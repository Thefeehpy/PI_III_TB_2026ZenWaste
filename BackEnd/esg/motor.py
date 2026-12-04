"""Indicadores de declarações ambientais, sem inferir destinação comprovada."""

from collections import Counter
from datetime import timedelta
from decimal import Decimal, localcontext


VERSAO_METODOLOGICA = 'zenwaste-declaracoes-v1'


def _soma(valores):
    return sum(valores, Decimal('0'))


def _numero(valor):
    return format(valor, 'f') if valor is not None else None


def _cobertura(numerador, denominador):
    if not denominador:
        return None
    return _numero((Decimal(numerador) * 100 / Decimal(denominador)).quantize(Decimal('0.01')))


def _agregar(registros):
    meses, categorias, duplicatas = {}, {}, Counter()
    massas, evitados, transportes = [], [], []
    com_evitado = com_transporte = 0
    for registro in registros:
        massa = Decimal(registro['quantidade_kg'])
        massas.append(massa)
        mes = registro['data'][:7]
        meses[mes] = meses.get(mes, Decimal('0')) + massa
        categoria = registro['categoria']
        categorias[categoria] = categorias.get(categoria, Decimal('0')) + massa
        # Igualdade dos campos sinaliza revisão; não prova duplicidade e não exclui registros.
        chave = (registro['produto'], registro['data'], massa,
                 registro['destino'].strip().casefold(), registro['referencia'].strip().casefold())
        duplicatas[chave] += 1
        if registro['co2_evitado_kg'] is not None and registro['fonte_evitado'].strip():
            evitados.append(Decimal(registro['co2_evitado_kg']))
            com_evitado += 1
        if registro['co2_transporte_kg'] is not None and registro['fonte_transporte'].strip():
            transportes.append(Decimal(registro['co2_transporte_kg']))
            com_transporte += 1
    return {
        'massa': _soma(massas), 'quantidade': len(registros),
        'evitado': _soma(evitados) if evitados else None,
        'transporte': _soma(transportes) if transportes else None,
        'com_evitado': com_evitado, 'com_transporte': com_transporte,
        'meses': meses, 'categorias': categorias,
        'possiveis_duplicatas': sum(n - 1 for n in duplicatas.values() if n > 1),
    }


def periodo_anterior(inicio, fim):
    """Um intervalo anterior de igual duração, inclusive os dois limites."""
    if not inicio or not fim:
        return None
    duracao = (fim - inicio).days + 1
    try:
        anterior_fim = inicio - timedelta(days=1)
        return anterior_fim - timedelta(days=duracao - 1), anterior_fim
    except OverflowError:
        return None


def construir_analise(registros, anteriores=None, intervalo_anterior=None):
    """Produz projeção reproduzível a partir de registros já filtrados pela empresa."""
    with localcontext() as contexto:
        contexto.prec = 50
        atual = _agregar(registros)
        anterior = _agregar(anteriores) if anteriores is not None else None
        comparacao = None
        if anterior is not None and intervalo_anterior:
            diferenca = atual['massa'] - anterior['massa']
            percentual = None
            if anterior['massa']:
                percentual = _numero((diferenca * 100 / anterior['massa']).quantize(Decimal('0.01')))
            comparacao = {
                'inicio': intervalo_anterior[0].isoformat(), 'fim': intervalo_anterior[1].isoformat(),
                'massa_kg': _numero(anterior['massa']), 'variacao_kg': _numero(diferenca),
                'variacao_percentual': percentual,
            }
        indicadores = [
            {'id': 'massa_declarada', 'nome': 'Reaproveitamento declarado', 'valor': _numero(atual['massa']), 'unidade': 'kg',
             'natureza': 'declaracao', 'fonte': 'Registros de reaproveitamento informados pela empresa',
             'formula': 'Soma das quantidades declaradas no período',
             'limite': 'Não comprova destinação, tratamento ou quantidade total gerada.'},
            {'id': 'emissao_evitada', 'nome': 'Emissões evitadas estimadas', 'valor': _numero(atual['evitado']), 'unidade': 'kg CO₂e',
             'natureza': 'estimativa', 'fonte': 'Fatores e fontes declarados por registro',
             'formula': 'Soma de massa (kg) × fator (kg CO₂e/kg)',
             'limite': 'Estimativa parcial, separada do inventário corporativo de emissões.'},
            {'id': 'emissao_transporte', 'nome': 'Emissões de transporte estimadas', 'valor': _numero(atual['transporte']), 'unidade': 'kg CO₂e',
             'natureza': 'estimativa', 'fonte': 'Distâncias e fatores declarados por registro',
             'formula': 'Soma de massa (t) × distância (km) × fator (kg CO₂e/t.km)',
             'limite': 'Somente registros com informações completas e fonte; não representa toda a operação.'},
        ]
        return {
            'versao_metodologica': VERSAO_METODOLOGICA,
            'indicadores': indicadores,
            'cobertura': {
                'registros': atual['quantidade'], 'com_fator_evitado': atual['com_evitado'],
                'percentual_fator_evitado': _cobertura(atual['com_evitado'], atual['quantidade']),
                'com_fator_transporte': atual['com_transporte'],
                'percentual_fator_transporte': _cobertura(atual['com_transporte'], atual['quantidade']),
                'possiveis_duplicatas': atual['possiveis_duplicatas'],
            },
            'evolucao_mensal': [{'mes': mes, 'quantidade_kg': _numero(valor)} for mes, valor in sorted(atual['meses'].items())],
            'categorias': [{'nome': nome, 'quantidade_kg': _numero(valor)} for nome, valor in sorted(atual['categorias'].items())],
            'comparacao': comparacao,
            'indisponiveis': [
                {'id': 'destinacao_comprovada', 'nome': 'Destinação comprovada', 'motivo': 'Não há evidência de tratamento final estruturada e validada.'},
                {'id': 'circularidade', 'nome': 'Taxa de circularidade', 'motivo': 'O total de resíduos gerados não está disponível como denominador.'},
                {'id': 'financeiro', 'nome': 'Valor recuperado comprovado', 'motivo': 'A comprovação financeira de produção depende de integração posterior.'},
                {'id': 'social', 'nome': 'Indicadores sociais', 'motivo': 'Os dados sociais necessários ainda não estão disponíveis.'},
                {'id': 'governanca', 'nome': 'Cobertura documental', 'motivo': 'A elegibilidade e as evidências documentais ainda precisam de contratos validados.'},
            ],
            'limitacoes': [
                'As informações são declarações e fatores informados pela empresa; origem e evidências não são verificadas automaticamente.',
                'Possíveis duplicatas são sinalizadas para revisão, sem exclusão automática.',
                'Não são inferidos reaproveitamento comprovado, conformidade legal ou certificação ESG.',
            ],
        }
