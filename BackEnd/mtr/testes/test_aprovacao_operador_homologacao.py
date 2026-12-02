
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from hashlib import sha256
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
from unittest.mock import patch
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import DatabaseError, connection, connections, transaction
from django.test import TransactionTestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from autenticacao.servicos import gerar_token
from empresas.models import Empresa
from mtr import aprovacao_homologacao as piloto
from mtr.models import (
    AprovacaoOperadorHomologacao, ConcessaoEmissaoSIGOR, DespachoSIGOR, OperadorMTR,
    RascunhoMTR, RevogacaoOperadorHomologacao, SolicitacaoEmissaoSIGOR,
)
from mtr.operacional import CONFIRMACOES
from mtr.servicos_mvp import ErroMTR, sessao_operador
from mtr.sigor.ativacao_api10 import permite
from mtr.sigor.preparacao import FORMATO

SENHA_FICTICIA = "Senha-de-fixture-01E"
REPRESENTACAO = b"Representacao ficticia no banco descartavel"
AMBIENTAL = b"Classificacao ficticia no banco descartavel"
COMANDO = "mtr_aprovar_operador_homologacao"
MODULO_COMANDO = f"mtr.management.commands.{COMANDO}"


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class AprovacaoOperadorTeste(TransactionTestCase):
    def setUp(self):
        self.assertEqual(connection.vendor, "postgresql")
        with connection.cursor() as cursor:
            cursor.execute("SELECT current_database(), inet_server_port(), (pg_control_system()).system_identifier::text")
            banco, porta, cluster = cursor.fetchone()
        self.assertTrue(banco.startswith("test_zenwaste_"))
        self.ambiente = {
            "perfil": "MTR_ISOLADO", "database": banco, "host": "127.0.0.1", "port": porta, "system_id": cluster,
        }
        self.empresa = Empresa.objects.create(
            razao_social="Empresa fictícia 01E", cnpj="11222333000181",
            email="mtr01e@example.test", telefone_whatsapp="11000000101", senha="",
        )
        users = get_user_model().objects
        self.pessoa = users.create_user("operador-01e", password=SENHA_FICTICIA, first_name="Operador fictício")
        self.aprovador = users.create_user("admin-01e", password=SENHA_FICTICIA)
        self.permissao = Permission.objects.get(content_type__app_label="mtr", codename=piloto.PERMISSAO)
        self.aprovador.user_permissions.add(self.permissao)
        self.op = OperadorMTR.objects.create(empresa=self.empresa, usuario=self.pessoa)
        self.metadata = {
            "formato": FORMATO, "empresa_email": self.empresa.email, "cnpj_informado": self.empresa.cnpj,
            "unidade": 98105, "responsavel_usuario": self.pessoa.username,
            "responsavel_nome": self.pessoa.get_full_name(),
            "evidencia_representacao_sha256": sha256(REPRESENTACAO).hexdigest(),
            "evidencia_ambiental_sha256": sha256(AMBIENTAL).hexdigest(),
            "representacao_confirmada": True, "ambiental_confirmada": True,
            "credencial_ref": "FICTICIA", "executor_ref": "TESTE_01E",
        }
        settings = override_settings(MTR_ISOLADO_ESPERADO=self.ambiente, MTR_SIGOR_CADASTRO_METADATA=self.metadata)
        settings.enable()
        self.addCleanup(settings.disable)
        self.api = self.cliente(self.empresa, self.pessoa)
        self.rascunho = self.criar_rascunho()
        self.agora = timezone.now()

    def cliente(self, empresa, pessoa):
        api = APIClient()
        token = sessao_operador(empresa, pessoa.username, SENHA_FICTICIA)["token_operador"]
        api.credentials(HTTP_AUTHORIZATION="Bearer " + gerar_token(empresa), HTTP_X_MTR_ACTOR_TOKEN=token)
        return api

    def criar_rascunho(self):
        dados = {campo: valor for papel in piloto.PAPEIS for campo, valor in (
            (papel + "_cnpj", self.empresa.cnpj), (papel + "_unidade", str(self.metadata["unidade"]))
        )}
        dados.update(resCodigoIbama="010101", origem_codigo="referencia_operador_homologacao",
                     marQuantidade="5.5", uniCodigo="3", traCodigo="4", tieCodigo="4", tiaCodigo="26", claCodigo="42")
        return RascunhoMTR.objects.create(
            empresa=self.empresa, ambiente="HOMOLOGACAO", dados=dados,
            contexto={
                "dados_simulados": False, "licencas_ficticias_homologacao": True,
                "descricoes": dict.fromkeys(["uniCodigo", "traCodigo", "tieCodigo", "tiaCodigo", "claCodigo"], "Teste"),
                "fonte_catalogo": "Referência fictícia de teste", "evidencia_classificacao": self.metadata["evidencia_ambiental_sha256"],
                "evidencia_participantes": self.metadata["evidencia_representacao_sha256"],
            },
        )

    def dados_aprovacao(self):
        return {
            "empresa_id": self.empresa.pk, "rascunho_id": self.rascunho.pk, "usuario": self.pessoa.username,
            "aprovador": self.aprovador, "chave": uuid4(), "inicio": self.agora - timedelta(minutes=1),
            "fim": self.agora + timedelta(minutes=15), "escopo_conferido": piloto.escopo_atual(self.rascunho, self.op),
            "versao_conferida": self.rascunho.versao, "operador_conferido": (self.op.pk, self.pessoa.pk),
        }

    def aprovar(self):
        return piloto.aprovar(**self.dados_aprovacao())[0]

    def revogar(self, aprovacao):
        return piloto.revogar(empresa_id=self.empresa.pk, usuario=self.pessoa.username,
                              aprovador=self.aprovador, aprovacao_id=aprovacao.pk)

    def post(self, caminho, dados, *, api=None, chave=None):
        return (api or self.api).post(
            f"/api/mtr/{caminho}/", dados, format="json", HTTP_IDEMPOTENCY_KEY=str(chave or uuid4()),
        )

    def revisar(self, *, rascunho=None, api=None, chave=None):
        r = rascunho or self.rascunho
        return self.post(f"rascunhos/{r.pk}/revisoes", {
            "versao": r.versao, "confirmacoes": dict.fromkeys(CONFIRMACOES, True),
        }, api=api, chave=chave)

    def preparar(self, modo="HOMOLOGACAO"):
        self.rascunho.refresh_from_db()
        return self.post(f"rascunhos/{self.rascunho.pk}/intencoes", {
            "versao": self.rascunho.versao, "modo": modo, "confirmar_preparacao": True,
        })

    def test_aprovacao_permite_revisar_e_preparar_sem_permitir_emissao(self):
        self.assertEqual(self.revisar().status_code, 403)
        self.aprovar()
        revisao = self.revisar()
        self.assertEqual(revisao.status_code, 201, revisao.data)
        self.assertEqual(self.preparar("SIMULACAO").status_code, 403)
        preparado = self.preparar()
        self.assertEqual(preparado.status_code, 201, preparado.data)
        despacho = DespachoSIGOR.objects.get()
        self.assertFalse(despacho.simulado)
        for acao in ("solicitacoes-emissao", "emitir", "executar-simulacao", "reconciliacoes"):
            resposta = self.post(f"sigor/despachos/{despacho.pk}/{acao}", {})
            self.assertEqual(resposta.status_code, 403, (acao, resposta.data))
        with patch("mtr.documentos_pedido.manifesto_participante", return_value=(None, self.rascunho, despacho, "FICTICIO")):
            for acao in ("documento", "recebimento"):
                self.assertEqual(self.post(f"fretes/{uuid4()}/{acao}", {}).status_code, 403)
        self.assertEqual(self.post("sigor/vinculos", {}).status_code, 403)
        self.assertFalse(permite(intencao_id=despacho.pk))
        self.assertFalse(SolicitacaoEmissaoSIGOR.objects.exists())
        self.assertFalse(ConcessaoEmissaoSIGOR.objects.exists())
        self.op.refresh_from_db()
        self.assertFalse(self.op.pode_revisar or self.op.pode_autorizar or self.op.verificado_homologacao)

    def test_sessao_aberta_e_recibo_nao_restauram_poder_revogado(self):
        aprovacao = self.aprovar()
        chave = uuid4()
        self.assertEqual(self.revisar(chave=chave).status_code, 201)
        self.assertEqual(self.revisar(chave=chave).status_code, 201)
        revogacao, nova = self.revogar(aprovacao)
        self.assertTrue(nova)
        self.assertEqual(self.revogar(aprovacao), (revogacao, False))
        self.assertEqual(self.revisar(chave=chave).status_code, 403)
        self.assertEqual(self.preparar().status_code, 403)
        self.assertEqual(AprovacaoOperadorHomologacao.objects.count(), 1)

    def test_renova_apos_revisao_sem_substituir_o_snapshot(self):
        anterior = self.aprovar()
        resposta = self.revisar()
        self.assertEqual(resposta.status_code, 201, resposta.data)
        self.revogar(anterior)
        self.assertEqual(self.preparar().status_code, 403)
        renovada = self.aprovar()
        self.assertNotEqual(renovada.pk, anterior.pk)
        preparada = self.preparar()
        self.assertEqual(preparada.status_code, 201, preparada.data)
        self.assertEqual(preparada.data['revisao']['id'], resposta.data['revisao']['id'])

    def test_sessao_aberta_expira_no_limite_da_vigencia(self):
        aprovacao = self.aprovar()
        with patch("mtr.aprovacao_homologacao.timezone") as relogio:
            relogio.now.return_value = aprovacao.valida_ate
            self.assertEqual(self.revisar().status_code, 403)

    def test_concessao_fica_restrita_a_empresa_operador_unidade_e_rascunho(self):
        self.aprovar()
        pessoa = get_user_model().objects.create_user("pessoa-sem-concessao", password=SENHA_FICTICIA, first_name="Outra pessoa")
        OperadorMTR.objects.create(empresa=self.empresa, usuario=pessoa)
        self.assertEqual(self.revisar(api=self.cliente(self.empresa, pessoa)).status_code, 403)
        outra = Empresa.objects.create(razao_social="Outra", cnpj="00000000000002", email="outra01e@example.test",
                                       telefone_whatsapp="11000000102", senha="")
        OperadorMTR.objects.create(empresa=outra, usuario=self.pessoa)
        self.assertEqual(self.revisar(api=self.cliente(outra, self.pessoa)).status_code, 404)
        self.assertEqual(self.revisar(rascunho=self.criar_rascunho()).status_code, 403)
        with override_settings(MTR_SIGOR_CADASTRO_METADATA={**self.metadata, "unidade": 98106}):
            self.assertEqual(self.revisar().status_code, 403)

    def test_alteracao_material_e_reversao_exigem_outra_aprovacao(self):
        self.aprovar()
        for quantidade in ("7", self.rascunho.dados["marQuantidade"]):
            resposta = self.api.patch(
                f"/api/mtr/rascunhos/{self.rascunho.pk}/",
                {"versao": self.rascunho.versao, "dados": {"marQuantidade": quantidade}, "contexto": self.rascunho.contexto},
                format="json", HTTP_IDEMPOTENCY_KEY=str(uuid4()),
            )
            self.assertEqual(resposta.status_code, 200, resposta.data)
            self.rascunho.refresh_from_db()
            self.assertEqual(self.revisar().status_code, 403)

    def test_divergencia_de_cenario_e_evidencia_negam_escrita(self):
        dados = self.dados_aprovacao()
        self.rascunho.dados["marQuantidade"] = "6"
        self.rascunho.save()
        with self.assertRaisesMessage(ErroMTR, "ESCOPO_DIVERGENTE"):
            piloto.aprovar(**dados)
        self.aprovar()
        with override_settings(MTR_SIGOR_CADASTRO_METADATA={**self.metadata, "evidencia_ambiental_sha256": "e" * 64}):
            self.assertEqual(self.revisar().status_code, 403)

    def test_autoaprovacao_e_ausencia_de_permissao_explicita(self):
        dados = self.dados_aprovacao()
        self.pessoa.user_permissions.add(self.permissao)
        with self.assertRaisesMessage(ErroMTR, "AUTOAPROVACAO_PROIBIDA"):
            piloto.aprovar(**{**dados, "aprovador": self.pessoa})
        sem_autoridade = get_user_model().objects.create_user("sem-permissao", is_superuser=True, is_staff=True)
        with self.assertRaisesMessage(ErroMTR, "APROVADOR_SEM_AUTORIDADE"):
            piloto.aprovar(**{**dados, "aprovador": sem_autoridade})
        self.assertFalse(AprovacaoOperadorHomologacao.objects.exists())

    def test_ambiente_divergente_nega_aprovacao_e_uso(self):
        self.aprovar()
        with override_settings(MTR_ISOLADO_ESPERADO={**self.ambiente, "system_id": "DIVERGENTE"}):
            with self.assertRaisesMessage(ErroMTR, "AMBIENTE_NAO_AUTORIZADO"):
                self.aprovar()
            self.assertEqual(self.revisar().status_code, 403)

    def test_rollback_e_imutabilidade_postgresql(self):
        with self.assertRaisesMessage(RuntimeError, "abortar"):
            with transaction.atomic():
                self.aprovar()
                raise RuntimeError("abortar")
        self.assertFalse(AprovacaoOperadorHomologacao.objects.exists())
        aprovacao = self.aprovar()
        self.revogar(aprovacao)
        for sql in ("UPDATE mtr_aprovacaooperadorhomologacao SET unidade = unidade",
                    "DELETE FROM mtr_revogacaooperadorhomologacao"):
            with self.assertRaisesMessage(DatabaseError, "FATO_MTR05_IMUTAVEL"):
                with transaction.atomic(), connection.cursor() as cursor:
                    cursor.execute(sql)

    def concorrer(self, operacoes):
        barreira = Barrier(len(operacoes), timeout=10)

        def executar(funcao):
            try:
                barreira.wait()
                return funcao()
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=len(operacoes)) as pool:
            return list(pool.map(executar, operacoes))

    def test_aprovacoes_concorrentes_nao_duplicam_escopo(self):
        primeira = self.dados_aprovacao()
        segunda = {**primeira, "chave": uuid4()}

        def tentar(dados):
            try:
                return piloto.aprovar(**dados)[0].pk
            except ErroMTR as erro:
                return str(erro.detail["codigo"])

        resultados = self.concorrer([lambda: tentar(primeira), lambda: tentar(segunda)])
        self.assertIn("APROVACAO_EXISTENTE", resultados)
        self.assertEqual(AprovacaoOperadorHomologacao.objects.count(), 1)

    def test_repeticao_idempotente_e_revogacao_concorrente(self):
        dados = self.dados_aprovacao()
        aprovacao, nova = piloto.aprovar(**dados)
        self.assertTrue(nova)
        self.assertEqual(piloto.aprovar(**dados), (aprovacao, False))
        with self.assertRaisesMessage(ErroMTR, "CHAVE_REUTILIZADA"):
            piloto.aprovar(**{**dados, "fim": self.agora + timedelta(hours=1)})
        resultados = self.concorrer([lambda: self.revogar(aprovacao), lambda: self.revogar(aprovacao)])
        self.assertEqual(sorted(nova for _, nova in resultados), [False, True])
        self.assertEqual(RevogacaoOperadorHomologacao.objects.count(), 1)

    def test_comando_confere_arquivos_e_exige_confirmacao_pessoal(self):
        dados = self.dados_aprovacao()
        with TemporaryDirectory() as pasta:
            raiz = Path(pasta)
            cadastro = raiz / "cadastro-api10.json"
            cadastro.write_text(json.dumps(self.metadata), encoding="utf-8")
            (raiz / "rep.md").write_bytes(REPRESENTACAO)
            ambiental = raiz / "ambiental.json"
            ambiental.write_bytes(AMBIENTAL)
            comum = {
                "empresa": self.empresa.pk, "operador": self.pessoa.username, "rascunho": self.rascunho.pk,
                "evidencia_representacao": "rep.md", "evidencia_ambiental": "ambiental.json", "stdout": StringIO(),
            }
            com_aprovador = {
                **comum, "aprovador": self.aprovador.username, "versao": self.rascunho.versao,
                "chave": dados["chave"], "inicio": dados["inicio"].isoformat(), "fim": dados["fim"].isoformat(),
                "cenario_sha256": dados["escopo_conferido"]["cenario_sha256"],
            }
            with patch.dict("os.environ", {"MTR_SIGOR_CADASTRO_API10": str(cadastro)}):
                call_command(COMANDO, "conferir", **comum)
                self.assertNotIn(REPRESENTACAO.decode(), comum["stdout"].getvalue())
                self.assertFalse(AprovacaoOperadorHomologacao.objects.exists())
                with patch(f"{MODULO_COMANDO}.sys.stdin.isatty", return_value=False):
                    with self.assertRaisesMessage(CommandError, "terminal pessoal"):
                        call_command(COMANDO, "aprovar", **com_aprovador)
                ambiental.write_bytes(b"Bytes trocados")
                with self.assertRaisesMessage(CommandError, "SHA-256 das evidências divergente"):
                    call_command(COMANDO, "conferir", **comum)
                ambiental.write_bytes(AMBIENTAL)
                with self.assertRaisesMessage(CommandError, "EVIDENCIA_PRIVADA_INVALIDA"):
                    call_command(COMANDO, "conferir", **{**comum, "evidencia_representacao": "../fora.md"})
                with patch(f"{MODULO_COMANDO}.sys.stdin.isatty", return_value=True), patch(
                    f"{MODULO_COMANDO}.getpass", return_value=SENHA_FICTICIA
                ), patch("builtins.input", return_value=f"APROVAR {self.rascunho.pk}"):
                    call_command(COMANDO, "aprovar", **com_aprovador)
                aprovacao = AprovacaoOperadorHomologacao.objects.get()
                saida = StringIO()
                call_command("mtr_preparar_homologacao", email=self.empresa.email, usuario=self.pessoa.username,
                             rascunho=self.rascunho.pk, stdout=saida)
                diagnostico = json.loads(saida.getvalue())
                self.assertEqual(diagnostico["aprovacao_preparo_vigente"], str(aprovacao.pk))
                self.assertFalse(diagnostico["vinculo_aplicado"])
                self.assertFalse(diagnostico["emissao_real_habilitada"])
                with patch(f"{MODULO_COMANDO}.sys.stdin.isatty", return_value=True), patch(
                    f"{MODULO_COMANDO}.getpass", return_value=SENHA_FICTICIA
                ), patch("builtins.input", return_value=f"REVOGAR {aprovacao.pk}"):
                    call_command(COMANDO, "revogar", empresa=self.empresa.pk, operador=self.pessoa.username,
                                 aprovador=self.aprovador.username, aprovacao=aprovacao.pk, stdout=StringIO())
            self.assertEqual(RevogacaoOperadorHomologacao.objects.count(), 1)
