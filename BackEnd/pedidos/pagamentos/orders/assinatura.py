"""Perfil FIN03 HMAC v1: ID com caixa preservada e timestamp em segundos.

Compatível com o código do SDK Python oficial consultado (blob 637bf357).
Exemplos documentais em milissegundos divergem: não tentar dois algoritmos.
O corpo é um sinal não assinado pelo HMAC; nunca comprova liquidação.
"""
from dataclasses import dataclass
import hashlib
import hmac
import re
import time
from collections.abc import Mapping

from .http import ErroOrders, json_limitado


@dataclass(frozen=True)
class SinalOrder:
    recurso_id: str
    evento_id: str


def id_order(valor):
    if not isinstance(valor, str) or not re.fullmatch(r"ORD[A-Za-z0-9]{8,100}", valor):
        raise ErroOrders("ORDERS_IDENTIFICADOR_INVALIDO")
    return valor


def verificar_notificacao(cabecalhos, parametros, corpo, segredo, *, agora=None):
    if not isinstance(cabecalhos, Mapping) or not isinstance(parametros, Mapping) or len(cabecalhos) > 64 or len(parametros) > 16:
        raise ErroOrders("ORDERS_NOTIFICACAO_INVALIDA")
    headers = {}
    for chave, valor in cabecalhos.items():
        if not isinstance(chave, str):
            raise ErroOrders("ORDERS_ASSINATURA_INVALIDA")
        k = chave.lower()
        if k in headers or not isinstance(valor, str) or len(valor) > 1024:
            raise ErroOrders("ORDERS_ASSINATURA_INVALIDA")
        headers[k] = valor
    assinatura = headers.get("x-signature", "")
    request_id = headers.get("x-request-id", "")
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", request_id):
        raise ErroOrders("ORDERS_ASSINATURA_INVALIDA")
    if hasattr(parametros, "getlist") and (len(parametros.getlist("data.id")) != 1 or len(parametros.getlist("type")) != 1):
        raise ErroOrders("ORDERS_NOTIFICACAO_INVALIDA")
    identificador = id_order(parametros.get("data.id"))
    if parametros.get("type") != "order":
        raise ErroOrders("ORDERS_TOPICO_INVALIDO")
    partes = {}
    for parte in assinatura.split(","):
        if "=" not in parte:
            raise ErroOrders("ORDERS_ASSINATURA_INVALIDA")
        chave, valor = (v.strip() for v in parte.split("=", 1))
        if chave in partes or chave not in ("ts", "v1"):
            raise ErroOrders("ORDERS_ASSINATURA_INVALIDA")
        partes[chave] = valor
    ts, recebido = partes.get("ts", ""), partes.get("v1", "")
    if not re.fullmatch(r"[0-9]{10}", ts) or not re.fullmatch(r"[a-f0-9]{64}", recebido):
        raise ErroOrders("ORDERS_ASSINATURA_INVALIDA")
    if not isinstance(segredo, str) or not segredo:
        raise ErroOrders("ORDERS_CONFIGURACAO_INVALIDA")
    manifest = f"id:{identificador};request-id:{request_id};ts:{ts};"
    esperado = hmac.new(segredo.encode(), manifest.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(esperado, recebido):
        raise ErroOrders("ORDERS_ASSINATURA_INVALIDA")
    if abs((time.time() if agora is None else agora) - int(ts)) > 300:
        raise ErroOrders("ORDERS_ASSINATURA_EXPIRADA")
    dados = json_limitado(corpo)
    if dados.get("type") != "order" or not isinstance(dados.get("data"), dict) or dados["data"].get("id") != identificador:
        raise ErroOrders("ORDERS_NOTIFICACAO_DIVERGENTE")
    # O ID da entrega serve para deduplicação, sem autoridade sobre pagamento.
    evento = dados.get("id")
    if evento is None:
        evento = "mp-" + hashlib.sha256(manifest.encode()).hexdigest()
    if type(evento) is int:
        evento = str(evento)
    if not isinstance(evento, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", evento):
        raise ErroOrders("ORDERS_EVENTO_INVALIDO")
    return SinalOrder(identificador, evento)
