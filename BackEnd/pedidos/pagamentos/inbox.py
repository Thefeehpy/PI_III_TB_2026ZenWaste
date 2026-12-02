from datetime import timedelta
import uuid

from django.db import transaction
from django.utils import timezone

from pedidos.financeiro import (AmbienteFinanceiro, ModoFinanceiro, NotificacaoFinanceira,
                               ProvedorFinanceiro, ProvenienciaFinanceira, RecursoFinanceiro, TipoRecursoFinanceiro)
from pedidos.models import EventoWebhook, RecursoPagamento, TentativaPagamento

from .conciliacao import conciliar_consulta
from .contratos import (ErroFIN02, LEASE_SEGUNDOS, MAX_TENTATIVAS, digest, fora_de_transacao,
                        identificador, validar_adapter)
from .efeitos import aplicar_material
from .persistencia import registrar


def receber_notificacao(notificacao, *, referencia_externa="", adapter=None):
    fora_de_transacao()
    if not isinstance(notificacao, NotificacaoFinanceira):
        raise ErroFIN02("NOTIFICACAO_INVALIDA")
    p = notificacao.recurso.proveniencia
    if p.modo is not ModoFinanceiro.MOCK or p.ambiente is not AmbienteFinanceiro.MOCK or p.provedor is not ProvedorFinanceiro.MOCK:
        if adapter is None:
            raise ErroFIN02("SOMENTE_NOTIFICACAO_MOCK")
        validar_adapter(adapter)
        if adapter.modo != "MERCADO_PAGO_HOMOLOG" or adapter.proveniencia != p:
            raise ErroFIN02("NOTIFICACAO_CONTEXTO_DIVERGENTE")
    identificador(notificacao.evento_id)
    identificador(notificacao.recurso.identificador)
    if referencia_externa:
        identificador(referencia_externa)
    conteudo = {"notificacao": notificacao, "referencia_externa": referencia_externa}
    sha = digest(conteudo)
    with transaction.atomic():
        e, criado = EventoWebhook.objects.get_or_create(financeiro_versao=2, provedor=p.provedor.value, ambiente=p.ambiente.value,
            conta_recebedora_ref=p.conta_recebedora_ref, aplicacao_ref=p.aplicacao_ref,
            topico=notificacao.recurso.tipo.value, identificador_externo=notificacao.evento_id,
            defaults={"modo": p.modo.value, "recurso_tipo": notificacao.recurso.tipo.value,
                      "recurso_identificador": notificacao.recurso.identificador, "referencia_externa": referencia_externa,
                      "conteudo_sha256": sha, "estado": "recebido"})
        if not criado and e.conteudo_sha256 != sha:
            e.estado = "divergente"
            e.codigo_erro = "ID_DE_NOTIFICACAO_CONFLITANTE"
            e.processado = False
            e.save(update_fields=["estado", "codigo_erro", "processado"])
            registrar(None, "auditoria", {"codigo": e.codigo_erro, "sha_observado": sha}, inbox=e)
        return e  # Somente depois da saída de atomic o chamador pode enviar ACK.


