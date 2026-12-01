from datetime import date
from decimal import Decimal
from io import BytesIO
from zipfile import ZIP_DEFLATED, ZipFile

from django.test import SimpleTestCase

from mercado.referencias.contratos import FalhaImportacao
from mercado.referencias.parsers import parse_pink, parse_ptax
from .fixtures import fechamento, pink, ptax


class ParsersTestes(SimpleTestCase):
    def test_pink_aba_nome_unidade_proveniencia_e_decimal(self):
        lote = parse_pink(pink())
        self.assertEqual(len(lote.pontos), 4)
        self.assertEqual(lote.pontos[0].valor, Decimal("100"))
        self.assertEqual(lote.pontos[0].publicado_em, date(2026, 6, 3))
        self.assertEqual(lote.pontos[-1].fim, date(2026, 6, 1))
        self.assertFalse(any(s.publicacao_habilitada for s in lote.definicoes))
        self.assertTrue(all(s.moeda_original == "USD" and s.unidade_original == "USD/mt" for s in lote.definicoes))

    def test_t11_marcadores_e_mes_omitido_sao_lacunas(self):
        lote = parse_pink(pink([("2026M03", 100, "…"), ("2026M05", "...", None)]))
        self.assertEqual(len(lote.pontos), 6)
        self.assertEqual(sum(p.valor is None for p in lote.pontos), 5)
        self.assertEqual([p.inicio.month for p in lote.pontos], [3, 3, 4, 4, 5, 5])

    def test_contrato_e_dados_invalidos_rejeitam_lote(self):
        for kwargs in ({"unidade": "($/dmtu)"}, {"formula": True}, {"especificacao": "metal reciclado"},
                       {"atribuicao": "origem desconhecida"}, {"linhas": [("2026M05", -1, 2)]},
                       {"linhas": [("2026M05", "sem informacao", 2)]},
                       {"linhas": [("2026M05", 1, 2), ("2026M05", 3, 4)]},
                       {"linhas": [("2026M06", 1, 2)]}):
            with self.subTest(kwargs=kwargs), self.assertRaises(FalhaImportacao):
                parse_pink(pink(**kwargs))

    def test_t13_zip_html_expansao_e_entidades(self):
        for conteudo in (b"<html>erro</html>", self._zip("a.xml", b"x" * 200000),
                         self._zip("a.xml", b'<!DOCTYPE x [<!ENTITY e "x">]>'),
                         self._zip("xl/externalLinks/a.xml", b"x")):
            with self.subTest(tamanho=len(conteudo)), self.assertRaises(FalhaImportacao):
                parse_pink(conteudo)

    @staticmethod
    def _zip(nome, valor):
        memoria = BytesIO()
        with ZipFile(memoria, "w", ZIP_DEFLATED) as arquivo:
            arquivo.writestr(nome, valor)
        return memoria.getvalue()

    def test_ptax_apenas_venda_fechamento_e_datas_economicas(self):
        dados = ptax([fechamento(venda=9, boletim="Abertura"), fechamento(venda=5.12345, compra=4.9)])
        lote = parse_ptax(dados, date(2026, 5, 1), date(2026, 5, 5))
        self.assertEqual([p.valor for p in lote.pontos], [None, None, None, Decimal("5.12345"), None])
        self.assertIsNone(lote.pontos[3].publicado_em)
        self.assertEqual(dict(lote.pontos[3].metadados)["data_hora_fonte"], "2026-05-04 13:05:00.123456")

    def test_ptax_rejeita_paginas_datas_duplicatas_moeda_e_valores(self):
        invalidos = [b'{"value":[],"@odata.nextLink":"https://exemplo.test"}',
                     b'{"value":[],"value":[]}', ptax([fechamento(), fechamento()]),
                     ptax([fechamento("2026-04-30")]), ptax([fechamento(venda=0)]),
                     ptax([fechamento(venda=float("nan"))]), ptax([fechamento(paridade=2)]),
                     ptax([{"cotacaoVenda": 5, "dataHoraCotacao": "2026-05-04"}])]
        for dados in invalidos:
            with self.subTest(dados=dados[:60]), self.assertRaises(FalhaImportacao):
                parse_ptax(dados, date(2026, 5, 1), date(2026, 5, 5))
