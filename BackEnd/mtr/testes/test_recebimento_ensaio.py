from datetime import timedelta
import json
from unittest.mock import patch

from django.db import connection
from django.test import override_settings
from django.utils import timezone

from mtr.models import DocumentoHomologacaoMTR
from mtr.servicos_mvp import ErroMTR
from mtr.sigor import leituras_independentes as leituras, recebimento_ensaio as recebimento
from mtr.sigor.privacidade import CredenciaisSIGOR
from mtr.testes import test_leituras_independentes as fixture


@override_settings(DEBUG=True, MTR_SIGOR_DOCUMENTOS_REDE_AUTORIZADA=True,
                   PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class TesteRecebimentoEnsaio(fixture.TesteLeiturasIndependentes):
    def setUp(self):
        super().setUp()
        self.dados = {
            "confirmar": True, "perfilDestinador": True, "nomeResponsavelRecebimento": "Pessoa de teste",
            "dataRecebimento": (timezone.now() + timedelta(seconds=1)).isoformat(),
            "nomeMotorista": "Motorista fictício", "placaVeiculo": "AAA1B23", "justificativa": "",
        }
        da_emissao = leituras.validar_wire(self.d.payload_wire)[0]["listaManifestoResiduos"][0]
        self.dados.update(unidade=da_emissao["uniCodigo"],
            quantidadeManifesto=str(da_emissao["marQuantidade"]), quantidadeRecebida=str(da_emissao["marQuantidade"]))
        self.enterContext(patch.object(leituras, "projecao", return_value={"disponivel": True, "consulta": "CONFERIDA"}))
        self.enterContext(patch.object(recebimento, "provedor_ambiente", return_value=CredenciaisSIGOR(
            "12345678901", "FICTICIA", str(self.metadata["unidade"]))))
        self.enterContext(patch.object(recebimento.timezone, "now", return_value=timezone.now() + timedelta(seconds=2)))
        self.resumo, _, _ = recebimento.preparar(self.d, self.op, self.dados)

    # A fixture original continua sendo exercitada em seu próprio módulo.
    test_pdf_validado_privado_e_reutilizado = None
    test_erro_textual_rodape_invalido_e_escopo_errado_nao_publicam_pdf = None
    test_api20_numero_divergente_e_correspondencia_com_reuso = None
    test_api20_normaliza_apenas_conversao_exata_de_massa_no_ensaio = None
    test_rede_nao_habilitada_sem_frase_e_sem_operacao_correspondente = None

    def receber(self):
        with patch.dict("os.environ", {"MTR_SIGOR_RECEBIMENTO_ENSAIO_CONFIRMADO": self.resumo}):
            return recebimento.executar(self.d, self.op, self.dados, self.resumo)

    def test_sucesso_e_retorno_idempotente_com_cliente_existente(self):
        def enviar(_, acao, numero, payload):
            self.assertFalse(connection.in_atomic_block)
            self.assertEqual((acao, numero), ("receber", self.vinculo["numero_nacional"]))
            self.assertTrue(DocumentoHomologacaoMTR.objects.get(rascunho=self.d.rascunho).recebimento_chave)
            manifesto = {**payload[0], "restResponseValido": True, "erroNacional": False}
            manifesto["listaManifestoResiduo"] = [{**payload[0]["listaManifestoResiduo"][0], "restResponseValido": True}]
            return json.dumps({"erro": False, "objetoResposta": [manifesto]}).encode()

        with patch.object(recebimento.ClienteDocumentosHomologacao, "_enviar", autospec=True, side_effect=enviar) as fake:
            self.assertEqual(self.receber(), "recebido")
            self.assertEqual(self.receber(), "recebido")
            fake.assert_called_once()
        self.assertEqual(self.d.eventos.filter(acao=recebimento.CLAIM).count(), 1)
        self.assertEqual(self.d.eventos.filter(acao=recebimento.RESULTADO).count(), 1)
        historico = recebimento.despacho.despacho_dto(self.d)["historico"]
        detalhes = {e["acao"]: e["detalhes"] for e in historico}
        self.assertEqual(detalhes[recebimento.CLAIM], {})
        self.assertEqual(detalhes[recebimento.RESULTADO], {"estado": "recebido"})
        self.d.refresh_from_db()
        self.assertEqual((self.d.estado, self.d.tentativas, leituras.identidade(self.d)), ("CONFIRMADA", 1, self.vinculo))

    def test_falha_apos_claim_permanece_indeterminada_e_nao_reenvia(self):
        with patch.object(recebimento.ClienteDocumentosHomologacao, "receber", side_effect=OSError) as fake:
            self.assertEqual(self.receber(), "indeterminado")
            self.assertEqual(self.receber(), "indeterminado")
            fake.assert_called_once()
        self.assertEqual(self.d.eventos.filter(acao=recebimento.CLAIM).count(), 1)

    def test_escopo_dados_e_autorizacao_divergentes_nao_consumem_tentativa(self):
        for mudanca in ({"perfilDestinador": False}, {"quantidadeManifesto": "999"},
                        {"quantidadeRecebida": "999"}, {"dataRecebimento": "2020-01-01T13:30:00-03:00"},
                        {"dataRecebimento": "2020-01-01T13:30:00"}):
            with self.subTest(mudanca=mudanca), self.assertRaises(ErroMTR):
                recebimento.preparar(self.d, self.op, {**self.dados, **mudanca})
        with patch.object(recebimento.ClienteDocumentosHomologacao, "receber") as fake:
            with self.assertRaises(ErroMTR):
                recebimento.executar(self.d, self.op, self.dados, self.resumo)
            with patch.dict("os.environ", {"MTR_SIGOR_RECEBIMENTO_ENSAIO_CONFIRMADO": self.resumo}):
                with self.assertRaises(ErroMTR):
                    recebimento.executar(self.d, self.op, {**self.dados, "placaVeiculo": "BBB2C34"}, self.resumo)
            fake.assert_not_called()
        self.assertFalse(DocumentoHomologacaoMTR.objects.filter(rascunho=self.d.rascunho).exists())
