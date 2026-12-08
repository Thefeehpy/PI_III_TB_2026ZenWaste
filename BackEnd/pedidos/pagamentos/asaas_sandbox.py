"""Adapter FIN-04 para Pix via Checkout hospedado Asaas em sandbox."""

from datetime import datetime, timezone as datetime_timezone
from base64 import b64encode
from decimal import Decimal, InvalidOperation
import hmac
from hashlib import sha256
import json
from pathlib import Path
import re
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, quote, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from django.conf import settings
from django.utils import timezone
from rest_framework.parsers import JSONParser
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from pedidos.financeiro import (AmbienteFinanceiro, EstadoFinanceiro, ModoFinanceiro,
    NotificacaoFinanceira, ObservacaoPagamento, ProvedorFinanceiro, ProvenienciaFinanceira,
    RecursoFinanceiro, SessaoCheckout, SituacaoFinanceira, TipoRecursoFinanceiro)

from .contratos import ConsultaAdapter, ErroFIN02, contexto as contexto_tentativa


ASAAS_API_BASE_URL = "https://api-sandbox.asaas.com/v3"
ASAAS_CHECKOUT_URL = "https://sandbox.asaas.com/checkoutSession/show"
ASAAS_APPLICATION_REF = "zenwaste-asaas-pix-sandbox-v1"
MAX_PAGINAS_COBRANCA = 10
TIMEOUT_SEGUNDOS = 8
SITUACOES_PAGAS = {"CONFIRMED", "RECEIVED"}
TAMANHO_MAXIMO_RESPOSTA = 262_144


class RecursoAsaasDesconhecido(ErroFIN02):
    def __init__(self):
        super().__init__("ASAAS_SESSAO_SEM_ID_PERSISTIDO")


