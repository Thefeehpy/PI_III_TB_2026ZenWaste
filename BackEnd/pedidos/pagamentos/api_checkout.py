"""Contrato do checkout hospedado disponível no ensaio local MOCK."""

import re
from contextlib import contextmanager

from django.conf import settings
from django.db import connection, transaction
from django.utils import timezone
from rest_framework.parsers import JSONParser
from rest_framework.response import Response

from autenticacao.servicos import VisaoAPIZenWaste, exigir_empresa
from pedidos.financeiro import calcular_material_centavos
from pedidos.models import EfeitoComercialPagamento, EventoWebhook, Pedido

from .contratos import ErroFIN02, MAX_TENTATIVAS, digest, fora_de_transacao, serializar
from .despacho import executar_despacho
from .persistencia import criar_intencao, snapshot_pedido


DIGEST = re.compile(r"[0-9a-f]{64}")
CHAVE = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
CONFLITOS = {
    "SNAPSHOT_COMERCIAL_ALTERADO", "CANCELAMENTO_COMERCIAL", "RESERVA_EXPIRADA",
    "RESERVA_DIVERGENTE", "MATERIAL_JA_CUMPRIDO", "SALDO_INSUFICIENTE",
    "OFERTA_INDISPONIVEL", "PRECONDICAO_COMERCIAL_INVALIDA", "CHAVE_REUTILIZADA",
    "CHAVE_OU_RECURSO_JA_RESERVADO", "OBRIGACAO_JA_RESERVADA", "OBRIGACAO_DIVERGENTE",
    "LEGADO_FINANCEIRO_NAO_CONVERTIVEL", "PEDIDO_INELEGIVEL",
    "MATERIAL_E_FRETE_DIVERGENTES", "MATERIAL_NAO_DISCRIMINADO", "VALOR_COMERCIAL_DIVERGENTE",
    "VENDEDORA_ASAAS_NAO_AUTORIZADA",
}
INDETERMINADOS = {
    "RESULTADO_INDETERMINADO", "DESPACHO_EM_ANDAMENTO", "AGUARDAR_RETRY",
    "DESPACHO_EXIGE_REVISAO_MANUAL", "SESSAO_DIVERGENTE", "CONCILIACAO_EXIGE_REVISAO",
    "RECURSO_MOCK_DESCONHECIDO", "ASAAS_OBJETO_CHECKOUT_RECUSADO",
}


def falha(codigo, http, mensagem):
    return Response({"codigo": codigo, "message": mensagem}, status=http)


def nao_encontrado():
    return falha("NAO_ENCONTRADO", 404, "Recurso não encontrado.")


@contextmanager
def leitura():
    fora_de_transacao()
    with transaction.atomic():
        with connection.cursor() as cursor:
            cursor.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        yield


def pedido_da_compradora(pk, empresa):
    return Pedido.objects.select_related("anuncio__produto__empresa", "transporte").filter(
        pk=pk, empresa_compradora=empresa, empresa_compradora__ativo=True,
    ).first()


def tentativas(pedido, backend):
    qs = pedido.pagamentos.select_related("obrigacao", "checkpoint", "confirmacao").filter(
        obrigacao__pedido=pedido, obrigacao__pagadora_id=pedido.empresa_compradora_id,
        modo=backend["modo"], provedor=backend["provedor"], ambiente=backend["ambiente"],
        finalidade="material", moeda="BRL", metodo="checkout",
    )
    if backend["modo"] == "ASAAS_PIX_SANDBOX":
        qs = qs.filter(conta_recebedora_ref=backend["conta_recebedora_ref"],
                       aplicacao_ref=backend["aplicacao_ref"],
                       obrigacao__recebedora_id=backend["vendedora_permitida_id"])
    return qs.order_by("-ocupa_obrigacao", "-criado_em", "-pk")


