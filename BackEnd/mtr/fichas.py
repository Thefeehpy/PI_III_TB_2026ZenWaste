"""Fichas declaradas pela empresa: conveniencia, sem aprovar ou enviar um MTR."""
from rest_framework import serializers
from rest_framework.response import Response
from mtr.models import FichaResiduoMTR
from mtr.views import VisaoMTR
from mtr.serializers import ContratoMTR
from mtr import servicos_mvp as s, operacional
from mtr.sigor_contrato import inteiro

CAMPOS = {'resCodigoIbama', 'origem_codigo', *operacional.TIPOS.values()}


def dto(f):
    return {'id':f.pk, 'nome':f.nome, 'dados':f.dados, 'descricoes':f.descricoes,
        'fonte_catalogo':f.fonte, 'evidencia_classificacao':f.evidencia_classificacao}


class EntradaFicha(ContratoMTR):
    rascunho_id = serializers.UUIDField()
    versao = serializers.IntegerField(min_value=1)
    nome = serializers.CharField(max_length=120)


def salvar(empresa, entrada):
    r = s.rascunho_da_empresa(empresa, entrada['rascunho_id'], True)
    s.versao(r, entrada['versao'])
    contexto = operacional._contexto(r.contexto)
    if r.ambiente != 'HOMOLOGACAO' or contexto['dados_simulados'] or not operacional._catalogo(r):
        raise s.ErroMTR('FICHA_INVALIDA', 'Selecione um resíduo do catálogo e confira os dados de homologação.', 422)
    try:
        for campo in operacional.TIPOS.values():
            inteiro(r.dados.get(campo))
            if not contexto['descricoes'].get(campo): raise ValueError()
        if not contexto['fonte_catalogo'] or not contexto['evidencia_classificacao']: raise ValueError()
        validacao = operacional.validar(r)['pendencias']
        if set(validacao) & CAMPOS or 'evidencia_classificacao' in validacao: raise ValueError()
    except ValueError:
        raise s.ErroMTR('FICHA_INCOMPLETA', 'Confira códigos, descrições, fonte e comprovante da classificação antes de salvar a ficha.', 422) from None
    f, _ = FichaResiduoMTR.objects.update_or_create(empresa=empresa, nome=entrada['nome'], defaults={
        'dados':{k:r.dados[k] for k in CAMPOS}, 'descricoes':contexto['descricoes'],
        'fonte':contexto['fonte_catalogo'], 'evidencia_classificacao':contexto['evidencia_classificacao']})
    s.evento(r, 'ficha_residuo_salva', ficha_id=f.pk, classificacao_declarada=True)
    return dto(f), 200


class FichasMTR(VisaoMTR):
    def get(self, request):
        return Response({'resultados':[dto(f) for f in FichaResiduoMTR.objects.filter(empresa=self.empresa).order_by('nome')]})

    def post(self, request):
        entrada = self.entrada(EntradaFicha)
        return self.comando('salvar-ficha-residuo', entrada, lambda: salvar(self.empresa, entrada))
