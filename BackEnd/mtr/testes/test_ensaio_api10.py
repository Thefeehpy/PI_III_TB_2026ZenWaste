
"""Perfil dedicado de ensaio, com transporte falso e PostgreSQL descartável."""
from datetime import timedelta
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4

from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection
from django.test import TransactionTestCase, override_settings
from django.utils import timezone

from mtr.models import ConcessaoEmissaoSIGOR, SolicitacaoEmissaoSIGOR
from mtr.servicos_mvp import ErroMTR, hash_dados
from mtr.sigor import ensaio_api10 as ensaio
from mtr.sigor.ativacao_api10 import permite
from mtr.sigor.escrita import TransporteAPI10Homologacao, despachar_autorizado
from mtr.testes import test_habilitacao_api10 as fixture
from mtr.testes.test_aprovacao_operador_homologacao import SENHA_FICTICIA


@override_settings(DEBUG=True, PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class TesteEnsaioAPI10(TransactionTestCase):
    cliente = fixture.TestesHabilitacaoAPI10.cliente
    criar_rascunho = fixture.TestesHabilitacaoAPI10.criar_rascunho
    dados_aprovacao = fixture.TestesHabilitacaoAPI10.dados_aprovacao
    aprovar = fixture.TestesHabilitacaoAPI10.aprovar
    post = fixture.TestesHabilitacaoAPI10.post
    revisar = fixture.TestesHabilitacaoAPI10.revisar
    preparar = fixture.TestesHabilitacaoAPI10.preparar
    gate = fixture.TestesHabilitacaoAPI10.gate

    def setUp(self):
        fixture.TestesHabilitacaoAPI10.setUp(self)
        self.aprovador.groups.remove(self.grupo)
        variavel = patch.dict("os.environ", {"MTR_SIGOR_ENSAIO_LOCAL_INTENCAO": str(self.d.pk)})
        variavel.start()
        self.addCleanup(variavel.stop)
        self.escopo, _ = ensaio._base(self.d)

    def habilitar(self):
        return ensaio.registrar(self.empresa, self.d.pk, self.op, self.escopo, 5)

    def test_gate_exige_sessao_local_intencao_exata_e_postgresql_isolado(self):
        with override_settings(DEBUG=False), self.assertRaises(ErroMTR):
            ensaio.exigir_perfil(self.d.pk)
        with self.assertRaises(ErroMTR):
            ensaio.exigir_perfil(uuid4())
        with override_settings(MTR_ISOLADO_ESPERADO=None), self.assertRaises(ErroMTR):
            ensaio.exigir_perfil(self.d.pk)
        with self.gate():
            self.assertFalse(permite(intencao_id=self.d.pk))
            with ensaio.sessao_local(self.d.pk):
                self.habilitar()
                self.assertTrue(permite(intencao_id=self.d.pk))
                self.assertFalse(permite(referencia=self.d.referencia, payload_sha256=self.d.resumo))
            self.assertFalse(permite(intencao_id=self.d.pk))
        self.assertFalse(SolicitacaoEmissaoSIGOR.objects.exists())
        self.assertFalse(ConcessaoEmissaoSIGOR.objects.exists())

    def test_escopo_divergente_e_autorizacao_expirada(self):
        with ensaio.sessao_local(self.d.pk), self.gate():
            with self.assertRaises(ErroMTR):
                ensaio.registrar(self.empresa, self.d.pk, self.op, {**self.escopo, "unidade": 1}, 5)
            primeira = self.habilitar()
            with patch("mtr.sigor.ensaio_api10.timezone.now", return_value=timezone.now()+timedelta(minutes=6)):
                self.assertFalse(permite(intencao_id=self.d.pk))
                with self.assertRaises(ErroMTR):
                    self.habilitar()
            self.assertEqual(self.d.eventos.filter(acao=ensaio.AUTORIZADA).get().pk, primeira.pk)

    def test_transporte_falso_uma_vez_sem_transacao_e_sem_concessao_ficticia(self):
        caso = self
        chamadas = []

        class Falso(TransporteAPI10Homologacao):
            rede_real = False

            def enviar(self, wire, conta, limite):
                caso.assertFalse(connection.in_atomic_block)
                caso.assertTrue(permite(referencia=caso.d.referencia, payload_sha256=caso.d.resumo))
                chamadas.append(conta.unidade)
                raise TimeoutError("Resposta incerta fictícia")

        with ensaio.sessao_local(self.d.pk), self.gate(), patch("urllib.request.build_opener",
                side_effect=AssertionError("SEM REDE")) as rede:
            self.habilitar()
            chave = uuid4()
            _, status = despachar_autorizado(self.empresa,self.d.pk,self.op,chave,transporte=Falso())
            self.assertEqual(status, 202)
            with self.assertRaises(ErroMTR):
                despachar_autorizado(self.empresa,self.d.pk,self.op,chave,transporte=Falso())
            rede.assert_not_called()
        self.d.refresh_from_db()
        self.op.refresh_from_db()
        self.assertEqual((self.d.estado, self.d.tentativas, chamadas), ("INDETERMINADA", 1, [self.metadata["unidade"]]))
        self.assertFalse(self.op.pode_revisar or self.op.pode_autorizar or self.op.verificado_homologacao)
        self.assertFalse(ConcessaoEmissaoSIGOR.objects.exists())

    def test_comando_recusa_envio_sem_frase_explicita(self):
        modulo = "mtr.management.commands.mtr_ensaio_api10"
        with TemporaryDirectory() as pasta:
            arquivo = Path(pasta) / "cadastro-api10.json"
            arquivo.write_text(json.dumps(self.metadata), encoding="utf-8")
            with patch.dict("os.environ", {"MTR_SIGOR_CADASTRO_API10": str(arquivo)}), patch(
                f"{modulo}.sys.stdin.isatty", return_value=True
            ), patch(f"{modulo}.getpass", return_value=SENHA_FICTICIA), patch("builtins.input", return_value=""), patch(
                f"{modulo}.provedor_ambiente", side_effect=AssertionError("SEM CREDENCIAL")
            ) as credencial:
                with self.assertRaisesMessage(CommandError, "Envio cancelado"):
                    call_command("mtr_ensaio_api10", "enviar", empresa=self.empresa.pk, intencao=self.d.pk,
                                 escopo_sha256=hash_dados(self.escopo))
                credencial.assert_not_called()
        self.assertFalse(ensaio.registrada(self.d))

    def test_fluxo_segregado_existente_impede_troca_de_perfil(self):
        self.aprovador.groups.add(self.grupo)
        fixture.TestesHabilitacaoAPI10.decisao(self)
        with ensaio.sessao_local(self.d.pk), self.assertRaisesMessage(ErroMTR, "INTENCAO_PERTENCE_AO_FLUXO_SEGREGADO"):
            self.habilitar()
