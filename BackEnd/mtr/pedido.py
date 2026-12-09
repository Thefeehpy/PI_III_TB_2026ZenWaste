"""Ponte entre o pedido pago e a preparação ambiental já existente."""
from hashlib import sha256
from mtr.models import RascunhoMTR, DespachoSIGOR, EventoMTR
from app.excecoes import ErroConflito


def criar_rascunho_pago(pedido, frete):
    r, criado = RascunhoMTR.objects.get_or_create(frete=frete, defaults={
        "empresa":frete.empresa_vendedora, "ambiente":"HOMOLOGACAO",
        "dados":{"gerador_cnpj":frete.empresa_vendedora.cnpj,
                 "marQuantidade":str(pedido.quantidade),
                 "transportador_cnpj":frete.transportadora.cnpj if frete.transportadora_id else frete.empresa_compradora.cnpj if frete.modalidade == 'retirada_cliente' else '',
                 "destinador_cnpj":""},
        "contexto":{"dados_simulados":False, "descricoes":{}, "fonte_catalogo":"",
            "evidencia_participantes":"", "evidencia_classificacao":"", "licencas_ficticias_homologacao":False},
    })
    if criado:
        EventoMTR.objects.create(rascunho=r, acao="pedido_pago_rascunho_criado", detalhes={
            "pedido_id":str(pedido.pk), "homologacao":True, "emissao_oficial":False,
            "pendencia":"Revisar participantes, unidades, quantidade ambiental e classificação."})
    return r


def status_mtr(frete):
    r = RascunhoMTR.objects.filter(frete=frete).first()
    if not r:
        return {"status":"aguardando_pagamento", "number":None, "documentAvailable":False}
    d = DespachoSIGOR.objects.filter(rascunho=r, simulado=False).first()
    numero = (d.resultado.get("numero_nacional") or d.resultado.get("numero_estadual")) if d and d.estado == "CONFIRMADA" else None
    doc = getattr(r, "documento_homologacao", None)
    return {"draftId":str(r.pk), "status":d.estado if d else "revisao_pendente", "number":numero,
        "quantity":str(r.dados.get("marQuantidade", "")), "unit":r.contexto.get("descricoes", {}).get("uniCodigo", ""),
        "documentAvailable":bool(numero and doc and doc.pdf and sha256(bytes(doc.pdf)).hexdigest() == doc.pdf_sha256), "environment":"homologacao",
        "receiptStatus":doc.recebimento_estado if doc else "pendente"}


def exigir_documento_para_retirada(frete):
    if not status_mtr(frete)["documentAvailable"]:
        raise ErroConflito("Revise e emita o MTR em homologação, recuperando o PDF oficial antes da retirada. Uma simulação não libera o transporte.")
