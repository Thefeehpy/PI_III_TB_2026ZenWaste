"""Contratos HTTP novos, totalmente offline; não comprovam aceite governamental."""
import json
from unittest.mock import patch
from django.test import SimpleTestCase
from mtr.sigor.documentos import ClienteDocumentosHomologacao
from mtr.sigor.privacidade import ErroSeguro


class TestesClienteDocumentos(SimpleTestCase):
    def setUp(self):
        self.cliente=ClienteDocumentosHomologacao("CREDENCIAL_FICTICIA",99001)

    def test_rede_fechada_antes_de_ler_credenciais(self):
        with patch("mtr.sigor.documentos.provedor_ambiente",side_effect=AssertionError("Não ler segredos")):
            with self.assertRaises(ErroSeguro): self.cliente.baixar_pdf("123456")

    def test_pdf_rejeita_erro_textual_em_resposta_200(self):
        for raw in (b"Manifesto nao encontrado",b'{"erro":true}',b"%PDF-documento incompleto"):
            with patch.object(self.cliente,"_enviar",return_value=raw):
                with self.assertRaises(ErroSeguro): self.cliente.baixar_pdf("123456")

    def test_pdf_preserva_bytes_do_documento(self):
        pdf=b"%PDF-1.7\nfixture sem validade governamental\n%%EOF"
        with patch.object(self.cliente,"_enviar",return_value=pdf): self.assertEqual(self.cliente.baixar_pdf("123456"),pdf)

    def test_recebimento_exige_correlacao_e_todas_validacoes(self):
        item={"resCodigoIbama":"000001","marQuantidade":2.125,"marQuantidadeRecebida":2.100,"traCodigo":9002,"uniCodigo":9001,"marJustificativa":"Fixture"}
        payload=[{"manNumero":"123456","dataRecebimento":1234,"nomeResponsavelRecebimento":"Pessoa fictícia","listaManifestoResiduo":[item]}]
        row={**payload[0],"restResponseValido":True,"erroNacional":False,"listaManifestoResiduo":[{**item,"restResponseValido":True,"uniCodigo":None}]}
        data={"erro":False,"objetoResposta":[row]}
        with patch.object(self.cliente,"_enviar",return_value=json.dumps(data).encode()):
            self.assertEqual(self.cliente.receber("123456",payload),"recebido")
        for campo,valor in [("manNumero","987654"),("restResponseValido",False),("erroNacional",True)]:
            alterado={"erro":False,"objetoResposta":[{**row,campo:valor}]}
            with patch.object(self.cliente,"_enviar",return_value=json.dumps(alterado).encode()):
                self.assertEqual(self.cliente.receber("123456",payload),"indeterminado")

    def test_timeout_nao_vira_baixa_confirmada(self):
        with patch.object(self.cliente,"_enviar",side_effect=TimeoutError):
            self.assertEqual(self.cliente.receber("123456",[{}]),"indeterminado")
