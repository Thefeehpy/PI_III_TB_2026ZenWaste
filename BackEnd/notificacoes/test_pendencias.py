from datetime import timedelta
from django.utils import timezone
from django.test import TestCase, override_settings

from .models import Notificacao
from .tests import TestesNotificacoes
from fretes.test_integracao import CenarioFretes
from .pendencias import contar_pendencias


@override_settings(DEBUG=True, INTEGRACAO_PAGAMENTO="sandbox")
class TestesPendenciasNotificacoes(TestCase):
    setUp = TestesNotificacoes.setUp
    autenticar_como = TestesNotificacoes.autenticar_como

    def criar_pedido(self):
        return self.client.post("/api/orders/", {
            "listingId": self.anuncio.pk, "quantity": "2.000", "buyer": self.dados_compradora,
            "pickupDate": (timezone.localdate() + timedelta(days=2)).isoformat(),
        }, format="json", HTTP_IDEMPOTENCY_KEY="pendencia-teste")

    def test_leitura_nao_remove_pendencia_e_resolucao_remove(self):
        pedido = self.criar_pedido().data
        self.autenticar_como(self.vendedora)
        antes = self.client.get("/api/notifications/").data
        self.assertEqual(antes["pendingCounts"]["coletas"], 1)
        self.client.post("/api/notifications/read-all/")
        depois = self.client.get("/api/notifications/").data
        self.assertEqual(depois["unreadCount"], 0)
        self.assertEqual(depois["pendingCounts"]["coletas"], 1)
        resposta = self.client.post(
            f'/api/orders/{pedido["id"]}/pickup/decision/',
            {"approve": True, "reason": "", "version": pedido["pickup"]["version"]},
            format="json", HTTP_IDEMPOTENCY_KEY="decisao-notificacao",
        )
        self.assertEqual(resposta.status_code, 200, resposta.data)
        self.assertEqual(self.client.get("/api/notifications/").data["pendingCounts"]["coletas"], 0)
        self.autenticar_como(self.compradora)
        atualizacoes = self.client.get("/api/notifications/").data["items"]
        self.assertEqual(atualizacoes[0]["title"], "Coleta atualizada")
        self.assertEqual(atualizacoes[0]["target"], f'/orders/{pedido["id"]}')

    def test_contador_isolado_e_reserva_expirada(self):
        pedido = self.criar_pedido().data
        self.assertEqual(self.client.get("/api/notifications/").data["pendingCounts"]["coletas"], 0)
        from pedidos.models import Pedido
        Pedido.objects.filter(pk=pedido["id"]).update(reserva_expira_em=timezone.now() - timedelta(seconds=1))
        self.autenticar_como(self.vendedora)
        self.assertEqual(self.client.get("/api/notifications/").data["pendingCounts"]["coletas"], 0)

    def test_evento_generico_sem_pedido_e_deduplicado(self):
        from .eventos import registrar_evento
        pedido = self.criar_pedido()
        evento = Notificacao.objects.get()
        for _ in range(2):
            registrar_evento(evento, [self.vendedora.pk], "Frete atualizado", "Conferir transporte", "/dashboard/freight-audit")
        self.autenticar_como(self.vendedora)
        resposta = self.client.get("/api/notifications/").data
        self.assertEqual(resposta["total"], 2)
        item = next(item for item in resposta["items"] if item["type"] == "atualizacao")
        self.assertEqual(item["description"], "Conferir transporte")
        self.assertNotIn("order", item)
        self.assertEqual(pedido.status_code, 201)


class TestesPendenciasFrete(CenarioFretes, TestCase):
    def test_divergencia_conta_uma_acao_somente_para_gestora(self):
        frete = self.divergente()
        self.assertEqual(contar_pendencias(self.vendedora)["fretes"], 1)
        self.assertEqual(contar_pendencias(self.compradora)["fretes"], 0)
        self.assertEqual(contar_pendencias(self.transportadora)["fretes"], 0)
        self.comando(frete, "resolver-divergencia", {"justificativa": "Aceite após conferência de teste."})
        self.assertEqual(contar_pendencias(self.vendedora)["fretes"], 0)
        self.assertTrue(Notificacao.objects.filter(empresa=self.compradora, tipo="atualizacao").exists())
