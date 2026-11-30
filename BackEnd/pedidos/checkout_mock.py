"""Strategy MOCK do checkout hospedado. Todo o estado vive na instância."""

from collections.abc import Callable
from dataclasses import replace
from datetime import datetime, timezone
from threading import RLock

from pedidos.financeiro import (
    CheckoutHospedado,
    ConflitoFinanceiro,
    CorrelacaoFinanceira,
    ContextoComercial,
    ContextoFinanceiro,
    ErroFinanceiro,
    EstadoFinanceiro,
    FinalidadeFinanceira,
    ModoFinanceiro,
    ObservacaoPagamento,
    OperacaoFinanceiraIndisponivel,
    RecursoFinanceiro,
    ResultadoConciliacao,
    SessaoCheckout,
    SituacaoFinanceira,
    TipoRecursoFinanceiro,
    conciliar_pagamento,
)


def _agora_utc() -> datetime:
    return datetime.now(timezone.utc)


def _identificador_deterministico(contexto: ContextoFinanceiro) -> str:
    return contexto.digest


class CheckoutMock:
    def __init__(
        self, *,
        relogio: Callable[[], datetime] = _agora_utc,
        gerar_identificador: Callable[[ContextoFinanceiro], str] = _identificador_deterministico,
    ):
        self._relogio = relogio
        self._gerar_identificador = gerar_identificador
        self._sessoes: dict[str, SessaoCheckout] = {}
        self._obrigacoes: set[tuple[str, FinalidadeFinanceira]] = set()
        self._tentativas: set[str] = set()
        self._referencias: set[str] = set()
        self._recursos: set[RecursoFinanceiro] = set()
        self._pagamentos: dict[RecursoFinanceiro, CorrelacaoFinanceira] = {}
        self._lock = RLock()

    @staticmethod
    def _validar_contexto(contexto: ContextoFinanceiro) -> None:
        if contexto.recebedor.proveniencia.modo is not ModoFinanceiro.MOCK:
            raise OperacaoFinanceiraIndisponivel("Contexto indisponível para o checkout MOCK.")
        if contexto.obrigacao.finalidade is not FinalidadeFinanceira.MATERIAL:
            raise OperacaoFinanceiraIndisponivel("Checkout de frete indisponível.")

    def criar_sessao(self, contexto: ContextoFinanceiro) -> SessaoCheckout:
        self._validar_contexto(contexto)
        with self._lock:
            chave = contexto.chave_idempotencia
            if chave in self._sessoes:
                return self.recuperar_sessao(contexto)

            obrigacao = (contexto.obrigacao.pedido_id, contexto.obrigacao.finalidade)
            if (
                obrigacao in self._obrigacoes or contexto.tentativa_id in self._tentativas
                or contexto.referencia_externa in self._referencias
            ):
                raise ConflitoFinanceiro("Já existe uma intenção. Consulte a tentativa original.")
            if contexto.expira_em <= self._agora():
                raise OperacaoFinanceiraIndisponivel("A intenção financeira já expirou.")

            identificador = self._gerar_identificador(contexto)
            if (
                not isinstance(identificador, str) or not 1 <= len(identificador) <= 100
                or identificador.strip() != identificador or not identificador.isprintable()
            ):
                raise ErroFinanceiro("Identificador MOCK inválido.")
            recurso = RecursoFinanceiro(
                TipoRecursoFinanceiro.SESSAO, f"mock_sessao_{identificador}", contexto.recebedor.proveniencia,
            )
            if recurso in self._recursos:
                raise ConflitoFinanceiro("Identificador de recurso MOCK já utilizado.")
            estado = EstadoFinanceiro(contexto, SituacaoFinanceira.SESSAO_CRIADA, "mock_sessao_criada")
            sessao = SessaoCheckout(estado, recurso)
            self._sessoes[chave] = sessao
            self._obrigacoes.add(obrigacao)
            self._tentativas.add(contexto.tentativa_id)
            self._referencias.add(contexto.referencia_externa)
            self._recursos.add(recurso)
            return sessao

    def recuperar_sessao(self, contexto: ContextoFinanceiro) -> SessaoCheckout:
        with self._lock:
            return self._recuperar(contexto, self._agora())

    def consultar_situacao(self, contexto: ContextoFinanceiro) -> EstadoFinanceiro:
        return self.recuperar_sessao(contexto).estado

    def cancelar_sessao(self, contexto: ContextoFinanceiro) -> SessaoCheckout:
        with self._lock:
            sessao = self.recuperar_sessao(contexto)
            estado = sessao.estado
            if estado.situacao is SituacaoFinanceira.CANCELADO:
                return sessao
            if estado.conciliacao_pendente or estado.situacao not in {
                SituacaoFinanceira.SESSAO_CRIADA, SituacaoFinanceira.PROCESSANDO, SituacaoFinanceira.PENDENTE,
            }:
                raise OperacaoFinanceiraIndisponivel("Cancelamento indisponível para esta sessão MOCK.")
            estado = replace(estado, situacao=SituacaoFinanceira.CANCELADO, situacao_original="mock_cancelado")
            return self._guardar(replace(sessao, estado=estado))

    def simular_resultado(
        self, contexto: ContextoFinanceiro, situacao: SituacaoFinanceira | None, comercial: ContextoComercial,
    ) -> ResultadoConciliacao:
        """Gera uma observação fictícia. Replays da confirmação mantêm a data original."""
        if situacao is not None and not isinstance(situacao, SituacaoFinanceira):
            raise ErroFinanceiro("Situação de simulação inválida.")
        with self._lock:
            agora = self._agora()
            sessao = self._recuperar(contexto, agora)
            anterior = sessao.estado.confirmacao
            recurso_sessao = sessao.recurso
            assert recurso_sessao is not None
            recurso = RecursoFinanceiro(
                TipoRecursoFinanceiro.PAYMENT, f"{recurso_sessao.identificador}_pagamento",
                contexto.recebedor.proveniencia,
            )
            observacao = ObservacaoPagamento(
                contexto.correlacao, recurso, situacao,
                f"mock_{situacao.value}" if situacao is not None else "mock_desconhecido",
                contexto.obrigacao.moeda, contexto.obrigacao.valor_centavos,
                anterior.confirmado_em if anterior and situacao is SituacaoFinanceira.CONFIRMADO else agora,
            )
            return self._conciliar(sessao, observacao, comercial, agora)

    def simular_observacao(
        self, contexto: ContextoFinanceiro, observacao: ObservacaoPagamento, comercial: ContextoComercial,
    ) -> ResultadoConciliacao:
        """Permite testar divergências com observações fictícias fornecidas pelo servidor."""
        with self._lock:
            agora = self._agora()
            sessao = self._recuperar(contexto, agora)
            return self._conciliar(sessao, observacao, comercial, agora)

    def _recuperar(self, contexto: ContextoFinanceiro, agora: datetime) -> SessaoCheckout:
        self._validar_contexto(contexto)
        sessao = self._sessoes.get(contexto.chave_idempotencia)
        if sessao is None:
            raise OperacaoFinanceiraIndisponivel("Sessão MOCK indisponível nesta instância.")
        if sessao.estado.contexto != contexto:
            raise ConflitoFinanceiro("Chave idempotente já utilizada com outro contexto.")
        return self._atualizar_expiracao(sessao, agora)

    def _agora(self) -> datetime:
        agora = self._relogio()
        if not isinstance(agora, datetime) or agora.utcoffset() is None:
            raise ErroFinanceiro("Relógio MOCK deve informar o fuso horário.")
        return agora

    def _conciliar(
        self, sessao: SessaoCheckout, observacao: ObservacaoPagamento,
        comercial: ContextoComercial, agora: datetime,
    ) -> ResultadoConciliacao:
        resultado = conciliar_pagamento(
            sessao.estado, observacao, comercial, agora=agora,
            vinculo_recurso=self._pagamentos.get(observacao.recurso),
        )
        if resultado.estado is not None:
            fato = resultado.estado.confirmacao
            if fato is not None:
                self._pagamentos[fato.recurso] = fato.correlacao
            self._guardar(replace(sessao, estado=resultado.estado))
        return resultado

    def _guardar(self, sessao: SessaoCheckout) -> SessaoCheckout:
        self._sessoes[sessao.estado.contexto.chave_idempotencia] = sessao
        return sessao

    def _atualizar_expiracao(self, sessao: SessaoCheckout, agora: datetime) -> SessaoCheckout:
        estado = sessao.estado
        if (
            agora >= estado.contexto.expira_em and not estado.conciliacao_pendente
            and estado.situacao in {
                SituacaoFinanceira.SESSAO_CRIADA, SituacaoFinanceira.PROCESSANDO, SituacaoFinanceira.PENDENTE,
            }
        ):
            estado = replace(estado, situacao=SituacaoFinanceira.EXPIRADO, situacao_original="mock_expirado")
            return self._guardar(replace(sessao, estado=estado))
        return sessao


def obter_checkout_hospedado(
    modo_backend: str, *,
    relogio: Callable[[], datetime] = _agora_utc,
    gerar_identificador: Callable[[ContextoFinanceiro], str] = _identificador_deterministico,
) -> CheckoutHospedado:
    """Seleciona apenas modos explicitamente disponíveis nesta etapa."""
    try:
        modo = ModoFinanceiro(modo_backend)
    except ValueError:
        raise OperacaoFinanceiraIndisponivel("Modo financeiro inválido.") from None
    if modo is not ModoFinanceiro.MOCK:
        raise OperacaoFinanceiraIndisponivel("Checkout Mercado Pago indisponível nesta etapa.")
    return CheckoutMock(relogio=relogio, gerar_identificador=gerar_identificador)
