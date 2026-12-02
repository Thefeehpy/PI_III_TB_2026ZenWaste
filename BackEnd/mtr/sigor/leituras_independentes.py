
"""Leituras do manifesto independente confirmado, separadas da API10."""
from hashlib import sha256
from hmac import compare_digest
import os
from pathlib import Path
import re
from uuid import uuid4

from django.db import connection, transaction

from mtr.models import EventoDespachoSIGOR
from mtr.servicos_mvp import ErroMTR, operador_transacional
from mtr.sigor import despacho as despachos, ensaio_api10, habilitacao_api10
from mtr.sigor.autoridade_api10 import assinar_habilitacao
from mtr.sigor.configuracao import provedor_ambiente
from mtr.sigor.documentos import ClienteDocumentosHomologacao
from mtr.sigor.emissao_controlada import validar_wire
from mtr.sigor.leitura import ClienteSIGORLeitura, ConsultaReferencia, TransporteHTTPSHomologacao
from mtr.sigor.privacidade import ErroSeguro
from mtr.sigor.protocolo import interpretar_consulta, manifesto_consulta

PDF_VALIDADO = "API11_PDF_ENSAIO_VALIDADO"
CONSULTA_CONFERIDA = "API20_ENSAIO_CONFERIDO"
CONSULTA_INCONCLUSIVA = "API20_ENSAIO_INCONCLUSIVO"
LIMITE_PDF = 4 * 1024 * 1024


def identidade(d):
    r = d.rascunho
    numero = d.resultado.get("numero_nacional")
    if (r.frete_id or r.excluido_em or not r.empresa.ativo or not despachos.ensaio_homologacao(r)
            or d.simulado or d.estado != "CONFIRMADA" or d.tentativas != 1
            or d.resultado.get("codigo") != "API10_CONFIRMADA"
            or not isinstance(numero, str) or not re.fullmatch(r"[0-9]{1,32}", numero) or not int(numero)):
        raise ErroMTR("MANIFESTO_INDISPONIVEL", "Manifesto independente HML confirmado não encontrado.", 404)
    return {"intencao_id": str(d.pk), "referencia": d.referencia, "numero_nacional": numero,
            "snapshot_sha256": d.revisao.resumo, "payload_sha256": d.resumo}


def conferir(d):
    ensaio_api10.exigir_perfil(d.pk)
    vinculo = identidade(d)
    escopo, conta = ensaio_api10._base(d)
    eventos = list(d.eventos.filter(acao=ensaio_api10.AUTORIZADA)[:2])
    decisao = eventos[0].detalhes.get("decisao") if len(eventos) == 1 else None
    assinatura = eventos[0].detalhes.get("assinatura") if len(eventos) == 1 else None
    if (not isinstance(decisao, dict) or not isinstance(assinatura, str)
            or decisao.get("escopo") != escopo or decisao.get("usuario_id") != d.operador.usuario_id
            or decisao.get("operador_id") != d.operador_id or decisao.get("acoes") != ["DESPACHAR_ENSAIO"]
            or not compare_digest(assinatura, assinar_habilitacao(ensaio_api10.AUTORIZADA, decisao))):
        raise ErroMTR("AUTORIZACAO_ORIGINAL_DIVERGENTE", "A origem da emissão não corresponde ao manifesto.", 409)
    return vinculo, conta


def validar_pdf(conteudo):
    if (not isinstance(conteudo, bytes) or not 0 < len(conteudo) <= LIMITE_PDF
            or not re.match(rb"%PDF-[12]\.[0-9][\r\n]", conteudo)):
        raise ErroSeguro("RESPOSTA_INCOMPATIVEL")
    rodape = re.search(rb"startxref\s+([0-9]{1,10})\s+%%EOF\s*\Z", conteudo[-2048:])
    if not rodape:
        raise ErroSeguro("RESPOSTA_INCOMPATIVEL")
    posicao = int(rodape[1])
    if posicao <= 0 or not re.match(rb"(?:xref\s|[0-9]+\s+[0-9]+\s+obj\b)", conteudo[posicao:posicao + 64]):
        raise ErroSeguro("RESPOSTA_INCOMPATIVEL")
    return conteudo


def raiz_privada():
    cadastro = os.getenv("MTR_SIGOR_CADASTRO_API10")
    if not cadastro:
        raise ErroSeguro("CONFIGURACAO_PRIVADA_INVALIDA")
    p = Path(cadastro).resolve().parent
    repo = Path(__file__).resolve().parents[3]
    if p.is_relative_to(repo) or any((pai / ".git").exists() for pai in (p, *p.parents)) or not p.is_dir():
        raise ErroSeguro("CONFIGURACAO_PRIVADA_INVALIDA")
    raiz = p / "mtr-hom-03-documentos"
    if raiz.resolve() != raiz:
        raise ErroSeguro("CONFIGURACAO_PRIVADA_INVALIDA")
    return raiz


def _arquivo(d, digest):
    if not isinstance(digest, str) or not re.fullmatch("[a-f0-9]{64}", digest):
        raise ErroSeguro("INTEGRIDADE_INVALIDA")
    raiz = raiz_privada()
    p = raiz / f"{d.pk}-{digest}.pdf"
    if p.resolve() != p:
        raise ErroSeguro("INTEGRIDADE_INVALIDA")
    return p


def _evento(d, *acoes):
    return d.eventos.filter(acao__in=acoes).order_by("-criado_em", "-pk").first()


