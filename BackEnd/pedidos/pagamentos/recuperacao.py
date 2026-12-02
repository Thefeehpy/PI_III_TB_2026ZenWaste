"""Lote limitado para execução server-side com adapter MOCK injetado.

Não agenda jobs, não aceita configuração de provedores pelo navegador e não
abre transação em torno do adapter. Cada serviço verifica sua própria lease.
"""
from django.db.models import Q
from django.utils import timezone
from pedidos.models import DespachoPagamento, EfeitoComercialPagamento, EventoWebhook
from .contratos import ErroFIN02, MAX_TENTATIVAS, fora_de_transacao, validar_adapter
from .despacho import executar_despacho
from .efeitos import aplicar_material
from .inbox import processar_notificacao


def recuperar_pendencias(adapter, *, limite=20, agora=None):
    fora_de_transacao()
    validar_adapter(adapter)
    if type(limite) is not int or not 1 <= limite <= 100:
        raise ErroFIN02("LIMITE_DE_LOTE_INVALIDO")
    agora = agora or timezone.now()
    resultados = []
    livres = Q(lease_ate__isnull=True) | Q(lease_ate__lte=agora)
    despachos = DespachoPagamento.objects.filter(livres, estado__in=["novo", "enviando", "indeterminado"],
        tentativas__lt=MAX_TENTATIVAS).filter(Q(proxima_tentativa_em__isnull=True) | Q(proxima_tentativa_em__lte=agora)).order_by("criado_em")
    inbox = EventoWebhook.objects.filter(livres, financeiro_versao=2, processado=False,
        estado__in=["recebido", "processando", "pendente", "orfao"], tentativas__lt=MAX_TENTATIVAS).order_by("recebido_em")
    efeitos = EfeitoComercialPagamento.objects.filter(estado__in=["pendente", "falha"], tentativas__lt=MAX_TENTATIVAS,
        tentativa__conciliacao="regular").order_by("pk")
    despachos = despachos.filter(tentativa__modo=adapter.modo)
    inbox = inbox.filter(modo=adapter.modo)
    efeitos = efeitos.filter(tentativa__modo=adapter.modo)
    if adapter.modo != "MOCK":
        p = adapter.proveniencia
        namespace = {"conta_recebedora_ref": p.conta_recebedora_ref, "aplicacao_ref": p.aplicacao_ref,
                     "provedor": p.provedor.value, "ambiente": p.ambiente.value}
        despachos = despachos.filter(**{"tentativa__"+k: v for k, v in namespace.items()})
        inbox = inbox.filter(**namespace)
        efeitos = efeitos.none()
    for categoria, registros in (("despacho", despachos), ("inbox", inbox), ("efeito", efeitos)):
        for r in registros[:limite-len(resultados)]:
            try:
                if categoria == "despacho":
                    executar_despacho(r.tentativa_id, adapter, operacao=r.operacao, agora=agora)
                elif categoria == "inbox":
                    processar_notificacao(r.pk, adapter, agora=agora)
                else:
                    aplicar_material(r.tentativa_id, agora=agora)
                codigo = "EXECUTADO"
            except ErroFIN02 as erro:
                codigo = erro.codigo
            resultados.append({"categoria": categoria, "id": str(r.pk), "resultado": codigo})
        if len(resultados) == limite:
            break
    return tuple(resultados)
