"""Testes puros: executar com python -m unittest pedidos.test_financeiro."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import FrozenInstanceError, replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal, localcontext
from threading import Barrier
from unittest import TestCase

from pedidos.checkout_mock import CheckoutMock, obter_checkout_hospedado
from pedidos.financeiro import (
    AmbienteFinanceiro,
    ConflitoFinanceiro,
    ContextoComercial,
    ContextoFinanceiro,
    ErroFinanceiro,
    EstadoFinanceiro,
    FatoFinanceiroPosterior,
    FinalidadeFinanceira,
    ModoFinanceiro,
    NotificacaoFinanceira,
    ObrigacaoFinanceira,
    ObservacaoPagamento,
    OperacaoFinanceiraIndisponivel,
    ProvenienciaFinanceira,
    ProvedorFinanceiro,
    RecebedorAutorizado,
    RecursoFinanceiro,
    SituacaoConciliacao,
    SituacaoFinanceira,
    SituacaoPedido,
    SituacaoReserva,
    TipoRecursoFinanceiro,
    calcular_material_centavos,
    calcular_resumo_dados,
    conciliar_fato_posterior,
    conciliar_pagamento,
    elegivel_para_indicadores_reais,
    valor_em_centavos,
)


AGORA = datetime(2026, 11, 30, 13, tzinfo=timezone.utc)
PRAZO = AGORA + timedelta(minutes=15)
MOCK = ProvenienciaFinanceira(
    ModoFinanceiro.MOCK, ProvedorFinanceiro.MOCK, AmbienteFinanceiro.MOCK, "mock-conta", "mock-aplicacao",
)
HOMOLOG = ProvenienciaFinanceira(
    ModoFinanceiro.MERCADO_PAGO_HOMOLOG, ProvedorFinanceiro.MERCADO_PAGO,
    AmbienteFinanceiro.HOMOLOGACAO, "conta-teste", "aplicacao-teste",
)
PROD = ProvenienciaFinanceira(
    ModoFinanceiro.MERCADO_PAGO_PROD, ProvedorFinanceiro.MERCADO_PAGO,
    AmbienteFinanceiro.PRODUCAO, "conta-ficticia", "aplicacao-ficticia",
)


def contexto_material() -> ContextoFinanceiro:
    material = ObrigacaoFinanceira.material(
        pedido_id="pedido-1", compradora_id="compradora", vendedora_id="vendedora",
        quantidade=Decimal("1.235"), preco_unitario=Decimal("100.00"),
    )
    recebedor = RecebedorAutorizado("vendedora", FinalidadeFinanceira.MATERIAL, MOCK)
    return ContextoFinanceiro(material, recebedor, "tentativa-1", "ref-1", "chave-1", PRAZO)


def contexto_frete() -> ContextoFinanceiro:
    frete = ObrigacaoFinanceira.frete(
        pedido_id="pedido-1", pagadora_id="pagadora-autorizada", transportadora_id="transportadora",
        valor_frete=Decimal("40.01"),
    )
    recebedor = RecebedorAutorizado("transportadora", FinalidadeFinanceira.FRETE, MOCK)
    return ContextoFinanceiro(frete, recebedor, "tentativa-2", "ref-2", "chave-2", PRAZO)


def observacao_confirmada(contexto: ContextoFinanceiro) -> ObservacaoPagamento:
    return ObservacaoPagamento(
        contexto.correlacao, RecursoFinanceiro(TipoRecursoFinanceiro.PAYMENT, "mock_pagamento", MOCK),
        SituacaoFinanceira.CONFIRMADO, "mock_confirmado", "BRL", contexto.obrigacao.valor_centavos, AGORA,
    )


class TestesContratosFinanceiros(TestCase):
    def test_modo_backend_e_bloqueios_antes_da_construcao(self):
        self.assertIsInstance(obter_checkout_hospedado("MOCK"), CheckoutMock)
        for modo in ("MERCADO_PAGO_HOMOLOG", "MERCADO_PAGO_PROD", "mock", "desconhecido", "", None):
            with self.subTest(modo=modo), self.assertRaises(OperacaoFinanceiraIndisponivel):
                obter_checkout_hospedado(modo)

    def test_proveniencia_incompativel_e_rejeitada(self):
        with self.assertRaises(ErroFinanceiro):
            replace(MOCK, ambiente=AmbienteFinanceiro.PRODUCAO)
        with self.assertRaises(ErroFinanceiro):
            replace(PROD, ambiente=AmbienteFinanceiro.DESCONHECIDO)

    def test_material_frete_e_comissao(self):
        material, frete = contexto_material(), contexto_frete()
        self.assertEqual(material.obrigacao.pedido_id, frete.obrigacao.pedido_id)
        self.assertEqual(material.obrigacao.finalidade, FinalidadeFinanceira.MATERIAL)
        self.assertEqual(frete.obrigacao.finalidade, FinalidadeFinanceira.FRETE)
        self.assertEqual(material.obrigacao.empresa_pagadora_id, "compradora")
        self.assertEqual(material.recebedor.empresa_id, "vendedora")
        self.assertEqual(frete.recebedor.empresa_id, "transportadora")
        self.assertEqual(material.obrigacao.valor_centavos, 12350)
        self.assertEqual(frete.obrigacao.valor_centavos, 4001)
        self.assertEqual(material.obrigacao.comissao_zenwaste_centavos, 0)
        self.assertEqual(frete.obrigacao.comissao_zenwaste_centavos, 0)

    def test_arredondamento_do_total_e_independente_do_contexto_decimal(self):
        with localcontext() as contexto:
            contexto.prec = 2
            self.assertEqual(calcular_material_centavos(Decimal("0.125"), Decimal("1.00")), 13)
            self.assertEqual(valor_em_centavos(Decimal("999999999999.99")), 99_999_999_999_999)
            self.assertEqual(valor_em_centavos(Decimal("1.230")), 123)

    def test_valores_invalidos(self):
        for valor in (
            1.23, Decimal("0.00"), Decimal("-1.00"), Decimal("1.001"), Decimal("NaN"),
            Decimal("sNaN"), Decimal("Infinity"), Decimal("1000000000000.00"), Decimal("1E+1000"),
        ):
            with self.subTest(valor=valor), self.assertRaises(ErroFinanceiro):
                valor_em_centavos(valor)
        for quantidade, preco in (("0.0001", "1"), ("0.001", "0.01"), ("1", "1.001"), ("NaN", "1")):
            with self.subTest(quantidade=quantidade, preco=preco), self.assertRaises(ErroFinanceiro):
                calcular_material_centavos(Decimal(quantidade), Decimal(preco))
        for valor in (0, -1, True, 1.0, Decimal("1"), 100_000_000_000_000):
            with self.subTest(valor=valor), self.assertRaises(ErroFinanceiro):
                replace(contexto_material().obrigacao, valor_centavos=valor)

    def test_rejeita_moeda_nao_suportada(self):
        with self.assertRaises(ErroFinanceiro):
            replace(contexto_material().obrigacao, moeda="USD")

    def test_contexto_congelado_e_digest_canonico(self):
        contexto = contexto_material()
        with self.assertRaises(FrozenInstanceError):
            contexto.chave_idempotencia = "outra-chave"
        with self.assertRaises(FrozenInstanceError):
            contexto.recebedor.empresa_id = "outra-empresa"
        hora_local = contexto.expira_em.astimezone(timezone(timedelta(hours=-3)))
        self.assertEqual(contexto.digest, replace(contexto, expira_em=hora_local).digest)
        self.assertNotEqual(contexto.digest, replace(contexto, referencia_externa="outra-ref").digest)

    def test_recebedor_precisa_corresponder_a_empresa_e_finalidade(self):
        contexto = contexto_material()
        for recebedor in (
            replace(contexto.recebedor, empresa_id="outra"),
            replace(contexto.recebedor, finalidade=FinalidadeFinanceira.FRETE),
        ):
            with self.subTest(recebedor=recebedor), self.assertRaises(ErroFinanceiro):
                replace(contexto, recebedor=recebedor)

    def test_identidades_por_tipo_conta_e_ambiente(self):
        pagamento = observacao_confirmada(contexto_material()).recurso
        for recurso in (
            replace(pagamento, tipo=TipoRecursoFinanceiro.ORDER),
            replace(pagamento, proveniencia=replace(MOCK, conta_recebedora_ref="outra-conta")),
            replace(pagamento, proveniencia=HOMOLOG),
        ):
            self.assertNotEqual(pagamento, recurso)
        self.assertEqual(NotificacaoFinanceira("evento-1", pagamento).recurso, pagamento)

    def test_apenas_producao_comprovada_e_elegivel_para_indicadores_reais(self):
        for proveniencia in (MOCK, HOMOLOG, None):
            self.assertFalse(elegivel_para_indicadores_reais(proveniencia, producao_comprovada=True))
        self.assertFalse(elegivel_para_indicadores_reais(PROD, producao_comprovada=False))
        self.assertTrue(elegivel_para_indicadores_reais(PROD, producao_comprovada=True))

    def test_digest_legado_preserva_decimal_e_nomes_dos_campos(self):
        dados = {"quantity": Decimal("1.230"), "listingId": "listing-1"}
        self.assertEqual(
            calcular_resumo_dados(dados),
            "42ddc1a5c210612b77b2f331b3265f78ff83d9eadb147d6a871d9c9425f57ac0",
        )


class TestesCheckoutMock(TestCase):
    def setUp(self):
        self.agora = AGORA
        self.contexto = contexto_material()
        self.comercial = ContextoComercial(
            "pedido-1", SituacaoPedido.PENDENTE, SituacaoReserva.ATIVA, PRAZO, True,
        )
        self.mock = CheckoutMock(relogio=lambda: self.agora)
        self.sessao = self.mock.criar_sessao(self.contexto)

    def simular(self, situacao, comercial=None):
        return self.mock.simular_resultado(self.contexto, situacao, comercial or self.comercial)

    def test_sessao_criada_deterministica_e_recuperavel(self):
        self.assertEqual(self.sessao.estado.situacao, SituacaoFinanceira.SESSAO_CRIADA)
        self.assertEqual(self.sessao.recurso.proveniencia, MOCK)
        self.assertTrue(self.sessao.recurso.identificador.startswith("mock_sessao_"))
        self.assertIsNone(self.sessao.checkout_url)
        self.assertIs(self.sessao, self.mock.criar_sessao(self.contexto))
        self.assertIs(self.sessao, self.mock.recuperar_sessao(self.contexto))
        outra_instancia = CheckoutMock(relogio=lambda: self.agora)
        self.assertEqual(self.sessao, outra_instancia.criar_sessao(self.contexto))

    def test_identificador_injetavel_e_colisao_recusada(self):
        mock = CheckoutMock(relogio=lambda: self.agora, gerar_identificador=lambda contexto: "fixo")
        sessao = mock.criar_sessao(self.contexto)
        self.assertEqual(sessao.recurso.identificador, "mock_sessao_fixo")
        segundo_contexto = replace(
            self.contexto, obrigacao=replace(self.contexto.obrigacao, pedido_id="pedido-2"),
            tentativa_id="outra-tentativa", referencia_externa="outra-ref", chave_idempotencia="outra-chave",
        )
        with self.assertRaises(ConflitoFinanceiro):
            mock.criar_sessao(segundo_contexto)

    def test_chave_reutilizada_com_contexto_diferente(self):
        for alterado in (
            replace(self.contexto, obrigacao=replace(self.contexto.obrigacao, valor_centavos=1)),
            replace(self.contexto, obrigacao=replace(self.contexto.obrigacao, pedido_id="pedido-2")),
            replace(self.contexto, referencia_externa="outra-ref"),
        ):
            with self.subTest(alterado=alterado), self.assertRaises(ConflitoFinanceiro):
                self.mock.criar_sessao(alterado)

    def test_chave_nova_na_mesma_finalidade_bloqueada(self):
        with self.assertRaises(ConflitoFinanceiro):
            self.mock.criar_sessao(replace(
                self.contexto, chave_idempotencia="outra-chave", tentativa_id="outra-tentativa",
                referencia_externa="outra-ref",
            ))

    def test_frete_e_contextos_mercado_pago_indisponiveis(self):
        for contexto in (
            contexto_frete(),
            replace(self.contexto, recebedor=replace(self.contexto.recebedor, proveniencia=HOMOLOG)),
            replace(self.contexto, recebedor=replace(self.contexto.recebedor, proveniencia=PROD)),
        ):
            for operacao in (
                self.mock.criar_sessao, self.mock.recuperar_sessao,
                self.mock.consultar_situacao, self.mock.cancelar_sessao,
            ):
                with self.subTest(contexto=contexto, operacao=operacao), self.assertRaises(
                    OperacaoFinanceiraIndisponivel
                ):
                    operacao(contexto)

    def test_processamento_pendencia_e_recusa_nao_regridem(self):
        for situacao in (
            SituacaoFinanceira.PROCESSANDO, SituacaoFinanceira.PENDENTE, SituacaoFinanceira.REJEITADO,
        ):
            resultado = self.simular(situacao)
            self.assertEqual(resultado.estado.situacao, situacao)
            self.assertIsNone(resultado.estado.confirmacao)
        self.assertEqual(self.simular(SituacaoFinanceira.PENDENTE).estado.situacao, SituacaoFinanceira.REJEITADO)

    def test_cancelamento_simulado_e_idempotente(self):
        cancelada = self.mock.cancelar_sessao(self.contexto)
        self.assertEqual(cancelada.estado.situacao, SituacaoFinanceira.CANCELADO)
        self.assertIs(cancelada, self.mock.cancelar_sessao(self.contexto))
        self.assertIsNone(cancelada.estado.confirmacao)

    def test_expiracao_no_limite_e_criacao_expirada_recusada(self):
        self.agora = PRAZO
        self.assertEqual(self.mock.consultar_situacao(self.contexto).situacao, SituacaoFinanceira.EXPIRADO)
        with self.assertRaises(OperacaoFinanceiraIndisponivel):
            CheckoutMock(relogio=lambda: self.agora).criar_sessao(self.contexto)

    def test_resultado_indeterminado_preserva_intencao_e_reserva(self):
        resultado = self.simular(SituacaoFinanceira.INDETERMINADO)
        self.assertEqual(resultado.estado.situacao, SituacaoFinanceira.INDETERMINADO)
        self.assertTrue(resultado.preservar_reserva)
        self.assertFalse(resultado.aplicar_cumprimento_material)
        self.agora = PRAZO + timedelta(seconds=1)
        recuperada = self.mock.criar_sessao(self.contexto)
        self.assertEqual(recuperada.recurso, self.sessao.recurso)
        self.assertIs(recuperada.estado.contexto, self.contexto)
        self.assertTrue(recuperada.estado.conciliacao_pendente)
        with self.assertRaises(OperacaoFinanceiraIndisponivel):
            self.mock.cancelar_sessao(self.contexto)
        with self.assertRaises(ConflitoFinanceiro):
            self.mock.criar_sessao(replace(
                self.contexto, chave_idempotencia="nova-chave", tentativa_id="nova-tentativa",
                referencia_externa="nova-ref", expira_em=self.agora + timedelta(minutes=15),
            ))

    def test_pendente_apos_resultado_indeterminado_preserva_reserva(self):
        self.simular(SituacaoFinanceira.INDETERMINADO)
        pendente = self.simular(SituacaoFinanceira.PENDENTE)
        self.assertEqual(pendente.estado.situacao, SituacaoFinanceira.PENDENTE)
        self.assertTrue(pendente.preservar_reserva)
        self.assertFalse(pendente.aplicar_cumprimento_material)

    def test_status_externo_desconhecido_exige_conciliacao(self):
        resultado = self.simular(None)
        self.assertEqual(resultado.estado.situacao, SituacaoFinanceira.INDETERMINADO)
        self.assertEqual(resultado.estado.situacao_original, "mock_desconhecido")
        self.assertTrue(resultado.preservar_reserva)
        self.assertIsNone(resultado.estado.confirmacao)

    def test_pagamento_confirmado_com_reserva_ativa(self):
        resultado = self.simular(SituacaoFinanceira.CONFIRMADO)
        self.assertTrue(resultado.aplicar_cumprimento_material)
        self.assertEqual(resultado.situacao, SituacaoConciliacao.REGULAR)
        self.assertEqual(resultado.estado.valor_confirmado_centavos, 12350)
        self.assertEqual(resultado.estado.confirmacao.recurso.tipo, TipoRecursoFinanceiro.PAYMENT)
        self.assertNotEqual(resultado.estado.confirmacao.recurso.identificador, self.sessao.recurso.identificador)
        with self.assertRaises(OperacaoFinanceiraIndisponivel):
            self.mock.cancelar_sessao(self.contexto)

    def test_confirmacao_apos_expiracao_da_reserva(self):
        self.agora = PRAZO
        comercial = replace(self.comercial, pedido=SituacaoPedido.EXPIRADO, reserva=SituacaoReserva.EXPIRADA)
        resultado = self.simular(SituacaoFinanceira.CONFIRMADO, comercial)
        self.assertEqual(resultado.estado.situacao, SituacaoFinanceira.CONFIRMADO)
        self.assertEqual(resultado.situacao, SituacaoConciliacao.RESERVA_EXPIRADA)
        self.assertFalse(resultado.aplicar_cumprimento_material)
        self.assertEqual(comercial.pedido, SituacaoPedido.EXPIRADO)
        self.assertEqual(comercial.reserva, SituacaoReserva.EXPIRADA)

    def test_confirmacao_apos_expiracao_do_checkout_com_reserva_ainda_ativa(self):
        self.agora = PRAZO
        comercial = replace(self.comercial, reserva_expira_em=PRAZO + timedelta(minutes=10))
        resultado = self.simular(SituacaoFinanceira.CONFIRMADO, comercial)
        self.assertEqual(resultado.estado.valor_confirmado_centavos, 12350)
        self.assertEqual(resultado.situacao, SituacaoConciliacao.CHECKOUT_EXPIRADO)
        self.assertFalse(resultado.aplicar_cumprimento_material)

    def test_confirmacao_anterior_recebida_depois_da_reserva_expirar(self):
        self.agora = PRAZO
        resultado = self.mock.simular_observacao(
            self.contexto, observacao_confirmada(self.contexto), self.comercial,
        )
        self.assertEqual(resultado.estado.confirmacao.confirmado_em, AGORA)
        self.assertEqual(resultado.situacao, SituacaoConciliacao.RESERVA_EXPIRADA)
        self.assertFalse(resultado.aplicar_cumprimento_material)

    def test_confirmacao_apos_cancelamento(self):
        self.mock.cancelar_sessao(self.contexto)
        comercial = replace(self.comercial, pedido=SituacaoPedido.CANCELADO, reserva=SituacaoReserva.ENCERRADA)
        resultado = self.simular(SituacaoFinanceira.CONFIRMADO, comercial)
        self.assertEqual(resultado.estado.situacao, SituacaoFinanceira.CONFIRMADO)
        self.assertEqual(resultado.situacao, SituacaoConciliacao.CANCELAMENTO_COMERCIAL)
        self.assertFalse(resultado.aplicar_cumprimento_material)

    def test_cancelamento_solicitado_e_precondicoes_comerciais_bloqueiam_cumprimento(self):
        for comercial, situacao in (
            (replace(self.comercial, cancelamento_solicitado=True), SituacaoConciliacao.CANCELAMENTO_COMERCIAL),
            (replace(self.comercial, elegivel_para_cumprimento=False), SituacaoConciliacao.CUMPRIMENTO_INELEGIVEL),
        ):
            with self.subTest(situacao=situacao):
                resultado = conciliar_pagamento(
                    self.sessao.estado, observacao_confirmada(self.contexto), comercial, agora=self.agora,
                )
                self.assertEqual(resultado.situacao, situacao)
                self.assertFalse(resultado.aplicar_cumprimento_material)
                self.assertIsNotNone(resultado.estado.confirmacao)

    def test_confirmacao_repetida_nao_reaplica_nem_regrede_com_evento_antigo(self):
        primeira = self.simular(SituacaoFinanceira.CONFIRMADO)
        self.agora = PRAZO
        replay = self.simular(SituacaoFinanceira.CONFIRMADO)
        self.assertTrue(replay.replay)
        self.assertFalse(replay.aplicar_cumprimento_material)
        self.assertEqual(primeira.estado, replay.estado)
        self.assertEqual(primeira.estado, self.simular(SituacaoFinanceira.PENDENTE).estado)
        self.assertEqual(primeira.estado.confirmacao, self.simular(None).estado.confirmacao)

    def test_mesmo_recurso_nao_confirma_duas_intencoes(self):
        primeira = self.mock.simular_observacao(
            self.contexto, observacao_confirmada(self.contexto), self.comercial,
        )
        segundo = replace(
            self.contexto, obrigacao=replace(self.contexto.obrigacao, pedido_id="pedido-2"),
            tentativa_id="tentativa-2", referencia_externa="ref-2", chave_idempotencia="chave-2",
        )
        self.mock.criar_sessao(segundo)
        resultado = self.mock.simular_observacao(
            segundo, observacao_confirmada(segundo), replace(self.comercial, pedido_id="pedido-2"),
        )
        self.assertTrue(primeira.aplicar_cumprimento_material)
        self.assertEqual(resultado.situacao, SituacaoConciliacao.DIVERGENCIA)
        self.assertIsNone(resultado.estado.confirmacao)

    def test_divergencias_bloqueiam_confirmacao(self):
        observacao = observacao_confirmada(self.contexto)
        correlacao = observacao.correlacao
        for divergencia in (
            replace(observacao, valor_centavos=1),
            replace(observacao, moeda="USD"),
            replace(observacao, correlacao=replace(correlacao, empresa_recebedora_id="outra")),
            replace(observacao, correlacao=replace(correlacao, finalidade=FinalidadeFinanceira.FRETE)),
            replace(observacao, correlacao=replace(correlacao, referencia_externa="outra-ref")),
            replace(observacao, correlacao=replace(correlacao, proveniencia=HOMOLOG)),
            replace(observacao, correlacao=replace(correlacao, proveniencia=replace(MOCK, aplicacao_ref="outra"))),
            replace(observacao, recurso=replace(observacao.recurso, proveniencia=HOMOLOG)),
            replace(observacao, recurso=replace(observacao.recurso, tipo=TipoRecursoFinanceiro.ORDER)),
        ):
            with self.subTest(divergencia=divergencia):
                resultado = self.mock.simular_observacao(self.contexto, divergencia, self.comercial)
                self.assertEqual(resultado.situacao, SituacaoConciliacao.DIVERGENCIA)
                self.assertTrue(resultado.preservar_reserva)
                self.assertIsNone(resultado.estado.confirmacao)
                self.assertFalse(resultado.aplicar_cumprimento_material)

    def test_recurso_sem_mapeamento_fica_em_conciliacao(self):
        observacao = observacao_confirmada(self.contexto)
        resultado = conciliar_pagamento(None, observacao, self.comercial, agora=self.agora)
        self.assertIs(resultado.observacao, observacao)
        self.assertEqual(resultado.situacao, SituacaoConciliacao.SEM_CORRESPONDENCIA)
        self.assertIsNone(resultado.estado)
        self.assertFalse(resultado.aplicar_cumprimento_material)

    def test_confirmacao_de_frete_nao_aplica_cumprimento_de_material(self):
        frete = contexto_frete()
        estado = EstadoFinanceiro(frete, SituacaoFinanceira.PENDENTE, "mock_pendente")
        resultado = conciliar_pagamento(estado, observacao_confirmada(frete), self.comercial, agora=self.agora)
        self.assertEqual(resultado.estado.valor_confirmado_centavos, 4001)
        self.assertFalse(resultado.aplicar_cumprimento_material)

    def test_reembolso_e_contestacao_preservam_pagamento_sem_efeito_fisico(self):
        pago = self.simular(SituacaoFinanceira.CONFIRMADO).estado
        pagamento = pago.confirmacao.recurso
        reembolso = FatoFinanceiroPosterior(
            RecursoFinanceiro(TipoRecursoFinanceiro.REFUND, "mock_reembolso", MOCK), pagamento, "BRL", 350,
        )
        contestacao = FatoFinanceiroPosterior(
            RecursoFinanceiro(TipoRecursoFinanceiro.CHARGEBACK, "mock_contestacao", MOCK), pagamento, "BRL", 1000,
        )
        resultado = conciliar_fato_posterior(pago, reembolso)
        self.assertFalse(resultado.aplicar_cumprimento_material)
        self.assertTrue(conciliar_fato_posterior(resultado.estado, reembolso).replay)
        estado = conciliar_fato_posterior(resultado.estado, contestacao).estado
        self.assertEqual(estado.valor_confirmado_centavos, 12350)
        self.assertEqual(estado.valor_reembolsado_centavos, 350)
        self.assertEqual(estado.situacao, SituacaoFinanceira.CONFIRMADO)
        self.assertEqual(estado.fatos_posteriores, (reembolso, contestacao))
        excedente = replace(reembolso, recurso=replace(reembolso.recurso, identificador="mock_excedente"),
                            valor_centavos=12001)
        excesso = conciliar_fato_posterior(estado, excedente)
        self.assertEqual(excesso.situacao, SituacaoConciliacao.DIVERGENCIA)
        self.assertEqual(excesso.estado.fatos_posteriores, estado.fatos_posteriores)


class RevisaoSequencias(TestCase):
    def setUp(self):
        self.contexto = contexto_material()
        self.comercial = ContextoComercial(
            self.contexto.obrigacao.pedido_id, SituacaoPedido.PENDENTE,
            SituacaoReserva.ATIVA, PRAZO, True,
        )
        self.mock = CheckoutMock(relogio=lambda: AGORA)
        self.mock.criar_sessao(self.contexto)

    def divergir(self):
        observacao = replace(observacao_confirmada(self.contexto), valor_centavos=1)
        resultado = self.mock.simular_observacao(self.contexto, observacao, self.comercial)
        self.assertEqual(resultado.situacao, SituacaoConciliacao.DIVERGENCIA)
        self.assertTrue(resultado.estado.conciliacao_pendente)

    def test_divergencia_pendente_nao_deve_ser_apagada_por_status_pendente(self):
        self.divergir()
        resultado = self.mock.simular_resultado(self.contexto, SituacaoFinanceira.PENDENTE, self.comercial)
        self.assertTrue(resultado.estado.conciliacao_pendente,
                        "DIVERGENCIA foi substituida por REGULAR sem resolucao explicita")

    def test_divergencia_pendente_nao_deve_ser_apagada_por_rejeicao(self):
        self.divergir()
        resultado = self.mock.simular_resultado(self.contexto, SituacaoFinanceira.REJEITADO, self.comercial)
        self.assertTrue(resultado.estado.conciliacao_pendente,
                        "REJEITADO apagou DIVERGENCIA e retornou preservar_reserva=False")

    def test_confirmacao_deve_preservar_fato_sem_autorizar_cumprimento_com_divergencia_nao_resolvida(self):
        self.divergir()
        resultado = self.mock.simular_observacao(self.contexto, observacao_confirmada(self.contexto), self.comercial)
        self.assertIsNotNone(resultado.estado.confirmacao)
        self.assertFalse(resultado.aplicar_cumprimento_material,
                         "Confirmacao posterior zerou a divergencia e autorizou cumprimento")

    def test_indeterminacao_pode_ser_resolvida_por_confirmacao_correlacionada(self):
        self.mock.simular_resultado(self.contexto, SituacaoFinanceira.INDETERMINADO, self.comercial)
        resultado = self.mock.simular_observacao(self.contexto, observacao_confirmada(self.contexto), self.comercial)
        self.assertEqual(resultado.situacao, SituacaoConciliacao.REGULAR)
        self.assertTrue(resultado.aplicar_cumprimento_material)

    def test_confirmado_divergencia_replay_preserva_pendencia_e_fato(self):
        confirmado = observacao_confirmada(self.contexto)
        primeiro = self.mock.simular_observacao(self.contexto, confirmado, self.comercial)
        self.divergir()
        replay = self.mock.simular_observacao(self.contexto, confirmado, self.comercial)
        self.assertTrue(replay.replay)
        self.assertTrue(replay.estado.conciliacao_pendente)
        self.assertEqual(primeiro.estado.confirmacao, replay.estado.confirmacao)
        self.assertFalse(replay.aplicar_cumprimento_material)

    def test_dois_pagamentos_preservam_primeiro_e_marcam_conflito(self):
        primeiro = observacao_confirmada(self.contexto)
        self.mock.simular_observacao(self.contexto, primeiro, self.comercial)
        segundo = replace(primeiro, recurso=replace(primeiro.recurso, identificador="mock_segundo_pagamento"))
        conflito = self.mock.simular_observacao(self.contexto, segundo, self.comercial)
        self.assertEqual(conflito.situacao, SituacaoConciliacao.CONFLITO)
        self.assertEqual(conflito.estado.confirmacao.recurso, primeiro.recurso)
        self.assertFalse(conflito.aplicar_cumprimento_material)

    def test_mesma_chave_em_oito_threads_retoma_mesma_sessao_na_instancia(self):
        barrier = Barrier(8)
        def criar(_):
            barrier.wait(timeout=5)
            return self.mock.criar_sessao(self.contexto)
        with ThreadPoolExecutor(max_workers=8) as executor:
            sessoes = list(executor.map(criar, range(8)))
        self.assertTrue(all(sessao is sessoes[0] for sessao in sessoes))

    def test_oito_chaves_na_mesma_obrigacao_admitem_uma_intencao_na_instancia(self):
        mock = CheckoutMock(relogio=lambda: AGORA)
        barrier = Barrier(8)
        def criar(i):
            contexto = replace(self.contexto, chave_idempotencia=f"mock-chave-{i}",
                               tentativa_id=f"mock-tentativa-{i}", referencia_externa=f"mock-ref-{i}")
            barrier.wait(timeout=5)
            try:
                mock.criar_sessao(contexto)
                return "criada"
            except ConflitoFinanceiro:
                return "conflito"
        with ThreadPoolExecutor(max_workers=8) as executor:
            resultados = list(executor.map(criar, range(8)))
        self.assertEqual(resultados.count("criada"), 1)
        self.assertEqual(resultados.count("conflito"), 7)


class TestesPreservacaoPendencias(TestCase):
    def setUp(self):
        self.contexto = contexto_material()
        self.comercial = ContextoComercial(
            "pedido-1", SituacaoPedido.PENDENTE, SituacaoReserva.ATIVA, PRAZO, True,
        )

    def preparar_pendencia(self, pendencia):
        mock = CheckoutMock(relogio=lambda: AGORA)
        mock.criar_sessao(self.contexto)
        observacao = observacao_confirmada(self.contexto)
        if pendencia is SituacaoConciliacao.DIVERGENCIA:
            mock.simular_observacao(
                self.contexto, replace(observacao, valor_centavos=1), self.comercial,
            )
        else:
            mock.simular_observacao(self.contexto, observacao, self.comercial)
            outra = replace(
                observacao, recurso=replace(observacao.recurso, identificador="mock_outro_pagamento"),
            )
            mock.simular_observacao(self.contexto, outra, self.comercial)
        self.assertEqual(mock.consultar_situacao(self.contexto).conciliacao, pendencia)
        return mock

    def test_pendencias_sobrevivem_a_todos_os_status_de_pagamento(self):
        for pendencia in (SituacaoConciliacao.DIVERGENCIA, SituacaoConciliacao.CONFLITO):
            for situacao in (*SituacaoFinanceira, None):
                with self.subTest(pendencia=pendencia, situacao=situacao):
                    mock = self.preparar_pendencia(pendencia)
                    observacao = replace(observacao_confirmada(self.contexto), situacao=situacao)
                    resultado = mock.simular_observacao(self.contexto, observacao, self.comercial)
                    self.assertEqual(resultado.situacao, pendencia)
                    self.assertEqual(resultado.estado.conciliacao, pendencia)
                    self.assertTrue(resultado.estado.conciliacao_pendente)
                    self.assertTrue(resultado.preservar_reserva)
                    self.assertFalse(resultado.aplicar_cumprimento_material)
                    if situacao is SituacaoFinanceira.CONFIRMADO:
                        self.assertIsNotNone(resultado.estado.confirmacao)

    def test_pendencia_nao_dispensa_validacao_da_observacao(self):
        original = observacao_confirmada(self.contexto)
        for pendencia in (SituacaoConciliacao.DIVERGENCIA, SituacaoConciliacao.CONFLITO):
            for observacao in (
                replace(original, valor_centavos=1),
                replace(original, moeda="USD"),
                replace(original, correlacao=replace(original.correlacao, finalidade=FinalidadeFinanceira.FRETE)),
                replace(original, correlacao=replace(original.correlacao, referencia_externa="mock_outra_ref")),
                replace(original, correlacao=replace(original.correlacao, empresa_recebedora_id="mock_outra_empresa")),
                replace(original, correlacao=replace(original.correlacao, proveniencia=HOMOLOG)),
                replace(original, recurso=replace(original.recurso, proveniencia=HOMOLOG)),
                replace(original, ocorrido_em=AGORA + timedelta(seconds=1)),
            ):
                with self.subTest(pendencia=pendencia, observacao=observacao):
                    mock = self.preparar_pendencia(pendencia)
                    anterior = mock.consultar_situacao(self.contexto).confirmacao
                    resultado = mock.simular_observacao(self.contexto, observacao, self.comercial)
                    self.assertEqual(resultado.estado.conciliacao, pendencia)
                    self.assertEqual(resultado.estado.confirmacao, anterior)
                    self.assertFalse(resultado.aplicar_cumprimento_material)
                    self.assertTrue(resultado.preservar_reserva)

    def test_fatos_posteriores_nao_apagam_pendencias(self):
        for pendencia in (SituacaoConciliacao.DIVERGENCIA, SituacaoConciliacao.CONFLITO):
            for tipo in (TipoRecursoFinanceiro.REFUND, TipoRecursoFinanceiro.CHARGEBACK):
                with self.subTest(pendencia=pendencia, tipo=tipo):
                    mock = self.preparar_pendencia(pendencia)
                    estado = mock.simular_observacao(
                        self.contexto, observacao_confirmada(self.contexto), self.comercial,
                    ).estado
                    fato = FatoFinanceiroPosterior(
                        RecursoFinanceiro(tipo, "mock_fato_posterior", MOCK),
                        estado.confirmacao.recurso, "BRL", 100,
                    )
                    aceito = conciliar_fato_posterior(estado, fato)
                    self.assertEqual(aceito.estado.conciliacao, pendencia)
                    self.assertEqual(aceito.estado.fatos_posteriores, (fato,))
                    self.assertEqual(aceito.estado.confirmacao, estado.confirmacao)
                    self.assertTrue(aceito.preservar_reserva)
                    replay = conciliar_fato_posterior(aceito.estado, fato)
                    self.assertTrue(replay.replay)
                    self.assertIs(replay.estado, aceito.estado)
                    self.assertTrue(replay.preservar_reserva)
                    self.assertFalse(replay.aplicar_cumprimento_material)
                    for invalido in (
                        replace(fato, pagamento=replace(fato.pagamento, identificador="mock_sem_vinculo")),
                        replace(fato, valor_centavos=estado.confirmacao.valor_centavos + 1),
                    ):
                        rejeitado = conciliar_fato_posterior(estado, invalido)
                        self.assertEqual(rejeitado.estado.conciliacao, pendencia)
                        self.assertEqual(rejeitado.estado.fatos_posteriores, ())
                        self.assertEqual(rejeitado.estado.confirmacao, estado.confirmacao)
                        self.assertTrue(rejeitado.preservar_reserva)
                    conflito = conciliar_fato_posterior(aceito.estado, replace(fato, valor_centavos=101))
                    self.assertEqual(conflito.estado.conciliacao, SituacaoConciliacao.CONFLITO)
                    self.assertEqual(conflito.estado.fatos_posteriores, (fato,))
                    self.assertFalse(conflito.aplicar_cumprimento_material)

    def test_indeterminacao_sem_divergencia_pode_ser_esclarecida(self):
        for situacao in (
            SituacaoFinanceira.PENDENTE, SituacaoFinanceira.REJEITADO, SituacaoFinanceira.CONFIRMADO,
        ):
            with self.subTest(situacao=situacao):
                mock = CheckoutMock(relogio=lambda: AGORA)
                mock.criar_sessao(self.contexto)
                mock.simular_resultado(self.contexto, SituacaoFinanceira.INDETERMINADO, self.comercial)
                resultado = mock.simular_resultado(self.contexto, situacao, self.comercial)
                self.assertEqual(resultado.estado.conciliacao, SituacaoConciliacao.REGULAR)
                self.assertEqual(resultado.estado.situacao, situacao)
                self.assertEqual(
                    resultado.aplicar_cumprimento_material, situacao is SituacaoFinanceira.CONFIRMADO,
                )

    def test_confirmacao_tardia_ou_cancelada_preserva_pendencia_e_fato(self):
        for pendencia in (SituacaoConciliacao.DIVERGENCIA, SituacaoConciliacao.CONFLITO):
            for comercial in (
                replace(self.comercial, pedido=SituacaoPedido.CANCELADO),
                replace(self.comercial, cancelamento_solicitado=True),
                replace(self.comercial, reserva=SituacaoReserva.EXPIRADA, reserva_expira_em=AGORA),
                replace(self.comercial, elegivel_para_cumprimento=False),
            ):
                with self.subTest(pendencia=pendencia, comercial=comercial):
                    mock = self.preparar_pendencia(pendencia)
                    resultado = mock.simular_observacao(
                        self.contexto, observacao_confirmada(self.contexto), comercial,
                    )
                    self.assertEqual(resultado.estado.conciliacao, pendencia)
                    self.assertEqual(resultado.estado.confirmacao.confirmado_em, AGORA)
                    self.assertFalse(resultado.aplicar_cumprimento_material)

    def test_replay_de_confirmacao_pendente_preserva_reserva_sem_reaplicar(self):
        for pendencia in (SituacaoConciliacao.DIVERGENCIA, SituacaoConciliacao.CONFLITO):
            with self.subTest(pendencia=pendencia):
                mock = self.preparar_pendencia(pendencia)
                observacao = observacao_confirmada(self.contexto)
                primeiro = mock.simular_observacao(self.contexto, observacao, self.comercial)
                replay = mock.simular_observacao(self.contexto, observacao, self.comercial)
                self.assertEqual(replay.estado, primeiro.estado)
                self.assertEqual(replay.estado.conciliacao, pendencia)
                self.assertTrue(replay.replay)
                self.assertTrue(replay.preservar_reserva)
                self.assertFalse(replay.aplicar_cumprimento_material)
