from django.urls import path

from comercializacao.views import (
    VisaoAssistenteCompra,
    VisaoDetalheAnuncioComercial,
    VisaoFinalizacaoAnuncio,
    VisaoAnunciosComerciais,
    VisaoAnunciosVendedor,
)


urlpatterns = [
    path("assistant/", VisaoAssistenteCompra.as_view(), name="api-marketplace-assistant"),
    path("ads/", VisaoAnunciosComerciais.as_view(), name="api-marketplace-ads"),
    path("ads/mine/", VisaoAnunciosVendedor.as_view(), name="api-marketplace-seller-ads"),
    path("ads/<int:pk>/", VisaoDetalheAnuncioComercial.as_view(), name="api-marketplace-ad-detail"),
    path("ads/<int:pk>/finalize/", VisaoFinalizacaoAnuncio.as_view(), name="api-marketplace-ad-finalize"),
]
