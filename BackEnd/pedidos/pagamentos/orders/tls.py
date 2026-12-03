"""Transporte de ensaio para a origem fixa Orders, sem proxy, retry ou redirect."""

import http.client
import re
import ssl
from urllib.parse import urlsplit

from ..contratos import fora_de_transacao
from .http import ErroOrders, LIMITE_BYTES, RespostaHTTP, TIMEOUT_SEGUNDOS


HOST_ORDERS = "api.mercadopago.com"


class TransporteOrdersTLS:
    sem_rede = False

    def requisitar(self, metodo, url, *, cabecalhos, corpo, timeout, limite_bytes):
        fora_de_transacao()
        partes = urlsplit(url)
        consulta = metodo == "GET" and re.fullmatch(r"/v1/orders(?:/ORD[A-Za-z0-9]{8,100})?", partes.path)
        criacao = metodo == "POST" and partes.path == "/v1/orders" and not partes.query
        if (partes.scheme != "https" or partes.netloc != HOST_ORDERS or partes.fragment
                or not (consulta or criacao) or len(url) > 4096
                or not 0 < timeout <= TIMEOUT_SEGUNDOS or not 0 < limite_bytes <= LIMITE_BYTES):
            raise ErroOrders("ORDERS_REQUISICAO_INVALIDA")
        caminho = partes.path + ("?" + partes.query if partes.query else "")
        conexao = http.client.HTTPSConnection(
            HOST_ORDERS, port=443, timeout=timeout, context=ssl.create_default_context(),
        )
        try:
            conexao.request(metodo, caminho, body=corpo, headers=cabecalhos)
            resposta = conexao.getresponse()
            espera = resposta.getheader("Retry-After")
            dados = resposta.read(limite_bytes + 1) if resposta.status in (200, 201) else b""
            if len(dados) > limite_bytes:
                raise ErroOrders("ORDERS_TAMANHO_INVALIDO")
            return RespostaHTTP(resposta.status, dados, {"Retry-After": espera} if espera else {})
        finally:
            conexao.close()
