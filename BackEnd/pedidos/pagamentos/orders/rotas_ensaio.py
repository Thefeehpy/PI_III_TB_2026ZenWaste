"""URLConf exclusiva de ensaio. A aplicação normal não inclui estas rotas."""

import logging
import re
from urllib.parse import urlsplit

from django.conf import settings
from django.urls import path
from django.utils import timezone
from rest_framework.parsers import JSONParser
from rest_framework.response import Response

from acesso.views import VisaoAPIAcesso, VisaoAPIPerfil, VisaoAPISaida
from autenticacao.servicos import VisaoAPIZenWaste, exigir_empresa

from ..api_checkout import CHAVE, CONFLITOS, DIGEST, falha, leitura, nao_encontrado, pedido_da_compradora, revisar
from ..contratos import ErroFIN02, serializar
from ..despacho import executar_despacho
from ..persistencia import criar_intencao
from .ensaio import AdapterOrdersEnsaio, RECUPERAVEIS


log = logging.getLogger("fin05")


def ensaio(requisicao):
    adapter = getattr(settings, "FIN05_ORDERS_ENSAIO", None)
    if (type(adapter) is not AdapterOrdersEnsaio or settings.DEBUG or not requisicao.is_secure()
            or requisicao.get_host() != urlsplit(adapter.autorizacao.origem_zenwaste).netloc
            or not adapter.autorizacao.inicio <= timezone.now() < adapter.autorizacao.fim):
        return None
    return adapter


def resposta_checkout(adapter, pedido, revisao, t):
    ordenada = t.registros_financeiros.filter(
        dados__codigo="PROVA_PROVEDOR_INCOMPLETA", dados__situacao_observada__isnull=False,
    ).order_by("-criado_em")
    observacao = ordenada.first()
    recursos = t.recursos_financeiros.filter(tipo="order")
    link = t.registros_financeiros.filter(dados__codigo="FIN05_REDIRECT_VALIDADO").order_by("-criado_em").first()
    estado_envio = t.despachos_financeiros.get(operacao="criar")
    ordem = observacao.dados.get("recurso") if observacao else None
    pode_abrir = (
        observacao and link and observacao.dados.get("situacao_observada") == "sessao_criada"
        and not ordenada.exclude(dados__situacao_observada="sessao_criada").exists()
        and link.dados.get("order") == ordem and recursos.count() == 1 and recursos.filter(identificador=ordem).exists()
        and not t.confirmacao_id and not adapter.notificacao_recebida(t)
        and not t.registros_financeiros.filter(dados__codigo="FIN05_SYNC_DIVERGENTE").exists()
        and not pedido.cancelamento_solicitado and not pedido.material_cumprido
        and t.ocupa_obrigacao and t.expira_em > timezone.now()
        and (estado_envio.estado == "concluido" or (estado_envio.estado == "indeterminado" and
             t.registros_financeiros.filter(dados__codigo="FIN05_CONSULTA_RESERVADA").exists()))
    )
    if t.obrigacao.snapshot_sha256 != revisao["snapshot_digest"] or t.valor_centavos != revisao["material_centavos"]:
        raise ErroFIN02("SNAPSHOT_COMERCIAL_ALTERADO")
    return {
        "tentativa_id": str(t.pk), "pedido_id": str(pedido.pk), "finalidade": "material",
        "modo": adapter.modo, "moeda": "BRL", "valor_centavos": t.valor_centavos,
        "snapshot_digest": t.obrigacao.snapshot_sha256,
        "situacao": "pendente" if pode_abrir else "indeterminado",
        "expira_em": serializar(min(t.expira_em, adapter.autorizacao.fim)),
        "checkout_url": f"https://www.mercadopago.com.br/checkout/v1/redirect?order_id={ordem}" if pode_abrir else None,
        "redirect_confirmado": bool(pode_abrir), "conciliacao_pendente": not pode_abrir, "recibo_id": None,
    }


