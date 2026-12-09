from django.urls import path
from pedidos.pagamentos.api_checkout import CheckoutAPI
from pedidos.pagamentos.asaas_sandbox import WebhookAsaasSandbox
from pedidos.views import VisaoSelecaoFrete, VisaoSolicitacoesColeta, VisaoPropostaColeta, VisaoDecisaoColeta

from pedidos.views import (
	VisaoAPICancelamentoPedido,
	VisaoAPIDetalhePedido,
	VisaoAPIPagamentoCartao,
	VisaoAPIPagamentoPix,
	VisaoAPIPedidos,
	VisaoAPINotificacaoPagamento,
	VisaoAPISimulacaoPagamento,
)


urlpatterns = [
    path("orders/<uuid:pk>/checkout-review/", CheckoutAPI.as_view(operacao="revisar")),
    path("orders/<uuid:pk>/checkout/", CheckoutAPI.as_view(operacao="criar")),
    path("orders/<uuid:pk>/payment-status/", CheckoutAPI.as_view(operacao="status")),
    path("orders/<uuid:pk>/checkout/<uuid:tentativa_id>/", CheckoutAPI.as_view(operacao="recuperar")),
    path("payments/webhooks/asaas-sandbox/", WebhookAsaasSandbox.as_view(), name="api-asaas-sandbox-webhook"),
    path("orders/pickup-requests/", VisaoSolicitacoesColeta.as_view()),
    path("orders/<uuid:pk>/pickup/propose/", VisaoPropostaColeta.as_view()),
    path("orders/<uuid:pk>/pickup/decision/", VisaoDecisaoColeta.as_view()),
    path("orders/<uuid:pk>/shipping/select/", VisaoSelecaoFrete.as_view()),
	path("orders/", VisaoAPIPedidos.as_view(), name="api-orders"),
	path("orders/<uuid:pk>/", VisaoAPIDetalhePedido.as_view(), name="api-order-detail"),
	path("orders/<uuid:pk>/payments/", VisaoAPIPagamentoCartao.as_view(), name="api-order-card-payment"),
	path("orders/<uuid:pk>/pix/", VisaoAPIPagamentoPix.as_view(), name="api-order-pix"),
	path("orders/<uuid:pk>/cancel/", VisaoAPICancelamentoPedido.as_view(), name="api-order-cancel"),
	path("orders/<uuid:pk>/sandbox-result/", VisaoAPISimulacaoPagamento.as_view(), name="api-order-sandbox-result"),
	path("payments/webhooks/<slug:provedor>/", VisaoAPINotificacaoPagamento.as_view(), name="api-payment-webhook"),
]
