from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
from unittest.mock import Mock
from uuid import uuid4

from django.db import close_old_connections
from django.test import TransactionTestCase, override_settings
from django.utils import timezone

from fretes.test_integracao import CenarioFretes
from pedidos.models import DespachoPagamento, ObrigacaoPagamento, Pedido, TentativaPagamento
from pedidos.pagamentos.contratos import contexto
from pedidos.pagamentos.inbox import processar_notificacao, receber_notificacao
from pedidos.testes_fin02.fake import PSPFakeDuravel


class TestesCheckoutHospedado(CenarioFretes, TransactionTestCase):
    def setUp(self):
        super().setUp()
        tmp = TemporaryDirectory(prefix="fin04-api-fake-")
        self.addCleanup(tmp.cleanup)
        self.psp = PSPFakeDuravel(Path(tmp.name) / "provedor.sqlite3")
        self.fabrica = Mock(return_value=self.psp)
        config = override_settings(DEBUG=True, FIN04_MOCK_ADAPTER=self.fabrica)
        config.enable()
        self.addCleanup(config.disable)
        self.pedido.situacao = "awaiting_payment"
        self.pedido.save(update_fields=["situacao"])
        self.reserva.situacao = "pronta"
        self.reserva.save(update_fields=["situacao"])
        self.base = f"/api/orders/{self.pedido.pk}"
        self.http = self.cliente(self.compradora)
        self.chave = str(uuid4())
        self.revisao = self.http.get(f"{self.base}/checkout-review/").json()
        self.comando = {"finalidade": "material", "snapshot_digest": self.revisao["snapshot_digest"]}

    def criar(self, http=None, *, chave=None, comando=None):
        return (http or self.http).post(
            self.base + "/checkout/", self.comando if comando is None else comando, format="json",
            HTTP_IDEMPOTENCY_KEY=self.chave if chave is None else chave,
        )

    def status(self):
        return self.http.get(self.base + "/payment-status/")

    def test_leituras_nao_inicializam_o_adapter_e_respostas_privadas_nao_sao_cacheaveis(self):
        self.assertEqual(self.revisao["material_centavos"], 2000)
        self.assertIsNone(self.revisao["frete"]["valor_centavos"])
        self.assertEqual(self.revisao["recebedora"]["id"], str(self.vendedora.pk))
        self.assertIsNone(self.status().json()["tentativa"])
        recuperacao = self.http.get(f"{self.base}/checkout/{uuid4()}/")
        self.assertEqual(recuperacao.status_code, 404)
        self.assertEqual(recuperacao["Cache-Control"], "no-store")
        self.assertFalse(TentativaPagamento.objects.exists())
        self.fabrica.assert_not_called()

    def test_todos_os_recursos_fora_da_empresa_retornam_o_mesmo_404(self):
        tentativa = self.criar().json()["tentativa_id"]
        terceiro = self.cliente(self.terceira)
        vendedor = self.cliente(self.vendedora)
        desconhecido = f"/api/orders/{uuid4()}/payment-status/"
        esperado = terceiro.get(desconhecido).json()
        for http in (terceiro, vendedor):
            for rota in ("/checkout-review/", "/payment-status/", f"/checkout/{tentativa}/"):
                resposta = http.get(self.base + rota)
                self.assertEqual((resposta.status_code, resposta.json()), (404, esperado))
            resposta = self.criar(http)
            self.assertEqual((resposta.status_code, resposta.json()), (404, esperado))
        self.assertEqual(self.cliente().get(self.base + "/checkout-review/").status_code, 401)
        self.compradora.ativo = False
        self.compradora.save(update_fields=["ativo"])
        self.assertEqual(self.status().status_code, 401)

    def test_modo_fechado_fora_do_ensaio(self):
        with override_settings(DEBUG=False):
            self.assertEqual(self.http.get(self.base + "/checkout-review/").status_code, 404)
            self.assertEqual(self.criar().status_code, 404)
        self.fabrica.assert_not_called()

    def test_revisao_alterada_e_entrada_adulterada_nao_criam_intencao(self):
        resposta = self.criar(comando={**self.comando, "valor_centavos": 1})
        self.assertEqual(resposta.status_code, 400)
        Pedido.objects.filter(pk=self.pedido.pk).update(nome_material_negociado="Outro material sintético")
        resposta = self.criar()
        self.assertEqual((resposta.status_code, resposta.json()["codigo"]), (409, "SNAPSHOT_COMERCIAL_ALTERADO"))
        self.assertFalse(ObrigacaoPagamento.objects.exists())
        self.assertFalse(TentativaPagamento.objects.exists())
        self.fabrica.assert_not_called()

    def test_reserva_vencida_impede_despacho(self):
        Pedido.objects.filter(pk=self.pedido.pk).update(reserva_expira_em=timezone.now() - timedelta(seconds=1))
        self.assertFalse(self.http.get(self.base + "/checkout-review/").json()["replay_permitido"])
        self.assertEqual(self.criar().json()["codigo"], "RESERVA_EXPIRADA")
        self.fabrica.assert_not_called()

    def test_concorrencia_mesma_chave_e_chave_diferente_usa_uma_tentativa(self):
        chaves = [self.chave, self.chave, str(uuid4())]
        entrada = Barrier(len(chaves))

        def enviar(chave):
            close_old_connections()
            try:
                http = self.cliente(self.compradora)
                entrada.wait(timeout=10)
                resposta = self.criar(http, chave=chave)
                return chave, resposta.status_code, resposta.json()
            finally:
                close_old_connections()

        with ThreadPoolExecutor(max_workers=len(chaves)) as pool:
            respostas = list(pool.map(enviar, chaves))
        tentativa = TentativaPagamento.objects.get()
        self.assertEqual(self.psp.quantidade_sessoes(), 1)
        self.assertEqual(DespachoPagamento.objects.get().tentativas, 1)
        for chave, status, dados in respostas:
            if chave == tentativa.chave_idempotencia:
                self.assertIn(status, (200, 202))
                self.assertEqual(dados["tentativa_id"], str(tentativa.pk))
            else:
                self.assertEqual(status, 409)

    def test_resposta_perdida_replay_preserva_contexto_e_get_nao_repete(self):
        self.psp.perder_resposta = True
        incerta = self.criar()
        self.assertEqual(incerta.status_code, 202)
        tentativa = TentativaPagamento.objects.get()
        original = contexto(tentativa)
        recuperacao = self.http.get(f"{self.base}/checkout/{tentativa.pk}/").json()
        self.assertEqual(self.status().json()["tentativa"], recuperacao)
        self.assertFalse(recuperacao["redirect_confirmado"])
        self.assertTrue(recuperacao["conciliacao_pendente"])
        self.assertEqual(self.fabrica.call_count, 1)
        DespachoPagamento.objects.update(proxima_tentativa_em=timezone.now())
        self.assertTrue(self.http.get(self.base + "/checkout-review/").json()["replay_permitido"])
        recuperada = self.criar().json()
        tentativa.refresh_from_db()
        self.assertEqual(contexto(tentativa), original)
        self.assertEqual(recuperada["tentativa_id"], str(tentativa.pk))
        self.assertTrue(recuperada["redirect_confirmado"])
        self.assertTrue(recuperada["checkout_url"].endswith(f"/simulador/{tentativa.pk}"))
        self.assertEqual(self.psp.quantidade_sessoes(), 1)

    def test_retorno_e_inbox_sao_distintos_da_confirmacao_financeira(self):
        self.assertEqual(self.criar().status_code, 200)
        t = TentativaPagamento.objects.get()
        c = contexto(t)
        consulta = self.http.get(self.base + "/payment-status/?approved=true").json()
        self.assertEqual(consulta["valor_confirmado_centavos"], 0)
        self.psp.definir(c, "confirmado")
        evento = receber_notificacao(self.psp.notificacao(c), referencia_externa=t.referencia_externa)
        pendente = self.status().json()
        self.assertIn("INBOX_PENDENTE", pendente["pendencias"])
        self.assertFalse(pendente["tentativa"]["redirect_confirmado"])
        self.assertIsNone(pendente["tentativa"]["recibo_id"])
        processar_notificacao(evento.pk, self.psp)
        confirmada = self.status().json()
        self.assertEqual(confirmada["valor_confirmado_centavos"], 2000)
        self.assertEqual(confirmada["tentativa"]["situacao"], "confirmado")
        self.assertIsNotNone(confirmada["tentativa"]["recibo_id"])
        self.assertEqual(confirmada["pendencias"], [])
