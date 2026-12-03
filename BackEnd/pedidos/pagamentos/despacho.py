"""Intenção/lease antes do adapter; conciliação e cumprimento depois do retorno."""
from datetime import timedelta
import uuid

from django.db import transaction
from django.utils import timezone

from anuncios.models import Reserva
from pedidos.models import DespachoPagamento, TentativaPagamento
from pedidos.servicos import _bloquear_anuncio_e_produto

from .conciliacao import conciliar_consulta, guardar_sessao
from .contratos import (ErroFIN02, LEASE_SEGUNDOS, MAX_TENTATIVAS, RecursoMockDesconhecido,
                        contexto, digest, fora_de_transacao, validar_adapter, validar_destino_adapter)
from .efeitos import aplicar_material
from .persistencia import bloquear_tentativa, registrar, snapshot_pedido, validar_condicoes_comerciais, validar_reserva


def _reservar(tentativa_id, operacao, agora, snapshot_esperado=None, adapter=None):
    with transaction.atomic():
        pedido, obrigacao, t = bloquear_tentativa(tentativa_id)
        d = DespachoPagamento.objects.select_for_update().get(tentativa=t, operacao=operacao)
        if d.estado == "concluido":
            return d, None, None, False
        if d.lease_ate and d.lease_ate > agora:
            raise ErroFIN02("DESPACHO_EM_ANDAMENTO")
        if d.tentativas >= MAX_TENTATIVAS:
            raise ErroFIN02("DESPACHO_EXIGE_REVISAO_MANUAL")
        if d.proxima_tentativa_em and d.proxima_tentativa_em > agora:
            raise ErroFIN02("AGUARDAR_RETRY")
        if t.conciliacao in ("divergencia", "conflito_de_fatos"):
            raise ErroFIN02("CONCILIACAO_EXIGE_REVISAO")
        if operacao == "criar" and d.tentativas == 0 and t.expira_em <= agora:
            _encerrar_sem_envio(pedido, t, "expirado", agora)
            return d, None, None, False
        if operacao == "criar" and snapshot_esperado is not None:
            anuncio, produto = _bloquear_anuncio_e_produto(pedido.anuncio_id)
            if (obrigacao.snapshot_sha256 != snapshot_esperado
                    or digest(snapshot_pedido(pedido, produto.empresa_id)) != snapshot_esperado):
                raise ErroFIN02("SNAPSHOT_COMERCIAL_ALTERADO")
            validar_condicoes_comerciais(pedido, adapter=adapter)
            validar_reserva(pedido, produto, anuncio, agora)
        recuperar = d.tentativas > 0
        d.tentativas += 1
        d.estado = "enviando"
        d.lease_token = uuid.uuid4()
        d.lease_ate = agora + timedelta(seconds=LEASE_SEGUNDOS)
        d.proxima_tentativa_em = None
        d.save(update_fields=["tentativas", "estado", "lease_token", "lease_ate", "proxima_tentativa_em"])
        registrar(t, "auditoria", {"codigo": "DESPACHO_RESERVADO", "operacao": operacao,
                                   "numero": d.tentativas, "lease": str(d.lease_token)})
        return d, d.lease_token, contexto(t), recuperar


def _encerrar_sem_envio(pedido, tentativa, situacao, agora):
    # Sob lock do pedido; só permitido quando nenhuma chamada foi reservada.
    tentativa.financeiro_situacao = situacao
    tentativa.situacao = "canceled" if situacao == "cancelado" else "expired"
    tentativa.ocupa_obrigacao = False
    tentativa.save(update_fields=["financeiro_situacao", "situacao", "ocupa_obrigacao"])
    pedido.reserva_financeira_protegida = False
    pedido.situacao = tentativa.situacao
    pedido.save(update_fields=["reserva_financeira_protegida", "situacao", "atualizado_em"])
    Reserva.objects.filter(pedido=pedido).update(situacao="cancelada" if situacao == "cancelado" else "expirada", data_finalizacao=agora)
    tentativa.despachos_financeiros.update(estado="concluido", codigo_erro="ENCERRADO_SEM_ENVIO")
    registrar(tentativa, "auditoria", {"codigo": "ENCERRADO_SEM_ENVIO", "situacao": situacao})


def _concluir(despacho_id, token, *, codigo="", agora=None):
    d0 = DespachoPagamento.objects.get(pk=despacho_id)
    with transaction.atomic():
        _, _, t = bloquear_tentativa(d0.tentativa_id)
        d = DespachoPagamento.objects.select_for_update().get(pk=despacho_id)
        if d.lease_token != token:
            registrar(t, "auditoria", {"codigo": "RESPOSTA_DE_LEASE_ANTIGA", "lease": str(token)})
            return
        d.estado = "concluido"
        d.lease_token = None
        d.lease_ate = None
        d.codigo_erro = codigo
        d.save(update_fields=["estado", "lease_token", "lease_ate", "codigo_erro"])
        registrar(t, "auditoria", {"codigo": "DESPACHO_CONCLUIDO", "operacao": d.operacao, "numero": d.tentativas})


