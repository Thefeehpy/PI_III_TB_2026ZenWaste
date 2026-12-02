"""APIs 11/14 de homologação. URLs fixas, TLS, sem redirects ou repetição de escrita."""
import json
from decimal import Decimal
import re
import ssl
import time
import urllib.request
from django.conf import settings
from mtr.sigor.configuracao import provedor_ambiente
from mtr.sigor.leitura import (BASE_HOMOLOGACAO, TransporteHTTPSHomologacao,
    RequisicaoPrivada, Operacao, envelope, token_privado, SemRedirecionamento)
from mtr.sigor.privacidade import ErroSeguro, json_estrito


class ClienteDocumentosHomologacao:
    def __init__(self, credencial_ref, unidade):
        self.ref, self.unidade = credencial_ref, unidade

    def _enviar(self, operacao, numero, payload=None):
        if not settings.DEBUG or not getattr(settings, "MTR_SIGOR_DOCUMENTOS_REDE_AUTORIZADA", False):
            raise ErroSeguro("REDE_NAO_AUTORIZADA")
        if not isinstance(numero, str) or not re.fullmatch(r"[0-9]{1,32}", numero):
            raise ErroSeguro("PARAMETRO_INVALIDO")
        if operacao not in ("pdf", "receber"):
            raise ErroSeguro("OPERACAO_BLOQUEADA")
        credenciais = provedor_ambiente(self.ref)
        if credenciais._payload_autenticacao()["unidade"] != str(self.unidade):
            raise ErroSeguro("CONFIGURACAO_PRIVADA_INVALIDA")
        port = TransporteHTTPSHomologacao(autorizacao_explicita=True)
        token = token_privado(envelope(port.enviar(RequisicaoPrivada(Operacao.AUTENTICAR, credenciais=credenciais)), autenticacao=True))
        rota = "/downloadManifesto/" + numero if operacao == "pdf" else "/receberManifestoLote"
        url = BASE_HOMOLOGACAO + rota
        contexto = ssl.create_default_context()
        contexto.minimum_version = ssl.TLSVersion.TLSv1_2
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), SemRedirecionamento(), urllib.request.HTTPSHandler(context=contexto))
        body = json.dumps(payload, ensure_ascii=False, allow_nan=False).encode() if payload is not None else b""
        request = urllib.request.Request(url, data=body, method="POST", headers={
            "Authorization":"Bearer " + token._revelar_ao_transporte(),
            "Content-Type":"application/json", "Accept":"application/pdf" if operacao == "pdf" else "application/json"})
        try:
            with opener.open(request, timeout=20) as response:
                if response.status != 200 or response.geturl() != url:
                    raise ErroSeguro("HTTP_INESPERADO")
                limite = 4 * 1024 * 1024
                inicio = time.monotonic()
                partes, total = [], 0
                while True:
                    if time.monotonic() - inicio > 20:
                        raise ErroSeguro("FALHA_DE_TRANSPORTE")
                    chunk = response.read(min(65536, limite + 1 - total))
                    if not chunk: break
                    partes.append(chunk); total += len(chunk)
                    if total > limite:
                        raise ErroSeguro("LIMITE_DE_RESPOSTA")
                return b"".join(partes)
        except Exception:
            raise ErroSeguro("FALHA_DE_TRANSPORTE") from None

    def baixar_pdf(self, numero):
        raw = self._enviar("pdf", numero)
        # Resposta 200 também pode conter erro textual. Nunca publicar como PDF.
        if not raw.startswith(b"%PDF-") or b"%%EOF" not in raw[-2048:]:
            raise ErroSeguro("RESPOSTA_INCOMPATIVEL")
        return raw

    def receber(self, numero, payload, *, conferir_residuo=False):
        try:
            data = json_estrito(self._enviar("receber", numero, payload).decode("utf-8-sig"))
            if data.get("erro") is not False or len(data["objetoResposta"]) != 1:
                return "indeterminado"
            item = data["objetoResposta"][0]
            esperado = payload[0]
            if item.get("restResponseValido") is not True or item.get("erroNacional") is not False or str(item.get("manNumero")) != numero:
                return "indeterminado"
            recebidos = item["listaManifestoResiduo"]
            if len(recebidos) != len(esperado["listaManifestoResiduo"]):
                return "indeterminado"
            for recebido, enviado in zip(recebidos, esperado["listaManifestoResiduo"]):
                if conferir_residuo and recebido.get("resCodigoIbama") != enviado["resCodigoIbama"]:
                    return "indeterminado"
                if recebido.get("restResponseValido") is not True:
                    return "indeterminado"
                if any(Decimal(str(recebido.get(k))) != Decimal(str(enviado[k])) for k in ("marQuantidade", "marQuantidadeRecebida")):
                    return "indeterminado"
                if any(recebido.get(k) != enviado[k] for k in ("resCodigoIbama", "traCodigo")):
                    return "indeterminado"
                if recebido.get("uniCodigo") is not None and recebido["uniCodigo"] != enviado["uniCodigo"]:
                    return "indeterminado"
            if any(item.get(k) != esperado[k] for k in ("dataRecebimento", "nomeResponsavelRecebimento")):
                return "indeterminado"
            return "recebido"
        except Exception:
            return "indeterminado"
