
"""API10 segregada com PostgreSQL descartável e transporte falso."""
import base64
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier, Event
from unittest.mock import patch
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import DatabaseError, connection, connections, transaction
from django.test import TransactionTestCase, override_settings
from django.utils import timezone

from empresas.models import Empresa
from mtr.models import DespachoSIGOR, EventoDespachoSIGOR, SolicitacaoEmissaoSIGOR
from mtr.servicos_mvp import ErroMTR, hash_dados
from mtr.sigor import habilitacao_api10 as h
from mtr.sigor.ativacao_api10 import destino_permitido, permite
from mtr.sigor.autoridade_api10 import AutoridadeHMACAPI10
from mtr.sigor.emissao_controlada import registrar_concessao
from mtr.sigor.configuracao import provedor_ambiente
from mtr.sigor.privacidade import ErroSeguro
from mtr.sigor.escrita import TransporteAPI10Homologacao, despachar_autorizado
from mtr.sigor.simulacao import TransporteDespachoSimulado
from mtr.testes import test_aprovacao_operador_homologacao as preparo


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class TestesHabilitacaoAPI10(TransactionTestCase):
    # Mesma infraestrutura e prova de preparo da 01E, sem herdar seus testes.
    cliente = preparo.AprovacaoOperadorTeste.cliente
    criar_rascunho = preparo.AprovacaoOperadorTeste.criar_rascunho
    dados_aprovacao = preparo.AprovacaoOperadorTeste.dados_aprovacao
    aprovar = preparo.AprovacaoOperadorTeste.aprovar
    post = preparo.AprovacaoOperadorTeste.post
    revisar = preparo.AprovacaoOperadorTeste.revisar
    preparar = preparo.AprovacaoOperadorTeste.preparar

    def setUp(self):
        preparo.AprovacaoOperadorTeste.setUp(self)
        segredo_teste = patch.dict("os.environ", {"MTR_SIGOR_API10_CHAVE_B64": base64.b64encode(bytes(range(32))).decode()})
        segredo_teste.start()
        self.addCleanup(segredo_teste.stop)
        cfg = override_settings(MTR_SIGOR_EXECUTOR_REFERENCIA=self.metadata["executor_ref"], MTR_SIGOR_CONTAS={})
        cfg.enable()
        self.addCleanup(cfg.disable)
        self.grupo = Group.objects.create(name=h.GRUPO_CONCEDENTE)
        self.aprovador.first_name = "Concedente fictício"
        self.aprovador.save(update_fields=["first_name"])
        self.aprovador.groups.add(self.grupo)
        self.aprovar()
        self.assertEqual(self.revisar().status_code, 201)
        r = self.preparar()
        self.assertEqual(r.status_code, 201, r.data)
        self.d = DespachoSIGOR.objects.get(pk=r.data["despacho"]["id"])
        self.hash_escopo = hash_dados(h._base(self.d)[0])
        self.manifesto = {"intencao_id": str(self.d.pk), "referencia": self.d.referencia,
                          "snapshot_sha256": self.d.revisao.resumo, "payload_sha256": self.d.resumo}
        self.inicio = (self.agora - timedelta(seconds=5)).isoformat()
        self.fim = (self.agora + timedelta(minutes=15)).isoformat()

    def decisao(self, acao=h.HABILITADA, *, ator=None, digest=None, inicio=None, fim=None):
        return h.registrar(self.d.pk, self.empresa.pk, ator or self.aprovador, acao,
                           digest or "d"*64, inicio or self.inicio, fim or self.fim,
                           escopo_conferido=self.hash_escopo)

    def solicitar(self, *, chave=None, api=None):
        return self.post(f"sigor/despachos/{self.d.pk}/solicitacoes-emissao", {}, chave=chave, api=api)

    def conceder(self, *, ator=None, alteracoes=None):
        ator = ator or self.aprovador
        p = SolicitacaoEmissaoSIGOR.objects.get(despacho=self.d)
        agora = timezone.now()
        s = {**p.escopo, "inicio": agora.isoformat(), "fim": (agora+timedelta(minutes=5)).isoformat(),
             "aprovador": f"django:{ator.pk}", "evidencia_aprovacao": "c"*64, **(alteracoes or {})}
        a = AutoridadeHMACAPI10()
        return registrar_concessao(p, s, a.assinar(s), a, concedente=ator)

    def liberar(self, concessao):
        return self.decisao(h.LIBERADA, digest="e"*64, inicio=concessao.valida_desde.isoformat(),
                            fim=concessao.valida_ate.isoformat())

    def preparar_fluxo(self):
        self.decisao()
        r = self.solicitar()
        self.assertEqual(r.status_code, 201, r.data)
        concessao = self.conceder()
        self.liberar(concessao)
        return concessao

    def gate(self):
        return override_settings(MTR_SIGOR_API10_LIBERACAO=self.manifesto, MTR_SIGOR_API10_REDE_EXPLICITA=True)

    def test_fluxo_segregado_e_liberacao_independente(self):
        self.assertEqual(self.solicitar().status_code, 403)
        evento = self.decisao()
        self.assertEqual(self.decisao().pk, evento.pk)
        chave = uuid4()
        resultado = self.solicitar(chave=chave)
        self.assertEqual(resultado.status_code, 201, resultado.data)
        self.assertEqual(self.solicitar(chave=chave).data, resultado.data)
        c = self.conceder()
        self.assertEqual(c.escopo["aprovador"], f"django:{self.aprovador.pk}")
        self.assertEqual(c.escopo["responsavel_usuario_id"], self.pessoa.pk)
        self.assertTrue(c.escopo["origem_simulada"] and c.escopo["aptidao_simulada"])
        self.assertFalse(c.escopo["licenca_real"])
        with self.gate():
            self.assertFalse(permite(intencao_id=self.d.pk))
            self.liberar(c)
            self.assertTrue(permite(intencao_id=self.d.pk))
            self.assertFalse(destino_permitido(("127.0.0.1", 443), {"127.0.0.1"}))
            self.assertFalse(permite(referencia=self.d.referencia, payload_sha256=self.d.resumo))
        self.op.refresh_from_db()
        self.assertFalse(self.op.pode_revisar or self.op.pode_autorizar or self.op.verificado_homologacao)
        dto = self.api.get(f"/api/mtr/sigor/despachos/{self.d.pk}/").data
        self.assertTrue(dto["homologacao_ensaio"])
        self.assertNotIn("assinatura", json.dumps(dto))

    def test_arquivo_ou_preparo_sem_decisao_assinada_nao_bastam(self):
        EventoDespachoSIGOR.objects.create(despacho=self.d, acao=h.HABILITADA,
                                          detalhes={"decisao": {"escopo": {}}, "assinatura": "arbitraria"})
        r = self.solicitar()
        self.assertEqual(r.status_code, 403)
        self.assertFalse(SolicitacaoEmissaoSIGOR.objects.exists())

    def test_solicitante_e_concedente_autenticados_e_distintos(self):
        self.pessoa.groups.add(self.grupo)
        with self.assertRaises(ErroMTR):
            self.decisao(ator=self.pessoa)
        sem_grupo = get_user_model().objects.create_user("super-ficticio", is_superuser=True, first_name="Outra pessoa")
        duplicado = get_user_model().objects.create_user("identidade-duplicada", first_name=self.pessoa.get_full_name())
        duplicado.groups.add(self.grupo)
        with self.assertRaises(ErroMTR):
            self.decisao(ator=duplicado)
        with self.assertRaises(ErroMTR):
            self.decisao(ator=sem_grupo)
        self.decisao()
        outro = get_user_model().objects.create_user("outro-api10", password=preparo.SENHA_FICTICIA, first_name="Outro")
        self.op.__class__.objects.create(empresa=self.empresa, usuario=outro, pode_autorizar=True)
        self.assertEqual(self.solicitar(api=self.cliente(self.empresa, outro)).status_code, 403)
        self.assertEqual(self.solicitar().status_code, 201)
        with self.assertRaises(ErroMTR):
            self.conceder(ator=self.pessoa)
        with self.assertRaises(ErroMTR):
            self.conceder(ator=sem_grupo)
        self.aprovador.groups.remove(self.grupo)
        with self.assertRaises(ErroMTR):
            self.conceder()

    def test_mudanca_de_hash_conta_cnpj_unidade_e_executor_nega_reuso(self):
        self.decisao()
        chave = uuid4()
        self.assertEqual(self.solicitar(chave=chave).status_code, 201)
        for metadata in ({**self.metadata, "unidade": 123},
                         {**self.metadata, "cnpj_informado": "00000000000002"},
                         {**self.metadata, "credencial_ref": "OUTRA_CONTA"}):
            with override_settings(MTR_SIGOR_CADASTRO_METADATA=metadata):
                self.assertEqual(self.solicitar(chave=chave).status_code, 403)
        with override_settings(MTR_SIGOR_EXECUTOR_REFERENCIA="OUTRO_EXECUTOR"):
            self.assertEqual(self.solicitar(chave=chave).status_code, 403)
        for alteracoes in ({"payload_sha256": "f"*64}, {"referencia": "OUTRA_REFERENCIA"},
                           {"intencao_id": str(uuid4())}, {"empresa_id": self.empresa.pk+1}):
            with self.assertRaises(ErroMTR):
                self.conceder(alteracoes=alteracoes)

    def test_conta_estatica_divergente_e_diagnostico_sem_segredos(self):
        with override_settings(MTR_SIGOR_CONTAS={str(self.empresa.pk): {"unidade": 999}}):
            with self.assertRaises(ErroMTR):
                self.decisao()
        with patch.dict("os.environ", {"MTR_SIGOR_CREDENCIAIS_ARQUIVO": "privado-nao-abrir.json",
                                      "FICTICIA_SENHA": "SEGREDO_FICTICIO"}):
            saida = StringIO()
            call_command("mtr_habilitar_api10", "diagnosticar", intencao=self.d.pk, empresa=self.empresa.pk, stdout=saida)
            self.assertIn('"fonte_credenciais": "ARQUIVO"', saida.getvalue())
            self.assertNotIn("SEGREDO_FICTICIO", saida.getvalue())
            self.assertNotIn("privado-nao-abrir", saida.getvalue())

    def test_revogacao_e_expiracao_derrubam_o_gate_e_os_recibos(self):
        self.preparar_fluxo()
        chave = uuid4()
        self.assertEqual(self.solicitar(chave=chave).status_code, 201)
        with self.gate():
            futuro = self.agora + timedelta(hours=1)
            with patch("mtr.sigor.habilitacao_api10.timezone.now", return_value=futuro):
                self.assertFalse(permite(intencao_id=self.d.pk))
                self.assertEqual(self.solicitar(chave=chave).status_code, 403)
            self.decisao(h.REVOGADA, digest="a"*64)
            self.assertFalse(permite(intencao_id=self.d.pk))
            self.assertEqual(self.solicitar(chave=chave).status_code, 403)
            with self.assertRaises(ErroMTR):
                self.decisao(fim=(self.agora+timedelta(minutes=30)).isoformat())

    def test_atomicidade_e_imutabilidade(self):
        with self.assertRaises(RuntimeError), transaction.atomic():
            self.decisao()
            raise RuntimeError("rollback do teste")
        self.assertFalse(h.restrita(self.d))
        evento = self.decisao()
        with self.assertRaises(DatabaseError), transaction.atomic(), connection.cursor() as cursor:
            cursor.execute("UPDATE mtr_eventodespachosigor SET detalhes='{}' WHERE id=%s", [evento.pk])
        self.assertTrue(h.restrita(self.d))

    def test_decisoes_concorrentes_sao_serializadas(self):
        barreira = Barrier(2, timeout=10)

        def abrir(digest):
            try:
                barreira.wait()
                return self.decisao(digest=digest).acao
            except ErroMTR as erro:
                return str(erro.detail["codigo"])
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            resultados = list(pool.map(abrir, ["d"*64, "c"*64]))
        self.assertCountEqual(resultados, [h.HABILITADA, "DECISAO_API10_IMUTAVEL"])
        self.assertEqual(self.d.eventos.filter(acao=h.HABILITADA).count(), 1)

    def test_despacho_falso_recibo_concorrente_e_resultado_incerto(self):
        self.preparar_fluxo()
        chamado = Event()
        continuar = Event()
        chamadas = []
        caso = self

        class Falso(TransporteAPI10Homologacao):
            rede_real = False

            def enviar(self, wire, conta, limite):
                caso.assertFalse(connection.in_atomic_block)
                caso.assertTrue(permite(referencia=caso.d.referencia, payload_sha256=caso.d.resumo))
                caso.assertTrue(destino_permitido(("127.0.0.1", 443), {"127.0.0.1"}))
                chamadas.append(conta.unidade)
                chamado.set()
                if not continuar.wait(15):
                    raise TimeoutError("A thread de teste não liberou o transporte.")
                raise TimeoutError("Resultado incerto fictício.")

        chave = uuid4()

        def enviar():
            try:
                return despachar_autorizado(self.empresa,self.d.pk,self.op,chave,transporte=Falso())
            finally:
                connections.close_all()

        with self.gate(), patch("urllib.request.build_opener", side_effect=AssertionError("SEM REDE")) as rede:
            with ThreadPoolExecutor(max_workers=1) as pool:
                futuro = pool.submit(enviar)
                try:
                    self.assertTrue(chamado.wait(15))
                    mesmo = despachar_autorizado(self.empresa, self.d.pk, self.op, chave, transporte=Falso())
                    self.assertEqual(mesmo[1], 202)
                    with self.assertRaises(ErroMTR):
                        despachar_autorizado(self.empresa,self.d.pk,self.op,uuid4(),transporte=Falso())
                finally:
                    continuar.set()
                self.assertEqual(futuro.result(), mesmo)
            with self.assertRaises(ErroMTR):
                despachar_autorizado(self.empresa,self.d.pk,self.op,chave,transporte=Falso())
            rede.assert_not_called()
        self.d.refresh_from_db()
        self.assertEqual(chamadas, [self.metadata["unidade"]])
        self.assertEqual((self.d.tentativas, self.d.estado), (1, "INDETERMINADA"))

    def test_revogacao_apos_claim_antes_do_io_consumiu_apenas_a_tentativa(self):
        self.preparar_fluxo()
        original = h.transmissao

        def revogar_apos_claim(despacho, trabalhador):
            self.decisao(h.REVOGADA, digest="a"*64)
            return original(despacho, trabalhador)

        class Falso(TransporteAPI10Homologacao):
            rede_real = False

        with self.gate(), patch("mtr.sigor.escrita.transmissao", side_effect=revogar_apos_claim), patch.object(
            Falso, "enviar", side_effect=AssertionError("TRANSPORTE BLOQUEADO")
        ) as io:
            _, status = despachar_autorizado(self.empresa, self.d.pk, self.op, uuid4(), transporte=Falso())
            self.assertEqual(status, 202)
            io.assert_not_called()
            self.assertFalse(permite(intencao_id=self.d.pk))
        self.d.refresh_from_db()
        self.assertEqual((self.d.tentativas, self.d.estado), (1, "INDETERMINADA"))

    def test_comandos_autenticam_a_pessoa_e_nao_expoem_assinatura(self):
        with TemporaryDirectory() as pasta:
            raiz = Path(pasta)
            cadastro = raiz / "cadastro-api10.json"
            cadastro.write_text(json.dumps(self.metadata), encoding="utf-8")
            (raiz / "evidencia.txt").write_text("Declaracao ficticia de ensaio", encoding="utf-8")
            argumentos = {
                "intencao": self.d.pk, "empresa": self.empresa.pk, "concedente": self.aprovador.username,
                "evidencia": "evidencia.txt", "escopo_sha256": self.hash_escopo,
                "inicio": self.inicio, "fim": self.fim, "stdout": StringIO(),
            }
            cmd = "mtr.management.commands.mtr_habilitar_api10"
            with override_settings(MTR_SIGOR_CONTAS={}), patch.dict("os.environ", {"MTR_SIGOR_CADASTRO_API10": str(cadastro)}):
                with patch(f"{cmd}.sys.stdin.isatty", return_value=True), patch(
                    f"{cmd}.getpass", return_value="senha inválida"
                ), self.assertRaises(CommandError):
                    call_command("mtr_habilitar_api10", "habilitar", **argumentos)
                self.assertFalse(h.restrita(self.d))
                with patch(f"{cmd}.sys.stdin.isatty", return_value=True), patch(
                    f"{cmd}.getpass", return_value=preparo.SENHA_FICTICIA
                ), patch("builtins.input", return_value=f"HABILITAR {self.d.referencia}"):
                    call_command("mtr_habilitar_api10", "habilitar", **argumentos)
                self.assertEqual(self.solicitar().status_code, 201)
                pedido = SolicitacaoEmissaoSIGOR.objects.get()
                modulo = "mtr.management.commands.mtr_conceder_api10"
                with patch(f"{modulo}.sys.stdin.isatty", return_value=True), patch(
                    f"{modulo}.getpass", side_effect=[preparo.SENHA_FICTICIA, f"AUTORIZAR {self.d.referencia}"]
                ):
                    call_command("mtr_conceder_api10", solicitacao=str(pedido.pk), concedente=self.aprovador.username,
                                 evidencia_aprovacao="c"*64, minutos=5, stdout=StringIO())
            self.assertNotIn("assinatura", argumentos["stdout"].getvalue())
            with self.gate():
                self.assertFalse(permite(intencao_id=self.d.pk))

    def test_fonte_de_credenciais_privada_precede_variaveis_sem_fallback(self):
        ref = self.metadata["credencial_ref"]
        with TemporaryDirectory() as pasta:
            arquivo = Path(pasta) / "privado-teste.json"
            arquivo.write_text(json.dumps({ref: {"cpfCnpj": "12345678901", "senha": "FIXTURE",
                                                 "unidade": str(self.metadata["unidade"])}}), encoding="utf-8")
            variaveis = {"MTR_SIGOR_CREDENCIAIS_ARQUIVO": str(arquivo), ref + "_CPF_CNPJ": "12345678901",
                         ref + "_SENHA": "OUTRA-FIXTURE", ref + "_UNIDADE": "754"}
            with patch.dict("os.environ", variaveis):
                self.assertEqual(int(provedor_ambiente(ref)._payload_autenticacao()["unidade"]), self.metadata["unidade"])
                arquivo.write_text("{}", encoding="utf-8")
                with self.assertRaises(ErroSeguro):
                    provedor_ambiente(ref)

    def test_designacao_nao_se_estende_a_outra_intencao_ou_empresa(self):
        self.preparar_fluxo()
        outra = Empresa.objects.create(razao_social="Outra conta fictícia", cnpj="00000000000002",
                                      telefone_whatsapp="11000000103", email="outra02@example.test", senha="")
        with self.gate():
            self.assertFalse(permite(intencao_id=uuid4()))
            with self.assertRaises(ErroMTR):
                despachar_autorizado(outra,self.d.pk,self.op,uuid4(),transporte=TransporteDespachoSimulado())
        self.d.refresh_from_db()
        self.assertEqual(self.d.tentativas, 0)
