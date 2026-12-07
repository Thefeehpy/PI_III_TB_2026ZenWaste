"""Contrato público real, vínculos, rollback e concorrência em PostgreSQL isolado."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest.mock import patch
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import make_password
from django.apps import apps as aplicativos
from django.core import signing
from django.db import connections, connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TestCase, TransactionTestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from acesso.cadastro import CadastroPublico
from autenticacao.servicos import gerar_token
from empresas.models import Empresa, EmpresaPapel, VinculoUsuarioEmpresa
from empresas.servicos import atribuir_papeis_empresa
from fretes.test_portal_transportadora import CenarioPortal
from pedidos import test_fluxo_frete as fluxo
from mtr.models import OperadorMTR, VinculoAmbientalSIGOR, RascunhoMTR


def entrada(**alteracoes):
    return {"razaoSocial": "Transportadora FICTÍCIA AUTH", "cnpj": "11.444.777/0001-61",
            "segmento": "Outro", "email": "auth@example.test", "telefone": "(11) 98888-1234",
            "password": "ficticia-Auth-1234", "tipoCadastro": "transportadora", **alteracoes}


class CadastroIntegrado(TestCase):
    def cadastro(self, **dados):
        return APIClient().post("/api/auth/register/", entrada(**dados), format="json")

    def cliente(self, empresa):
        c = APIClient()
        c.credentials(HTTP_AUTHORIZATION="Bearer " + gerar_token(empresa))
        return c

    def test_cadastro_transportadora_persiste_usuario_vinculo_e_papel_sem_poderes(self):
        r = self.cadastro()
        self.assertEqual(r.status_code, 201, r.data)
        empresa = Empresa.objects.get()
        self.assertEqual(empresa.cnpj, "11444777000161")
        usuario = empresa.acesso_usuario.usuario
        self.assertTrue(usuario.check_password(entrada()["password"]))
        self.assertFalse(usuario.is_staff or usuario.is_superuser)
        self.assertEqual(usuario.user_permissions.count(), 0)
        self.assertEqual(set(empresa.papeis.values_list("codigo", flat=True)), {"transportadora"})
        self.assertFalse(OperadorMTR.objects.exists())
        self.assertFalse(VinculoAmbientalSIGOR.objects.exists())
        login = APIClient().post("/api/auth/login/", {"email": empresa.email, "password": entrada()["password"]}, format="json")
        self.assertEqual(login.status_code, 200, login.data)
        self.assertEqual(login.data["user"]["usuarioId"], str(usuario.pk))
        self.assertNotIn("password", r.data["user"])
        self.assertEqual(self.cliente(empresa).get("/api/auth/me/").status_code, 200)

    def test_omissao_do_tipo_preserva_cadastro_comercial(self):
        dados = entrada()
        del dados["tipoCadastro"]
        r = APIClient().post("/api/auth/register/", dados, format="json")
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(set(r.data["user"]["roles"]), {"compradora", "vendedora"})

    def test_validacoes_campos_nao_criam_registros(self):
        casos = [{"cnpj": "123"}, {"email": "nao-email"}, {"telefone": "123"}, {"password": "curta"},
                 {"confirmPassword": "diferente"}, {"tipoCadastro": "admin"}, {"razaoSocial": ""}]
        for caso in casos:
            with self.subTest(caso=tuple(caso)):
                self.assertEqual(self.cadastro(**caso).status_code, 400)
        self.assertFalse(Empresa.objects.exists())
        self.assertFalse(get_user_model().objects.exists())

    def test_injecao_de_identidade_papel_e_privilegios_rejeitada(self):
        for campo, valor in [("roles", ["vendedora"]), ("is_superuser", True), ("is_staff", True),
                             ("empresa_id", 42), ("usuario_acesso", 42), ("pode_autorizar", True), ("ativo", True)]:
            with self.subTest(campo=campo):
                self.assertEqual(self.cadastro(**{campo: valor}).status_code, 400)
        self.assertFalse(get_user_model().objects.exists())

    def test_duplicidade_cnpj_email_e_telefone(self):
        self.assertEqual(self.cadastro().status_code, 201)
        for dados in [{}, {"cnpj": "11222333000181", "email": "AUTH@example.test", "telefone": "11999999998"},
                      {"cnpj": "11222333000181", "email": "outro@example.test"}]:
            self.assertEqual(self.cadastro(**dados).status_code, 400)
        self.assertEqual(Empresa.objects.count(), 1)
        self.assertEqual(get_user_model().objects.count(), 1)

    def test_falha_posterior_a_empresa_desfaz_usuario_empresa_papeis(self):
        with patch("empresas.servicos.atribuir_papeis_empresa", side_effect=RuntimeError("falha fictícia")):
            with self.assertRaises(RuntimeError):
                self.cadastro()
        self.assertEqual(Empresa.objects.count(), 0)
        self.assertEqual(get_user_model().objects.count(), 0)
        self.assertEqual(EmpresaPapel.objects.count(), 0)

    def test_vinculo_revogado_usuario_inativo_e_empresa_inativa_invalidam_token(self):
        for alvo in ("vinculo", "usuario", "empresa", "vinculo_removido"):
            with self.subTest(alvo=alvo):
                self.assertEqual(self.cadastro().status_code, 201)
                empresa = Empresa.objects.get()
                c = self.cliente(empresa)
                if alvo == "vinculo_removido":
                    empresa.acesso_usuario.delete()
                elif alvo == "vinculo":
                    empresa.acesso_usuario.ativo = False
                    empresa.acesso_usuario.save(update_fields=["ativo"])
                elif alvo == "usuario":
                    empresa.acesso_usuario.usuario.is_active = False
                    empresa.acesso_usuario.usuario.save(update_fields=["is_active"])
                else:
                    empresa.ativo = False
                    empresa.save(update_fields=["ativo"])
                self.assertEqual(c.get("/api/auth/me/").status_code, 401)
                login = APIClient().post("/api/auth/login/", {"email": empresa.email, "password": entrada()["password"]}, format="json")
                self.assertEqual(login.status_code, 401)
                VinculoUsuarioEmpresa.objects.all().delete()
                EmpresaPapel.objects.all().delete()
                Empresa.objects.all().delete()
                get_user_model().objects.all().delete()

    def test_multiplos_papeis_preservados_e_remocao_de_papel_refletida_na_api(self):
        self.cadastro()
        empresa = Empresa.objects.get()
        atribuir_papeis_empresa(empresa, ["compradora", "vendedora"])
        c = self.cliente(empresa)
        self.assertEqual(len(c.get("/api/auth/me/").data["user"]["roles"]), 3)
        empresa.vinculos_papeis.filter(papel__codigo="transportadora").delete()
        self.assertEqual(c.get("/api/fretes/portal-transportadora/").status_code, 403)

    def test_atualizacao_senha_mantem_conta_nativa_sincronizada(self):
        self.cadastro()
        empresa = Empresa.objects.get()
        r = self.cliente(empresa).patch("/api/auth/me/", {"password": "outra-ficticia-2026"}, format="json")
        self.assertEqual(r.status_code, 200, r.data)
        for senha, status in [(entrada()["password"], 401), ("outra-ficticia-2026", 200)]:
            r = APIClient().post("/api/auth/login/", {"email": empresa.email, "password": senha}, format="json")
            self.assertEqual(r.status_code, status)

    def test_api_nao_confia_em_rotas_e_menus_do_frontend(self):
        self.cadastro()
        c = self.cliente(Empresa.objects.get())
        self.assertEqual(c.get("/api/inventory/items/").status_code, 403)
        self.assertEqual(c.post("/api/marketplace/ads/", {}, format="json").status_code, 403)
        self.assertEqual(c.post("/api/orders/", {}, format="json").status_code, 403)
        self.assertEqual(c.get("/api/fretes/portal-transportadora/").status_code, 200)

    def test_novo_token_nao_permite_trocar_empresa_e_patch_nao_concede_papel(self):
        from django.core import signing
        from autenticacao.servicos import SAL_ASSINATURA_TOKEN
        self.cadastro()
        empresa = Empresa.objects.get()
        c = self.cliente(empresa)
        r = c.patch("/api/auth/me/", {"roles": ["vendedora"], "empresa_id": 999}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data["user"]["roles"], ["transportadora"])
        token = signing.dumps({"empresa_id": empresa.pk, "usuario_id": empresa.acesso_usuario.usuario_id + 1}, salt=SAL_ASSINATURA_TOKEN)
        c.credentials(HTTP_AUTHORIZATION="Bearer " + token)
        self.assertEqual(c.get("/api/auth/me/").status_code, 401)


class CadastroConcorrente(TransactionTestCase):
    def test_migration_sobre_base_legada_preserva_sessao_multiplos_papeis_e_mtr(self):
        executor = MigrationExecutor(connection)
        folhas = executor.loader.graph.leaf_nodes()
        anterior = [("empresas", "0004_padronizar_colunas_preservando_pks")]
        try:
            executor.migrate(anterior)
            antigos = executor.loader.project_state(anterior).apps
            EmpresaAntiga = antigos.get_model("empresas", "Empresa")
            PapelAntigo = antigos.get_model("empresas", "PapelEmpresa")
            VinculoPapelAntigo = antigos.get_model("empresas", "EmpresaPapel")
            senha_empresa = "empresa-legada-ficticia-2026"
            hash_anterior = make_password(senha_empresa)
            empresa = EmpresaAntiga.objects.create(cnpj="11222333000181", razao_social="Legada FICTÍCIA",
                email="legada-integracao@example.test", telefone_whatsapp="11999999999", senha=hash_anterior)
            for codigo in ("vendedora", "compradora", "transportadora"):
                papel, _ = PapelAntigo.objects.get_or_create(codigo=codigo, defaults={"descricao": codigo})
                VinculoPapelAntigo.objects.create(empresa=empresa, papel=papel)
            pessoa = get_user_model().objects.create_user(username="pessoa-legada-ficticia",
                password="individual-ficticia-2026", first_name="Pessoa Fictícia")
            operador = OperadorMTR.objects.create(empresa_id=empresa.pk, usuario=pessoa,
                pode_revisar=True, pode_autorizar=False, verificado_homologacao=False)
            try:
                Conexao = aplicativos.get_model("mtr", "ConexaoSIGOR")
            except LookupError:
                Conexao = None
            conexao = Conexao.objects.create(empresa_id=empresa.pk, operador=operador, unidade=99001,
                segredo_cifrado="CIFRA-FICTICIA-NAO-CREDENCIAL", verificada_em=timezone.now()) if Conexao else None
            token_legado = signing.dumps({"empresa_id": empresa.pk}, salt="zenwaste.empresa.auth")
            MigrationExecutor(connection).migrate([("empresas", "0005_vinculo_usuario_empresa")])
            atual = Empresa.objects.get(pk=empresa.pk)
            self.assertEqual(atual.senha, hash_anterior)
            self.assertEqual(atual.cnpj, empresa.cnpj)
            self.assertEqual(set(atual.papeis.values_list("codigo", flat=True)), {"vendedora", "compradora", "transportadora"})
            self.assertFalse(VinculoUsuarioEmpresa.objects.exists())
            pessoa.refresh_from_db()
            operador.refresh_from_db()
            self.assertTrue(pessoa.check_password("individual-ficticia-2026"))
            self.assertEqual((operador.pode_revisar, operador.pode_autorizar, operador.verificado_homologacao), (True, False, False))
            cliente = APIClient()
            cliente.credentials(HTTP_AUTHORIZATION="Bearer " + token_legado)
            self.assertEqual(cliente.get("/api/auth/me/").status_code, 200)
            self.assertEqual(APIClient().post("/api/auth/login/", {"email": atual.email, "password": senha_empresa}, format="json").status_code, 200)
            if conexao:
                conexao.refresh_from_db()
                self.assertEqual(conexao.segredo_cifrado, "CIFRA-FICTICIA-NAO-CREDENCIAL")
                self.assertIsNone(conexao.revogada_em)
            MigrationExecutor(connection).migrate(anterior)
            self.assertEqual(EmpresaAntiga.objects.get(pk=empresa.pk).senha, hash_anterior)
            self.assertTrue(OperadorMTR.objects.filter(pk=operador.pk).exists())
            if conexao:
                self.assertTrue(Conexao.objects.filter(pk=conexao.pk).exists())
        finally:
            MigrationExecutor(connection).migrate(folhas)

    def test_cadastro_concorrente_nao_deixa_usuario_orfao(self):
        barreira = Barrier(2)
        def registrar():
            try:
                serializer = CadastroPublico(data=entrada())
                serializer.is_valid(raise_exception=True)
                barreira.wait(timeout=10)
                try:
                    serializer.save()
                    return 201
                except Exception as error:
                    from rest_framework.exceptions import ValidationError
                    if not isinstance(error, ValidationError):
                        raise
                    return 400
            finally:
                connections.close_all()
        with ThreadPoolExecutor(max_workers=2) as executor:
            resultados = list(executor.map(lambda _: registrar(), range(2)))
        self.assertEqual(sorted(resultados), [201, 400])
        self.assertEqual(Empresa.objects.count(), 1)
        self.assertEqual(get_user_model().objects.count(), 1)
        self.assertEqual(EmpresaPapel.objects.count(), 1)

    def test_migration_aditiva_reversivel_preserva_empresa_usuario_e_papeis_legados(self):
        executor = MigrationExecutor(connection)
        folhas = executor.loader.graph.leaf_nodes()
        anterior = [("empresas", "0004_padronizar_colunas_preservando_pks")]
        atual = [("empresas", "0005_vinculo_usuario_empresa")]
        try:
            executor.migrate(anterior)
            apps = executor.loader.project_state(anterior).apps
            EmpresaAntiga = apps.get_model("empresas", "Empresa")
            empresa = EmpresaAntiga.objects.create(cnpj="11222333000181", razao_social="Legada FICTÍCIA", email="legada@example.test", telefone_whatsapp="11999999999", senha="hash-legado-ficticio")
            usuario = get_user_model().objects.create_user(username="legado-ficticio")
            executor = MigrationExecutor(connection)
            executor.migrate(atual)
            self.assertEqual(Empresa.objects.get(pk=empresa.pk).email, empresa.email)
            self.assertTrue(get_user_model().objects.filter(pk=usuario.pk).exists())
            self.assertFalse(VinculoUsuarioEmpresa.objects.exists())
            self.assertFalse(EmpresaPapel.objects.filter(empresa_id=empresa.pk).exists())
            executor = MigrationExecutor(connection)
            executor.migrate(anterior)
            self.assertTrue(EmpresaAntiga.objects.filter(pk=empresa.pk).exists())
        finally:
            MigrationExecutor(connection).migrate(folhas)


class TransportadoraAutonoma(CenarioPortal, TestCase):
    def test_nova_transportadora_descobre_convite_e_envia_cotacao_sem_admin(self):
        r = APIClient().post("/api/auth/register/", entrada(), format="json")
        self.assertEqual(r.status_code, 201, r.data)
        transportadora = Empresa.objects.get(pk=r.data["user"]["id"])
        f = self.oportunidade(transportadora)
        login = APIClient().post("/api/auth/login/", {"email": transportadora.email, "password": entrada()["password"]}, format="json")
        cliente = APIClient()
        cliente.credentials(HTTP_AUTHORIZATION="Bearer " + login.data["token"])
        self.assertEqual(cliente.get("/api/fretes/portal-transportadora/").data["paginacao"]["total"], 1)
        r = cliente.post(f"/api/fretes/{f.pk}/enviar-cotacao/", {"valor": "125.50", "prazo_dias": 2}, format="json", HTTP_IDEMPOTENCY_KEY=str(uuid4()))
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(f.cotacoes.get().transportadora_id, transportadora.pk)
        self.assertEqual(cliente.get(f"/api/fretes/{self.contratado().pk}/").status_code, 404)


@override_settings(DEBUG=True, INTEGRACAO_PAGAMENTO="sandbox")
class CompraComTransportadoraAutonoma(fluxo.TestesCompraComFrete):
    # Reutiliza também todas as regressões do ciclo pago/frete/MTR com a conta nova.
    def setUp(self):
        super().setUp()
        r = APIClient().post("/api/auth/register/", entrada(), format="json")
        self.assertEqual(r.status_code, 201, r.data)
        self.transportadora = Empresa.objects.get(pk=r.data["user"]["id"])

    def test_compra_cotacao_pagamento_mtr_sem_poder_ambiental_automatico(self):
        pedido, frete, cotacao = self.selecionado()
        r = self.pagar(pedido)
        self.assertEqual(r.status_code, 200, r.data)
        frete.refresh_from_db()
        self.assertEqual(frete.transportadora_id, self.transportadora.pk)
        self.assertTrue(RascunhoMTR.objects.filter(frete=frete, ambiente="HOMOLOGACAO").exists())
        self.assertFalse(OperadorMTR.objects.filter(empresa=self.transportadora).exists())
        self.assertFalse(VinculoAmbientalSIGOR.objects.filter(empresa=self.transportadora).exists())
