from django.urls import path

from mercado.views import VisaoPrecosMercado, VisaoSugestaoDescricao, VisaoSugestaoPreco
from mercado.views_intelligence import VisaoIndicadoresInternos, VisaoHistoricoInterno


urlpatterns = [
    path("intelligence/", VisaoIndicadoresInternos.as_view(), name="api-market-intelligence"),
    path("intelligence/series/<str:serie_id>/history/", VisaoHistoricoInterno.as_view(), name="api-market-intelligence-history"),
    path("prices/", VisaoPrecosMercado.as_view(), name="api-market-prices"),
    path("suggest-price/", VisaoSugestaoPreco.as_view(), name="api-market-suggest-price"),
    path("suggest-description/", VisaoSugestaoDescricao.as_view(), name="api-market-suggest-description"),
]
