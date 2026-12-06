import hashlib
import hmac
import json
from unittest.mock import patch

from django.test import TestCase, override_settings

from pedidos.models import Pedido, TentativaPagamento
from pedidos import tests as testes_pedidos
from .models import Notificacao


@override_settings(INTEGRACAO_PAGAMENTO="sandbox", DEBUG=True, SEGREDO_NOTIFICACAO_PAGAMENTO="test-webhook-secret")
class TestesNotificacoes(TestCase):
    setUp = testes_pedidos.TestesAPIPedidosPagamentos.setUp
    autenticar_como = testes_pedidos.TestesAPIPedidosPagamentos.autenticar_como
    criar_pedido = testes_pedidos.TestesAPIPedidosPagamentos.criar_pedido

    def pagamento(self, pedido_id, token="demo_approved_test-token"):
        return self.client.post(f"/api/orders/{pedido_id}/payments/", {
            "method": "credit", "token": token, "brand": "Visa", "last4": "4242", "installments": 1,
        }, format="json", HTTP_IDEMPOTENCY_KEY="pagamento-teste")

    def test_pedido_pagamento_e_repeticoes(self):
        pedido = self.criar_pedido()
        self.assertEqual(pedido.status_code, 201, pedido.data)
        self.assertEqual(self.criar_pedido().data["id"], pedido.data["id"])
        self.assertEqual(Notificacao.objects.filter(tipo="pedido_criado").count(), 1)
        self.assertEqual(self.pagamento(pedido.data["id"]).data["status"], Pedido.Situacao.PAGO)
        self.assertEqual(self.pagamento(pedido.data["id"]).data["status"], Pedido.Situacao.PAGO)
        self.assertEqual(Notificacao.objects.exclude(tipo="atualizacao").count(), 2)
        self.autenticar_como(self.vendedora)
        resposta = self.client.get("/api/notifications/")
        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta.data["unreadCount"], 2)
        self.assertEqual({x["type"] for x in resposta.data["items"]}, {"pedido_criado", "pedido_pago"})
        pago = next(x for x in resposta.data["items"] if x["type"] == "pedido_pago")
        self.assertTrue(pago["simulated"])
        self.assertEqual(pago["order"]["quantity"], "2.500")
        self.assertEqual(pago["order"]["total"], "31.25")
        self.assertEqual(pago["order"]["buyerCompany"], self.compradora.razao_social)
        self.assertNotIn("token", str(resposta.data).lower())

    def test_pagamento_recusado_nao_gera_confirmacao(self):
        pedido = self.criar_pedido()
        resposta = self.pagamento(pedido.data["id"], "demo_declined_test")
        self.assertEqual(resposta.data["status"], Pedido.Situacao.FALHOU)
        self.assertEqual(list(Notificacao.objects.exclude(tipo="atualizacao").values_list("tipo", flat=True)), ["pedido_criado"])

    def test_pedido_com_cotacao_de_frete_notifica_vendedora(self):
        resposta = self.client.post("/api/orders/", {
            "listingId": self.anuncio.pk, "quantity": "2.000", "fulfillment": "quote",
            "destination": "Rua Destino, 100, São Paulo/SP, 01000-000", "buyer": self.dados_compradora,
        }, format="json", HTTP_IDEMPOTENCY_KEY="pedido-com-frete")
        self.assertEqual(resposta.status_code, 201, resposta.data)
        self.autenticar_como(self.vendedora)
        itens = self.client.get("/api/notifications/").data["items"]
        self.assertEqual(len(itens), 1)
        self.assertEqual(itens[0]["type"], "pedido_criado")
        self.assertEqual(itens[0]["order"]["delivery"], "quote")

    def test_pix_so_notifica_pagamento_apos_confirmacao_e_sem_duplicatas(self):
        pedido_id = self.criar_pedido().data["id"]
        resposta = self.client.post(f"/api/orders/{pedido_id}/pix/", {}, format="json", HTTP_IDEMPOTENCY_KEY="pix-notificacao")
        self.assertEqual(resposta.data["status"], Pedido.Situacao.PENDENTE)
        self.assertEqual(Notificacao.objects.filter(tipo="pedido_criado").count(), 1)
        pagamento = TentativaPagamento.objects.get(pedido_id=pedido_id)
        corpo = json.dumps({"eventId": "evt-notificacao", "paymentReference": pagamento.referencia_provedor,
                            "status": "paid", "amountCents": pagamento.valor_centavos}, separators=(",", ":")).encode()
        assinatura = hmac.new(b"test-webhook-secret", corpo, hashlib.sha256).hexdigest()
        for _ in range(2):
            retorno = self.client.generic("POST", "/api/payments/webhooks/sandbox/", corpo,
                                          content_type="application/json", HTTP_X_PAYMENT_SIGNATURE=assinatura)
            self.assertEqual(retorno.status_code, 200, retorno.data)
        self.assertEqual(Notificacao.objects.filter(tipo="pedido_pago").count(), 1)

    def test_isolamento_e_leitura(self):
        self.criar_pedido()
        notificacao = Notificacao.objects.get(tipo="pedido_criado")
        self.assertEqual(self.client.get("/api/notifications/").data["total"], 1)
        self.assertEqual(self.client.patch(f"/api/notifications/{notificacao.pk}/", {"read": True}, format="json").status_code, 404)
        self.assertEqual(self.client.post("/api/notifications/read-all/").data["updated"], 1)
        self.client.credentials()
        self.assertEqual(self.client.get("/api/notifications/").status_code, 401)
        self.autenticar_como(self.vendedora)
        self.assertEqual(self.client.patch(f"/api/notifications/{notificacao.pk}/", {"read": True}, format="json").status_code, 200)
        self.assertEqual(self.client.get("/api/notifications/").data["unreadCount"], 0)
        self.assertEqual(self.client.patch(f"/api/notifications/{notificacao.pk}/", {"read": False}, format="json").status_code, 200)
        self.assertEqual(self.client.post("/api/notifications/read-all/").data["updated"], 1)
        self.assertEqual(self.client.post("/api/notifications/read-all/").data["updated"], 0)
        self.assertEqual(self.client.patch(f"/api/notifications/{notificacao.pk}/", {}, format="json").status_code, 400)
        self.assertEqual(self.client.get("/api/notifications/?page=0").status_code, 400)

    def test_falha_na_notificacao_reverte_pedido(self):
        with patch("notificacoes.servicos.registrar_notificacao_pedido", side_effect=RuntimeError("erro de teste")):
            with self.assertRaises(RuntimeError):
                self.criar_pedido()
        self.assertFalse(Pedido.objects.exists())
        self.assertFalse(Notificacao.objects.exists())

    def test_falha_na_resposta_reverte_pedido_e_notificacao(self):
        with patch("pedidos.views.serializar_pedido", side_effect=RuntimeError("erro de teste")):
            with self.assertRaises(RuntimeError):
                self.criar_pedido()
        self.assertFalse(Pedido.objects.exists())
        self.assertFalse(Notificacao.objects.exists())
