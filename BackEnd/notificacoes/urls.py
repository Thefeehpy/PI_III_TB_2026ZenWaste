from django.urls import path

from .views import ListaNotificacoes, NotificacaoDetalhe, MarcarTodasLidas

urlpatterns = [
    path("", ListaNotificacoes.as_view()),
    path("read-all/", MarcarTodasLidas.as_view()),
    path("<uuid:pk>/", NotificacaoDetalhe.as_view()),
]
