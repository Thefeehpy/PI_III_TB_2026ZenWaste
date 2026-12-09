"""Compartilhamento privado do documento e baixa pelo destinador habilitado."""
from hashlib import sha256
from decimal import Decimal
from uuid import UUID
from django.conf import settings
from django.db import transaction
from django.http import HttpResponse
from django.utils import timezone
from rest_framework import serializers
from rest_framework.response import Response
from fretes.models import Frete
from mtr.models import RascunhoMTR, DespachoSIGOR, DocumentoHomologacaoMTR, EventoMTR
from mtr.views import VisaoMTR
from mtr import servicos_mvp as s
from mtr.sigor.configuracao import conta_da_empresa
from mtr.sigor.ambiental import obter_vinculo
from mtr.sigor.documentos import ClienteDocumentosHomologacao


def manifesto_participante(empresa, frete_id):
    f = Frete.objects.filter(pk=frete_id).first()
    if not f:
        raise s.ErroMTR("NAO_ENCONTRADO", "Documento não encontrado.", 404)
    r = RascunhoMTR.objects.filter(frete=f, ambiente="HOMOLOGACAO").first()
    d = DespachoSIGOR.objects.filter(rascunho=r, simulado=False, estado="CONFIRMADA").first() if r else None
    participante = empresa.pk in (f.empresa_vendedora_id, f.empresa_compradora_id, f.transportadora_id)
    if not participante and d:
        destino = d.revisao.snapshot.get("vinculos", {}).get("DESTINADOR", {})
        conta = getattr(settings, "MTR_SIGOR_CONTAS_RECEBIMENTO", {}).get(str(empresa.pk), {})
        participante = destino.get("cpf_cnpj") == "".join(c for c in empresa.cnpj if c.isdigit()) and conta.get("unidade") == destino.get("unidade")
    if not participante:
        raise s.ErroMTR("NAO_ENCONTRADO", "Documento não encontrado.", 404)
    if not d:
        raise s.ErroMTR("EMISSAO_PENDENTE", "O manifesto ainda não possui emissão governamental confirmada.", 409)
    numero = d.resultado.get("numero_nacional") or d.resultado.get("numero_estadual")
    if not numero:
        raise s.ErroMTR("EMISSAO_PENDENTE", "Número oficial não confirmado.", 409)
    return f, r, d, numero


def recuperar_pdf_confirmado(d, op):
    r = d.rascunho
    if d.simulado or d.estado != "CONFIRMADA" or r.ambiente != "HOMOLOGACAO" or op.empresa_id != r.empresa_id or not op.verificado_homologacao:
        raise s.ErroMTR("EMISSAO_PENDENTE", "Emissão ou habilitação individual pendente.", 409)
    numero = d.resultado.get("numero_nacional") or d.resultado.get("numero_estadual")
    v = obter_vinculo(r.empresa, d.revisao.snapshot["vinculos"]["GERADOR"]["id"], "GERADOR")
    conta = conta_da_empresa(r.empresa, v, op)
    raw = ClienteDocumentosHomologacao(conta.credencial_ref, conta.unidade).baixar_pdf(numero)
    with transaction.atomic():
        s.operador_transacional(op, r.empresa, "pode_autorizar")
        RascunhoMTR.objects.select_for_update().get(pk=r.pk)
        doc, _ = DocumentoHomologacaoMTR.objects.select_for_update().get_or_create(rascunho=r)
        if not doc.pdf:
            doc.pdf, doc.pdf_sha256 = raw, sha256(raw).hexdigest()
            doc.save()
            EventoMTR.objects.create(rascunho=r, operador=op, acao="pdf_homologacao_recuperado", detalhes={"sha256":doc.pdf_sha256})


class DocumentoPedidoMTR(VisaoMTR):
    def get(self, request, frete_id):
        _, r, _, numero = manifesto_participante(self.empresa, frete_id)
        doc = DocumentoHomologacaoMTR.objects.filter(rascunho=r).first()
        if not doc or not doc.pdf:
            raise s.ErroMTR("PDF_PENDENTE", "PDF oficial ainda não recuperado pela geradora.", 409)
        raw = bytes(doc.pdf)
        if sha256(raw).hexdigest() != doc.pdf_sha256:
            raise s.ErroMTR("INTEGRIDADE_INVALIDA", "Documento indisponível.", 409)
        response = HttpResponse(raw, content_type="application/pdf")
        response["Content-Disposition"] = f'attachment; filename="MTR-HOMOLOGACAO-{numero}.pdf"'
        response["Cache-Control"] = "private, no-store"
        response["X-Content-Type-Options"] = "nosniff"
        return response

    def post(self, request, frete_id):
        _, r, d, numero = manifesto_participante(self.empresa, frete_id)
        if r.empresa_id != self.empresa.pk:
            raise s.ErroMTR("GERADOR_NECESSARIO", "Somente a geradora pode recuperar o documento pela API.", 403)
        op = self.operador("pode_autorizar")
        if d.eventos.filter(acao='INTERFACE_HML_PREPARADA').exists():
            from mtr.sigor.pdf_conectado import recuperar
            recuperar(d, op)
            return Response({'disponivel':True, 'homologacao':True})
        if not op.verificado_homologacao:
            raise s.ErroMTR("OPERADOR_NECESSARIO", "Habilitação individual de homologação pendente.", 403)
        try:
            recuperar_pdf_confirmado(d, op)
        except Exception:
            raise s.ErroMTR("PDF_INDISPONIVEL", "A CETESB não devolveu um PDF válido. Confira a configuração privada e tente novamente.", 503) from None
        return Response({"disponivel":True, "homologacao":True})


