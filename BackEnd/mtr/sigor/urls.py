from django.urls import path
from mtr.sigor import http as v
from mtr.sigor.http_leituras import PDFEnsaioIndependente
from mtr.sigor.conexao import ConexaoSIGORView, RevogarConexaoSIGORView
from mtr.sigor.envio_interface import EstadoEnvioInterface, PreparacaoEnvioInterface, EnvioInterface, ConsultaEnvioInterface
from mtr import destinadora_views as dest
from mtr.sigor.catalogos_conectados import CatalogoConectado

urlpatterns=[
    path('rascunhos/<uuid:id>/catalogos/<slug:operacao>/',CatalogoConectado.as_view()),
    path('perfis-ambientais/', dest.PerfisAmbientais.as_view()),
    path('destinadora/recebimentos/', dest.ListaRecebimentos.as_view()),
    path('destinadora/consultar/', dest.ConsultaManifesto.as_view()),
    path('destinadora/tratamentos/', dest.TratamentosRecebimento.as_view()),
    path('destinadora/recebimentos/<uuid:id>/', dest.DetalheRecebimento.as_view()),
    path('destinadora/recebimentos/<uuid:id>/revisar/', dest.RevisaoRecebimento.as_view()),
    path('destinadora/recebimentos/<uuid:id>/preparar/', dest.IntencaoRecebimento.as_view()),
    path('destinadora/recebimentos/<uuid:id>/enviar/', dest.EnvioRecebimento.as_view()),
    path('destinadora/recebimentos/<uuid:id>/conciliar/', dest.ConciliacaoRecebimento.as_view()),
    path('conexao/', ConexaoSIGORView.as_view()),
    path('conexao/<uuid:id>/revogar/', RevogarConexaoSIGORView.as_view()),
    path('rascunhos/<uuid:id>/envio-hml/', EstadoEnvioInterface.as_view()),
    path('rascunhos/<uuid:id>/envio-hml/preparar/', PreparacaoEnvioInterface.as_view()),
    path('rascunhos/<uuid:id>/envio-hml/enviar/', EnvioInterface.as_view()),
    path('rascunhos/<uuid:id>/envio-hml/consultar/', ConsultaEnvioInterface.as_view()),
    path('rascunhos/<uuid:id>/diagnostico/',v.DiagnosticoCenarioSIGOR.as_view()),
    path('contratos/',v.ContratosSIGOR.as_view()),
    path('vinculos/',v.VinculosSIGOR.as_view()),
    path('vinculos/<uuid:id>/revogacao/',v.RevogacaoSIGOR.as_view()),
    path('catalogos/referencia-operador/',v.ReferenciaOperadorSIGOR.as_view()),
    path('leituras/<slug:operacao>/',v.ConsultaSIGOR.as_view()),
    path('capturas/<uuid:id>/',v.CapturasSIGOR.as_view()),
    path('rascunhos/<uuid:id>/revisoes/',v.RevisaoSIGOR.as_view()),
    path('rascunhos/<uuid:id>/preparacoes/',v.PreparacaoSIGOR.as_view()),
    path('despachos/<uuid:id>/',v.DetalheDespachoSIGOR.as_view()),
    path('despachos/<uuid:id>/pdf-ensaio/',PDFEnsaioIndependente.as_view()),
    path('despachos/<uuid:id>/executar-simulacao/',v.ExecutarSimulacaoSIGOR.as_view()),
    path('despachos/<uuid:id>/reconciliacoes/',v.ReconciliacaoSIGOR.as_view()),
    path('despachos/<uuid:id>/conferencias-comerciais/',v.ConferenciaComercialSIGOR.as_view()),
    path('despachos/<uuid:id>/solicitacoes-emissao/',v.SolicitacaoEmissaoSIGOR.as_view()),
    path('despachos/<uuid:id>/emitir/',v.EmissaoGovernamentalSIGOR.as_view()),
]
