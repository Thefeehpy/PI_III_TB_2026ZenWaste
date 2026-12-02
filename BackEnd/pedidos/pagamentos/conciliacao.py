"""Fatos financeiros commitados antes do cumprimento. Nenhum HTTP neste módulo."""
from dataclasses import replace
from datetime import datetime

from django.db import transaction
from django.utils import timezone

from anuncios.models import Reserva
from pedidos.financeiro import (ContextoComercial, EstadoFinanceiro, FatoFinanceiroConfirmado,
    FatoFinanceiroPosterior, ObservacaoPagamento, RecursoFinanceiro, SituacaoConciliacao,
    SituacaoFinanceira, SituacaoPedido, SituacaoReserva, TipoRecursoFinanceiro,
    conciliar_fato_posterior, conciliar_pagamento)
from pedidos.models import EfeitoComercialPagamento, RecursoPagamento, RegistroFinanceiro, TentativaPagamento

from .contratos import ConsultaAdapter, ErroFIN02, contexto, digest, fora_de_transacao, identificador, serializar
from .persistencia import bloquear_tentativa, registrar


def recurso_dto(recurso):
    from pedidos.financeiro import AmbienteFinanceiro, ModoFinanceiro, ProvedorFinanceiro, ProvenienciaFinanceira
    t = recurso.tentativa
    p = ProvenienciaFinanceira(ModoFinanceiro(t.modo), ProvedorFinanceiro(recurso.provedor),
        AmbienteFinanceiro(recurso.ambiente), recurso.conta_recebedora_ref, recurso.aplicacao_ref)
    return RecursoFinanceiro(TipoRecursoFinanceiro(recurso.tipo), recurso.identificador, p)


def vincular_recurso(tentativa, recurso):
    c = contexto(tentativa)
    if recurso.proveniencia != c.recebedor.proveniencia:
        raise ErroFIN02("NAMESPACE_DIVERGENTE")
    identificador(recurso.identificador)
    r, _ = RecursoPagamento.objects.get_or_create(
        provedor=tentativa.provedor, ambiente=tentativa.ambiente, conta_recebedora_ref=tentativa.conta_recebedora_ref,
        aplicacao_ref=tentativa.aplicacao_ref, tipo=recurso.tipo.value, identificador=recurso.identificador,
        defaults={"tentativa": tentativa})
    if r.tentativa_id != tentativa.pk:
        raise ErroFIN02("RECURSO_JA_VINCULADO")
    return r


def carregar_estado(tentativa):
    c = contexto(tentativa)
    confirmado = None
    if tentativa.confirmacao_id:
        registro = tentativa.confirmacao
        confirmado = FatoFinanceiroConfirmado(c.correlacao, recurso_dto(registro.recurso), c.obrigacao.moeda,
            registro.dados["valor_centavos"], datetime.fromisoformat(registro.dados["confirmado_em"]))
    posteriores = tuple(FatoFinanceiroPosterior(recurso_dto(r.recurso), confirmado.recurso,
            r.dados["moeda"], r.dados["valor_centavos"])
        for r in tentativa.registros_financeiros.filter(tipo="posterior").select_related("recurso__tentativa")
    ) if confirmado else ()
    return EstadoFinanceiro(c, SituacaoFinanceira(tentativa.financeiro_situacao), "financeiro_persistido",
        SituacaoConciliacao(tentativa.conciliacao), confirmado, posteriores)


def _comercial(pedido):
    reserva = Reserva.objects.filter(pedido=pedido).first()
    estado_reserva = (SituacaoReserva.ENCERRADA if pedido.material_cumprido else
        SituacaoReserva.ATIVA if reserva and reserva.situacao in ("pronta", "em_captacao") else SituacaoReserva.EXPIRADA)
    return ContextoComercial(str(pedido.pk), SituacaoPedido(pedido.situacao), estado_reserva,
        pedido.reserva_expira_em, bool(reserva) and not pedido.material_cumprido, pedido.cancelamento_solicitado)


def _pendencia(tentativa, codigo, *, inbox=None, observado_sha=None):
    registrar(tentativa, "auditoria", {"codigo": codigo, "observado_sha256": observado_sha}, inbox=inbox)
    tentativa.conciliacao = ("conflito_de_fatos" if tentativa.conciliacao == "conflito_de_fatos" else "divergencia")
    tentativa.save(update_fields=["conciliacao"])


def guardar_sessao(tentativa_id, sessao):
    fora_de_transacao()
    with transaction.atomic():
        _, _, t = bloquear_tentativa(tentativa_id)
        if sessao.estado.contexto != contexto(t) or sessao.recurso is None:
            _pendencia(t, "SESSAO_DIVERGENTE")
            return t
        vincular_recurso(t, sessao.recurso)
        # Não aceitar decisão comercial ou estado final vindos da sessão.
        registrar(t, "auditoria", {"codigo": "SESSAO_RECUPERADA", "tipo": sessao.recurso.tipo.value})
        return t