def pode_repetir(pedido, tentativa, agora):
    if (pedido.cancelamento_solicitado or pedido.material_cumprido
            or pedido.reserva_expira_em <= agora or pedido.situacao not in ("awaiting_payment", "pending")):
        return False
    if tentativa is None:
        return not pedido.pagamentos.exists()
    if tentativa.confirmacao_id or tentativa.conciliacao in ("divergencia", "conflito_de_fatos"):
        return False
    d = tentativa.despachos_financeiros.filter(operacao="criar").first()
    return bool(
        d and d.estado in ("novo", "indeterminado", "enviando")
        and d.tentativas < MAX_TENTATIVAS
        and (not d.lease_ate or d.lease_ate <= agora)
        and (not d.proxima_tentativa_em or d.proxima_tentativa_em <= agora)
    )


def revisar(pedido, agora, backend):
    recebedora = pedido.anuncio.produto.empresa
    snapshot = snapshot_pedido(pedido, recebedora.pk)
    transporte = getattr(pedido, "transporte", None) if pedido.modalidade_entrega == "quote" else None
    tentativa = tentativas(pedido, backend).first()
    sha = digest(snapshot)
    return {
        "pedido_id": str(pedido.pk),
        "empresa_id": str(pedido.empresa_compradora_id),
        "numero": pedido.numero,
        "item": {"nome": snapshot["material"], "quantidade": snapshot["quantidade"], "unidade": snapshot["unidade"]},
        "material_centavos": calcular_material_centavos(pedido.quantidade, pedido.preco_unitario),
        "moeda": "BRL",
        "recebedora": {"id": str(recebedora.pk), "nome": recebedora.razao_social},
        "frete": {
            "valor_centavos": int(transporte.valor_frete * 100) if transporte else None,
            "descricao": "Pagamento separado do material" if transporte else "Sem frete neste pedido",
        },
        "snapshot_digest": sha,
        "replay_permitido": (tentativa is None or tentativa.obrigacao.snapshot_sha256 == sha)
        and pode_repetir(pedido, tentativa, agora),
    }


def situacao(tentativa):
    estado = tentativa.financeiro_situacao
    if estado in ("cancelado", "rejeitado", "expirado"):
        return "expirado"
    return estado if estado in ("sessao_criada", "pendente", "confirmado") else "indeterminado"


