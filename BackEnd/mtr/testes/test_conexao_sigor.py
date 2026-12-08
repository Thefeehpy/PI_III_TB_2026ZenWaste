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
from mtr.sigor.privacidade import ErroSeguro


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

    def post(self, dados=None):
        return self.api.post("/api/mtr/sigor/conexao/", dados or self.dados, format="json", secure=True,
        )

    def test_autentica_uma_vez_cifra_e_nao_concede_poderes(self):
        r = self.post()
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(TransporteFalso.chamadas, [Operacao.AUTENTICAR])
        c = ConexaoSIGOR.objects.get()
        self.assertNotIn(self.dados["senha"], c.segredo_cifrado)
        self.assertNotIn(self.dados["cpf"], c.segredo_cifrado)
        carga = json.loads(Fernet(self.chave).decrypt(c.segredo_cifrado.encode()))
        self.assertEqual(carga["senha"], self.dados["senha"])
        self.assertEqual((carga["empresa"], carga["operador"], carga["unidade"]), (self.empresa.pk, None, 12345))
        self.assertIsNone(c.operador_id)
        for segredo in [self.dados["cpf"], self.dados["senha"], "TOKEN-FICTICIO", c.segredo_cifrado]:
            self.assertNotIn(segredo, r.content.decode())
        self.op.refresh_from_db()
        self.assertFalse(self.op.pode_revisar)
        self.assertFalse(self.op.pode_autorizar)
        self.assertFalse(VinculoAmbientalSIGOR.objects.exists())
        self.assertFalse(r.data["autoriza_emissao"])
        self.assertEqual(r["Cache-Control"], "no-store")

    def test_exige_sessao_empresarial_em_todas_as_acoes(self):
        self.post()
        c = ConexaoSIGOR.objects.get()
        TransporteFalso.chamadas = []
        self.api.credentials()
        self.assertIn(self.post().status_code, [401, 403])
        self.assertIn(self.api.get('/api/mtr/sigor/conexao/').status_code, [401, 403])
        self.assertIn(self.api.post(f'/api/mtr/sigor/conexao/{c.pk}/revogar/', {}, format='json').status_code, [401, 403])
        self.assertEqual(TransporteFalso.chamadas, [])

    def test_cnpj_chega_ao_transporte_sem_truncar_e_fica_cifrado(self):
        dados = {"cnpj": "00000000000001", "senha": self.dados["senha"], "unidade": 12345}
        enviados = []
        enviar_original = TransporteFalso.enviar

        def enviar(transporte, pedido):
            enviados.append(json.loads(pedido._para_http()[3]))
            return enviar_original(transporte, pedido)

        with patch.object(TransporteFalso, "enviar", enviar):
            r = self.post(dados)
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(enviados, [{"cpfCnpj": dados["cnpj"], "senha": dados["senha"], "unidade": "12345"}])
        c = ConexaoSIGOR.objects.get()
        carga = json.loads(Fernet(self.chave).decrypt(c.segredo_cifrado.encode()))
        self.assertEqual(carga["cpfCnpj"], dados["cnpj"])
        self.assertNotIn(dados["cnpj"], r.content.decode())
        self.assertNotIn(dados["cnpj"], c.segredo_cifrado)

    def test_documento_ausente_incompleto_ou_ambiguo_nao_acessa_rede(self):
        for documento in [{}, {"cnpj": "1234567890123"}, {"cnpj": "123456789012345"},
                          {"cnpj": "00000000000001", "cpf": "12345678901"}]:
            with self.subTest(documento=documento):
                r = self.post({"senha": self.dados["senha"], "unidade": 12345, **documento})
                self.assertEqual(r.status_code, 400)
        self.assertEqual(TransporteFalso.chamadas, [])
        self.assertFalse(ConexaoSIGOR.objects.exists())

    def test_isola_empresas_inclusive_com_token_de_operador_alheio(self):
        self.post()
        c = ConexaoSIGOR.objects.get()
        self.api.credentials(HTTP_AUTHORIZATION="Bearer " + gerar_token(self.outra))
        r = self.api.get("/api/mtr/sigor/conexao/", HTTP_X_MTR_ACTOR_TOKEN=self.actor)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data['conexoes'], [])
        self.assertEqual(self.api.post(f'/api/mtr/sigor/conexao/{c.pk}/revogar/', {}, format='json').status_code, 404)
        c.refresh_from_db()
        self.assertIsNone(c.revogada_em)
        self.assertTrue(c.segredo_cifrado)
        self.assertEqual(ConexaoSIGOR.objects.count(), 1)

    def test_conecta_e_lista_sem_usuario_ou_operador_pessoal(self):
        self.api.credentials(HTTP_AUTHORIZATION="Bearer " + gerar_token(self.outra))
        self.post()
        self.assertEqual(len(self.api.get("/api/mtr/sigor/conexao/").data["conexoes"]), 1)
        self.assertFalse(OperadorMTR.objects.filter(empresa=self.outra).exists())

    def test_reconectar_atualiza_mesma_unidade_sem_duplicar(self):
        self.post()
        c = ConexaoSIGOR.objects.get()
        self.post()
        self.assertEqual(ConexaoSIGOR.objects.get().pk, c.pk)

    def test_conexoes_individuais_anteriores_sao_preservadas(self):
        from django.utils import timezone
        c = ConexaoSIGOR.objects.create(empresa=self.empresa, operador=self.op, unidade=12345,
            segredo_cifrado='CIFRA-LEGADA-FICTICIA', verificada_em=timezone.now())
        self.assertEqual(self.api.get('/api/mtr/sigor/conexao/').data['conexoes'], [])
        self.assertEqual(self.api.post(f'/api/mtr/sigor/conexao/{c.pk}/revogar/', {}, format='json').status_code, 404)
        self.post()
        c.refresh_from_db()
        self.assertEqual(c.segredo_cifrado, 'CIFRA-LEGADA-FICTICIA')
        self.assertEqual(ConexaoSIGOR.objects.count(), 2)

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
        self.assertEqual(r.status_code, 503)
        self.assertEqual(r.data['codigo'], 'SIGOR_FALHA_DE_TRANSPORTE')
        self.assertNotIn("senha-privada", r.content.decode())
        self.assertFalse(ConexaoSIGOR.objects.exists())

    def test_distingue_rejeicao_rede_tls_e_resposta_sem_expor_segredos(self):
        casos = [('AUTENTICACAO_REJEITADA', 502, 'CPF do usuário SIGOR'),
                 ('ACESSO_REJEITADO', 502, 'recusou o acesso'),
                 ('FALHA_DE_TRANSPORTE', 503, 'Falha de rede'),
                 ('TLS_NAO_VALIDADO', 502, 'conexão segura'),
                 ('RESPOSTA_INCOMPATIVEL', 502, 'resposta incompatível')]
        for categoria, status, mensagem in casos:
            erro = ErroSeguro(categoria, status_http=401, codigo_api='007')
            with self.subTest(categoria=categoria), patch.object(TransporteFalso, 'enviar', side_effect=erro), self.assertLogs('mtr.sigor.conexao', level='WARNING') as logs:
                r = self.post()
            self.assertEqual(r.status_code, status)
            self.assertEqual(r.data['codigo'], 'SIGOR_' + categoria)
            self.assertIn(mensagem, r.data['message'])
            self.assertEqual(r.data['diagnostico']['categoria'], categoria)
            for segredo in [self.dados['cpf'], self.dados['senha'], 'TOKEN-FICTICIO']:
                self.assertNotIn(segredo, r.content.decode())
                self.assertNotIn(segredo, ''.join(logs.output))
        self.assertFalse(ConexaoSIGOR.objects.exists())

    def test_rejeicao_real_do_envelope_nao_ecoA_mensagem_do_sigOR(self):
        corpo = json.dumps({'erro': True, 'mensagem': 'senha-privada-12345678901', 'objetoResposta': None}).encode()
        with patch.object(TransporteFalso, 'enviar', return_value=RespostaPrivada(200, 'application/json', corpo)):
            r = self.post()
        self.assertEqual(r.data['codigo'], 'SIGOR_AUTENTICACAO_REJEITADA')
        self.assertNotIn('senha-privada', r.content.decode())
        self.assertNotIn('12345678901', r.content.decode())
        self.assertNotIn('codigo_api', r.data['diagnostico'])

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
