"""Recebimento consultado e confirmado pelo destinador do ensaio independente."""
from decimal import Decimal
from hmac import compare_digest
import os
from uuid import uuid4

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from rest_framework import serializers

from mtr.documentos_pedido import EntradaRecebimento
from mtr.models import DocumentoHomologacaoMTR
from mtr.servicos_mvp import ErroMTR, hash_dados, operador_transacional
from mtr.sigor import despacho, leituras_independentes as leituras
from mtr.sigor.configuracao import provedor_ambiente
from mtr.sigor.documentos import ClienteDocumentosHomologacao
from mtr.sigor.emissao_controlada import validar_wire
from mtr.sigor.privacidade import ErroSeguro
from mtr.sigor.protocolo import massa_consulta_equivalente

CLAIM = "API14_ENSAIO_TENTATIVA"
RESULTADO = "API14_ENSAIO_RESULTADO"


class EntradaEnsaio(EntradaRecebimento):
    nomeResponsavelRecebimento = serializers.CharField(max_length=120)
    unidade = serializers.ChoiceField(choices=(1, 2, 3, 20, 21))
    quantidadeManifesto = serializers.DecimalField(max_digits=12, decimal_places=4, min_value=Decimal("0.0001"))
    quantidadeRecebida = serializers.DecimalField(max_digits=12, decimal_places=4, min_value=Decimal("0.0001"))
    perfilDestinador = serializers.BooleanField()


def conferir(d, operador):
    vinculo, conta = leituras.conferir(d)
    r = d.rascunho
    destino = d.revisao.snapshot["vinculos"]["DESTINADOR"]
    if (operador.pk != d.operador_id or operador.empresa_id != r.empresa_id
            or (destino["cpf_cnpj"], destino["unidade"]) != (conta.gerador_cnpj, conta.unidade)):
        raise ErroMTR("DESTINADOR_NECESSARIO", "O recebimento exige o destinador do manifesto.", 403)
    leitura = leituras.projecao(d)
    if not leitura["disponivel"] or leitura["consulta"] != "CONFERIDA":
        raise ErroMTR("DOCUMENTO_OU_CONSULTA_PENDENTE", "Confira o PDF e a consulta antes do recebimento.", 409)
    return vinculo, conta


def preparar(d, operador, dados):
    vinculo, conta = conferir(d, operador)
    entrada = EntradaEnsaio(data=dados)
    entrada.is_valid(raise_exception=True)
    v = entrada.validated_data
    confirmacao = d.eventos.filter(acao="RESULTADO_REGISTRADO", detalhes__codigo="API10_CONFIRMADA").first()
    data_informada = parse_datetime(dados["dataRecebimento"])
    if (not data_informada or timezone.is_naive(data_informada)
            or not v["confirmar"] or not v["perfilDestinador"] or not confirmacao
            or not confirmacao.criado_em.replace(microsecond=0) <= v["dataRecebimento"] <= timezone.now()):
        raise ErroMTR("DADOS_RECEBIMENTO_INVALIDOS", "Confira a data do ensaio e a atuação como destinador.", 422)
    original = validar_wire(d.payload_wire)[0]["listaManifestoResiduos"][0]
    unidade, quantidade = v["unidade"], v["quantidadeManifesto"]
    if (unidade, quantidade) != (original["uniCodigo"], Decimal(str(original["marQuantidade"]))) and not (
            massa_consulta_equivalente(unidade, quantidade, original)):
        raise ErroMTR("MASSA_DIVERGENTE", "A unidade e a massa devem corresponder ao manifesto consultado.", 422)
    if quantidade != v["quantidadeRecebida"] and not v["justificativa"]:
        raise ErroMTR("JUSTIFICATIVA_NECESSARIA", "Justifique a diferença da quantidade recebida.", 422)

    payload = [{"manNumero": vinculo["numero_nacional"], "dataRecebimento": int(v["dataRecebimento"].timestamp()*1000),
        "nomeMotorista": v["nomeMotorista"], "placaVeiculo": v["placaVeiculo"],
        "nomeResponsavelRecebimento": v["nomeResponsavelRecebimento"], "observacoes": v["justificativa"],
        "listaManifestoResiduo": [{"resCodigoIbama": original["resCodigoIbama"], "marQuantidade": float(quantidade),
            "marQuantidadeRecebida": float(v["quantidadeRecebida"]), "traCodigo": original["traCodigo"],
            "uniCodigo": unidade, "marJustificativa": v["justificativa"]}]}]
    resumo = hash_dados({"manifesto": vinculo, "empresa_id": conta.empresa_id, "unidade": conta.unidade,
                         "operador_id": operador.pk, "recebimento": payload})
    return resumo, payload, conta


def executar(d, operador, dados, resumo_autorizado):
    despacho.fora_atomic()
    if (os.getenv("MTR_SIGOR_RECEBIMENTO_ENSAIO_CONFIRMADO") != resumo_autorizado
            or not resumo_autorizado or not settings.DEBUG or not settings.MTR_SIGOR_DOCUMENTOS_REDE_AUTORIZADA):
        raise ErroMTR("RECEBIMENTO_NAO_AUTORIZADO", "Recebimento conectado não autorizado.", 403)
    empresa = d.rascunho.empresa
    with transaction.atomic(durable=True):
        despacho.empresa_lock(empresa)
        atual = despacho.obter(empresa, d.pk, True)
        op = operador_transacional(operador, empresa, None)
        despacho.conferir(atual, empresa)
        resumo, payload, conta = preparar(atual, op, dados)
        if not compare_digest(resumo, resumo_autorizado):
            raise ErroMTR("RECEBIMENTO_DIVERGENTE", "Os dados mudaram após a autorização.", 409)
        doc, _ = DocumentoHomologacaoMTR.objects.select_for_update().get_or_create(rascunho=atual.rascunho)
        if doc.recebimento_chave:
            if (doc.recebimento_resumo, doc.recebimento_operador_id) != (resumo, op.pk):
                raise ErroMTR("TENTATIVA_EXISTENTE", "Consulte o recebimento anterior.", 409)
            return doc.recebimento_estado
        credencial = provedor_ambiente(conta.credencial_ref)
        if credencial._payload_autenticacao()["unidade"] != str(conta.unidade):
            raise ErroSeguro("CONFIGURACAO_PRIVADA_INVALIDA")
        chave = uuid4()
        doc.recebimento_chave, doc.recebimento_resumo, doc.recebimento_operador = chave, resumo, op
        doc.recebimento_estado = "indeterminado"
        doc.save(update_fields=["recebimento_chave", "recebimento_resumo", "recebimento_operador",
                                "recebimento_estado", "atualizado_em"])
        despacho.evento(atual, CLAIM, resumo_sha256=resumo, operador_id=op.pk)
    try:
        estado = ClienteDocumentosHomologacao(conta.credencial_ref, conta.unidade).receber(
            payload[0]["manNumero"], payload, conferir_residuo=True)
    except (ErroSeguro, OSError):
        estado = "indeterminado"
    if estado not in {"recebido", "indeterminado"}:
        estado = "indeterminado"
    with transaction.atomic(durable=True):
        doc = DocumentoHomologacaoMTR.objects.select_for_update().get(rascunho=d.rascunho)
        if doc.recebimento_chave != chave:
            raise ErroMTR("TENTATIVA_EXISTENTE", "Consulte o recebimento anterior.", 409)
        doc.recebimento_estado = estado
        doc.save(update_fields=["recebimento_estado", "atualizado_em"])
        despacho.evento(d, RESULTADO, estado=estado)
    return estado