def processar_notificacao(evento_id, adapter, *, agora=None):
    fora_de_transacao()
    validar_adapter(adapter)
    agora = agora or timezone.now()
    with transaction.atomic():
        e = EventoWebhook.objects.select_for_update().get(pk=evento_id, financeiro_versao=2)
        if e.modo != adapter.modo or (e.modo != "MOCK" and (
                e.conta_recebedora_ref != adapter.proveniencia.conta_recebedora_ref
                or e.aplicacao_ref != adapter.proveniencia.aplicacao_ref
                or e.ambiente != adapter.proveniencia.ambiente.value or e.provedor != adapter.proveniencia.provedor.value)):
            raise ErroFIN02("ADAPTER_CONTEXTO_DIVERGENTE")
        if e.processado:
            return e
        if e.estado == "divergente":
            raise ErroFIN02("ID_DE_NOTIFICACAO_CONFLITANTE")
        if e.lease_ate and e.lease_ate > agora:
            raise ErroFIN02("INBOX_EM_ANDAMENTO")
        if e.tentativas >= MAX_TENTATIVAS:
            raise ErroFIN02("INBOX_EXIGE_REVISAO_MANUAL")
        e.tentativas += 1
        e.lease_token = uuid.uuid4()
        e.lease_ate = agora + timedelta(seconds=LEASE_SEGUNDOS)
        e.estado = "processando"
        e.save(update_fields=["tentativas", "lease_token", "lease_ate", "estado"])
        token = e.lease_token
    codigo, alvo = "", None
    try:
        p = ProvenienciaFinanceira(ModoFinanceiro(e.modo), ProvedorFinanceiro(e.provedor), AmbienteFinanceiro(e.ambiente),
                                   e.conta_recebedora_ref, e.aplicacao_ref)
        recurso = RecursoFinanceiro(TipoRecursoFinanceiro(e.recurso_tipo), e.recurso_identificador, p)
        consulta = adapter.consultar_evento(NotificacaoFinanceira(e.identificador_externo, recurso))
        if consulta.recurso_origem != recurso:
            raise ErroFIN02("ORIGEM_DA_CONSULTA_DIVERGENTE")
        if e.referencia_externa and e.referencia_externa != consulta.observacao.correlacao.referencia_externa:
            raise ErroFIN02("REFERENCIA_DA_NOTIFICACAO_DIVERGENTE")
        vinculo = RecursoPagamento.objects.filter(provedor=e.provedor, ambiente=e.ambiente,
            conta_recebedora_ref=e.conta_recebedora_ref, aplicacao_ref=e.aplicacao_ref, tipo=e.recurso_tipo,
            identificador=e.recurso_identificador).first()
        alvo = (vinculo.tentativa_id if vinculo else consulta.observacao.correlacao.tentativa_id)
        t = TentativaPagamento.objects.filter(pk=alvo, obrigacao__isnull=False, modo=e.modo, ambiente=e.ambiente,
            provedor=e.provedor, conta_recebedora_ref=e.conta_recebedora_ref, aplicacao_ref=e.aplicacao_ref).first()
        if not t:
            raise ErroFIN02("EVENTO_ORFAO")
        t = conciliar_consulta(t.pk, consulta, inbox=e, agora=agora)
        if t.conciliacao in ("divergencia", "conflito_de_fatos", "resultado_indeterminado"):
            codigo = "CONCILIACAO_PENDENTE"
        elif t.confirmacao_id:
            try:
                aplicar_material(t.pk, agora=agora)
            except ErroFIN02:
                pass  # Fato confirmado e recibo retentável independem do ACK.
    except Exception as erro:
        codigo = erro.codigo if isinstance(erro, ErroFIN02) else "CONSULTA_INDISPONIVEL"
    with transaction.atomic():
        atual = EventoWebhook.objects.select_for_update().get(pk=e.pk)
        if atual.lease_token != token:
            return atual
        if atual.estado == "divergente":
            atual.lease_token = None
            atual.lease_ate = None
            atual.save(update_fields=["lease_token", "lease_ate"])
            return atual
        if alvo and TentativaPagamento.objects.filter(pk=alvo, obrigacao__isnull=False,
                conta_recebedora_ref=atual.conta_recebedora_ref, aplicacao_ref=atual.aplicacao_ref).exists():
            atual.pagamento_id = alvo
        atual.codigo_erro = codigo
        atual.estado = ("processado" if not codigo else "orfao" if codigo == "EVENTO_ORFAO" else "pendente")
        atual.processado = not bool(codigo)
        atual.lease_token = None
        atual.lease_ate = None
        atual.save(update_fields=["pagamento", "codigo_erro", "estado", "processado", "lease_token", "lease_ate"])
        if codigo:
            registrar(None, "auditoria", {"codigo": codigo, "numero": atual.tentativas}, inbox=atual)
        return atual