def sessao(pedido, tentativa, revisao, agora):
    o = tentativa.obrigacao
    if (o.snapshot_sha256 != revisao["snapshot_digest"] or o.finalidade != "material" or o.moeda != "BRL"
            or o.valor_centavos != revisao["material_centavos"] or tentativa.valor_centavos != o.valor_centavos
            or str(o.recebedora_id) != revisao["recebedora"]["id"]):
        raise ErroFIN02("SNAPSHOT_COMERCIAL_ALTERADO")
    estado = situacao(tentativa)
    pendencias = []
    if tentativa.conciliacao != "regular" or estado == "indeterminado":
        pendencias.append("CONCILIACAO_PENDENTE")
    if pedido.cancelamento_solicitado and estado != "expirado":
        pendencias.append("CANCELAMENTO_PENDENTE")
    if tentativa.despachos_financeiros.exclude(estado="concluido").exists():
        pendencias.append("DESPACHO_PENDENTE")
    if EventoWebhook.objects.filter(
        financeiro_versao=2, provedor=tentativa.provedor, ambiente=tentativa.ambiente,
        conta_recebedora_ref=tentativa.conta_recebedora_ref, aplicacao_ref=tentativa.aplicacao_ref, processado=False,
    ).exists():
        pendencias.append("INBOX_PENDENTE")
    if tentativa.registros_financeiros.filter(tipo="posterior").exists():
        pendencias.append("FATOS_POSTERIORES")
    if estado == "confirmado" and (
        not tentativa.checkpoint_id or tentativa.checkpoint.dados.get("completo") is not True
        or not EfeitoComercialPagamento.objects.filter(
            tentativa=tentativa, confirmacao_id=tentativa.confirmacao_id, estado="aplicado",
        ).exists()
    ):
        pendencias.append("CONFIRMACAO_EM_REVISAO")
    recurso_sessao = tentativa.recursos_financeiros.filter(
        tipo="sessao", provedor=tentativa.provedor, ambiente=tentativa.ambiente,
        conta_recebedora_ref=tentativa.conta_recebedora_ref, aplicacao_ref=tentativa.aplicacao_ref,
    ).first()
    redirecionar = (
        not pendencias and estado in ("sessao_criada", "pendente")
        and tentativa.expira_em > agora and pedido.reserva_expira_em > agora
        and pedido.situacao in ("awaiting_payment", "pending") and not pedido.cancelamento_solicitado
        and tentativa.ocupa_obrigacao and not tentativa.confirmacao_id and not pedido.material_cumprido
        and recurso_sessao is not None
    )
    if redirecionar and tentativa.modo == "MOCK":
        checkout_url = f"/checkout/hospedado/pedido/{pedido.pk}/simulador/{tentativa.pk}"
    elif redirecionar and tentativa.modo == "ASAAS_PIX_SANDBOX":
        from .asaas_sandbox import url_checkout_sandbox
        checkout_url = url_checkout_sandbox(recurso_sessao.identificador)
    else:
        checkout_url = None
    return {
        "tentativa_id": str(tentativa.pk),
        "pedido_id": str(pedido.pk),
        "finalidade": "material",
        "modo": tentativa.modo,
        "moeda": "BRL",
        "valor_centavos": o.valor_centavos,
        "snapshot_digest": o.snapshot_sha256,
        "situacao": estado,
        "expira_em": serializar(tentativa.expira_em),
        "checkout_url": checkout_url,
        "checkout_resource_id": recurso_sessao.identificador if recurso_sessao and tentativa.modo == "ASAAS_PIX_SANDBOX" else None,
        "redirect_confirmado": redirecionar,
        "conciliacao_pendente": bool(pendencias),
        "recibo_id": str(tentativa.confirmacao_id) if tentativa.confirmacao_id and not pendencias else None,
    }, pendencias


