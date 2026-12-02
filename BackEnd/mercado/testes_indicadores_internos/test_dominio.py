from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from unittest.mock import patch

from django.test import SimpleTestCase

from mercado.intelligence.interno.contratos import ConsultaIndisponivel
from mercado.intelligence.interno.elegibilidade import avaliar, snapshot_comercial
from mercado.intelligence.interno.servico import consultar
from pedidos.financeiro import (AmbienteFinanceiro, FatoFinanceiroPosterior, FinalidadeFinanceira,
    ModoFinanceiro, ProvenienciaFinanceira, ProvedorFinanceiro, RecursoFinanceiro,
    SituacaoConciliacao, TipoRecursoFinanceiro)
from .fixtures import REFERENCIA, FonteSintetica, evidencia, negociacao


class ElegibilidadeTestes(SimpleTestCase):
    def avaliar(self, n, evidencias=None, **opcoes):
        return avaliar(n, evidencias if evidencias is not None else [evidencia(n)],
                       empresa_id=opcoes.get("empresa_id", n.compradora_id),
                       perspectiva=opcoes.get("perspectiva", "comprador"), referencia=REFERENCIA)

    def test_real_e_recebimento_integral_usa_ultima_confirmacao(self):
        n = negociacao()
        operacao, motivo = self.avaliar(n)
        self.assertEqual(motivo, "ELEGIVEL")
        self.assertEqual(operacao.instante, n.remessas[0].confirmado_em)
        self.assertEqual(operacao.preco_unitario, Decimal(100))

    def test_pagamento_pendente_cancelamento_e_solicitacao_excluidos(self):
        for campos in ({"situacao": "pending"}, {"situacao": "canceled"}, {"cancelamento_solicitado": True}):
            n = replace(negociacao(), **campos)
            self.assertIsNone(self.avaliar(n)[0])

    def test_pagamento_posterior_ao_recebimento_define_conclusao(self):
        n = negociacao()
        n = replace(n, pago_em=n.remessas[0].confirmado_em + timedelta(days=1))
        self.assertEqual(self.avaliar(n)[0].instante, n.pago_em)

    def test_escopo_empresa_e_perspectiva(self):
        n = negociacao()
        self.assertEqual(self.avaliar(n, empresa_id="terceira")[1], "FORA_DO_ESCOPO")
        self.assertIsNotNone(self.avaliar(n, empresa_id=n.vendedora_id, perspectiva="vendedor")[0])
        self.assertIsNone(self.avaliar(n, empresa_id=n.compradora_id, perspectiva="vendedor")[0])

    def test_paid_sem_prova_nunca_e_elegivel(self):
        n = negociacao()
        self.assertIsNone(self.avaliar(n, [])[0])
        for campos in ({"producao_comprovada": False}, {"comprovacao_ref": ""}, {"eventos_completos": False},
                       {"conciliacao": SituacaoConciliacao.DIVERGENCIA}, {"revisao": ""}):
            with self.subTest(campos=campos):
                self.assertIsNone(self.avaliar(n, [evidencia(n, **campos)])[0])

    def test_mock_e_homologacao_nao_sao_reais(self):
        n, e = negociacao(), evidencia(negociacao())
        for modo, provedor, ambiente in ((ModoFinanceiro.MOCK, ProvedorFinanceiro.MOCK, AmbienteFinanceiro.MOCK),
            (ModoFinanceiro.MERCADO_PAGO_HOMOLOG, ProvedorFinanceiro.MERCADO_PAGO, AmbienteFinanceiro.HOMOLOGACAO)):
            p = ProvenienciaFinanceira(modo, provedor, ambiente, "CONTA-FICTICIA", "APP-FICTICIA")
            fato = replace(e.fato, correlacao=replace(e.fato.correlacao, proveniencia=p), recurso=replace(e.fato.recurso, proveniencia=p))
            self.assertIsNone(self.avaliar(n, [replace(e, fato=fato)])[0])

    def test_material_separado_de_frete_e_taxas(self):
        n, e = negociacao(), evidencia(negociacao())
        self.assertEqual(self.avaliar(n, [e])[0].preco_unitario, 100)
        frete = replace(e, fato=replace(e.fato, correlacao=replace(e.fato.correlacao, finalidade=FinalidadeFinanceira.FRETE)))
        self.assertIsNone(self.avaliar(n, [frete])[0])
        self.assertIsNone(self.avaliar(n, [replace(e, fato=replace(e.fato, valor_centavos=25000))])[0])

    def test_replay_igual_uma_operacao_conflito_nao_escolhe_vencedor(self):
        n, e = negociacao(), evidencia(negociacao())
        self.assertIsNotNone(self.avaliar(n, [e, e])[0])
        self.assertIsNone(self.avaliar(n, [e, replace(e, revisao="outra-revisao")])[0])

    def test_snapshot_decimal_equivalente_independe_de_zeros_a_direita(self):
        n = negociacao()
        outro = replace(n, preco_unitario=Decimal("100.00"), quantidade=Decimal("2.000"), valor_material=Decimal("200.00"))
        self.assertEqual(snapshot_comercial(n), snapshot_comercial(outro))

    def test_estornos_parciais_integrais_chargeback_e_replay_excluem(self):
        n, e = negociacao(), evidencia(negociacao())
        for tipo, valor in ((TipoRecursoFinanceiro.REFUND, 100), (TipoRecursoFinanceiro.REFUND, 20000),
                            (TipoRecursoFinanceiro.CHARGEBACK, 100)):
            fato = FatoFinanceiroPosterior(RecursoFinanceiro(tipo, "EVENTO-FICTICIO", e.fato.recurso.proveniencia),
                                          e.fato.recurso, "BRL", valor)
            self.assertEqual(self.avaliar(n, [replace(e, fatos_posteriores=(fato, fato))])[1], "ESTORNO_OU_CONTESTACAO")

    def test_alteracao_posterior_do_snapshot_nao_reinterpreta_pagamento(self):
        n = negociacao()
        e = evidencia(n)
        for campo, valor in (("quantidade", Decimal(3)), ("preco_unitario", Decimal(110)), ("material", "Outro")):
            self.assertIsNone(self.avaliar(replace(n, **{campo: valor}), [e])[0])

    def test_retirada_propria_informacao_da_transportadora_ressalva_pendente(self):
        n = negociacao()
        for remessas in ((), (replace(n.remessas[0], confirmado_em=None),),
                         (replace(n.remessas[0], confirmadora_id=n.vendedora_id),),
                         (replace(n.remessas[0], tipo_recebimento="com_ressalva", ressalva=True),)):
            self.assertIsNone(self.avaliar(replace(n, remessas=remessas))[0])

    def test_multiplas_remessas_replay_pendente_quantidade_divergente(self):
        n = negociacao()
        a = replace(n.remessas[0], quantidade=Decimal(1))
        b = replace(a, id="segunda", confirmado_em=a.confirmado_em + timedelta(days=1))
        self.assertEqual(self.avaliar(replace(n, remessas=(a, a, b)))[0].instante, b.confirmado_em)
        for remessas in ((a,), (a, replace(b, confirmado_em=None)), (a, replace(b, quantidade=Decimal(2))),
                         (a, replace(a, quantidade=Decimal(2)))):
            self.assertIsNone(self.avaliar(replace(n, remessas=remessas))[0])

    def test_normalizacao_t_kg_preserva_preco_quantidade(self):
        n = negociacao(preco=Decimal(100), quantidade=Decimal(".002"))
        n = replace(n, unidade="t", remessas=(replace(n.remessas[0], quantidade=Decimal(2)),))
        o, _ = self.avaliar(n)
        self.assertEqual(o.preco_unitario, Decimal(".1"))
        self.assertEqual(o.quantidade, Decimal(2))
        self.assertIsNone(self.avaliar(replace(n, remessas=(replace(n.remessas[0], unidade="m3"),)))[0])

    def test_data_futura_e_snapshot_incompleto(self):
        n = negociacao(data=REFERENCIA + timedelta(days=1))
        self.assertIsNone(self.avaliar(n)[0])
        n = negociacao()
        self.assertIsNone(self.avaliar(n, [evidencia(n, snapshot_comercial_sha256="invalido")])[0])


