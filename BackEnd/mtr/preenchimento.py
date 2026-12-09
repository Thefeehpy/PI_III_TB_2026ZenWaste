"""Reaproveitamento comercial e ambiental; nenhuma leitura chama o SIGOR."""
from decimal import Decimal
from django.db.models import Q
from django.utils import timezone
from mtr import servicos_mvp as s
from mtr.models import VinculoAmbientalSIGOR, RevogacaoVinculoSIGOR, RevisaoAmbientalSIGOR
from mtr.sigor import ambiental as a
from mtr.sigor_contrato import ErroContratoMTR, identificador, inteiro, quantidade

PREFIXOS = {'GERADOR': 'gerador', 'TRANSPORTADOR': 'transportador', 'DESTINADOR': 'destinador'}

# Códigos do catálogo SIGOR HML verificado e unidades do cadastro comercial.
# Fatores normalizam em kg, litro ou unidade. Não há conversão entre dimensões.
KG = ('massa', Decimal('1'))
TONELADA = ('massa', Decimal('1000'))
LITRO = ('volume', Decimal('1'))
METRO_CUBICO = ('volume', Decimal('1000'))
UNIDADE = ('contagem', Decimal('1'))
UNIDADES_SIGOR = {1: UNIDADE, 2: KG, 3: TONELADA, 20: METRO_CUBICO, 21: LITRO}
UNIDADES_COMERCIAIS = {
    'kg': KG, 't': TONELADA, 'ton': TONELADA, 'l': LITRO,
    'm3': METRO_CUBICO, 'm³': METRO_CUBICO, 'un': UNIDADE,
}


def comparar_quantidade(r):
    if not r.frete_id or r.ambiente != 'HOMOLOGACAO':
        return 'NAO_APLICAVEL'
    try:
        codigo = inteiro(r.dados.get('uniCodigo'))
        valor = quantidade(r.dados.get('marQuantidade'))
    except ErroContratoMTR:
        return 'PENDENTE'
    if r.contexto.get('dados_simulados') and codigo == 9001:
        # As fixtures antigas não têm dimensão física e nunca são transmissíveis.
        return 'SIMULACAO'
    comercial = UNIDADES_COMERCIAIS.get(r.frete.unidade.strip().lower())
    ambiental = UNIDADES_SIGOR.get(codigo)
    if comercial is None or ambiental is None:
        return 'EQUIVALENCIA_DESCONHECIDA'
    if comercial[0] != ambiental[0]:
        return 'DIMENSOES_INCOMPATIVEIS'
    normalizado = valor * ambiental[1]
    if normalizado != r.frete.quantidade * comercial[1]:
        return 'QUANTIDADE_DIVERGENTE'
    if (ambiental[0] == 'massa' and r.frete.peso_toneladas is not None
            and normalizado > r.frete.peso_toneladas * TONELADA[1]):
        return 'CAPACIDADE_DIVERGENTE'
    return 'EQUIVALENTE'


DIVERGENCIAS = {'EQUIVALENCIA_DESCONHECIDA', 'DIMENSOES_INCOMPATIVEIS',
                'QUANTIDADE_DIVERGENTE', 'CAPACIDADE_DIVERGENTE'}


def quantidade_divergente(r):
    return comparar_quantidade(r) in DIVERGENCIAS


def exigir_quantidade_regularizada(r):
    if r.frete_id and comparar_quantidade(r) != 'EQUIVALENTE':
        raise s.ErroMTR('QUANTIDADE_EXIGE_REGULARIZACAO',
            'Regularize a quantidade, a unidade ou a capacidade da remessa antes de emitir.', 422)


def conferir_quantidade(r, confirmacoes=None):
    if not quantidade_divergente(r):
        return
    if not r.contexto.get('justificativa_quantidade', '').strip():
        raise s.ErroMTR('JUSTIFICATIVA_QUANTIDADE_NECESSARIA',
            'A quantidade ou unidade ambiental precisa de revisão. Registre a justificativa.', 422)
    if confirmacoes is not None and confirmacoes.get('divergencia_quantidade') is not True:
        raise s.ErroMTR('CONFIRMACAO_DIVERGENCIA_NECESSARIA',
            'Confirme expressamente a divergência de quantidade ou unidade e a justificativa nesta revisão.', 422)


def vinculos_disponiveis(r):
    q = VinculoAmbientalSIGOR.objects.filter(empresa=r.empresa, simulado=False)
    q = q.exclude(pk__in=RevogacaoVinculoSIGOR.objects.values('vinculo_id'))
    q = q.filter(Q(valido_ate__isnull=True) | Q(valido_ate__gt=timezone.now()))
    documentos = {'GERADOR': identificador(r.empresa.cnpj)}
    if r.frete_id:
        documentos['TRANSPORTADOR'] = identificador(r.frete.transportadora.cnpj) if r.frete.transportadora_id else identificador(r.frete.empresa_compradora.cnpj) if r.frete.modalidade == 'retirada_cliente' else ''
    return [a.vinculo_dto(v) for v in q.order_by('papel', 'unidade', 'id')
            if v.papel not in documentos or v.cpf_cnpj == documentos[v.papel]]


