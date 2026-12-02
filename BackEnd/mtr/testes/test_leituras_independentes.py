
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4

from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection
from django.test import TransactionTestCase, override_settings
from rest_framework.test import APIClient

from autenticacao.servicos import gerar_token
from empresas.models import Empresa
from mtr.servicos_mvp import ErroMTR
from mtr.sigor import ensaio_api10 as ensaio, leituras_independentes as leituras
from mtr.sigor.escrita import TransporteAPI10Homologacao, despachar_autorizado
from mtr.sigor.leitura import ClienteSIGORLeitura, Operacao, RespostaPrivada
from mtr.sigor.privacidade import CredenciaisSIGOR, ErroSeguro
from mtr.sigor.simulacao import TransporteDespachoSimulado
from mtr.testes import test_ensaio_api10 as fixture
from mtr.testes.test_aprovacao_operador_homologacao import SENHA_FICTICIA


def pdf_basico():
    inicio = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\n"
    return inicio + b"xref\n0 1\n0000000000 65535 f \ntrailer\n<< /Size 1 >>\nstartxref\n" + str(len(inicio)).encode() + b"\n%%EOF\n"


@override_settings(DEBUG=True, PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class TesteLeiturasIndependentes(TransactionTestCase):
    cliente = fixture.TesteEnsaioAPI10.cliente
    criar_rascunho = fixture.TesteEnsaioAPI10.criar_rascunho
    dados_aprovacao = fixture.TesteEnsaioAPI10.dados_aprovacao
    aprovar = fixture.TesteEnsaioAPI10.aprovar
    post = fixture.TesteEnsaioAPI10.post
    revisar = fixture.TesteEnsaioAPI10.revisar
    preparar = fixture.TesteEnsaioAPI10.preparar
    gate = fixture.TesteEnsaioAPI10.gate
    habilitar = fixture.TesteEnsaioAPI10.habilitar

    def setUp(self):
        fixture.TesteEnsaioAPI10.setUp(self)

        class Falso(TransporteAPI10Homologacao):
            rede_real = False

            def enviar(self, wire, conta, limite):
                return TransporteDespachoSimulado().enviar(wire)

        with ensaio.sessao_local(self.d.pk), self.gate():
            self.habilitar()
            despachar_autorizado(self.empresa, self.d.pk, self.op, uuid4(), transporte=Falso())
        self.d.refresh_from_db()
        self.vinculo = leituras.identidade(self.d)
        self.privado = self.enterContext(TemporaryDirectory())
        cadastro = Path(self.privado) / "cadastro-api10.json"
        cadastro.write_text(json.dumps(self.metadata), encoding="utf-8")
        self.enterContext(patch.dict("os.environ", {"MTR_SIGOR_CADASTRO_API10": str(cadastro)}))

    def executar(self, operacao, *, vinculo=None):
        with patch.dict("os.environ", {"MTR_SIGOR_LEITURA_ENSAIO_OPERACAO": operacao}):
            return leituras.executar(self.d, self.op, operacao, self.vinculo if vinculo is None else vinculo)

    def test_pdf_validado_privado_e_reutilizado(self):
        def baixar(numero):
            self.assertFalse(connection.in_atomic_block)
            self.assertEqual(numero, self.vinculo["numero_nacional"])
            return pdf_basico()

        with patch.object(leituras.ClienteDocumentosHomologacao, "baixar_pdf", side_effect=baixar) as cliente:
            self.assertFalse(leituras.projecao(self.d)["disponivel"])
            self.assertEqual(self.executar("pdf")["estado"], "DISPONIVEL")
            self.assertTrue(self.executar("pdf")["reutilizado"])
            cliente.assert_called_once()
        self.assertEqual(leituras.ler_pdf(self.d), pdf_basico())
        rota = f"/api/mtr/sigor/despachos/{self.d.pk}/pdf-ensaio/"
        resposta = self.api.get(rota)
        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta["Cache-Control"], "private, no-store")
        outra = Empresa.objects.create(razao_social="Outra", email="outra03@example.test",
            cnpj="00000000000002", telefone_whatsapp="11000000107", senha="")
        aliena = APIClient()
        aliena.credentials(HTTP_AUTHORIZATION="Bearer "+gerar_token(outra))
        self.assertEqual(aliena.get(rota).status_code, 404)
        arquivo = next((Path(self.privado) / "mtr-hom-03-documentos").glob("*.pdf"))
        arquivo.write_bytes(b"corrompido")
        self.assertFalse(leituras.projecao(self.d)["disponivel"])
        self.assertEqual(self.api.get(rota).status_code, 404)

    def test_erro_textual_rodape_invalido_e_escopo_errado_nao_publicam_pdf(self):
        for retorno in (b'{"erro":true}', b"%PDF-1.4\ntexto\n%%EOF\n", b"%PDF-1.4\nstartxref\n999\n%%EOF"):
            with patch.object(leituras.ClienteDocumentosHomologacao, "baixar_pdf", return_value=retorno):
                with self.assertRaises(ErroSeguro):
                    self.executar("pdf")
        with patch.object(leituras.ClienteDocumentosHomologacao, "baixar_pdf") as cliente:
            with self.assertRaises(ErroMTR):
                self.executar("pdf", vinculo={**self.vinculo, "numero_nacional": "1234"})
            cliente.assert_not_called()
        self.assertFalse(leituras.projecao(self.d)["disponivel"])
        self.assertEqual(self.d.eventos.filter(acao=leituras.PDF_VALIDADO).count(), 0)

    def test_api20_numero_divergente_e_correspondencia_com_reuso(self):
        original = TransporteDespachoSimulado().consultar(
            self.d.payload_wire, None, self.d.revisao.snapshot["vinculos"]["GERADOR"]
        )._json()
        resultado = original["objetoResposta"]
        resposta = {**original, "objetoResposta": {**resultado, "manNumero": "42"}}
        chamadas = []

        class Falso:
            def enviar(_, req):
                chamadas.append(req.operacao)
                if req.operacao == Operacao.AUTENTICAR:
                    conteudo = {"erro": False, "objetoResposta": "TOKEN-TESTE"}
                else:
                    conteudo = resposta
                return RespostaPrivada(200, "application/json", json.dumps(conteudo, default=str).encode())

        credencial = CredenciaisSIGOR("12345678901", "FICTICIA", str(self.metadata["unidade"]))
        with patch.object(leituras, "provedor_ambiente", return_value=credencial), patch.object(
            leituras, "TransporteHTTPSHomologacao", return_value=Falso()
        ):
            self.assertEqual(self.executar("consulta")["codigo"], "CONSULTA_NUMERO_DIVERGENTE")
            self.assertEqual(leituras.projecao(self.d)["consulta"], "INCONCLUSIVA")
            resposta = {**original, "objetoResposta": [resultado, resultado]}
            self.assertEqual(self.executar("consulta")["estado"], "INCONCLUSIVA")
            resposta = {**original, "objetoResposta": [{**resultado, "seuCodigo": "OUTRA-REFERENCIA"}]}
            self.assertEqual(self.executar("consulta")["codigo"], "CONSULTA_REFERENCIA_DIVERGENTE")
            resposta = {**original, "objetoResposta": [{**resultado, "seuCodigo": self.d.referencia}]}
            self.assertEqual(self.executar("consulta")["estado"], "CONFERIDA")
            self.assertTrue(self.executar("consulta")["reutilizado"])
        self.assertEqual(chamadas, [Operacao.AUTENTICAR, Operacao.CONSULTAR_REFERENCIA]*4)
        self.assertEqual(leituras.projecao(self.d)["consulta"], "CONFERIDA")
        self.d.refresh_from_db()
        self.assertEqual((self.d.estado, self.d.tentativas), ("CONFIRMADA", 1))

    def test_api20_normaliza_apenas_conversao_exata_de_massa_no_ensaio(self):
        from mtr.sigor.protocolo import interpretar_consulta

        gerador = self.d.revisao.snapshot["vinculos"]["GERADOR"]
        payload = leituras.validar_wire(self.d.payload_wire)
        payload[0]["listaManifestoResiduos"][0].update(uniCodigo=2, marQuantidade=1)
        original = TransporteDespachoSimulado().consultar(json.dumps(payload, default=str), None, gerador)._json()
        manifesto = original["objetoResposta"]
        item = manifesto["listaManifestoResiduo"][0]

        def interpretar(unidade, quantidade, *, ensaio):
            item.update(unidade={"uniCodigo": unidade}, marQuantidade=quantidade)
            resposta = RespostaPrivada(200, "application/json", json.dumps(original, default=str).encode())
            return interpretar_consulta(resposta, payload, gerador, equivalencia_massa=ensaio).estado

        self.assertEqual(interpretar(3, "0.0010", ensaio=True), "CONFIRMADA")
        self.assertEqual(interpretar(3, "0.0010", ensaio=False), "INDETERMINADA")
        self.assertEqual(interpretar(3, "0.0011", ensaio=True), "INDETERMINADA")
        self.assertEqual(interpretar(21, "0.0010", ensaio=True), "INDETERMINADA")
        self.assertEqual(interpretar("3", "0.0010", ensaio=True), "INDETERMINADA")

    def test_rede_nao_habilitada_sem_frase_e_sem_operacao_correspondente(self):
        with patch.object(leituras.ClienteDocumentosHomologacao, "baixar_pdf") as cliente:
            with self.assertRaises(ErroMTR):
                leituras.executar(self.d, self.op, "pdf", self.vinculo)
            modulo = "mtr.management.commands.mtr_leitura_ensaio"
            with patch.dict("os.environ", {"MTR_SIGOR_LEITURA_ENSAIO_OPERACAO": "pdf"}), patch(
                f"{modulo}.sys.stdin.isatty", return_value=True
            ), patch(f"{modulo}.getpass", return_value=SENHA_FICTICIA), patch("builtins.input", return_value=""):
                with self.assertRaisesMessage(CommandError, "LEITURA_CANCELADA"):
                    call_command("mtr_leitura_ensaio", "pdf", empresa=self.empresa.pk, intencao=self.d.pk,
                                 numero=self.vinculo["numero_nacional"])
            cliente.assert_not_called()
