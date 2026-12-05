"""Fixtures sintéticas: estes testes não comprovam negociações ou pagamentos reais."""
from dataclasses import FrozenInstanceError, replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_DOWN, localcontext
import json
from pathlib import Path
import random
import subprocess
import sys
import unittest

from mercado.intelligence import DadoInvalido, Grupo, Operacao, analisar, arredondar_exibicao, normalizar

D = Decimal
AGORA = datetime.fromisoformat('2026-12-01T12:00:00-03:00')
GRUPO = Grupo('fixture:empresa-a:compras:negociacoes', 'PEAD', 'BRL', 'kg')


def fato(id='a', dias=1, preco='110', quantidade='2', grupo=GRUPO, instante=None):
    return Operacao(id, grupo, instante or AGORA - timedelta(days=dias), preco, quantidade)


def amostra(preco_atual='110', preco_anterior='100', n_atual=10, n_anterior=10):
    return ([fato(f'a{i}', preco=preco_atual) for i in range(n_atual)] +
            [fato(f'b{i}', dias=40, preco=preco_anterior, quantidade='3') for i in range(n_anterior)])


class TestesMotorIntelligence(unittest.TestCase):
    def test_t01_golden_contrato_calculos_e_janelas(self):
        golden = json.loads((Path(__file__).parent / 'testdata/intelligence_v1_golden.json').read_text())
        r = analisar(amostra(), referencia=AGORA)
        i = r.indicadores[0]
        saida = r.para_dict()
        self.assertEqual(saida['metodologia']['codigo'], golden['codigo'])
        self.assertEqual(saida['referencia'], golden['referencia'])
        for nome in ['atual', 'anterior']:
            janela = saida['janela_' + nome]
            metrica = saida['indicadores'][0][nome]
            self.assertEqual({**janela, **{k: metrica[k] for k in ['operacoes', 'media', 'mediana', 'volume']}}, golden[nome])
        self.assertEqual(saida['janela_historico']['inicio'], golden['historico_inicio'])
        self.assertEqual(len(i.historico), golden['pontos_historico'])
        for campo in ['variacao_percentual', 'tendencia', 'situacao_dados']:
            self.assertEqual(saida['indicadores'][0][campo], golden[campo])
        json.dumps(saida, allow_nan=False)

    def test_t02_limites_e_classificacao_antes_do_arredondamento(self):
        for preco, tendencia in [('98', 'estavel'), ('102', 'estavel'), ('97.999999', 'queda'), ('102.000001', 'alta')]:
            with self.subTest(preco=preco):
                i = analisar(amostra(preco), referencia=AGORA).indicadores[0]
                self.assertEqual(i.tendencia, tendencia)
        i = analisar(amostra('102.000001'), referencia=AGORA).indicadores[0]
        self.assertEqual(arredondar_exibicao(i.variacao_percentual), '2.00')
        self.assertEqual(i.tendencia, 'alta')

    def test_t03_nove_em_qualquer_janela_bloqueia_tendencia_sem_apagar_media_conhecida(self):
        for a, b in [(9, 10), (10, 9), (0, 10)]:
            with self.subTest(a=a, b=b):
                i = analisar(amostra(n_atual=a, n_anterior=b), referencia=AGORA).indicadores[0]
                self.assertEqual(i.situacao_dados, 'insuficiente')
                self.assertEqual(i.tendencia, 'indeterminada')
                self.assertIsNone(i.variacao_percentual)
                self.assertEqual(i.atual.media, D('110') if a else None)

    def test_t04_bordas_semiabertas_utc_e_dias_completos(self):
        r = analisar([], referencia=AGORA)
        inicio = r.janela_historico.inicio
        fronteira = r.janela_atual.inicio
        registros = [fato('h', instante=inicio), fato('antes', instante=inicio - timedelta(microseconds=1)),
                     fato('b', instante=r.janela_anterior.inicio), fato('a', instante=fronteira.astimezone(timezone.utc)),
                     fato('ultimo', instante=r.janela_atual.fim - timedelta(microseconds=1)),
                     fato('hoje', instante=r.janela_atual.fim), fato('futuro', instante=AGORA + timedelta(days=1))]
        r = analisar(registros, referencia=AGORA)
        self.assertEqual(r.indicadores[0].atual.operacoes, 2)
        self.assertEqual(r.indicadores[0].anterior.operacoes, 1)
        self.assertEqual(sum(p.metricas.operacoes for p in r.indicadores[0].historico), 4)
        self.assertEqual(r.fora_do_historico, 3)
        utc_antes_da_meia_noite = datetime.fromisoformat('2026-12-01T02:00:00+00:00')
        r = analisar([], referencia=utc_antes_da_meia_noite)
        self.assertEqual(r.janela_atual.fim.date().isoformat(), '2026-11-30')

    def test_t04_inicio_de_dia_com_horario_de_verao_inexistente(self):
        r = analisar([], referencia=datetime.fromisoformat('2018-11-04T12:00:00-02:00'))
        self.assertEqual(r.janela_atual.fim.hour, 1)
        self.assertEqual(r.janela_atual.fim.astimezone(timezone.utc).hour, 3)

    def test_t05_invalidos_sao_rejeitados_com_motivo_sem_vazamento_de_valor(self):
        for valor in ['0', '-1', 'NaN', 'sNaN', 'Infinity', '-Infinity', '', 'invalido', None, True, 1.5, '1e18', '0.0000000000001']:
            for campo in ['preco_unitario', 'quantidade']:
                with self.subTest(valor=valor, campo=campo):
                    r = analisar([replace(fato(), **{campo: valor})], referencia=AGORA, grupos=[GRUPO])
                    self.assertEqual(len(r.rejeicoes), 1)
                    self.assertEqual(r.indicadores[0].situacao_dados, 'indisponivel')
                    self.assertIsNone(r.indicadores[0].atual.media)

    def test_t05_sem_fatos_e_gaps_nao_viram_precos_zero(self):
        r = analisar([], referencia=AGORA, grupos=[GRUPO])
        self.assertEqual(r.indicadores[0].tendencia, 'indeterminada')
        self.assertTrue(all(p.metricas.media is None for p in r.indicadores[0].historico))
        self.assertIsNone(r.indicadores[0].atual.volume)
        self.assertEqual(analisar([], referencia=AGORA).indicadores, ())

    def test_t06_parte_pura_deduplica_operacao_em_varias_tentativas(self):
        r = analisar(amostra() + amostra(), referencia=AGORA)
        self.assertEqual(r.duplicatas_descartadas, 20)
        self.assertEqual(r.indicadores[0].atual.operacoes, 10)
        self.assertEqual(r.indicadores[0].atual.volume, D('20'))

    def test_t06_duplicatas_conflitantes_nao_escolhem_um_preco_arbitrario(self):
        r = analisar([fato(), fato(preco='120')], referencia=AGORA, grupos=[GRUPO])
        self.assertEqual(r.indicadores[0].atual.operacoes, 0)
        self.assertEqual(r.rejeicoes[0].motivo, 'OPERACAO_DUPLICADA_CONFLITANTE')
        self.assertEqual(r.rejeicoes[0].registros, 2)

    def test_t06_versao_invalida_da_mesma_operacao_tambem_bloqueia_a_valida(self):
        r = analisar([fato(), fato(quantidade='0')], referencia=AGORA)
        self.assertFalse(r.indicadores)
        self.assertEqual(len(r.rejeicoes), 2)

    def test_t10_toneladas_normalizam_preco_e_quantidade_sem_alterar_total(self):
        entrada = fato(preco='2800', quantidade='1.5', grupo=replace(GRUPO, unidade='t', moeda='brl'))
        normal = normalizar(entrada)
        self.assertEqual(normal.grupo.unidade, 'kg')
        self.assertEqual(normal.preco_unitario, D('2.8'))
        self.assertEqual(normal.quantidade, D('1500'))
        self.assertEqual(normal.preco_unitario * normal.quantidade, D('4200'))
        r = analisar([entrada, replace(normal, id='outra')], referencia=AGORA)
        self.assertEqual(len(r.indicadores), 1)
        self.assertEqual(r.indicadores[0].atual.operacoes, 2)

    def test_t10_moedas_materiais_grandezas_e_contextos_nao_se_misturam(self):
        grupos = [GRUPO, replace(GRUPO, moeda='USD'), replace(GRUPO, material='PET'),
                  replace(GRUPO, unidade='un'), replace(GRUPO, unidade='m3'), replace(GRUPO, unidade='dmtu'),
                  replace(GRUPO, contexto='fixture:empresa-b:compras:negociacoes'),
                  replace(GRUPO, contexto='fixture:empresa-a:vendas:negociacoes'),
                  replace(GRUPO, qualidade='limpo'), replace(GRUPO, regiao='SP')]
        r = analisar([fato(grupo=g) for g in grupos], referencia=AGORA)
        # IDs iguais em contextos diferentes são válidos; iguais no mesmo contexto são conflito.
        self.assertTrue(r.rejeicoes)
        r = analisar([fato(str(i), grupo=g) for i, g in enumerate(grupos)], referencia=AGORA)
        self.assertEqual(len(r.indicadores), len(grupos))
        self.assertTrue(all(i.atual.operacoes == 1 for i in r.indicadores))

    def test_normalizacao_idempotente_e_limites_apos_conversao(self):
        normal = normalizar(fato(preco='0.000000001', grupo=replace(GRUPO, unidade='t')))
        self.assertEqual(normalizar(normal), normal)
        for preco, quantidade in [('0.000000000001', '1'), ('1', '1000000000000000')]:
            with self.subTest(preco=preco, quantidade=quantidade):
                with self.assertRaisesRegex(DadoInvalido, 'NUMERO_FORA_DOS_LIMITES'):
                    normalizar(fato(preco=preco, quantidade=quantidade, grupo=replace(GRUPO, unidade='t')))

    def test_dimensao_exigida_ausente_bloqueia_comparacao_sem_inventar_regiao(self):
        r = analisar(amostra(), referencia=AGORA, dimensoes_exigidas=['regiao'])
        i = r.indicadores[0]
        self.assertEqual(i.situacao_dados, 'nao_comparavel')
        self.assertEqual(i.atual.operacoes, 10)
        self.assertIsNone(i.atual.media)
        self.assertIsNone(i.variacao_percentual)
        self.assertIsNone(i.grupo.regiao)

    def test_media_aritmetica_difere_da_ponderada_e_mediana_separada(self):
        i = analisar([fato('1', preco='10', quantidade='100'), fato('2', preco='20', quantidade='1'), fato('3', preco='90', quantidade='1')], referencia=AGORA).indicadores[0]
        self.assertEqual(i.atual.media, D('40'))
        self.assertEqual(i.atual.mediana, D('20'))
        self.assertEqual(i.atual.volume, D('102'))

    def test_atipico_iqr_inclusivo_sinalizado_sem_remocao(self):
        ops = [fato(str(i), preco=str(i)) for i in range(1, 10)] + [fato('atipico', preco='100')]
        i = analisar(ops, referencia=AGORA).indicadores[0]
        self.assertEqual(i.atual.atipicas, ('atipico',))
        self.assertEqual(i.atual.media, D('14.5'))
        self.assertEqual(i.atual.mediana, D('5.5'))
        self.assertEqual(i.atual.operacoes, 10)
        menor = analisar(ops[:8] + ops[-1:], referencia=AGORA).indicadores[0]
        self.assertEqual(menor.atual.atipicas, ())

    def test_contexto_decimal_ambiente_nao_muda_resultado_ou_estado_global(self):
        esperado = analisar(amostra('102.000001'), referencia=AGORA).para_dict()
        with localcontext() as contexto:
            contexto.prec = 2
            contexto.rounding = ROUND_DOWN
            self.assertEqual(analisar(amostra('102.000001'), referencia=AGORA).para_dict(), esperado)
            self.assertEqual(contexto.prec, 2)
            self.assertEqual(contexto.rounding, ROUND_DOWN)

    def test_resultado_e_dtos_imutaveis_e_ordem_dos_fatos_irrelevante(self):
        ops = amostra()
        esperado = analisar(ops, referencia=AGORA)
        random.Random(42).shuffle(ops)
        self.assertEqual(analisar(ops, referencia=AGORA), esperado)
        with self.assertRaises(FrozenInstanceError):
            esperado.indicadores = ()

    def test_validacao_de_contrato_e_timezone_obrigatorio(self):
        for entrada in [fato(instante=datetime(2026, 11, 1)), fato(grupo=replace(GRUPO, unidade='desconhecida')), fato(grupo=replace(GRUPO, contexto='')), fato(grupo=replace(GRUPO, moeda='R$')), fato(id='')]:
            with self.subTest(entrada=entrada):
                self.assertEqual(len(analisar([entrada], referencia=AGORA).rejeicoes), 1)
        with self.assertRaises(DadoInvalido):
            analisar([], referencia=datetime(2026, 12, 1))
        with self.assertRaises(DadoInvalido):
            analisar([], referencia=AGORA, dimensoes_exigidas=['cpf'])

    def test_exibicao_round_half_up_sem_mudar_fatos(self):
        self.assertEqual(arredondar_exibicao(D('1.005')), '1.01')
        self.assertIsNone(arredondar_exibicao(None))
        with self.assertRaises(DadoInvalido):
            arredondar_exibicao(D('Infinity'))

    def test_motor_importavel_sem_django_sdk_ou_conexoes(self):
        script = '''
import builtins, socket
original = builtins.__import__
def importar(nome, *args, **kwargs):
    if nome.split('.')[0] in {'django', 'psycopg2', 'google', 'dotenv', 'httpx', 'gemini_api'}:
        raise AssertionError('Dependencia proibida: ' + nome)
    return original(nome, *args, **kwargs)
builtins.__import__ = importar
socket.socket.connect = lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError('Rede proibida'))
from mercado.intelligence import analisar
from datetime import datetime, timezone
assert analisar([], referencia=datetime(2026, 12, 1, tzinfo=timezone.utc)).indicadores == ()
'''
        subprocess.run([sys.executable, '-B', '-c', script], check=True, capture_output=True, text=True, cwd=Path(__file__).resolve().parents[1])