class CheckoutAPI(VisaoAPIZenWaste):
    parser_classes = [JSONParser]
    operacao = ""

    def finalize_response(self, *args, **kwargs):
        resposta = super().finalize_response(*args, **kwargs)
        resposta["Cache-Control"] = "no-store"
        return resposta

    def _backend(self):
        if getattr(settings, "ASAAS_CHECKOUT_SANDBOX_ENABLED", False):
            from .asaas_sandbox import ASAAS_APPLICATION_REF, AsaasPixSandbox
            if not AsaasPixSandbox.configurado():
                return None
            return {
                "modo": "ASAAS_PIX_SANDBOX", "provedor": "asaas", "ambiente": "sandbox",
                "conta_recebedora_ref": settings.ASAAS_SANDBOX_WALLET_ID,
                "aplicacao_ref": ASAAS_APPLICATION_REF,
                "vendedora_permitida_id": str(settings.ASAAS_SANDBOX_SELLER_COMPANY_ID),
                "factory": lambda _pedido_id: AsaasPixSandbox(),
            }
        fabrica = getattr(settings, "FIN04_MOCK_ADAPTER", None)
        if settings.DEBUG and callable(fabrica):
            return {"modo": "MOCK", "provedor": "mock", "ambiente": "mock",
                    "conta_recebedora_ref": "", "aplicacao_ref": "zenwaste-fin02-mock",
                    "vendedora_permitida_id": "", "factory": fabrica}
        return None

    def _erro(self, erro):
        if erro.codigo == "PEDIDO_NAO_ENCONTRADO":
            return nao_encontrado()
        if erro.codigo in CONFLITOS:
            return falha(erro.codigo, 409, "A revisão ou a reserva do pedido exige atualização.")
        return falha("CHECKOUT_INDISPONIVEL", 503, "Serviço de checkout indisponível.")

    def get(self, requisicao, pk, tentativa_id=None):
        if self.operacao == "criar":
            return self.http_method_not_allowed(requisicao, pk)
        backend = self._backend()
        if not backend:
            return nao_encontrado()
        try:
            with leitura():
                empresa, erro = exigir_empresa(requisicao)
                if erro is not None:
                    return erro
                pedido = pedido_da_compradora(pk, empresa)
                if pedido is None:
                    return nao_encontrado()
                if tentativa_id is not None:
                    tentativa = tentativas(pedido, backend).filter(pk=tentativa_id).first()
                    if tentativa is None:
                        return nao_encontrado()
                else:
                    tentativa = tentativas(pedido, backend).first()
                agora = timezone.now()
                revisao = revisar(pedido, agora, backend)
                if self.operacao == "revisar":
                    return Response(revisao)
                resultado, pendencias = sessao(pedido, tentativa, revisao, agora) if tentativa else (None, [])
                if self.operacao == "recuperar":
                    return Response(resultado)
                valor = tentativa.confirmacao.dados["valor_centavos"] if tentativa and tentativa.confirmacao_id else 0
                return Response({
                    "pedido_id": str(pedido.pk), "snapshot_digest": revisao["snapshot_digest"],
                    "tentativa": resultado, "valor_confirmado_centavos": valor,
                    "ultima_conferencia": serializar(tentativa.checkpoint.criado_em if tentativa and tentativa.checkpoint_id else agora),
                    "pendencias": pendencias,
                })
        except ErroFIN02 as erro:
            return self._erro(erro)

    def post(self, requisicao, pk, tentativa_id=None):
        if self.operacao != "criar":
            return self.http_method_not_allowed(requisicao, pk)
        backend = self._backend()
        if not backend:
            return nao_encontrado()
        empresa, erro = exigir_empresa(requisicao)
        if erro is not None:
            return erro
        if pedido_da_compradora(pk, empresa) is None:
            return nao_encontrado()
        corpo = requisicao.data
        chave = requisicao.headers.get("Idempotency-Key", "")
        if (not isinstance(corpo, dict) or set(corpo) != {"finalidade", "snapshot_digest"}
                or corpo["finalidade"] != "material" or not isinstance(corpo["snapshot_digest"], str)
                or not DIGEST.fullmatch(corpo["snapshot_digest"]) or not CHAVE.fullmatch(chave)):
            return falha("COMANDO_INVALIDO", 400, "Informe finalidade material, revisão e chave idempotente válidas.")
        sha = corpo["snapshot_digest"]
        try:
            adapter = backend["factory"](pk)
            tentativa = criar_intencao(pk, empresa, chave, snapshot_esperado=sha,
                modo=backend["modo"], provedor=backend["provedor"], ambiente=backend["ambiente"],
                conta_recebedora_ref=backend["conta_recebedora_ref"], aplicacao_ref=backend["aplicacao_ref"],
                vendedora_permitida_id=backend["vendedora_permitida_id"])
            try:
                executar_despacho(tentativa.pk, adapter, snapshot_esperado=sha)
            except ErroFIN02 as erro:
                if erro.codigo not in INDETERMINADOS:
                    raise
            with leitura():
                pedido = pedido_da_compradora(pk, empresa)
                if pedido is None:
                    return nao_encontrado()
                tentativa = tentativas(pedido, backend).filter(pk=tentativa.pk).first()
                if tentativa is None:
                    return nao_encontrado()
                agora = timezone.now()
                resultado, pendencias = sessao(pedido, tentativa, revisar(pedido, agora, backend), agora)
                return Response(resultado, status=202 if pendencias else 200)
        except ErroFIN02 as erro:
            return self._erro(erro)