def wallet_id_conta(resultado):
    carteiras = resultado.get("data")
    if (resultado.get("object") != "list" or resultado.get("hasMore") is not False
            or not isinstance(carteiras, list) or len(carteiras) != 1):
        raise ErroFIN02("ASAAS_CARTEIRA_NAO_IDENTIFICADA")
    carteira = carteiras[0]
    identificador = carteira.get("id") if isinstance(carteira, dict) and carteira.get("object") == "wallet" else None
    if not isinstance(identificador, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", identificador):
        raise ErroFIN02("ASAAS_CARTEIRA_NAO_IDENTIFICADA")
    return identificador


def url_checkout_sandbox(checkout_id):
    if not isinstance(checkout_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", checkout_id):
        raise ErroFIN02("ASAAS_ID_CHECKOUT_INVALIDO")
    return f"{ASAAS_CHECKOUT_URL}/{checkout_id}"


def referencia_cobranca_confere(pagamento, checkout_id, referencia_externa):
    referencia = pagamento.get("externalReference")
    sessao = pagamento.get("checkoutSession")
    if referencia in (None, ""):
        # O Sandbox pode omitir a referência na cobrança gerada pelo checkout.
        # Nesse caso, a leitura do próprio pagamento deve trazer a sessão exata.
        return sessao == checkout_id
    return referencia == referencia_externa and sessao in (None, checkout_id)


class _SemRedirecionamento(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _requisicao_json(chave, metodo, caminho, *, payload=None, query=None):
    url = ASAAS_API_BASE_URL + caminho
    if query:
        url += "?" + urlencode(query)
    corpo = None if payload is None else json.dumps(payload, separators=(",", ":")).encode("utf-8")
    requisicao = Request(url, data=corpo, method=metodo, headers={
        "accept": "application/json", "content-type": "application/json",
        "access_token": chave, "user-agent": "ZenWaste/asaas-pix-sandbox",
    })
    try:
        with build_opener(_SemRedirecionamento).open(requisicao, timeout=TIMEOUT_SEGUNDOS) as resposta:
            if resposta.status < 200 or resposta.status >= 300:
                raise ErroFIN02("ASAAS_API_INDISPONIVEL")
            bruto = resposta.read(TAMANHO_MAXIMO_RESPOSTA + 1)
            if len(bruto) > TAMANHO_MAXIMO_RESPOSTA:
                raise ErroFIN02("ASAAS_RESPOSTA_INVALIDA")
            dados = json.loads(bruto.decode("utf-8"))
    except ErroFIN02:
        raise
    except HTTPError as erro:
        if erro.code == 400 and metodo == "POST" and caminho == "/checkouts":
            try:
                bruto = erro.read(TAMANHO_MAXIMO_RESPOSTA + 1)
                dados = json.loads(bruto) if len(bruto) <= TAMANHO_MAXIMO_RESPOSTA else None
            except (OSError, ValueError, RecursionError):
                dados = None
            erros = dados.get("errors") if isinstance(dados, dict) else None
            if (isinstance(erros, list) and erros
                    and all(isinstance(item, dict) and item.get("code") == "invalid_object" for item in erros)):
                raise ErroFIN02("ASAAS_OBJETO_CHECKOUT_RECUSADO") from None
        raise ErroFIN02("ASAAS_API_INDISPONIVEL") from None
    except (URLError, TimeoutError, OSError, ValueError):
        # Não propaga corpo de erro nem credenciais para a API/logs do ZenWaste.
        raise ErroFIN02("ASAAS_API_INDISPONIVEL") from None
    if not isinstance(dados, dict):
        raise ErroFIN02("ASAAS_RESPOSTA_INVALIDA")
    return dados


def _montantes_centavos(valor):
    try:
        decimal = Decimal(str(valor))
        escalado = decimal * 100
    except (InvalidOperation, ValueError, TypeError):
        raise ErroFIN02("ASAAS_RESPOSTA_INVALIDA") from None
    if not decimal.is_finite() or escalado != escalado.to_integral_value() or escalado <= 0:
        raise ErroFIN02("ASAAS_RESPOSTA_INVALIDA")
    return int(escalado)


def _instante(dados):
    for campo in ("paymentDate", "confirmedDate", "clientPaymentDate", "dateCreated"):
        valor = dados.get(campo)
        if not isinstance(valor, str) or not valor:
            continue
        try:
            dt = datetime.fromisoformat(valor.replace("Z", "+00:00"))
            return dt.replace(tzinfo=datetime_timezone.utc) if dt.utcoffset() is None else dt.astimezone(datetime_timezone.utc)
        except ValueError:
            continue
    return timezone.now()


class AsaasPixSandbox:
    modo = ModoFinanceiro.ASAAS_PIX_SANDBOX.value
    provedor = ProvedorFinanceiro.ASAAS.value
    ambiente = AmbienteFinanceiro.SANDBOX.value
    api_base_url = ASAAS_API_BASE_URL
    sem_rede = False
    garantia_idempotencia = False

    def __init__(self, *, transporte=None):
        self.api_key = getattr(settings, "ASAAS_SANDBOX_API_KEY", "")
        self.wallet_id = getattr(settings, "ASAAS_SANDBOX_WALLET_ID", "")
        self.seller_company_id = str(getattr(settings, "ASAAS_SANDBOX_SELLER_COMPANY_ID", "") or "")
        self.callback_base_url = getattr(settings, "ASAAS_SANDBOX_CALLBACK_BASE_URL", "")
        self.webhook_token = getattr(settings, "ASAAS_SANDBOX_WEBHOOK_TOKEN", "")
        self.application_ref = ASAAS_APPLICATION_REF
        self._transporte = transporte or _requisicao_json

    @property
    def account_ref(self):
        return self.wallet_id

    @classmethod
    def configurado(cls):
        adapter = cls()
        callback = urlsplit(adapter.callback_base_url)
        identificadores_validos = all(
            isinstance(value, str) and value and value.strip() == value and value.isprintable() and len(value) <= 128
            for value in (adapter.wallet_id, adapter.seller_company_id)
        )
        return bool(
            adapter.api_key and identificadores_validos
            and adapter.webhook_token and 32 <= len(adapter.webhook_token) <= 255
            and not any(c.isspace() for c in adapter.webhook_token)
            and callback.scheme == "https" and callback.hostname and not callback.username
            and not callback.password and not callback.query and not callback.fragment
        )

    def _proveniencia(self, wallet_id=None):
        return ProvenienciaFinanceira(ModoFinanceiro.ASAAS_PIX_SANDBOX, ProvedorFinanceiro.ASAAS,
            AmbienteFinanceiro.SANDBOX, wallet_id or self.wallet_id, self.application_ref)

    def _api(self, metodo, caminho, *, payload=None, query=None):
        if not self.api_key or not self.wallet_id:
            raise ErroFIN02("ASAAS_SANDBOX_NAO_CONFIGURADO")
        return self._transporte(self.api_key, metodo, caminho, payload=payload, query=query)

    def _validar_conta(self):
        resultado = self._api("GET", "/wallets/")
        if wallet_id_conta(resultado) != self.wallet_id:
            raise ErroFIN02("ASAAS_CONTA_RECEBEDORA_DIVERGENTE")

    def _checkout_id(self, contexto):
        from pedidos.models import RecursoPagamento

        recurso = RecursoPagamento.objects.filter(
            tentativa_id=contexto.tentativa_id, tipo=TipoRecursoFinanceiro.SESSAO.value,
            provedor=self.provedor, ambiente=self.ambiente, conta_recebedora_ref=self.wallet_id,
            aplicacao_ref=self.application_ref,
        ).first()
        if recurso is None:
            raise RecursoAsaasDesconhecido()
        return recurso.identificador

    def _sessao(self, contexto, checkout_id):
        url = url_checkout_sandbox(checkout_id)
        recurso = RecursoFinanceiro(TipoRecursoFinanceiro.SESSAO, checkout_id, self._proveniencia())
        estado = EstadoFinanceiro(contexto, SituacaoFinanceira.SESSAO_CRIADA, "asaas_checkout_criado")
        return SessaoCheckout(estado, recurso, url)

    def criar_sessao(self, contexto):
        if contexto.obrigacao.finalidade.value != "material":
            raise ErroFIN02("ASAAS_FINALIDADE_NAO_HABILITADA")
        self._validar_conta()
        minutos = min(1440, int((contexto.expira_em - timezone.now()).total_seconds() // 60))
        if minutos < 10:
            raise ErroFIN02("ASAAS_RESERVA_MENOR_QUE_EXPIRACAO_MINIMA")
        base = self.callback_base_url.rstrip("/")
        if not base.startswith("https://"):
            raise ErroFIN02("ASAAS_CALLBACK_INVALIDO")
        url_status = f"{base}/checkout/hospedado/pedido/{quote(contexto.obrigacao.pedido_id, safe='')}/status"
        payload = {
            "billingTypes": ["PIX"],
            "chargeTypes": ["DETACHED"],
            "minutesToExpire": minutos,
            "externalReference": contexto.referencia_externa,
            "callback": {
                "successUrl": f"{url_status}?approved=true",
                "cancelUrl": f"{url_status}?checkout=canceled",
                "expiredUrl": f"{url_status}?checkout=expired",
            },
            "items": [{
                "name": f"Material do pedido {contexto.obrigacao.pedido_id[:8]}",
                "description": "Pagamento somente do material; frete separado.",
                "imageBase64": b64encode(Path(__file__).with_name("asaas_item_sandbox.png").read_bytes()).decode("ascii"),
                "quantity": 1,
                "value": float(Decimal(contexto.obrigacao.valor_centavos) / 100),
            }],
        }
        resposta = self._api("POST", "/checkouts", payload=payload)
        # A sessão já foi criada. Guarde o ID retornado e monte o link no host
        # Sandbox conhecido para que a recuperação use o mesmo recurso.
        return self._sessao(contexto, resposta.get("id"))

    def recuperar_sessao(self, contexto):
        return self._sessao(contexto, self._checkout_id(contexto))

    def cancelar_sessao(self, contexto):
        raise ErroFIN02("ASAAS_CANCELAMENTO_NAO_HABILITADO")

    def consultar(self, contexto):
        checkout_id = self._checkout_id(contexto)
        return self._consultar_checkout(contexto, checkout_id)

    def consultar_evento(self, notificacao: NotificacaoFinanceira):
        if notificacao.recurso.tipo is not TipoRecursoFinanceiro.SESSAO:
            raise ErroFIN02("ASAAS_RECURSO_DE_WEBHOOK_INVALIDO")
        if notificacao.recurso.proveniencia != self._proveniencia():
            raise ErroFIN02("ASAAS_CONTA_RECEBEDORA_DIVERGENTE")
        from pedidos.models import RecursoPagamento, TentativaPagamento

        recurso = RecursoPagamento.objects.filter(
            tipo=TipoRecursoFinanceiro.SESSAO.value, provedor=self.provedor, ambiente=self.ambiente,
            conta_recebedora_ref=self.wallet_id, aplicacao_ref=self.application_ref,
            identificador=notificacao.recurso.identificador,
        ).select_related("tentativa__obrigacao").first()
        tentativa = recurso.tentativa if recurso else None
        if tentativa is None and 1 <= len(notificacao.referencia_externa) <= 128:
            tentativa = TentativaPagamento.objects.filter(
                modo=self.modo, provedor=self.provedor, ambiente=self.ambiente,
                conta_recebedora_ref=self.wallet_id, aplicacao_ref=self.application_ref,
                referencia_externa=notificacao.referencia_externa,
            ).select_related("obrigacao").first()
        if tentativa is None:
            # A resposta de criação pode ter sido perdida. Sem vínculo local exato não
            # associamos o webhook a um pedido por aproximação.
            raise ErroFIN02("ASAAS_REFERENCIA_NAO_VINCULADA")
        c = contexto_tentativa(tentativa)
        known_id = self._checkout_id(c)
        if known_id != notificacao.recurso.identificador:
            raise ErroFIN02("ASAAS_SESSAO_DIVERGENTE")
        exigir_pagamento = notificacao.tipo_evento == "CHECKOUT_PAID"
        consulta = self._consultar_checkout(c, known_id, exigir_pagamento=exigir_pagamento)
        if exigir_pagamento and consulta.observacao.situacao is not SituacaoFinanceira.CONFIRMADO:
            raise ErroFIN02("ASAAS_PAGAMENTO_AINDA_NAO_CONFIRMADO")
        return consulta

    def _listar_cobrancas(self, *, checkout_id):
        resultados, offset = [], 0
        for _ in range(MAX_PAGINAS_COBRANCA):
            pagina = self._api("GET", "/payments", query={
                "checkoutSession": checkout_id, "limit": 100, "offset": offset,
            })
            itens = pagina.get("data")
            if not isinstance(itens, list):
                raise ErroFIN02("ASAAS_RESPOSTA_INVALIDA")
            resultados.extend(item for item in itens if isinstance(item, dict))
            if not pagina.get("hasMore"):
                return resultados
            offset += len(itens)
            if not itens:
                raise ErroFIN02("ASAAS_PAGINACAO_INVALIDA")
        raise ErroFIN02("ASAAS_PAGINACAO_LIMITE")

    def _instante_sessao_sem_cobranca(self, contexto, checkout_id):
        from pedidos.models import RegistroFinanceiro, RecursoPagamento

        sessao = RecursoPagamento.objects.filter(
            tentativa_id=contexto.tentativa_id, tipo=TipoRecursoFinanceiro.SESSAO.value,
            identificador=checkout_id, provedor=self.provedor, ambiente=self.ambiente,
            conta_recebedora_ref=self.wallet_id, aplicacao_ref=self.application_ref,
        ).first()
        if sessao is None:
            raise RecursoAsaasDesconhecido()
        # Reaproveita o instante já registrado na primeira leitura desse estado.
        instante_anterior = RegistroFinanceiro.objects.filter(
            recurso=sessao, tentativa_id=contexto.tentativa_id, tipo="observacao", dados__situacao="pendente",
        ).order_by("criado_em", "pk").values_list("dados__ocorrido_em", flat=True).first()
        return datetime.fromisoformat(instante_anterior) if instante_anterior else sessao.criado_em

    def _consultar_checkout(self, contexto, checkout_id, *, exigir_pagamento=False):
        self._validar_conta()
        pagamentos = self._listar_cobrancas(checkout_id=checkout_id)
        if exigir_pagamento and not pagamentos:
            raise ErroFIN02("ASAAS_PAGAMENTO_AINDA_INDISPONIVEL")
        if len(pagamentos) > 1:
            raise ErroFIN02("ASAAS_MULTIPLAS_COBRANCAS_PARA_CHECKOUT")
        sessao = RecursoFinanceiro(TipoRecursoFinanceiro.SESSAO, checkout_id, self._proveniencia())
        if not pagamentos:
            observacao = ObservacaoPagamento(contexto.correlacao, sessao, SituacaoFinanceira.PENDENTE,
                "asaas_sem_cobranca", "BRL", contexto.obrigacao.valor_centavos,
                self._instante_sessao_sem_cobranca(contexto, checkout_id))
            return ConsultaAdapter(observacao, revisao=1, completo=True, recurso_origem=sessao,
                pagadora_id=contexto.obrigacao.empresa_pagadora_id)

        resumo = pagamentos[0]
        payment_id = resumo.get("id")
        if not isinstance(payment_id, str) or not 1 <= len(payment_id) <= 128:
            raise ErroFIN02("ASAAS_RESPOSTA_INVALIDA")
        pagamento = self._api("GET", f"/payments/{quote(payment_id, safe='')}")
        if pagamento.get("id") != payment_id:
            raise ErroFIN02("ASAAS_ID_COBRANCA_DIVERGENTE")
        if pagamento.get("checkoutSession") not in (None, checkout_id):
            raise ErroFIN02("ASAAS_ID_CHECKOUT_DIVERGENTE")
        valor_centavos = _montantes_centavos(pagamento.get("value"))
        status = pagamento.get("status")
        situacao = SituacaoFinanceira.CONFIRMADO if status in SITUACOES_PAGAS else SituacaoFinanceira.PENDENTE
        recurso = RecursoFinanceiro(TipoRecursoFinanceiro.PAYMENT, payment_id, self._proveniencia())
        referencia = pagamento.get("externalReference")
        correlacao = contexto.correlacao
        if not referencia_cobranca_confere(pagamento, checkout_id, contexto.referencia_externa):
            # O motor de conciliaÃ§Ã£o persiste a divergÃªncia e impede a baixa de estoque.
            from dataclasses import replace
            correlacao = replace(correlacao, referencia_externa=referencia if isinstance(referencia, str) else "asaas-sem-referencia")
        billing = pagamento.get("billingType")
        if billing != "PIX":
            from dataclasses import replace
            correlacao = replace(correlacao, referencia_externa="asaas-meio-divergente")
        instante = _instante(pagamento)
        observacao = ObservacaoPagamento(correlacao, recurso, situacao,
            str(status or "asaas_status_ausente")[:128], "BRL", valor_centavos, instante)
        revisao_sha = sha256(json.dumps({
            "id": payment_id, "checkout": checkout_id, "status": status,
            "value": str(pagamento.get("value")), "externalReference": referencia,
            "billingType": billing,
        }, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()
        revisao = int(revisao_sha[:15], 16) + 1
        return ConsultaAdapter(observacao, revisao=revisao, completo=True,
            recurso_origem=sessao, pagadora_id=contexto.obrigacao.empresa_pagadora_id)


class WebhookAsaasSandbox(APIView):
    """Recebe, registra e tenta reconciliar eventos do Checkout Pix sandbox."""

    authentication_classes = ()
    permission_classes = (AllowAny,)
    parser_classes = (JSONParser,)
    eventos_checkout = {"CHECKOUT_CREATED", "CHECKOUT_PAID", "CHECKOUT_CANCELED", "CHECKOUT_EXPIRED"}

    def post(self, request):
        if not getattr(settings, "ASAAS_CHECKOUT_SANDBOX_ENABLED", False) or not AsaasPixSandbox.configurado():
            return Response(status=404)
        adapter = AsaasPixSandbox()
        token = request.headers.get("asaas-access-token", "")
        if not token or not hmac.compare_digest(token, adapter.webhook_token):
            return Response(status=401)
        body = request.data
        evento_id = body.get("id") if isinstance(body, dict) else None
        tipo = body.get("event") if isinstance(body, dict) else None
        checkout = body.get("checkout") if isinstance(body, dict) else None
        checkout_id = checkout.get("id") if isinstance(checkout, dict) else None
        if (not isinstance(evento_id, str) or not evento_id or len(evento_id) > 128
                or tipo not in self.eventos_checkout or not isinstance(checkout_id, str)
                or not checkout_id or len(checkout_id) > 128):
            return Response(status=400)
        reference = checkout.get("externalReference", "") if isinstance(checkout, dict) else ""
        if not isinstance(reference, str):
            reference = ""
        proveniencia = adapter._proveniencia()
        recurso = RecursoFinanceiro(TipoRecursoFinanceiro.SESSAO, checkout_id, proveniencia)
        notificacao = NotificacaoFinanceira(evento_id, recurso, tipo_evento=tipo,
                                            referencia_externa=reference)
        from .inbox import processar_notificacao, receber_notificacao

        try:
            evento = receber_notificacao(notificacao)
            if evento.estado == "divergente":
                return Response(status=409)
            evento = processar_notificacao(evento.pk, adapter)
        except ErroFIN02 as erro:
            return Response(status=409 if erro.codigo == "ID_DE_NOTIFICACAO_CONFLITANTE" else 503)
        return Response(status=200 if evento.processado else 503)
