"""GET público sem credenciais, proxies de ambiente ou redirecionamentos."""

from datetime import date
import socket
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, HTTPSHandler, ProxyHandler, Request, build_opener

from .contratos import FalhaImportacao
from .fontes import PINK, PINK_URL, PTAX, PTAX_BASE

LIMITE_BYTES = 8 * 1024 * 1024
TIMEOUT = 15
ORCAMENTO_SEGUNDOS = 45


def parametros_ptax(inicio, fim):
    if type(inicio) is not date or type(fim) is not date or not 0 <= (fim - inicio).days < 31:
        raise FalhaImportacao("INTERVALO_INVALIDO")
    return {"inicio": inicio.isoformat(), "fim": fim.isoformat()}


def url_fonte(fonte, parametros):
    if fonte == PINK and parametros == {}:
        return PINK_URL
    if fonte == PTAX and set(parametros) == {"inicio", "fim"}:
        try:
            inicio, fim = (date.fromisoformat(parametros[k]) for k in ("inicio", "fim"))
            parametros_ptax(inicio, fim)
        except (TypeError, ValueError):
            raise FalhaImportacao("INTERVALO_INVALIDO") from None
        query = urlencode({"@moeda": "'USD'", "@dataInicial": inicio.strftime("'%m-%d-%Y'"),
                           "@dataFinalCotacao": fim.strftime("'%m-%d-%Y'"), "$format": "json"})
        return PTAX_BASE + "CotacaoMoedaPeriodo(moeda=@moeda,dataInicial=@dataInicial,dataFinalCotacao=@dataFinalCotacao)?" + query
    raise FalhaImportacao("FONTE_OU_PARAMETROS_INVALIDOS")


class SemRedirecionamento(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise FalhaImportacao("REDIRECIONAMENTO_RECUSADO")


def baixar(fonte, parametros):
    url = url_fonte(fonte, parametros)
    cliente = build_opener(ProxyHandler({}), HTTPSHandler(), SemRedirecionamento())
    inicio = time.monotonic()
    try:
        with cliente.open(Request(url, headers={"User-Agent": "ZenWaste-INT02/1.0"}), timeout=TIMEOUT) as resposta:
            if resposta.status != 200:
                raise FalhaImportacao("HTTP_NAO_200")
            mime = resposta.headers.get_content_type()
            permitidos = {PINK: {"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                                 "application/octet-stream"}, PTAX: {"application/json"}}
            if mime not in permitidos[fonte]:
                raise FalhaImportacao("CONTENT_TYPE_INVALIDO")
            tamanho = resposta.headers.get("Content-Length")
            if tamanho is not None and (not tamanho.isdecimal() or int(tamanho) > LIMITE_BYTES):
                raise FalhaImportacao("ARTEFATO_EXCESSIVO")
            partes, total = [], 0
            while True:
                if time.monotonic() - inicio > ORCAMENTO_SEGUNDOS:
                    raise FalhaImportacao("TIMEOUT")
                parte = resposta.read1(64 * 1024)
                if not parte:
                    break
                total += len(parte)
                if total > LIMITE_BYTES:
                    raise FalhaImportacao("ARTEFATO_EXCESSIVO")
                partes.append(parte)
            return b"".join(partes)
    except FalhaImportacao:
        raise
    except (TimeoutError, socket.timeout):
        raise FalhaImportacao("TIMEOUT") from None
    except (HTTPError, URLError, OSError, ValueError):
        raise FalhaImportacao("TRANSPORTE_INDISPONIVEL") from None
