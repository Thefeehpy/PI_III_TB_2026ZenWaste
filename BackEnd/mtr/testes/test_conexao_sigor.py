import json
from unittest.mock import patch

from cryptography.fernet import Fernet
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from autenticacao.servicos import gerar_token
from empresas.models import Empresa
from mtr.models import ConexaoSIGOR, OperadorMTR, VinculoAmbientalSIGOR
from mtr.servicos_mvp import sessao_operador
from mtr.sigor.leitura import Operacao, RespostaPrivada


class TransporteFalso:
    rede_real = False
    chamadas = []

    def enviar(self, pedido):
        self.chamadas.append(pedido.operacao)
        return RespostaPrivada(200, "application/json", b'{"erro":false,"objetoResposta":"TOKEN-FICTICIO"}')


@override_settings(MTR_SIGOR_CONEXAO_HML_HABILITADA=True, MTR_SIGOR_CONEXAO_TRANSPORTE=TransporteFalso,
                   PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class ConexaoSIGORTeste(TestCase):
    def setUp(self):
        from django.core.cache import cache
        cache.clear()
        self.chave = Fernet.generate_key()
        self.config = override_settings(MTR_SIGOR_CONEXAO_CHAVE=self.chave.decode())
        self.config.enable()
        self.addCleanup(self.config.disable)
        TransporteFalso.chamadas = []
        self.empresa = Empresa.objects.create(razao_social="Empresa ficticia conexao", cnpj="00000000000001",
            email="conexao@example.test", telefone_whatsapp="11000000001", senha="")
        self.outra = Empresa.objects.create(razao_social="Outra ficticia conexao", cnpj="00000000000002",
            email="outra-conexao@example.test", telefone_whatsapp="11000000002", senha="")
        pessoa = get_user_model().objects.create_user("conexao-teste", password="SENHA-LOCAL-FICTICIA", first_name="Responsavel")
        self.op = OperadorMTR.objects.create(empresa=self.empresa, usuario=pessoa)
        self.actor = sessao_operador(self.empresa, "conexao-teste", "SENHA-LOCAL-FICTICIA")["token_operador"]
        self.api = APIClient()
        self.api.credentials(HTTP_AUTHORIZATION="Bearer " + gerar_token(self.empresa))
        self.dados = {"cpf": "12345678901", "senha": " SENHA-SIGOR-FICTICIA ", "unidade": 12345}

    def post(self, dados=None, actor=True):
        return self.api.post("/api/mtr/sigor/conexao/", dados or self.dados, format="json", secure=True,
            **({"HTTP_X_MTR_ACTOR_TOKEN": self.actor} if actor else {}))

    def test_autentica_uma_vez_cifra_e_nao_concede_poderes(self):
        r = self.post()
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(TransporteFalso.chamadas, [Operacao.AUTENTICAR])
        c = ConexaoSIGOR.objects.get()
        self.assertNotIn(self.dados["senha"], c.segredo_cifrado)
        self.assertNotIn(self.dados["cpf"], c.segredo_cifrado)
        carga = json.loads(Fernet(self.chave).decrypt(c.segredo_cifrado.encode()))
        self.assertEqual(carga["senha"], self.dados["senha"])
        self.assertEqual((carga["empresa"], carga["operador"], carga["unidade"]), (self.empresa.pk, self.op.pk, 12345))
        for segredo in [self.dados["cpf"], self.dados["senha"], "TOKEN-FICTICIO", c.segredo_cifrado]:
            self.assertNotIn(segredo, r.content.decode())
        self.op.refresh_from_db()
        self.assertFalse(self.op.pode_revisar)
        self.assertFalse(self.op.pode_autorizar)
        self.assertFalse(VinculoAmbientalSIGOR.objects.exists())
        self.assertFalse(r.data["autoriza_emissao"])
        self.assertEqual(r["Cache-Control"], "no-store")

    def test_exige_empresa_e_pessoa_individual(self):
        self.assertEqual(self.post(actor=False).status_code, 403)
        self.api.credentials()
        self.assertIn(self.post().status_code, [401, 403])
        self.assertEqual(TransporteFalso.chamadas, [])

    def test_isola_empresa_e_operador(self):
        self.post()
        self.api.credentials(HTTP_AUTHORIZATION="Bearer " + gerar_token(self.outra))
        r = self.api.get("/api/mtr/sigor/conexao/", HTTP_X_MTR_ACTOR_TOKEN=self.actor)
        self.assertEqual(r.status_code, 403)
        self.assertEqual(ConexaoSIGOR.objects.count(), 1)

    def test_get_sem_operador_nao_divulga_vinculos(self):
        self.post()
        self.assertEqual(self.api.get("/api/mtr/sigor/conexao/").data["conexoes"], [])

    def test_revogacao_apaga_credencial_e_e_idempotente(self):
        self.post()
        c = ConexaoSIGOR.objects.get()
        url = f"/api/mtr/sigor/conexao/{c.pk}/revogar/"
        for _ in range(2):
            self.assertEqual(self.api.post(url, {}, format="json", HTTP_X_MTR_ACTOR_TOKEN=self.actor).status_code, 200)
        c.refresh_from_db()
        self.assertEqual(c.segredo_cifrado, "")
        self.assertIsNotNone(c.revogada_em)
        self.assertEqual(self.api.get("/api/mtr/sigor/conexao/", HTTP_X_MTR_ACTOR_TOKEN=self.actor).data["conexoes"], [])

    @override_settings(MTR_SIGOR_CONEXAO_CHAVE="invalida")
    def test_sem_chave_valida_nao_acessa_sigOR(self):
        self.assertEqual(self.post().status_code, 503)
        self.assertEqual(TransporteFalso.chamadas, [])

    @override_settings(MTR_SIGOR_CONEXAO_HML_HABILITADA=False)
    def test_recurso_desabilitado_nao_autentica(self):
        self.assertEqual(self.post().status_code, 503)
        self.assertEqual(TransporteFalso.chamadas, [])

    def test_rejeicao_nao_armazena_credencial_nem_expoe_excecao(self):
        with patch.object(TransporteFalso, "enviar", side_effect=RuntimeError("senha-privada-nao-publicar")):
            r = self.post()
        self.assertEqual(r.status_code, 502)
        self.assertNotIn("senha-privada", r.content.decode())
        self.assertFalse(ConexaoSIGOR.objects.exists())

    def test_validacao_nao_ecoA_dados_sensiveis(self):
        r = self.post({**self.dados, "cpf": "cpf-invalido"})
        self.assertEqual(r.status_code, 400)
        self.assertNotIn("cpf-invalido", r.content.decode())
        self.assertFalse(ConexaoSIGOR.objects.exists())

    @override_settings(DEBUG=False)
    def test_exige_https_fora_do_desenvolvimento(self):
        r = self.api.post("/api/mtr/sigor/conexao/", self.dados, format="json", HTTP_X_MTR_ACTOR_TOKEN=self.actor)
        self.assertEqual(r.status_code, 400)
        self.assertEqual(TransporteFalso.chamadas, [])