def completar(r, dados, contexto):
    """Resolve IDs no servidor; CNPJs comerciais nao sao editaveis pelo browser."""
    dados, contexto = dict(dados), dict(contexto)
    if r.frete_id:
        conhecidos = {'gerador_cnpj': r.frete.empresa_vendedora.cnpj,
                      'transportador_cnpj': r.frete.transportadora.cnpj if r.frete.transportadora_id else r.frete.empresa_compradora.cnpj if r.frete.modalidade == 'retirada_cliente' else ''}
        for campo, valor in conhecidos.items():
            try:
                coincide = not dados.get(campo) or identificador(dados[campo]) == identificador(valor)
            except ValueError:
                coincide = False
            if not coincide:
                raise s.ErroMTR('DADO_COMERCIAL_DIVERGENTE',
                    'Participante diferente do frete. Corrija o cadastro comercial antes de revisar.', 422,
                    pendencias={campo: 'Este documento vem do cadastro vinculado ao frete.'})
            dados[campo] = valor
        if not dados.get('marQuantidade'):
            dados['marQuantidade'] = str(r.frete.quantidade)
    ids = dict(contexto.get('vinculos_reutilizados', {}))
    if r.frete_id:
        candidatos = vinculos_disponiveis(r)
        # Compradora somente e sugerida se JA possui declaracao ambiental.
        for papel, prefixo in PREFIXOS.items():
            if papel in ids:
                continue
            cnpj = dados.get(prefixo + '_cnpj')
            if papel == 'DESTINADOR' and not cnpj:
                cnpj = r.frete.empresa_compradora.cnpj
            compativeis = [v for v in candidatos if v['papel'] == papel and v['cpf_cnpj'] == cnpj
                and (not dados.get(prefixo + '_unidade') or str(v['unidade']) == str(dados[prefixo + '_unidade']))]
            if len(compativeis) == 1:
                ids[papel] = compativeis[0]['id']
    for papel, id in ids.items():
        v = a.obter_vinculo(r.empresa, id, papel)
        prefixo = PREFIXOS[papel]
        if v.simulado:
            raise s.ErroMTR('VINCULO_SIMULADO', 'Selecione cadastro com evidencia, separado das fixtures.', 422)
        if r.frete_id and papel in ('GERADOR', 'TRANSPORTADOR') and v.cpf_cnpj != identificador(dados[prefixo + '_cnpj']):
            raise s.ErroMTR('PARTICIPANTE_DIVERGENTE', 'A unidade nao pertence a parte comercial vinculada.', 422)
        dados.update({prefixo + '_cnpj': v.cpf_cnpj, prefixo + '_unidade': str(v.unidade)})
    if ids:
        contexto['vinculos_reutilizados'] = ids
    return dados, contexto


def projecao(r):
    """GET nao grava nem transforma declaracao empresarial em habilitacao SIGOR."""
    if not r.frete_id:
        return None
    revisao = RevisaoAmbientalSIGOR.objects.filter(rascunho=r, snapshot__versao_rascunho=r.versao).order_by('-criada_em').first()
    fonte = revisao.snapshot['procedencia'] if revisao else s.fonte_comercial(r.empresa, r.frete)
    if revisao:
        return {'campos_comerciais': fonte['campos'], 'dados_sugeridos': revisao.snapshot['dados'],
                'vinculos_selecionados': {p:v['id'] for p,v in revisao.snapshot['vinculos'].items()},
                'vinculos_disponiveis': list(revisao.snapshot['vinculos'].values()), 'pendencias': {},
                'campos_protegidos': ['gerador_cnpj', 'transportador_cnpj'],
                'quantidade_origem': 'Frete.quantidade', 'quantidade_expedida_confirmada': False,
                'divergencia_quantidade': (revisao.snapshot['confirmacoes'].get('divergencia_quantidade', False)
                                          or (r.estado == 'APROVADO' and quantidade_divergente(r))),
                'situacao_quantidade': revisao.snapshot.get('comparacao_quantidade') or comparar_quantidade(r),
                'habilitacao_ambiental_inferida': False}
    try:
        dados, contexto = completar(r, r.dados, r.contexto)
        pendencias = {}
    except (s.ErroMTR, ValueError):
        dados, contexto = r.dados, r.contexto
        pendencias = {'participantes': 'Revise documentos e cadastros ambientais vinculados.'}
    return {'campos_comerciais': fonte['campos'], 'dados_sugeridos': dados,
            'vinculos_selecionados': contexto.get('vinculos_reutilizados', {}),
            'vinculos_disponiveis': vinculos_disponiveis(r), 'pendencias': pendencias,
            'campos_protegidos': ['gerador_cnpj', 'transportador_cnpj'],
            'quantidade_origem': 'Frete.quantidade', 'quantidade_expedida_confirmada': False,
            'divergencia_quantidade': quantidade_divergente(r),
            'situacao_quantidade': comparar_quantidade(r),
            'habilitacao_ambiental_inferida': False}