def ler_pdf(d):
    esperado = identidade(d)
    fato = _evento(d, PDF_VALIDADO)
    if not fato:
        raise ErroSeguro("PDF_PENDENTE")
    info = fato.detalhes
    if any(info.get(k) != valor for k, valor in esperado.items()):
        raise ErroSeguro("INTEGRIDADE_INVALIDA")
    try:
        with _arquivo(d, info.get("sha256")).open("rb") as entrada:
            dados = validar_pdf(entrada.read(LIMITE_PDF + 1))
    except OSError:
        raise ErroSeguro("PDF_INDISPONIVEL") from None
    if info.get("bytes") != len(dados) or sha256(dados).hexdigest() != info["sha256"]:
        raise ErroSeguro("INTEGRIDADE_INVALIDA")
    return dados


def _estado_consulta(d, esperado):
    resultado = _evento(d, CONSULTA_CONFERIDA, CONSULTA_INCONCLUSIVA)
    if resultado and all(resultado.detalhes.get(k) == valor for k, valor in esperado.items()):
        return "CONFERIDA" if resultado.acao == CONSULTA_CONFERIDA else "INCONCLUSIVA"
    return "PENDENTE"


def projecao(d):
    esperado = identidade(d)
    try:
        ler_pdf(d)
        disponivel = True
    except (ErroSeguro, OSError):
        disponivel = False
    return {"disponivel": disponivel,
            "motivo": "PDF conferido em homologação." if disponivel else "PDF de homologação ainda indisponível.",
            "consulta": _estado_consulta(d, esperado)}


def _consultar(d, conta, nacional):
    cliente = ClienteSIGORLeitura(provedor_ambiente(conta.credencial_ref),
                                 TransporteHTTPSHomologacao(autorizacao_explicita=True))
    try:
        cliente.autenticar()
        resposta = cliente.consultar_referencia(ConsultaReferencia(conta.unidade, d.referencia))
        resultado = interpretar_consulta(
            resposta, validar_wire(d.payload_wire), d.revisao.snapshot["vinculos"]["GERADOR"],
            lista_unitaria=True, equivalencia_massa=True,
        )
        if resultado.estado != "CONFIRMADA":
            return resultado.codigo
        if resultado.numero_nacional != nacional:
            return "CONSULTA_NUMERO_DIVERGENTE"
        if d.resultado.get("numero_estadual") and resultado.numero_estadual != d.resultado["numero_estadual"]:
            return "CONSULTA_NUMERO_DIVERGENTE"
        m = manifesto_consulta(resposta, lista_unitaria=True)
        if any(chave in m and m[chave] is not None and m[chave] != d.referencia
               for chave in ("seuCodigo", "manSeuCodigo")):
            return "CONSULTA_REFERENCIA_DIVERGENTE"
        return "API20_CORRESPONDENCIA_ENCONTRADA"
    finally:
        cliente.fechar()


def _salvar_pdf(d, dados):
    digest = sha256(dados).hexdigest()
    raiz = raiz_privada()
    raiz.mkdir(mode=0o700, exist_ok=True)
    destino = _arquivo(d, digest)
    temporario = raiz / f".{uuid4().hex}.tmp"
    fd = os.open(temporario, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0), 0o600)
    try:
        with os.fdopen(fd, "wb") as arquivo:
            arquivo.write(dados)
        os.replace(temporario, destino)
    finally:
        temporario.unlink(missing_ok=True)
    return {"sha256": digest, "bytes": len(dados)}


def executar(d, operador, operacao, escopo_conferido):
    if (connection.in_atomic_block or operacao not in {"pdf", "consulta"}
            or os.getenv("MTR_SIGOR_LEITURA_ENSAIO_OPERACAO") != operacao):
        raise ErroMTR("LEITURA_NAO_AUTORIZADA", "Operação consultiva específica indisponível.", 403)
    with habilitacao_api10._serializar_transporte(d.pk):
        empresa = d.rascunho.empresa
        d = despachos.obter(empresa, d.pk)
        vinculo, conta = conferir(d)
        if vinculo != escopo_conferido or operador.pk != d.operador_id:
            raise ErroMTR("LEITURA_DIVERGENTE", "Identidade ou manifesto divergente.", 403)
        with transaction.atomic():
            despachos.empresa_lock(empresa)
            operador_transacional(operador, empresa, None)
            despachos.conferir(d, empresa)
        if operacao == "pdf":
            if _evento(d, PDF_VALIDADO):
                ler_pdf(d)
                return {"estado": "DISPONIVEL", "reutilizado": True}
            raiz_privada()
            dados = validar_pdf(ClienteDocumentosHomologacao(conta.credencial_ref, conta.unidade).baixar_pdf(vinculo["numero_nacional"]))
            evento, estado, detalhes = PDF_VALIDADO, "DISPONIVEL", _salvar_pdf(d, dados)
        else:
            if _estado_consulta(d, vinculo) == "CONFERIDA":
                return {"estado": "CONFERIDA", "reutilizado": True}
            try:
                codigo = _consultar(d, conta, vinculo["numero_nacional"])
            except ErroSeguro as erro:
                codigo = erro.categoria
            evento, estado = (CONSULTA_CONFERIDA, "CONFERIDA") if codigo == "API20_CORRESPONDENCIA_ENCONTRADA" else (
                CONSULTA_INCONCLUSIVA, "INCONCLUSIVA"
            )
            detalhes = {"codigo": codigo}
        with transaction.atomic():
            despachos.empresa_lock(empresa)
            operador_transacional(operador, empresa, None)
            atual = despachos.obter(empresa, d.pk, True)
            if conferir(atual)[0] != vinculo:
                raise ErroMTR("LEITURA_DIVERGENTE", "O manifesto mudou durante a leitura.", 409)
            EventoDespachoSIGOR.objects.create(despacho=atual, acao=evento,
                detalhes={**vinculo, **detalhes, "operador_id": operador.pk, "ambiente": "HOMOLOGACAO"})
        return {"estado": estado, **detalhes, "reutilizado": False}