class EntradaRecebimento(serializers.Serializer):
    dataRecebimento = serializers.DateTimeField()
    nomeMotorista = serializers.CharField(max_length=120)
    placaVeiculo = serializers.RegexField(r"^[A-Z0-9]{7}$")
    quantidadeRecebida = serializers.DecimalField(max_digits=12, decimal_places=3, min_value=Decimal("0.001"))
    justificativa = serializers.CharField(max_length=1000, required=False, allow_blank=True, default="")
    confirmar = serializers.BooleanField()


class RecebimentoPedidoMTR(VisaoMTR):
    def post(self, request, frete_id):
        f, r, d, numero = manifesto_participante(self.empresa, frete_id)
        op = self.operador("pode_autorizar")
        entrada = EntradaRecebimento(data=request.data); entrada.is_valid(raise_exception=True)
        v = entrada.validated_data
        destino = d.revisao.snapshot["vinculos"]["DESTINADOR"]
        if not op.verificado_homologacao or s.primitivo(destino)["cpf_cnpj"] != "".join(c for c in self.empresa.cnpj if c.isdigit()):
            raise s.ErroMTR("DESTINADOR_NECESSARIO", "A baixa exige a empresa destinadora e uma pessoa habilitada.", 403)
        conta = getattr(settings, "MTR_SIGOR_CONTAS_RECEBIMENTO", {}).get(str(self.empresa.pk), {})
        if conta.get("unidade") != destino["unidade"] or conta.get("operador_id") != op.pk or not conta.get("credencial_ref"):
            raise s.ErroMTR("CONTA_PENDENTE", "Conta privada do destinador não configurada.", 422)
        if not f.recebimento_confirmado or not v["confirmar"] or v["dataRecebimento"] > timezone.now() or (f.retirado_em and v["dataRecebimento"] < f.retirado_em):
            raise s.ErroMTR("RECEBIMENTO_PENDENTE", "Confirme o recebimento comercial e revise os dados ambientais.", 422)
        dados = d.revisao.snapshot["dados"]
        from decimal import Decimal
        if v["quantidadeRecebida"] != Decimal(str(dados["marQuantidade"])) and not v["justificativa"]:
            raise s.ErroMTR("JUSTIFICATIVA_NECESSARIA", "Justifique a diferença da quantidade recebida.", 422)
        payload = [{"manNumero":numero, "dataRecebimento":int(v["dataRecebimento"].timestamp()*1000),
            "nomeMotorista":v["nomeMotorista"], "placaVeiculo":v["placaVeiculo"],
            "nomeResponsavelRecebimento":op.nome_responsavel, "observacoes":v["justificativa"],
            "listaManifestoResiduo":[{"resCodigoIbama":dados["resCodigoIbama"], "marQuantidade":float(dados["marQuantidade"]),
                "marQuantidadeRecebida":float(v["quantidadeRecebida"]), "traCodigo":int(dados["traCodigo"]),
                "uniCodigo":int(dados["uniCodigo"]), "marJustificativa":v["justificativa"]}]}]
        try: chave = UUID(request.headers.get("Idempotency-Key", ""))
        except ValueError: raise s.ErroMTR("CHAVE_OBRIGATORIA", "Informe uma chave UUID.", 400) from None
        resumo = s.hash_dados(payload)
        # Claim confirmado antes do POST: queda, timeout ou resposta parcial proíbem repetição.
        with transaction.atomic(durable=True):
            s.operador_transacional(op, self.empresa, "pode_autorizar")
            RascunhoMTR.objects.select_for_update().get(pk=r.pk)
            doc, _ = DocumentoHomologacaoMTR.objects.select_for_update().get_or_create(rascunho=r)
            if doc.recebimento_chave:
                if doc.recebimento_chave != chave or doc.recebimento_resumo != resumo or doc.recebimento_operador_id != op.pk:
                    raise s.ErroMTR("TENTATIVA_EXISTENTE", "Consulte a baixa anterior; novo envio bloqueado.", 409)
                return Response({"estado":doc.recebimento_estado})
            # Falta de configuração deve ser detectada antes de consumir a tentativa.
            if not settings.DEBUG or not getattr(settings, "MTR_SIGOR_DOCUMENTOS_REDE_AUTORIZADA", False):
                raise s.ErroMTR("REDE_NAO_AUTORIZADA", "Recebimento governamental não configurado.", 503)
            doc.recebimento_estado = "indeterminado"
            doc.recebimento_chave, doc.recebimento_resumo, doc.recebimento_operador = chave, resumo, op
            doc.save()
        estado = ClienteDocumentosHomologacao(conta["credencial_ref"], conta["unidade"]).receber(numero, payload)
        with transaction.atomic():
            doc = DocumentoHomologacaoMTR.objects.select_for_update().get(pk=doc.pk)
            doc.recebimento_estado = estado; doc.save(update_fields=["recebimento_estado", "atualizado_em"])
            s.evento(r,"recebimento_homologacao",op,estado=estado)
        return Response({"estado":estado})
