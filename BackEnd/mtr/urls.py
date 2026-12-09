from django.urls import include,path
from mtr import views as v
from mtr.documentos_pedido import DocumentoPedidoMTR, RecebimentoPedidoMTR
from mtr.fichas import FichasMTR

urlpatterns=[
    path('rascunhos/<uuid:id>/catalogos/',v.CatalogosLocaisMTR.as_view()),
    path('painel/',v.PainelMTR.as_view()),
    path('fichas-residuos/',FichasMTR.as_view()),
    path('pedidos/<uuid:pedido_id>/preparar-retirada/',v.PreparacaoRetiradaMTR.as_view()),
    path('rascunhos/<uuid:id>/excluir/',v.ExclusaoRascunhoMTR.as_view()),
    path('rascunhos/<uuid:id>/regularizacao-quantidade/',v.RegularizacaoQuantidadeMTR.as_view()),
    path('fretes/<uuid:frete_id>/documento/',DocumentoPedidoMTR.as_view()),
    path('fretes/<uuid:frete_id>/recebimento/',RecebimentoPedidoMTR.as_view()),
    path('sigor/',include('mtr.sigor.urls')),
    path('contexto/',v.ContextoMTR.as_view()), path('operacoes/',v.OperacoesMTR.as_view()),
    path('fretes/<uuid:id>/preenchimento/',v.PreenchimentoMTR.as_view()), path('catalogos/',v.CatalogosMTR.as_view()),
    path('responsaveis/',v.ResponsavelMTR.as_view()),
    path('sessoes-operador/',v.SessaoMTR.as_view()), path('rascunhos/',v.ListaRascunhosMTR.as_view()),
    path('rascunhos/<uuid:id>/',v.DetalheRascunhoMTR.as_view()), path('rascunhos/<uuid:id>/validacao/',v.ValidacaoMTR.as_view()),
    path('rascunhos/<uuid:id>/revisoes/',v.RevisaoMTR.as_view()), path('rascunhos/<uuid:id>/intencoes/',v.PreparacaoMTR.as_view()),
    path('intencoes/<uuid:id>/',v.IntencaoMTR.as_view()), path('intencoes/<uuid:id>/enviar/',v.EnvioMTR.as_view()),
    path('intencoes/<uuid:id>/reconciliacoes/',v.ReconciliacaoMTR.as_view()), path('comandos/<uuid:chave>/',v.ConsultaReciboMTR.as_view()),
    path('emissao-real/',v.EmissaoRealBloqueadaMTR.as_view()),
]
