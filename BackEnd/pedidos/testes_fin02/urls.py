from django.urls import include, path
from anuncios.views import VisaoCriacaoListagemAnuncioLegado

urlpatterns = [path("anuncio", VisaoCriacaoListagemAnuncioLegado.as_view()),
    path("api/", include("pedidos.urls")), path("api/fretes/", include("fretes.urls")),
    path("api/mtr/", include("mtr.urls")), path("api/esg/", include("esg.urls")),
    path("api/inventory/", include("produtos.urls")), path("api/marketplace/", include("comercializacao.urls")),
    path("api/market/", include("mercado.urls")), path("api/auth/", include("acesso.urls")),
    path("api/notifications/", include("notificacoes.urls"))]