def conciliar_consulta(tentativa_id, consulta, *, inbox=None, agora=None):
    fora_de_transacao()
    if not isinstance(consulta, ConsultaAdapter) or not isinstance(consulta.observacao, ObservacaoPagamento):
        raise ErroFIN02("CONTRATO_DE_CONSULTA_INVALIDO")
    if type(consulta.revisao) is not int or not 1 <= consulta.revisao < 2**63:
        raise ErroFIN02("REVISAO_DA_FONTE_INVALIDA")
    agora = agora or timezone.now()
    with transaction.atomic():
        pedido, o, t = bloquear_tentativa(tentativa_id)
        estado = carregar_estado(t)
        obs = consulta.observacao
        # Detalhe textual externo não é propagado para histórico/log de erro.
        obs = ObservacaoPagamento(obs.correlacao, obs.recurso, obs.situacao,
            obs.situacao.value if isinstance(obs.situacao, SituacaoFinanceira) else "desconhecido",
            obs.moeda, obs.valor_centavos, obs.ocorrido_em)
        if consulta.pendencias:
            permitidas = {"PAGADORA_NAO_COMPROVADA", "AMBIENTE_A_CONFIRMAR_FIN05", "COMPLETUDE_NAO_COMPROVADA"}
            if not isinstance(consulta.pendencias, tuple) or any(p not in permitidas for p in consulta.pendencias):
                raise ErroFIN02("PENDENCIA_DA_FONTE_INVALIDA")
            if obs.correlacao != estado.contexto.correlacao or obs.recurso.proveniencia != estado.contexto.recebedor.proveniencia:
                _pendencia(t, "OBSERVACAO_DIVERGENTE", inbox=inbox, observado_sha=digest(obs))
                return t
            try:
                # Identidade observada não equivale a confirmação: reter IDs inclusive
                # quando o webhook chega antes da resposta de criação.
                vincular_recurso(t, obs.recurso)
                if consulta.recurso_origem is not None:
                    vincular_recurso(t, consulta.recurso_origem)
            except ErroFIN02 as erro:
                _pendencia(t, erro.codigo, inbox=inbox, observado_sha=digest(obs))
                return t
            registrar(t, "auditoria", {"codigo": "PROVA_PROVEDOR_INCOMPLETA", "pendencias": consulta.pendencias,
                "situacao_observada": obs.situacao.value if isinstance(obs.situacao, SituacaoFinanceira) else "desconhecido",
                "valor_centavos": obs.valor_centavos, "moeda": obs.moeda, "recurso": obs.recurso.identificador,
                "revisao_fonte": consulta.revisao}, inbox=inbox)
            _pendencia(t, "PROVA_PROVEDOR_INCOMPLETA", inbox=inbox, observado_sha=digest(obs))
            return t
        if t.modo != "MOCK":
            # FIN-05 deve revisar/atestar as provas do PSP antes de liberar esta fronteira.
            _pendencia(t, "FIN03_COMPROVACAO_NAO_HABILITADA", inbox=inbox, observado_sha=digest(obs))
            return t
        resultado = conciliar_pagamento(estado, obs, _comercial(pedido), agora=agora)
        if resultado.estado is None:
            raise ErroFIN02("ESTADO_FINANCEIRO_AUSENTE")
        valido = (consulta.pagadora_id == str(o.pagadora_id)
                  and obs.correlacao == estado.contexto.correlacao and obs.recurso.proveniencia == estado.contexto.recebedor.proveniencia
                  and obs.moeda == o.moeda and type(obs.valor_centavos) is int and obs.valor_centavos == o.valor_centavos
                  and obs.ocorrido_em <= agora and obs.recurso.tipo not in (TipoRecursoFinanceiro.REFUND, TipoRecursoFinanceiro.CHARGEBACK)
                  and (obs.situacao is not SituacaoFinanceira.CONFIRMADO or obs.recurso.tipo is TipoRecursoFinanceiro.PAYMENT))
        if not valido:
            _pendencia(t, "OBSERVACAO_DIVERGENTE", inbox=inbox, observado_sha=digest({"observacao": obs, "pagadora_id": consulta.pagadora_id}))
            return t
        try:
            recurso = vincular_recurso(t, obs.recurso)
            if consulta.recurso_origem is not None:
                vincular_recurso(t, consulta.recurso_origem)
        except ErroFIN02 as erro:
            _pendencia(t, erro.codigo, inbox=inbox, observado_sha=digest(obs))
            return t
        registrar(t, "observacao", obs, recurso=recurso, inbox=inbox)
        novo = resultado.estado
        if obs.situacao is SituacaoFinanceira.CONFIRMADO:
            # Registrar também confirmação conflitante: não apagar dinheiro observado.
            registro = registrar(t, "confirmacao", {"moeda": obs.moeda, "valor_centavos": obs.valor_centavos,
                "confirmado_em": obs.ocorrido_em, "recurso": obs.recurso.identificador}, recurso=recurso, inbox=inbox)
            if not t.confirmacao_id:
                t.confirmacao = registro
            outros = o.tentativas.exclude(pk=t.pk).filter(ocupa_obrigacao=True)
            if outros.exists():
                outros.update(conciliacao="conflito_de_fatos")
                novo = replace(novo, conciliacao=SituacaoConciliacao.CONFLITO)
            else:
                t.ocupa_obrigacao = True
        for posterior in consulta.posteriores:
            if not isinstance(posterior, FatoFinanceiroPosterior):
                registrar(t, "auditoria", {"codigo": "FATO_POSTERIOR_INVALIDO"}, inbox=inbox)
                novo = replace(novo, conciliacao=SituacaoConciliacao.DIVERGENCIA)
                continue
            conciliado = conciliar_fato_posterior(novo, posterior)
            if conciliado.estado and posterior in conciliado.estado.fatos_posteriores:
                try:
                    r = vincular_recurso(t, posterior.recurso)
                    registrar(t, "posterior", {"moeda": posterior.moeda, "valor_centavos": posterior.valor_centavos,
                        "pagamento": posterior.pagamento.identificador}, recurso=r, inbox=inbox)
                except ErroFIN02 as erro:
                    conciliado = replace(conciliado, estado=replace(novo, conciliacao=SituacaoConciliacao.CONFLITO))
                    registrar(t, "auditoria", {"codigo": erro.codigo}, inbox=inbox)
            novo = conciliado.estado
        t.financeiro_situacao = novo.situacao.value
        t.conciliacao = novo.conciliacao.value
        t.situacao = {"confirmado": "paid", "rejeitado": "failed", "cancelado": "canceled", "expirado": "expired"}.get(t.financeiro_situacao, "pending")
        if t.financeiro_situacao in ("rejeitado", "cancelado", "expirado") and not t.confirmacao_id and t.conciliacao == "regular":
            t.ocupa_obrigacao = False
            pedido.reserva_financeira_protegida = False
            if t.financeiro_situacao in ("cancelado", "expirado"):
                pedido.situacao = "canceled" if t.financeiro_situacao == "cancelado" else "expired"
                Reserva.objects.filter(pedido=pedido).update(situacao="cancelada" if pedido.situacao == "canceled" else "expirada",
                                                            data_finalizacao=agora)
            pedido.save(update_fields=["reserva_financeira_protegida", "situacao", "atualizado_em"])
        # A ausência de itens em resposta antiga nunca apaga fatos posteriores.
        anterior = t.checkpoint
        posteriores_validos = tuple(p for p in consulta.posteriores if isinstance(p, FatoFinanceiroPosterior))
        sha_consulta = digest({"observacao": obs, "posteriores": posteriores_validos})
        revisionavel = not anterior or consulta.revisao > anterior.dados["revisao_fonte"]
        if anterior and consulta.revisao == anterior.dados["revisao_fonte"]:
            if sha_consulta != anterior.dados["sha_consulta"]:
                t.conciliacao = "conflito_de_fatos"
            revisionavel = sha_consulta == anterior.dados["sha_consulta"]
        completos = (consulta.completo is True and len(posteriores_validos) == len(consulta.posteriores)
                     and set(novo.fatos_posteriores) <= set(posteriores_validos))
        if revisionavel:
            t.checkpoint = registrar(t, "checkpoint", {"revisao_fonte": consulta.revisao, "sha_consulta": sha_consulta,
                "completo": completos, "posteriores_sha256": sorted({digest(p) for p in posteriores_validos})}, inbox=inbox)
        t.save(update_fields=["confirmacao", "checkpoint", "financeiro_situacao", "conciliacao", "situacao", "ocupa_obrigacao"])
        if t.confirmacao_id:
            efeito, criado = EfeitoComercialPagamento.objects.get_or_create(obrigacao=o,
                defaults={"tentativa": t, "confirmacao": t.confirmacao,
                          "estado": "pendente" if t.conciliacao == "regular" and not novo.fatos_posteriores else "excecao",
                          "codigo_erro": "" if t.conciliacao == "regular" and not novo.fatos_posteriores else "CONCILIACAO_PENDENTE"})
        return t