def _falhar(despacho_id, token, codigo, agora, *, aguardar_segundos=0):
    d0 = DespachoPagamento.objects.get(pk=despacho_id)
    with transaction.atomic():
        _, _, t = bloquear_tentativa(d0.tentativa_id)
        d = DespachoPagamento.objects.select_for_update().get(pk=despacho_id)
        registrar(t, "auditoria", {"codigo": codigo, "numero": d.tentativas, "lease": str(token)})
        if d.lease_token != token:
            return
        d.estado = "indeterminado"
        d.codigo_erro = codigo
        d.lease_token = None
        d.lease_ate = None
        d.proxima_tentativa_em = agora + timedelta(seconds=max(min(60, 2 ** d.tentativas), aguardar_segundos))
        d.save(update_fields=["estado", "codigo_erro", "lease_token", "lease_ate", "proxima_tentativa_em"])
        em_aberto = not t.confirmacao_id and t.financeiro_situacao not in ("rejeitado", "cancelado", "expirado")
        if em_aberto:
            t.financeiro_situacao = "indeterminado"
            t.situacao = "pending"
        if em_aberto and t.conciliacao not in ("divergencia", "conflito_de_fatos"):
            t.conciliacao = "resultado_indeterminado"
        t.save(update_fields=["financeiro_situacao", "situacao", "conciliacao"])


def executar_despacho(tentativa_id, adapter, *, operacao="criar", agora=None, snapshot_esperado=None):
    fora_de_transacao()
    validar_adapter(adapter)
    t0 = TentativaPagamento.objects.select_related("obrigacao").get(pk=tentativa_id)
    validar_destino_adapter(adapter, t0)
    if adapter.modo != "MOCK" and operacao != "criar":
        raise ErroFIN02("FIN03_CANCELAMENTO_FORA_DO_ESCOPO")
    if operacao not in ("criar", "cancelar"):
        raise ErroFIN02("OPERACAO_INVALIDA")
    inicio = agora or timezone.now()
    d, token, c, recuperar = _reservar(tentativa_id, operacao, inicio, snapshot_esperado, adapter)
    if token is None:
        return TentativaPagamento.objects.get(pk=tentativa_id)
    try:
        # Tudo abaixo, inclusive leitura ao adapter, está fora de atomic/locks.
        if recuperar:
            try:
                sessao = adapter.recuperar_sessao(c)
            except RecursoMockDesconhecido:
                if operacao != "criar" or getattr(adapter, "garantia_idempotencia", False) is not True:
                    raise
                sessao = adapter.criar_sessao(c)  # Mesma referência, chave e contexto.
        else:
            sessao = adapter.criar_sessao(c) if operacao == "criar" else adapter.cancelar_sessao(c)
        if operacao == "cancelar" and recuperar and sessao.estado.situacao.value not in ("confirmado", "cancelado", "rejeitado", "expirado"):
            sessao = adapter.cancelar_sessao(c)
        t = guardar_sessao(tentativa_id, sessao)
        if t.conciliacao in ("divergencia", "conflito_de_fatos"):
            raise ErroFIN02("SESSAO_DIVERGENTE")
        consulta = adapter.consultar(c)
        t = conciliar_consulta(tentativa_id, consulta, agora=agora or timezone.now())
    except Exception as erro:
        codigo = erro.codigo if isinstance(erro, ErroFIN02) else "RESULTADO_INDETERMINADO"
        _falhar(
            d.pk, token, codigo, agora or timezone.now(),
            aguardar_segundos=getattr(erro, "aguardar_segundos", 0),
        )
        raise ErroFIN02(codigo) from None
    codigo = ""
    if t.confirmacao_id:
        try:
            aplicar_material(t.pk, agora=agora)
        except ErroFIN02 as erro:
            codigo = erro.codigo  # Nunca repetir criação financeira por falha de baixa.
    _concluir(d.pk, token, codigo=codigo, agora=agora)
    return TentativaPagamento.objects.get(pk=tentativa_id)


def solicitar_cancelamento(tentativa_id, empresa, adapter, *, agora=None):
    fora_de_transacao()
    validar_adapter(adapter)
    with transaction.atomic():
        p, o, t = bloquear_tentativa(tentativa_id)
        if p.empresa_compradora_id != empresa.pk or not empresa.ativo:
            raise ErroFIN02("PEDIDO_NAO_ENCONTRADO")
        if p.material_cumprido or o.registros.filter(tipo="confirmacao").exists():
            raise ErroFIN02("CANCELAMENTO_NAO_E_REEMBOLSO")
        p.cancelamento_solicitado = True
        p.save(update_fields=["cancelamento_solicitado", "atualizado_em"])
        DespachoPagamento.objects.get_or_create(tentativa=t, operacao="cancelar")
        if t.despachos_financeiros.get(operacao="criar").tentativas == 0:
            _encerrar_sem_envio(p, t, "cancelado", agora or timezone.now())
            return t
    return executar_despacho(tentativa_id, adapter, operacao="cancelar", agora=agora)