class ServicoTestes(SimpleTestCase):
    def test_replay_de_evidencia_nao_muda_digest_ou_contagem(self):
        n, e = negociacao(), evidencia(negociacao())
        with patch("mercado.intelligence.interno.servico.ler_negociacoes", return_value=[n]):
            a = consultar(n.compradora_id, "comprador", REFERENCIA, financeiro=FonteSintetica([e]))
            b = consultar(n.compradora_id, "comprador", REFERENCIA, financeiro=FonteSintetica([e, e]))
        self.assertEqual(a.digest, b.digest)
        self.assertEqual(a.resultado.indicadores[0].atual.operacoes, 1)

    def test_fin02_pendente_nao_consulta_comercial_nem_fabrica_preco(self):
        with patch("mercado.intelligence.interno.servico.ler_negociacoes", side_effect=AssertionError):
            c = consultar("empresa", "comprador", REFERENCIA)
        self.assertEqual(c.situacao, "aguardando_evidencia_financeira")
        self.assertFalse(c.resultado.indicadores)

    def test_golden_motor_int01_e_limite_de_amostra(self):
        antigos = [negociacao(f"a-{i}", data=datetime(2026, 10, 20, tzinfo=timezone.utc)) for i in range(10)]
        novos = [negociacao(f"b-{i}", preco=Decimal(110)) for i in range(10)]
        for quantidade in (9, 10):
            ns = antigos + novos[:quantidade]
            fonte = FonteSintetica([evidencia(n) for n in ns])
            with patch("mercado.intelligence.interno.servico.ler_negociacoes", return_value=ns):
                c = consultar(ns[0].compradora_id, "comprador", REFERENCIA, financeiro=fonte)
            i = c.resultado.indicadores[0]
            self.assertEqual(i.atual.media, Decimal(110))
            self.assertEqual(i.anterior.media, Decimal(100))
            self.assertEqual(i.atual.volume, Decimal(2 * quantidade))
            self.assertEqual(i.tendencia, "alta" if quantidade == 10 else "indeterminada")
            if quantidade == 10:
                self.assertEqual(i.variacao_percentual, Decimal(10))

    def test_reembolso_posterior_retira_operacao_muda_digest(self):
        n, e = negociacao(), evidencia(negociacao())
        with patch("mercado.intelligence.interno.servico.ler_negociacoes", return_value=[n]):
            a = consultar(n.compradora_id, "comprador", REFERENCIA, financeiro=FonteSintetica([e]))
            b = consultar(n.compradora_id, "comprador", REFERENCIA, financeiro=FonteSintetica([replace(e, conciliacao=SituacaoConciliacao.DIVERGENCIA)]))
        self.assertNotEqual(a.digest, b.digest)
        self.assertFalse(b.resultado.indicadores)

    def test_dimensoes_desconhecidas_nao_fabricam_comparabilidade(self):
        n = replace(negociacao(), qualidade=None, regiao=None)
        with patch("mercado.intelligence.interno.servico.ler_negociacoes", return_value=[n]):
            c = consultar(n.compradora_id, "comprador", REFERENCIA, financeiro=FonteSintetica([evidencia(n)]))
        self.assertEqual(c.resultado.indicadores[0].situacao_dados, "nao_comparavel")
        self.assertIsNone(c.resultado.indicadores[0].atual.media)
