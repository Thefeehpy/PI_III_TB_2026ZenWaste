from rest_framework.response import Response
from mtr.views import VisaoMTR, LimiteSessaoOperador
from mtr import destinadora as s
from mtr import destinadora_contrato as c
from mtr.servicos_mvp import ErroMTR


class PerfisAmbientais(VisaoMTR):
    def get(self, request):
        return Response(s.perfis(self.empresa), headers={'Cache-Control': 'no-store'})


class ListaRecebimentos(VisaoMTR):
    def get(self, request):
        from uuid import UUID
        try:
            id = UUID(request.query_params.get('vinculo_id', ''))
        except ValueError:
            raise ErroMTR('UNIDADE_NECESSARIA', 'Selecione a unidade destinadora.', 400) from None
        busca = request.query_params.get('busca', '')
        if len(busca) > 32 or (busca and not busca.isascii()) or (busca and not busca.isdigit()):
            raise ErroMTR('NUMERO_INVALIDO', 'Pesquise pelo número do MTR.', 400)
        return Response(s.listar(self.empresa, id, busca), headers={'Cache-Control': 'no-store'})


class TratamentosRecebimento(VisaoMTR):
    throttle_classes = [LimiteSessaoOperador]

    def get(self, request):
        from uuid import UUID
        from mtr.sigor.catalogos import normalizar_catalogo
        from mtr.sigor.envio_interface import credencial
        from mtr.sigor.privacidade import ErroSeguro
        try:
            id = UUID(request.query_params.get('vinculo_id', ''))
        except ValueError:
            raise ErroMTR('UNIDADE_NECESSARIA', 'Selecione uma unidade válida.', 400) from None
        v = s.autorizar_unidade(self.empresa, id)
        try:
            itens = s.porta().tratamentos(credencial(s.conexao(self.empresa, v)))
            return Response({'itens': normalizar_catalogo('tratamentos', itens)}, headers={'Cache-Control': 'no-store'})
        except ErroSeguro:
            raise ErroMTR('CATALOGO_INDISPONIVEL', 'Catálogo SIGOR indisponível. Nenhum dado foi alterado.', 502) from None


class ConsultaManifesto(VisaoMTR):
    throttle_classes = [LimiteSessaoOperador]

    def post(self, request):
        # Consulta externa é leitura; importação local é única por empresa/unidade/número.
        data = self.entrada(c.ConsultaDestinadora)
        body, status = s.consultar(self.empresa, data)
        return Response(body, status=status, headers={'Cache-Control': 'no-store'})


class DetalheRecebimento(VisaoMTR):
    def get(self, request, id):
        return Response(s.detalhe(s.obter(self.empresa, id)), headers={'Cache-Control': 'no-store'})

    def patch(self, request, id):
        data = self.entrada(c.SalvarRecebimento)
        op = self.operador('pode_revisar')
        return self.comando(f'dest-salvar:{id}', data, lambda: s.salvar(self.empresa, id, data, op), op,
            conferir=lambda: s.obter(self.empresa, id, True))


class RevisaoRecebimento(VisaoMTR):
    def post(self, request, id):
        data = self.entrada(c.RevisarRecebimento)
        body, status = s.revisar(self.empresa, id, data, self.operador('pode_revisar'), request.headers.get('Idempotency-Key'))
        return Response(body, status=status)


class IntencaoRecebimento(VisaoMTR):
    def post(self, request, id):
        data = self.entrada(c.ConfirmarRecebimento)
        op = self.operador('pode_autorizar')
        return self.comando(f'dest-preparar:{id}', data, lambda: s.preparar(self.empresa, id, data, op), op,
            conferir=lambda: s.obter(self.empresa, id, True))


class EnvioRecebimento(VisaoMTR):
    throttle_classes = [LimiteSessaoOperador]

    def post(self, request, id):
        if not request.is_secure():
            raise ErroMTR('HTTPS_NECESSARIO', 'Use HTTPS para confirmar o recebimento.', 400)
        data = self.entrada(c.ConfirmarRecebimento)
        body, status = s.enviar(self.empresa, id, data, self.operador('pode_autorizar'), request.headers.get('Idempotency-Key'))
        return Response(body, status=status)


class ConciliacaoRecebimento(VisaoMTR):
    def post(self, request, id):
        if request.data:
            raise ErroMTR('CAMPO_NAO_PERMITIDO', 'A conciliação não aceita alteração de dados.', 400)
        body, status = s.conciliar(self.empresa, id, self.operador('pode_autorizar'))
        return Response(body, status=status)
