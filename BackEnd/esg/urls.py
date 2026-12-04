from django.urls import path
from .views import InteligenciaESG, Relatorio, Registros, RegistroDetalhe

urlpatterns = [
    path('relatorio/', Relatorio.as_view()),
    path('registros/', Registros.as_view()),
    path('registros/<uuid:pk>/', RegistroDetalhe.as_view()),
    path('inteligencia/', InteligenciaESG.as_view()),
]
