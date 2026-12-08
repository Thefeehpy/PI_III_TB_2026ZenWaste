"""Porta API13/14 da destinadora; URLs fechadas, sem redirects/retry/produção."""
import json
from copy import deepcopy
from decimal import Decimal
from hashlib import sha256
import ssl
import time
import urllib.request
from mtr.sigor.documentos import ClienteDocumentosHomologacao
from mtr.sigor.leitura import (BASE_HOMOLOGACAO, LIMITE_RESPOSTA, Operacao,
    RequisicaoPrivada, RespostaPrivada, SemRedirecionamento, TransporteHTTPSHomologacao,
    ClienteSIGORLeitura, envelope, token_privado)
from mtr.sigor.privacidade import ErroSeguro
from mtr.sigor.protocolo import numero
from mtr.sigor_contrato import json_wire


class TransporteDestinadora:
    rede_real = True

    def _enviar(self, operacao, numero_mtr, segredo, payload=None, autorizar=None):
        if operacao not in {'consultar', 'receber'} or numero(numero_mtr) != numero_mtr:
            raise ErroSeguro('OPERACAO_BLOQUEADA')
        port = TransporteHTTPSHomologacao(autorizacao_explicita=True)
        token = token_privado(envelope(port.enviar(RequisicaoPrivada(Operacao.AUTENTICAR, credenciais=segredo)), autenticacao=True))
        leitura = operacao == 'consultar'
        url = BASE_HOMOLOGACAO + ('/retornaManifesto/' + numero_mtr if leitura else '/receberManifestoLote')
        numerico = deepcopy(payload)
        if not leitura:
            for row in numerico[0]['listaManifestoResiduo']:
                for k in ['marQuantidade', 'marQuantidadeRecebida']:
                    row[k] = Decimal(str(row[k]))
        body = None if leitura else json_wire(numerico).encode('utf-8')
        contexto = ssl.create_default_context()
        contexto.minimum_version = ssl.TLSVersion.TLSv1_2
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), SemRedirecionamento(), urllib.request.HTTPSHandler(context=contexto))
        req = urllib.request.Request(url, data=body, method='GET' if leitura else 'POST',
            headers={'Authorization': 'Bearer ' + token._revelar_ao_transporte(), 'Content-Type': 'application/json', 'Accept': 'application/json'})
        if not leitura:
            if autorizar is None:
                raise ErroSeguro('REDE_NAO_AUTORIZADA')
            autorizar()  # Consentimento e tentativa duráveis, revalidados após autenticar.
        try:
            with opener.open(req, timeout=20) as r:
                if r.geturl() != url or r.status != 200:
                    raise ErroSeguro('HTTP_INESPERADO', status_http=r.status)
                partes, total, inicio = [], 0, time.monotonic()
                while True:
                    chunk = r.read(min(65536, LIMITE_RESPOSTA + 1 - total))
                    if not chunk:
                        break
                    total += len(chunk)
                    if total > LIMITE_RESPOSTA or time.monotonic() - inicio > 30:
                        raise ErroSeguro('LIMITE_DE_RESPOSTA')
                    partes.append(chunk)
                return RespostaPrivada(r.status, r.headers.get('Content-Type', ''), b''.join(partes))
        except ErroSeguro:
            raise
        except Exception:
            raise ErroSeguro('FALHA_DE_TRANSPORTE') from None

    def consultar(self, numero_mtr, segredo):
        return self._enviar('consultar', numero_mtr, segredo)

    def tratamentos(self, segredo):
        cliente = ClienteSIGORLeitura(segredo, TransporteHTTPSHomologacao(autorizacao_explicita=True))
        try:
            cliente.autenticar()
            return cliente.consultar_catalogo(Operacao.TRATAMENTOS).para_consumo_local_sem_log()
        finally:
            cliente.fechar()

    def receber(self, numero_mtr, payload, segredo, autorizar):
        resposta = self._enviar('receber', numero_mtr, segredo, payload, autorizar)
        self.resposta_sha256 = sha256(json_wire(resposta._json()).encode('utf-8')).hexdigest()
        return interpretar_recebimento(resposta, numero_mtr, payload)


def interpretar_recebimento(resposta, numero_mtr, payload):
    """Reutiliza o parser API14 existente e confere os campos efetivamente alterados."""
    try:
        data = resposta._json()
        row = data['objetoResposta'][0]
        esperado = payload[0]
        if any(row.get(k) != esperado[k] for k in ['nomeMotorista', 'placaVeiculo']):
            return False
        for item, enviado in zip(row['listaManifestoResiduo'], esperado['listaManifestoResiduo']):
            if item.get('traCodigoNovo') != enviado.get('traCodigoNovo'):
                return False
            if enviado.get('marJustificativa') and item.get('marJustificativa') != enviado['marJustificativa']:
                return False
        class Parser(ClienteDocumentosHomologacao):
            def _enviar(self, *args, **kwargs):
                return json.dumps(data).encode('utf-8')
        return Parser('', 0).receber(numero_mtr, payload, conferir_residuo=True) == 'recebido'
    except Exception:
        return False