class VisaoEnsaio(VisaoAPIZenWaste):
    def finalize_response(self, *args, **kwargs):
        resposta = super().finalize_response(*args, **kwargs)
        resposta["Cache-Control"] = "no-store"
        resposta["Referrer-Policy"] = "no-referrer"
        return resposta


class AcessoEnsaio(VisaoAPIAcesso):
    def post(self, requisicao):
        adapter = ensaio(requisicao)
        if adapter is None:
            return nao_encontrado()
        resposta = super().post(requisicao)
        if resposta.status_code == 200 and resposta.data["user"]["id"] != adapter.autorizacao.compradora_id:
            return nao_encontrado()
        resposta["Cache-Control"] = "no-store"
        return resposta


class CheckoutOrdersEnsaio(VisaoEnsaio):
    parser_classes = [JSONParser]
    acao = ""

    def despacho(self, requisicao, pk, tentativa_id=None):
        adapter = ensaio(requisicao)
        if adapter is None or adapter.autorizacao.pedido_id != pk:
            return nao_encontrado()
        empresa, erro = exigir_empresa(requisicao)
        if erro is not None:
            return erro
        if str(empresa.pk) != adapter.autorizacao.compradora_id:
            return nao_encontrado()
        try:
            if requisicao.method == "POST":
                return self._escrever(requisicao, adapter, empresa, pk)
            return self._ler(adapter, empresa, pk, tentativa_id)
        except ErroFIN02 as erro:
            if erro.codigo == "PEDIDO_NAO_ENCONTRADO":
                return nao_encontrado()
            if erro.codigo in CONFLITOS or erro.codigo in {
                "FIN05_CONTEXTO_NAO_AUTORIZADO", "FIN05_RESERVA_INSUFICIENTE", "FIN05_LIMITE_CONSULTAS",
                "FIN05_ENSAIO_INTERROMPIDO", "AGUARDAR_RETRY",
            }:
                return falha(erro.codigo, 409, "O estado do ensaio impede esta ação.")
            return falha("FIN05_SERVICO_INDISPONIVEL", 503, "Consulte a mesma tentativa antes de prosseguir.")

    def get(self, requisicao, pk, tentativa_id=None):
        if self.acao in ("criar", "sincronizar"):
            return self.http_method_not_allowed(requisicao, pk)
        return self.despacho(requisicao, pk, tentativa_id)

    def post(self, requisicao, pk, tentativa_id=None):
        if self.acao not in ("criar", "sincronizar"):
            return self.http_method_not_allowed(requisicao, pk)
        return self.despacho(requisicao, pk)

    def _ler(self, adapter, empresa, pk, tentativa_id=None):
        with leitura():
            pedido = pedido_da_compradora(pk, empresa)
            if pedido is None:
                return nao_encontrado()
            t = adapter.tentativa()
            revisao = revisar(pedido, timezone.now())
            revisao["replay_permitido"] = t is None and revisao["replay_permitido"]
            if self.acao == "revisar":
                return Response(revisao)
            if tentativa_id is not None and (t is None or t.pk != tentativa_id):
                return nao_encontrado()
            sessao = resposta_checkout(adapter, pedido, revisao, t) if t else None
            if self.acao in ("recuperar", "criar"):
                return Response(sessao, status=202 if self.acao == "criar" and sessao and sessao["conciliacao_pendente"] else 200)
            pendencias = ["PROVA_PROVEDOR_INCOMPLETA"] if sessao and sessao["conciliacao_pendente"] else []
            return Response({"pedido_id": str(pk), "snapshot_digest": revisao["snapshot_digest"], "tentativa": sessao,
                "valor_confirmado_centavos": 0, "ultima_conferencia": serializar(timezone.now()), "pendencias": pendencias})

    def _escrever(self, requisicao, adapter, empresa, pk):
        pedido = pedido_da_compradora(pk, empresa)
        if pedido is None:
            return nao_encontrado()
        if self.acao == "sincronizar":
            t = adapter.tentativa()
            if t is None:
                return nao_encontrado()
            adapter.sincronizar(t)
            return self._ler(adapter, empresa, pk)
        corpo = requisicao.data
        chave = requisicao.headers.get("Idempotency-Key", "")
        if (not isinstance(corpo, dict) or set(corpo) != {"finalidade", "snapshot_digest"}
                or corpo["finalidade"] != "material" or not isinstance(corpo["snapshot_digest"], str)
                or not DIGEST.fullmatch(corpo["snapshot_digest"]) or not CHAVE.fullmatch(chave)):
            return falha("COMANDO_INVALIDO", 400, "Revise o pedido e informe a chave idempotente.")
        sha = corpo["snapshot_digest"]
        t = criar_intencao(pk, empresa, chave, snapshot_esperado=sha, modo=adapter.modo, adapter=adapter)
        if not t.despachos_financeiros.get(operacao="criar").tentativas:
            try:
                executar_despacho(t.pk, adapter, snapshot_esperado=sha)
            except ErroFIN02 as erro:
                if erro.codigo in CONFLITOS:
                    raise
                if erro.codigo not in RECUPERAVEIS | {"DESPACHO_EM_ANDAMENTO", "AGUARDAR_RETRY"}:
                    adapter.interromper(t, erro.codigo)
                # A intenção permaneceu gravada. O cliente pode ler e solicitar consulta, nunca outro POST no PSP.
        return self._ler(adapter, empresa, pk)


