"""Verificação da central com servidor e PostgreSQL descartáveis."""
import os
from pathlib import Path
import subprocess

from django.test import LiveServerTestCase, override_settings

from autenticacao.servicos import gerar_token
from pedidos.tests import TestesAPIPedidosPagamentos


@override_settings(INTEGRACAO_PAGAMENTO="sandbox", DEBUG=True)
class FluxoNotificacoesNavegador(LiveServerTestCase):
    setUp = TestesAPIPedidosPagamentos.setUp
    autenticar_como = TestesAPIPedidosPagamentos.autenticar_como
    criar_pedido = TestesAPIPedidosPagamentos.criar_pedido

    def test_jornada(self):
        pedido = self.criar_pedido()
        self.assertEqual(pedido.status_code, 201, pedido.data)
        pagamento = self.client.post(f'/api/orders/{pedido.data["id"]}/payments/', {
            "method": "credit", "token": "demo_approved_test-token", "brand": "Visa", "last4": "4242", "installments": 1,
        }, format="json", HTTP_IDEMPOTENCY_KEY="browser-payment")
        self.assertEqual(pagamento.data["status"], "paid", pagamento.data)
        ambiente = os.environ.copy()
        ambiente.update({"ZEN_NOTIF_API_TESTE": self.live_server_url,
                         "ZEN_NOTIF_VENDEDORA": gerar_token(self.vendedora),
                         "ZEN_NOTIF_COMPRADORA": gerar_token(self.compradora)})
        raiz = Path(__file__).resolve().parents[2]
        resultado = subprocess.run(["node", str(raiz / "tests" / "notificacoes" / "fluxo.cjs")], cwd=raiz,
                                   env=ambiente, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
        self.assertEqual(resultado.returncode, 0, resultado.stdout + "\n" + resultado.stderr)
        print(resultado.stdout)
