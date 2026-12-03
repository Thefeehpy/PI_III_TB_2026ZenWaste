"""Fronteira HTTP injetável. Esta entrega não fornece transporte de rede."""
from dataclasses import dataclass, field
import json
from typing import Mapping, Protocol
from urllib.parse import urlsplit

from ..contratos import ErroFIN02, fora_de_transacao

ORIGEM_API = "https://api.mercadopago.com"
LIMITE_BYTES = 262_144
TIMEOUT_SEGUNDOS = 10


@dataclass(frozen=True)
class RespostaHTTP:
    status: int
    corpo: bytes = field(repr=False)
    cabecalhos: Mapping[str, str] = field(default_factory=dict, repr=False)


class TransporteHTTP(Protocol):
    sem_rede: bool

    def requisitar(self, metodo, url, *, cabecalhos, corpo, timeout, limite_bytes) -> RespostaHTTP: ...


class ErroOrders(ErroFIN02):
    """Somente códigos fixos atravessam a fronteira; nunca o corpo/erro do PSP."""
    def __init__(self, codigo, *, aguardar_segundos=0):
        super().__init__(codigo)
        self.aguardar_segundos = aguardar_segundos


def _objeto_unico(pares):
    resultado = {}
    for chave, valor in pares:
        if chave in resultado:
            raise ValueError("JSON_DUPLICADO")
        resultado[chave] = valor
    return resultado


def json_limitado(corpo):
    if not isinstance(corpo, bytes) or len(corpo) > LIMITE_BYTES:
        raise ErroOrders("ORDERS_TAMANHO_INVALIDO")
    try:
        valor = json.loads(corpo.decode("utf-8"), object_pairs_hook=_objeto_unico,
                           parse_constant=lambda _: (_ for _ in ()).throw(ValueError()))
    except (ValueError, UnicodeError, RecursionError):
        raise ErroOrders("ORDERS_JSON_INVALIDO") from None
    if not isinstance(valor, dict):
        raise ErroOrders("ORDERS_JSON_INVALIDO")
    return valor


class ClienteOrders:
    def __init__(self, transporte, token, *, origem=ORIGEM_API):
        if origem != ORIGEM_API or urlsplit(origem).scheme != "https":
            raise ErroOrders("ORDERS_ORIGEM_NAO_PERMITIDA")
        if not self._transporte_permitido(transporte):
            raise ErroOrders("FIN03_EXIGE_HTTP_SIMULADO")
        if not isinstance(token, str) or not 1 <= len(token) <= 4096 or any(c.isspace() for c in token):
            raise ErroOrders("ORDERS_CONFIGURACAO_INVALIDA")
        self.transporte = transporte
        self._token = token
        self.origem = origem

    def _transporte_permitido(self, transporte):
        return getattr(transporte, "sem_rede", None) is True

    def executar(self, metodo, caminho, *, dados=None, chave=None):
        fora_de_transacao()
        if not self._transporte_permitido(self.transporte):
            raise ErroOrders("FIN03_EXIGE_HTTP_SIMULADO")
        if metodo not in ("GET", "POST") or not caminho.startswith("/v1/orders") or "#" in caminho:
            raise ErroOrders("ORDERS_REQUISICAO_INVALIDA")
        cabecalhos = {"Authorization": "Bearer " + self._token, "Accept": "application/json", "Content-Type": "application/json"}
        if chave:
            cabecalhos["X-Idempotency-Key"] = chave
        corpo = None if dados is None else json.dumps(dados, sort_keys=True, separators=(",", ":")).encode()
        try:
            resposta = self.transporte.requisitar(metodo, self.origem + caminho, cabecalhos=cabecalhos,
                corpo=corpo, timeout=TIMEOUT_SEGUNDOS, limite_bytes=LIMITE_BYTES)
        except TimeoutError:
            raise ErroOrders("ORDERS_RESULTADO_INDETERMINADO") from None
        except Exception:
            raise ErroOrders("ORDERS_TRANSPORTE_INDISPONIVEL") from None
        if not isinstance(resposta, RespostaHTTP) or type(resposta.status) is not int:
            raise ErroOrders("ORDERS_RESPOSTA_INVALIDA")
        if resposta.status == 429:
            espera = next((v for k, v in resposta.cabecalhos.items() if k.lower() == "retry-after"), "60")
            espera = int(espera) if isinstance(espera, str) and espera.isascii() and espera.isdigit() and len(espera) <= 6 else 60
            raise ErroOrders("ORDERS_LIMITE_REQUISICOES", aguardar_segundos=max(1, min(3600, espera)))
        if 500 <= resposta.status <= 599:
            raise ErroOrders("ORDERS_PROVEDOR_INDISPONIVEL", aguardar_segundos=10)
        if resposta.status not in ((200, 201) if metodo == "POST" else (200,)):
            codigo = {401: "ORDERS_NAO_AUTORIZADO", 403: "ORDERS_NAO_AUTORIZADO", 404: "ORDERS_RECURSO_NAO_ENCONTRADO"}.get(resposta.status, "ORDERS_REQUISICAO_RECUSADA")
            raise ErroOrders(codigo)
        return json_limitado(resposta.corpo)