class WebhookOrdersEnsaio(VisaoEnsaio):
    def post(self, requisicao):
        adapter = ensaio(requisicao)
        if adapter is None:
            return nao_encontrado()
        limite = 65536
        tamanho = requisicao.META.get("CONTENT_LENGTH", "")
        if not tamanho.isascii() or not tamanho.isdecimal() or len(tamanho) > 5 or not 0 < int(tamanho) <= limite:
            return falha("CORPO_INVALIDO", 413, "Notificação acima do limite ou sem tamanho.")
        try:
            corpo = requisicao.body
            if len(corpo) != int(tamanho):
                return falha("CORPO_INVALIDO", 400, "Notificação inválida.")
            adapter.receber_webhook(requisicao.headers, requisicao.query_params, corpo)
        except ErroFIN02 as erro:
            ts = re.search(r"(?:^|,)\s*ts=([0-9]{1,16})(?:,|$)", requisicao.headers.get("X-Signature", "")[:1024])
            log.info("FIN05 notificação recusada codigo=%s digitos_ts=%s", erro.codigo, len(ts[1]) if ts else 0)
            return falha("NOTIFICACAO_RECUSADA", 401, "Notificação recusada.")
        return Response(status=202)


urlpatterns = [
    path("api/auth/login/", AcessoEnsaio.as_view()),
    path("api/auth/me/", VisaoAPIPerfil.as_view(http_method_names=["get", "head", "options"])),
    path("api/auth/logout/", VisaoAPISaida.as_view()),
    path("api/orders/<uuid:pk>/checkout-review/", CheckoutOrdersEnsaio.as_view(acao="revisar")),
    path("api/orders/<uuid:pk>/checkout/", CheckoutOrdersEnsaio.as_view(acao="criar")),
    path("api/orders/<uuid:pk>/payment-status/", CheckoutOrdersEnsaio.as_view(acao="status")),
    path("api/orders/<uuid:pk>/checkout/<uuid:tentativa_id>/", CheckoutOrdersEnsaio.as_view(acao="recuperar")),
    path("api/fin05/orders/<uuid:pk>/consultar/", CheckoutOrdersEnsaio.as_view(acao="sincronizar")),
    path("api/fin05/webhook/orders/", WebhookOrdersEnsaio.as_view()),
]
