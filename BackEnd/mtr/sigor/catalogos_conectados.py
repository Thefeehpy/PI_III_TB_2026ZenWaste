"""Consulta restrita de catalogos pela conexao da geradora, sem emissao."""
from hashlib import sha256
from django.core.cache import cache
from django.conf import settings
from rest_framework.response import Response
from mtr.views import VisaoMTR
from mtr import servicos_mvp as s
from mtr.sigor.conexao import configurada, opcao, falha_conexao
from mtr.sigor.envio_interface import conexao_da_geradora, credencial
from mtr.sigor.leitura import ClienteSIGORLeitura, TransporteHTTPSHomologacao, Operacao, validar_operacao
from mtr.sigor.catalogos import normalizar_catalogo
from mtr.sigor.privacidade import ErroSeguro

PERMITIDAS = {o.value:o for o in [Operacao.UNIDADES_MEDIDA, Operacao.TRATAMENTOS,
    Operacao.ESTADOS_FISICOS, Operacao.CLASSES_POR_RESIDUO, Operacao.ACONDICIONAMENTOS_POR_ESTADO]}


class CatalogoConectado(VisaoMTR):
    def get(self, request, id, operacao):
        r = s.rascunho_da_empresa(self.empresa, id)
        if r.ambiente != 'HOMOLOGACAO' or r.contexto.get('dados_simulados'):
            raise s.ErroMTR('SOMENTE_HOMOLOGACAO', 'Use um manifesto preparado para homologação.', 422)
        if operacao not in PERMITIDAS or set(request.query_params) - {'parametro'}:
            raise s.ErroMTR('OPERACAO_INVALIDA', 'Selecione um catálogo disponível.', 400)
        op = PERMITIDAS[operacao]
        parametro = request.query_params.get('parametro')
        try: validar_operacao(op, parametro)
        except ErroSeguro:
            raise s.ErroMTR('PARAMETRO_INVALIDO', 'Selecione primeiro o resíduo ou estado físico correspondente.', 400) from None
        if not configurada():
            raise s.ErroMTR('CONEXAO_INDISPONIVEL', 'Conecte o SIGOR da geradora para consultar as opções.', 422)
        c = conexao_da_geradora(r)
        chave = 'mtr-catalogo:' + sha256(f'{c.pk}:{c.verificada_em}:{c.segredo_cifrado}:{operacao}:{parametro}'.encode()).hexdigest()
        resultado = cache.get(chave)
        if resultado is None:
            cliente = None
            try:
                factory = getattr(settings, 'MTR_SIGOR_CONEXAO_TRANSPORTE', None)
                port = factory() if factory else TransporteHTTPSHomologacao(autorizacao_explicita=opcao('MTR_SIGOR_CONEXAO_REDE_AUTORIZADA'))
                if factory and getattr(port, 'rede_real', True) is not False: raise ErroSeguro('REDE_NAO_AUTORIZADA')
                cliente = ClienteSIGORLeitura(credencial(c), port)
                cliente.autenticar()
                itens = cliente.consultar_catalogo(op, parametro=parametro).para_consumo_local_sem_log()
                resultado = {'itens':normalizar_catalogo(operacao, itens), 'fonte':f'API SIGOR-MTR de homologação · {operacao}', 'ambiente':'HOMOLOGACAO'}
                cache.set(chave, resultado, 300)
            except ErroSeguro as e:
                raise falha_conexao(e) from None
            finally:
                if cliente: cliente.fechar()
        return Response(resultado, headers={'Cache-Control':'private, no-store'})
