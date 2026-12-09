"""Cadastro público empresarial e de transportadoras, sem aprovação administrativa."""
from django.test import TestCase
from rest_framework.test import APIClient

from empresas.models import Empresa


class CadastroPublicoTransportadoraTeste(TestCase):
    def setUp(self):
        self.api = APIClient()
        self.dados = {"razaoSocial": "Transportadora Ficticia", "cnpj": "11222333000181",
            "segmento": "Transporte", "email": "carrier@example.test", "telefone": "11999999999",
            "password": "senha-ficticia-cadastro"}

    def cadastrar(self, **extras):
        return self.api.post("/api/auth/register/", {**self.dados, **extras}, format="json")

    def test_transportadora_publica_ativa_sem_aprovacao_e_login_imediato(self):
        r = self.cadastrar(perfil="transportadora")
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data["user"]["roles"], ["transportadora"])
        self.assertTrue(r.data["user"]["ativo"])
        empresa = Empresa.objects.get()
        self.assertTrue(empresa.acesso_usuario.usuario.check_password(self.dados["password"]))
        self.assertEqual(empresa.senha, "!")
        self.assertNotEqual(empresa.senha, self.dados["password"])
        self.assertNotIn(self.dados["password"], r.content.decode())
        login = self.api.post("/api/auth/login/", {"email": self.dados["email"], "password": self.dados["password"]}, format="json")
        self.assertEqual(login.status_code, 200, login.data)
        self.assertEqual(login.data["user"]["roles"], ["transportadora"])
        self.assertTrue(login.data["token"])

    def test_cadastro_legado_sem_perfil_preserva_papeis_comerciais(self):
        r = self.cadastrar()
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(set(r.data["user"]["roles"]), {"compradora", "vendedora"})

    def test_perfil_desconhecido_nao_cria_empresa(self):
        for perfil in ["admin", "superuser", "", None]:
            r = self.cadastrar(perfil=perfil)
            self.assertEqual(r.status_code, 400, r.data)
        self.assertFalse(Empresa.objects.exists())

    def test_papeis_arbitrarios_do_navegador_nao_sao_atribuidos(self):
        r = self.cadastrar(perfil="transportadora", roles=["admin", "vendedora"], is_staff=True)
        self.assertEqual(r.status_code, 400, r.data)
        self.assertFalse(Empresa.objects.exists())

    def test_email_duplicado_nao_cria_empresa_ou_papel_parcial(self):
        self.cadastrar()
        r = self.cadastrar(perfil="transportadora", cnpj="04252011000110")
        self.assertEqual(r.status_code, 400, r.data)
        self.assertEqual(Empresa.objects.count(), 1)
        self.assertFalse(Empresa.objects.filter(papeis__codigo="transportadora").exists())

    def test_tipo_cadastro_e_unico_nome_canonico_e_nao_aceita_ambiguidade(self):
        for tipo in ("empresa", "transportadora"):
            r = self.cadastrar(perfil="transportadora", tipoCadastro=tipo)
            self.assertEqual(r.status_code, 400, r.data)
            self.assertIn("tipoCadastro", r.data)
        self.assertFalse(Empresa.objects.exists())

    def test_tipo_canonico_e_nome_anterior_utilizam_mesmo_vinculo_e_regras(self):
        from empresas.models import VinculoUsuarioEmpresa
        r = self.cadastrar(tipoCadastro="transportadora")
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data["user"]["roles"], ["transportadora"])
        self.assertEqual(VinculoUsuarioEmpresa.objects.count(), 1)
