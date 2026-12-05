from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal
from io import StringIO
from threading import Barrier
from unittest.mock import patch
import uuid

from django.core.management import call_command
from django.db import DatabaseError, close_old_connections, connection, transaction
from django.test import TransactionTestCase
from django.utils import timezone

from mercado.models import ExecucaoImportacaoMercado as Execucao
from mercado.models import ObservacaoReferenciaMercado as Observacao
from mercado.models import SerieReferenciaMercado as Serie
from mercado.referencias.consultas import (
    CalendarioValidado, comparar_mensal, conversao_mensal_indicativa, historico_serie,
    observacoes_publicaveis, ultimo_lote_valido,
)
from mercado.referencias.contratos import FalhaImportacao, Lote
from mercado.referencias.fontes import CATALOGO_PTAX, PINK, PTAX, SERIES_PINK
from mercado.referencias.importacao import importar
from .fixtures import fechamento, pink, ptax

PARAMETROS = {"inicio": "2026-05-01", "fim": "2026-05-31"}


def importar_pink(conteudo=None):
    return importar(PINK, coletor=lambda *_: conteudo if conteudo is not None else pink())


def importar_ptax(conteudo):
    return importar(PTAX, PARAMETROS, coletor=lambda *_: conteudo)


class PersistenciaTestes(TransactionTestCase):
    def test_t12_reimportacao_idempotente_mesma_fonte_hash_parser(self):
        conteudo = pink()
        a, b = importar_pink(conteudo), importar_pink(conteudo)
        self.assertEqual(a.pk, b.pk)
        self.assertEqual(Execucao.objects.count(), 1)
        self.assertEqual(Observacao.objects.count(), 4)
        self.assertEqual(Serie.objects.count(), 2)
        self.assertEqual(a.status, Execucao.Status.PUBLICADA)
        self.assertEqual(len(a.artefato_sha256), 64)
        self.assertIsNotNone(a.coletado_em.tzinfo)
        self.assertEqual(a.versao_parser, "pink-mensal-v1")

    def test_t11_t12_mesma_url_novo_hash_revisa_historico_inclusive_null(self):
        anterior = importar_pink(pink())
        novo = importar_pink(pink([("2026M04", 105, 200), ("2026M05", "…", 220)]))
        self.assertEqual(anterior.fonte_url, novo.fonte_url)
        self.assertNotEqual(anterior.artefato_sha256, novo.artefato_sha256)
        self.assertEqual(Observacao.objects.count(), 8)
        serie = Serie.objects.get(codigo="aluminum")
        vigentes = list(historico_serie(serie))
        self.assertEqual([p.valor for p in vigentes], [Decimal(105), None])
        self.assertTrue(all(p.revisao == 2 and p.revisao_anterior_id for p in vigentes))
        self.assertEqual(Observacao.objects.filter(execucao=anterior, serie=serie).get(periodo_inicio=date(2026, 5, 1)).valor, 110)
        self.assertEqual(ultimo_lote_valido(PINK).pk, novo.pk)
        self.assertFalse(observacoes_publicaveis(serie).exists())

    def test_t11_ultimo_mes_publicado_vs_anterior_sem_pular_lacuna(self):
        importar_pink(pink([("2026M03", 100, 200), ("2026M05", 110, 220)]))
        resultado = comparar_mensal(Serie.objects.get(codigo="aluminum"))
        self.assertEqual(resultado["atual"].periodo_inicio, date(2026, 5, 1))
        self.assertEqual(resultado["anterior"].periodo_inicio, date(2026, 4, 1))
        self.assertIsNone(resultado["anterior"].valor)
        self.assertIsNone(resultado["variacao_percentual"])

    def test_comparacao_mensal_decimal(self):
        importar_pink()
        resultado = comparar_mensal(Serie.objects.get(codigo="aluminum"))
        self.assertEqual(resultado["variacao_percentual"], Decimal(10))

    def test_mesmo_hash_nova_versao_parser_e_nova_revisao(self):
        conteudo = pink()
        primeira = importar_pink(conteudo)
        with patch("mercado.referencias.importacao.PARSER_PINK", "pink-mensal-v2"):
            segunda = importar_pink(conteudo)
        self.assertNotEqual(primeira.pk, segunda.pk)
        self.assertEqual(primeira.artefato_sha256, segunda.artefato_sha256)
        self.assertEqual(Observacao.objects.count(), 8)

    def test_definicao_com_versao_nova_preserva_a_anterior(self):
        importar_pink()
        from mercado.referencias.parsers import parse_pink
        conteudo = pink([("2026M04", 100, 200), ("2026M05", 130, 260)])
        lote = parse_pink(conteudo)
        nova = replace(SERIES_PINK[0], versao_definicao="sintetica-v2", titulo="Definição sintética revisada")
        with patch("mercado.referencias.importacao.parse_pink", return_value=Lote((nova, SERIES_PINK[1]), lote.pontos)):
            importar_pink(conteudo)
        self.assertEqual(Serie.objects.filter(codigo="aluminum").count(), 2)
        self.assertEqual(Serie.objects.get(codigo="aluminum", versao_definicao=SERIES_PINK[0].versao_definicao).observacoes.count(), 2)

    def test_t12_concorrentes_mesmo_artefato_publicam_uma_vez(self):
        conteudo, barreira = pink(), Barrier(2)

        def executar():
            close_old_connections()
            try:
                def coletor(*_):
                    barreira.wait(timeout=10)
                    return conteudo
                return importar(PINK, coletor=coletor).pk
            finally:
                close_old_connections()

        with ThreadPoolExecutor(max_workers=2) as executor:
            ids = list(executor.map(lambda _: executar(), range(2)))
        self.assertEqual(ids[0], ids[1])
        self.assertEqual(Execucao.objects.count(), 1)
        self.assertEqual(Observacao.objects.count(), 4)

    def test_t12_concorrentes_novos_hashes_sem_fork_e_sem_lote_antigo_vencer(self):
        importar_pink()
        barreira = Barrier(2)
        antigo = pink([("2026M04", 100, 200), ("2026M05", 111, 220)])
        recente = pink([("2026M04", 100, 200), ("2026M05", 112, 220)])
        instante = timezone.now()

        def executar(conteudo, coletado):
            close_old_connections()
            try:
                from mercado.referencias.importacao import _iniciar, _publicar
                from mercado.referencias.parsers import parse_pink
                from mercado.referencias.fontes import PARSER_PINK, PINK_URL
                import hashlib
                execucao = _iniciar(PINK, hashlib.sha256(conteudo).hexdigest(), PARSER_PINK, PINK_URL, {}, coletado)
                barreira.wait(timeout=10)
                try:
                    return _publicar(execucao, parse_pink(conteudo)).status
                except FalhaImportacao as erro:
                    from mercado.referencias.importacao import _falhar
                    _falhar(execucao, erro.codigo)
                    return erro.codigo
            finally:
                close_old_connections()

        with ThreadPoolExecutor(max_workers=2) as executor:
            a = executor.submit(executar, antigo, instante)
            b = executor.submit(executar, recente, instante + timedelta(seconds=1))
            self.assertIn(a.result(), ("publicada", "LOTE_ANTERIOR_A_ATUAL"))
            self.assertEqual(b.result(), "publicada")
        serie = Serie.objects.get(codigo="aluminum")
        self.assertEqual(list(historico_serie(serie))[-1].valor, 112)
        filhos = Observacao.objects.exclude(revisao_anterior=None).values_list("revisao_anterior_id", flat=True)
        self.assertEqual(len(list(filhos)), len(set(filhos)))

    def test_t14_rollback_auditoria_e_retry_preservam_ultimo_valido(self):
        primeiro = importar_pink()
        conteudo = pink([("2026M04", 120, 240), ("2026M05", 130, 260)])
        criar = Observacao.objects.create
        chamadas = 0

        def falhar(**campos):
            nonlocal chamadas
            chamadas += 1
            if chamadas == 2:
                raise RuntimeError("falha sintética após primeira linha")
            return criar(**campos)

        with patch.object(Observacao.objects, "create", side_effect=falhar), self.assertRaises(FalhaImportacao):
            importar_pink(conteudo)
        self.assertEqual(Observacao.objects.count(), 4)
        self.assertEqual(ultimo_lote_valido(PINK).pk, primeiro.pk)
        execucao = Execucao.objects.exclude(pk=primeiro.pk).get()
        self.assertEqual(execucao.status, "falha")
        self.assertEqual(execucao.codigo_falha, "IMPORTACAO_INTERROMPIDA")
        self.assertFalse(execucao.observacoes.exists())
        recuperada = importar_pink(conteudo)
        self.assertEqual(execucao.pk, recuperada.pk)
        self.assertEqual(recuperada.status, "publicada")
        self.assertEqual([t["resultado"] for t in recuperada.tentativas], ["iniciada", "falha", "iniciada", "publicada"])
        self.assertEqual(Observacao.objects.count(), 8)

    def test_lote_invalido_sem_dados_e_transporte_nao_substituem_valido(self):
        primeiro = importar_pink()
        with self.assertRaises(FalhaImportacao):
            importar_pink(b"<html>indisponivel</html>")
        vazio = importar_pink(pink([("2026M05", None, "…")]))
        self.assertEqual(vazio.status, "sem_dados")
        self.assertFalse(vazio.observacoes.exists())
        with self.assertRaises(FalhaImportacao):
            importar(PINK, coletor=lambda *_: (_ for _ in ()).throw(FalhaImportacao("TIMEOUT")))
        self.assertTrue(Execucao.objects.filter(artefato_sha256=None, codigo_falha="TIMEOUT").exists())
        self.assertEqual(ultimo_lote_valido(PINK).pk, primeiro.pk)

    def test_historico_pink_truncado_nao_mantem_preco_antigo_como_novo(self):
        primeiro = importar_pink()
        with self.assertRaisesMessage(FalhaImportacao, "HISTORICO_PINK_TRUNCADO"):
            importar_pink(pink([("2026M04", 105, 210)]))
        self.assertEqual(ultimo_lote_valido(PINK).pk, primeiro.pk)
        self.assertEqual(Observacao.objects.count(), 4)

    def test_definicao_imutavel_exige_versao_nova(self):
        importar_pink()
        from mercado.referencias.parsers import parse_pink
        conteudo = pink([("2026M05", 130, 260)])
        lote = parse_pink(conteudo)
        alterada = replace(SERIES_PINK[0], publicacao_habilitada=True)
        with patch("mercado.referencias.importacao.parse_pink", return_value=Lote((alterada, SERIES_PINK[1]), lote.pontos)):
            with self.assertRaisesMessage(FalhaImportacao, "DEFINICAO_REQUER_NOVA_VERSAO"):
                importar_pink(conteudo)
        self.assertFalse(Serie.objects.get(codigo="aluminum").publicacao_habilitada)

    def test_trigger_impede_alteracao_delete_e_insercao_em_lote_publicado(self):
        execucao = importar_pink()
        ponto = execucao.observacoes.first()
        for acao in (
            lambda: Observacao.objects.filter(pk=ponto.pk).update(valor=999),
            lambda: Serie.objects.filter(pk=ponto.serie_id).update(publicacao_habilitada=True),
            lambda: Execucao.objects.filter(pk=execucao.pk).update(status="falha"),
            lambda: Execucao.objects.filter(pk=execucao.pk).update(tentativas=[]),
            lambda: Observacao.objects.create(serie=ponto.serie, execucao=execucao,
                                              periodo_inicio=date(2026, 1, 1), periodo_fim=date(2026, 2, 1), valor=1),
            lambda: connection.cursor().execute("DELETE FROM market_observacaoreferenciamercado WHERE id=%s", [ponto.pk]),
        ):
            with self.assertRaises(DatabaseError), transaction.atomic():
                acao()
        self.assertEqual(Observacao.objects.get(pk=ponto.pk).valor, ponto.valor)

    def test_falha_de_tentativa_tardia_auditada_sem_corromper_publicacao(self):
        execucao = importar_pink()
        from mercado.referencias.importacao import _falhar
        eventos = execucao.tentativas
        _falhar(execucao, "IMPORTACAO_INTERROMPIDA", "tentativa-sintetica-concorrente")
        execucao.refresh_from_db()
        self.assertEqual(execucao.status, "publicada")
        self.assertEqual(execucao.codigo_falha, "")
        self.assertEqual(execucao.tentativas[:-1], eventos)
        self.assertEqual(execucao.tentativas[-1]["tentativa"], "tentativa-sintetica-concorrente")
        self.assertEqual(execucao.tentativas[-1]["resultado"], "falha")

    def test_trigger_revisao_cruzada_e_constraint_finita(self):
        execucao = importar_pink()
        anterior = execucao.observacoes.first()
        nova = Execucao.objects.create(fonte=PINK, artefato_sha256="a" * 64, versao_parser="v2", fonte_url=execucao.fonte_url)
        for valor, inicio, fim, serie, revisao in (
            (Decimal("NaN"), date(2026, 1, 1), date(2026, 2, 1), anterior.serie, None),
            (Decimal("Infinity"), date(2026, 1, 1), date(2026, 2, 1), anterior.serie, None),
            (1, anterior.periodo_inicio, anterior.periodo_fim, Serie.objects.exclude(pk=anterior.serie_id).get(), anterior),
        ):
            with self.assertRaises(DatabaseError), transaction.atomic():
                # SQL direto: Django já rejeita NaN/Infinity antes de enviar ao banco.
                with connection.cursor() as cursor:
                    cursor.execute("""INSERT INTO market_observacaoreferenciamercado
                        (id, serie_id, execucao_id, periodo_inicio, periodo_fim, valor,
                         metadados, revisao, revisao_anterior_id)
                        VALUES (%s,%s,%s,%s,%s,%s,'{}',%s,%s)""",
                        [uuid.uuid4(), serie.pk, nova.pk, inicio, fim, valor, 2 if revisao else 1,
                         revisao.pk if revisao else None])

    def test_t11_t10_conversao_mes_com_feriado_e_cobertura(self):
        importar_pink()
        observacao = Serie.objects.get(codigo="aluminum").observacoes.get(periodo_inicio=date(2026, 5, 1))
        dados = ptax([fechamento("2026-05-04", 5), fechamento("2026-05-05", 7)])
        importar_ptax(dados)
        # Calendário sintético revisado: apenas dois dias esperados; não é calendário real.
        dias = frozenset({date(2026, 5, 4), date(2026, 5, 5)})
        calendario = CalendarioValidado(date(2026, 5, 1), dias, CATALOGO_PTAX, "a" * 64)
        ausente = conversao_mensal_indicativa(observacao)
        self.assertEqual(ausente["valor_original"], 110)
        self.assertIsNone(ausente["valor_brl"])
        convertido = conversao_mensal_indicativa(observacao, calendario=calendario)
        self.assertEqual(convertido["media_ptax_venda"], Decimal(6))
        self.assertEqual(convertido["valor_brl"], Decimal(660))
        self.assertEqual(convertido["unidade_brl"], "BRL/mt")
        for invalido in (replace(calendario, mes=date(2026, 4, 1)),
                         replace(calendario, dias_esperados=dias | {date(2026, 5, 6)}),
                         replace(calendario, evidencia_sha256="nao_validado")):
            self.assertIsNone(conversao_mensal_indicativa(observacao, calendario=invalido)["valor_brl"])
        # Uma revisão com lacuna substitui o fechamento anterior, sem preenchimento.
        importar_ptax(ptax([fechamento("2026-05-04", 5)]))
        self.assertIsNone(conversao_mensal_indicativa(observacao, calendario=calendario)["valor_brl"])
        self.assertEqual(conversao_mensal_indicativa(observacao, calendario=calendario)["valor_original"], 110)

    def test_comandos_controlados_e_sem_url_arbitraria(self):
        resultado = importar_pink()
        with patch("mercado.management.commands.importar_pink_sheet.importar", return_value=resultado) as chamada:
            saida = StringIO()
            call_command("importar_pink_sheet", stdout=saida)
            chamada.assert_called_once_with(PINK)
            self.assertIn("publicada", saida.getvalue())
        with patch("mercado.management.commands.importar_ptax.importar", return_value=resultado) as chamada:
            call_command("importar_ptax", inicio=date(2026, 5, 1), fim=date(2026, 5, 31), stdout=StringIO())
            chamada.assert_called_once_with(PTAX, PARAMETROS)
