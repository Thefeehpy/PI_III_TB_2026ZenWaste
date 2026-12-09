"""Leitura do PDF com a mesma conexao da geradora usada na emissao HML."""
import re
import ssl
import time
import urllib.request
from hashlib import sha256
from django.db import transaction
from django.views.decorators.debug import sensitive_variables
from mtr import servicos_mvp as s
from mtr.models import DocumentoHomologacaoMTR, RascunhoMTR
from mtr.sigor.envio_interface import conexao_da_geradora, credencial, configurada, opcao
from mtr.sigor.despacho import conferir
from mtr.sigor.leitura import (BASE_HOMOLOGACAO, TransporteHTTPSHomologacao, RequisicaoPrivada,
    Operacao, token_privado, envelope, SemRedirecionamento)


class TransportePDFConectado:
    @sensitive_variables()
    def baixar(self, numero, segredo):
        if not isinstance(numero, str) or not re.fullmatch(r'[0-9]{1,32}', numero):
            raise ValueError('Numero invalido')
        token = token_privado(envelope(TransporteHTTPSHomologacao(autorizacao_explicita=True).enviar(
            RequisicaoPrivada(Operacao.AUTENTICAR, credenciais=segredo)), autenticacao=True))
        url = BASE_HOMOLOGACAO + '/downloadManifesto/' + numero
        ctx = ssl.create_default_context(); ctx.minimum_version = ssl.TLSVersion.TLSv1_2
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), SemRedirecionamento(), urllib.request.HTTPSHandler(context=ctx))
        req = urllib.request.Request(url, data=b'', method='POST', headers={
            'Authorization':'Bearer ' + token._revelar_ao_transporte(), 'Accept':'application/pdf', 'Content-Type':'application/json'})
        with opener.open(req, timeout=20) as resposta:
            if resposta.status != 200 or resposta.geturl() != url: raise ValueError('Resposta invalida')
            partes, total, inicio = [], 0, time.monotonic()
            while True:
                bloco = resposta.read(min(65536, 4*1024*1024+1-total))
                if not bloco: break
                total += len(bloco); partes.append(bloco)
                if total > 4*1024*1024 or time.monotonic()-inicio > 20: raise ValueError('Limite excedido')
            return b''.join(partes)


@sensitive_variables()
def recuperar(d, op):
    r = d.rascunho
    if not opcao('MTR_SIGOR_ENVIO_INTERFACE_HML_HABILITADO') or not configurada():
        raise s.ErroMTR('CONEXAO_SIGOR_NECESSARIA', 'Conecte o SIGOR da geradora.', 422)
    if d.simulado or d.estado != 'CONFIRMADA' or r.ambiente != 'HOMOLOGACAO':
        raise s.ErroMTR('EMISSAO_PENDENTE', 'Aguarde a emissão confirmada pelo SIGOR.', 409)
    with transaction.atomic():
        s.operador_transacional(op, r.empresa, 'pode_autorizar')
        conferir(d, r.empresa)
        c = conexao_da_geradora(r)
    numero = d.resultado.get('numero_nacional') or d.resultado.get('numero_estadual')
    try:
        raw = TransportePDFConectado().baixar(numero, credencial(c))
        if not isinstance(raw, bytes) or len(raw) > 4*1024*1024 or not raw.startswith(b'%PDF-') or b'%%EOF' not in raw[-2048:]:
            raise ValueError()
    except Exception:
        raise s.ErroMTR('PDF_INDISPONIVEL', 'O SIGOR não devolveu um PDF válido. Atualize a conexão e tente recuperar o documento novamente.', 503) from None
    with transaction.atomic():
        s.operador_transacional(op, r.empresa, 'pode_autorizar')
        RascunhoMTR.objects.select_for_update().get(pk=r.pk)
        atual = conexao_da_geradora(r, bloquear=True)
        if atual.pk != c.pk or atual.verificada_em != c.verificada_em or atual.segredo_cifrado != c.segredo_cifrado:
            raise s.ErroMTR('CONEXAO_ALTERADA', 'A conexão mudou. Recupere o documento novamente.', 409)
        conferir(d, r.empresa)
        doc, _ = DocumentoHomologacaoMTR.objects.select_for_update().get_or_create(rascunho=r)
        if not doc.pdf:
            doc.pdf, doc.pdf_sha256 = raw, sha256(raw).hexdigest(); doc.save()
            s.evento(r, 'pdf_homologacao_recuperado', op, sha256=doc.pdf_sha256, origem='CONEXAO_SIGOR_GERADORA')
