
"""Entrega local e privada de PDF validado. Esta rota não realiza HTTP externo."""
from django.http import HttpResponse

from mtr.servicos_mvp import ErroMTR
from mtr.views import VisaoMTR
from mtr.sigor.despacho import obter
from mtr.sigor.leituras_independentes import identidade, ler_pdf
from mtr.sigor.preparacao import exigir_ambiente_mtr05
from mtr.sigor.privacidade import ErroSeguro


class PDFEnsaioIndependente(VisaoMTR):
    def get(self, request, id):
        exigir_ambiente_mtr05()
        d = obter(self.empresa, id)
        numero = identidade(d)["numero_nacional"]
        if self.operador(None).pk != d.operador_id:
            raise ErroMTR("MANIFESTO_INDISPONIVEL", "Documento indisponível neste contexto.", 404)
        try:
            dados = ler_pdf(d)
        except (ErroSeguro, OSError):
            raise ErroMTR("PDF_INDISPONIVEL", "O PDF validado ainda não está disponível.", 404) from None
        resposta = HttpResponse(dados, content_type="application/pdf")
        resposta["Content-Disposition"] = f'attachment; filename="MTR-HOMOLOGACAO-ENSAIO-{numero}.pdf"'
        resposta["Cache-Control"] = "private, no-store"
        resposta["X-Content-Type-Options"] = "nosniff"
        return resposta
