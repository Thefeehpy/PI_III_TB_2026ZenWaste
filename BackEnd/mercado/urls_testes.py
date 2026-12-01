"""Rotas de regressão offline; não é o roteamento de produção."""
from django.urls import include, path

urlpatterns = [
    path("api/market/", include("mercado.urls")),
    path("api/inventory/", include("produtos.urls")),
    path("api/marketplace/", include("comercializacao.urls")),
    path("api/", include("pedidos.urls")),
    path("api/fretes/", include("fretes.urls")),
    path("api/mtr/", include("mtr.urls")),
]
