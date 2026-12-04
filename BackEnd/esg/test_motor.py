from datetime import date
from decimal import Decimal
from unittest import TestCase

from esg.motor import construir_analise, periodo_anterior


def registro(**alteracoes):
    dados = {
        'id': '1', 'produto': 1, 'data': '2026-11-10', 'quantidade_kg': '2.500',
        'categoria': 'Papel', 'destino': 'Destino', 'referencia': 'DOC-1',
        'co2_evitado_kg': '0.000000001', 'fonte_evitado': 'Fonte A',
        'co2_transporte_kg': '0.2', 'fonte_transporte': 'Fonte B',
    }
    return {**dados, **alteracoes}


class MotorESGTests(TestCase):
    def test_precision_coverage_and_months(self):
        dados = construir_analise([
            registro(),
            registro(id='2', data='2026-12-01', quantidade_kg='999999999.999',
                     co2_evitado_kg=None, fonte_evitado='', co2_transporte_kg=None, fonte_transporte=''),
        ])
        indicadores = {item['id']: item for item in dados['indicadores']}
        self.assertEqual(Decimal(indicadores['massa_declarada']['valor']), Decimal('1000000002.499'))
        self.assertEqual(indicadores['emissao_evitada']['valor'], '0.000000001')
        self.assertEqual(dados['cobertura']['percentual_fator_evitado'], '50.00')
        self.assertEqual([item['mes'] for item in dados['evolucao_mensal']], ['2026-11', '2026-12'])

    def test_missing_source_and_empty_data_are_not_reported_as_verified(self):
        dados = construir_analise([registro(fonte_evitado='', fonte_transporte='')])
        self.assertIsNone(dados['indicadores'][1]['valor'])
        self.assertIsNone(dados['indicadores'][2]['valor'])
        self.assertEqual(dados['cobertura']['percentual_fator_evitado'], '0.00')
        vazio = construir_analise([])
        self.assertIsNone(vazio['cobertura']['percentual_fator_evitado'])
        self.assertIsNone(vazio['indicadores'][1]['valor'])
        self.assertEqual(vazio['indicadores'][0]['valor'], '0')

    def test_suspected_duplicates_are_flagged_not_discarded(self):
        dados = construir_analise([registro(), registro(id='2', destino=' destino ', referencia='doc-1')])
        self.assertEqual(dados['cobertura']['possiveis_duplicatas'], 1)
        self.assertEqual(Decimal(dados['indicadores'][0]['valor']), Decimal('5'))

    def test_comparison_uses_equal_inclusive_period_and_zero_denominator(self):
        intervalo = periodo_anterior(date(2026, 3, 1), date(2026, 3, 10))
        self.assertEqual(intervalo, (date(2026, 2, 19), date(2026, 2, 28)))
        dados = construir_analise([registro()], [], intervalo)
        self.assertEqual(dados['comparacao']['variacao_kg'], '2.500')
        self.assertIsNone(dados['comparacao']['variacao_percentual'])
        self.assertIsNone(periodo_anterior(date.min, date.min))
