"""Contratos e decisões puras do checkout hospedado de pedidos."""

import hashlib
import json
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timezone
from decimal import Context, Decimal, ROUND_HALF_UP, localcontext
from enum import Enum
from typing import Protocol


class ErroFinanceiro(ValueError):
    """Violação de uma regra do checkout hospedado."""


class OperacaoFinanceiraIndisponivel(ErroFinanceiro):
    pass


class ConflitoFinanceiro(ErroFinanceiro):
    pass


class ModoFinanceiro(str, Enum):
    MOCK = "MOCK"
    MERCADO_PAGO_HOMOLOG = "MERCADO_PAGO_HOMOLOG"
    MERCADO_PAGO_PROD = "MERCADO_PAGO_PROD"
    ASAAS_PIX_SANDBOX = "ASAAS_PIX_SANDBOX"


class AmbienteFinanceiro(str, Enum):
    DESCONHECIDO = "desconhecido"
    MOCK = "mock"
    HOMOLOGACAO = "homologacao"
    PRODUCAO = "producao"
    SANDBOX = "sandbox"


class ProvedorFinanceiro(str, Enum):
    MOCK = "mock"
    MERCADO_PAGO = "mercado_pago"
    ASAAS = "asaas"


# A proveniência é declarada por configuração/evidência do backend.
_PROVENIENCIA_POR_MODO = {
    ModoFinanceiro.MOCK: (ProvedorFinanceiro.MOCK, AmbienteFinanceiro.MOCK),
    ModoFinanceiro.MERCADO_PAGO_HOMOLOG: (
        ProvedorFinanceiro.MERCADO_PAGO, AmbienteFinanceiro.HOMOLOGACAO,
    ),
    ModoFinanceiro.MERCADO_PAGO_PROD: (
        ProvedorFinanceiro.MERCADO_PAGO, AmbienteFinanceiro.PRODUCAO,
    ),
    ModoFinanceiro.ASAAS_PIX_SANDBOX: (ProvedorFinanceiro.ASAAS, AmbienteFinanceiro.SANDBOX),
}


class FinalidadeFinanceira(str, Enum):
    MATERIAL = "material"
    FRETE = "frete"


class TipoRecursoFinanceiro(str, Enum):
    SESSAO = "sessao"
    ORDER = "order"
    PREFERENCE = "preference"
    PAYMENT = "payment"
    REFUND = "refund"
    CHARGEBACK = "chargeback"


class SituacaoFinanceira(str, Enum):
    SESSAO_CRIADA = "sessao_criada"
    PROCESSANDO = "processando"
    PENDENTE = "pendente"
    CONFIRMADO = "confirmado"
    REJEITADO = "rejeitado"
    CANCELADO = "cancelado"
    EXPIRADO = "expirado"
    INDETERMINADO = "indeterminado"


class SituacaoConciliacao(str, Enum):
    REGULAR = "regular"
    INDETERMINADO = "resultado_indeterminado"
    SEM_CORRESPONDENCIA = "sem_correspondencia"
    DIVERGENCIA = "divergencia"
    CONFLITO = "conflito_de_fatos"
    RESERVA_EXPIRADA = "reserva_expirada"
    CHECKOUT_EXPIRADO = "checkout_expirado"
    CANCELAMENTO_COMERCIAL = "cancelamento_comercial"
    CUMPRIMENTO_INELEGIVEL = "cumprimento_inelegivel"


class SituacaoPedido(str, Enum):
    AGUARDANDO_PAGAMENTO = "awaiting_payment"
    PENDENTE = "pending"
    PAGO = "paid"
    FALHOU = "failed"
    CANCELADO = "canceled"
    EXPIRADO = "expired"


class SituacaoReserva(str, Enum):
    ATIVA = "ativa"
    EXPIRADA = "expirada"
    ENCERRADA = "encerrada"


COMISSAO_ZENWASTE_CENTAVOS = 0
CENTAVO = Decimal("0.01")
VALOR_MAXIMO = Decimal("999999999999.99")
CENTAVOS_MAXIMOS = 99_999_999_999_999


def _identificador(valor: str) -> None:
    if (
        not isinstance(valor, str) or not 1 <= len(valor) <= 128
        or valor.strip() != valor or not valor.isprintable()
    ):
        raise ErroFinanceiro("Identificador financeiro inválido.")


def _data_utc(valor: datetime) -> datetime:
    if not isinstance(valor, datetime) or valor.utcoffset() is None:
        raise ErroFinanceiro("Informe uma data financeira com fuso horário.")
    return valor.astimezone(timezone.utc)


def _decimal_exato(valor: Decimal, unidade: Decimal, maximo: Decimal) -> None:
    if not isinstance(valor, Decimal) or not valor.is_finite() or not 0 < valor <= maximo:
        raise ErroFinanceiro("Valor decimal fora dos limites financeiros.")
    with localcontext(Context(prec=32)):
        if valor.quantize(unidade) != valor:
            raise ErroFinanceiro("Precisão decimal inválida.")


def _centavos_validos(valor: int) -> bool:
    return type(valor) is int and 0 < valor <= CENTAVOS_MAXIMOS


def calcular_resumo_dados(dados: dict) -> str:
    conteudo = json.dumps(dados, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(conteudo.encode("utf-8")).hexdigest()


def valor_em_centavos(valor: Decimal) -> int:
    """Converte um montante BRL já expresso com precisão de centavos."""
    _decimal_exato(valor, CENTAVO, VALOR_MAXIMO)
    with localcontext(Context(prec=32)):
        return int(valor * 100)


def calcular_material_centavos(quantidade: Decimal, preco_unitario: Decimal) -> int:
    """Usa os campos comerciais congelados no pedido e arredonda só o total."""
    _decimal_exato(quantidade, Decimal("0.001"), Decimal("999999999.999"))
    _decimal_exato(preco_unitario, CENTAVO, Decimal("9999999999.99"))
    with localcontext(Context(prec=32)):
        total = (quantidade * preco_unitario).quantize(CENTAVO, rounding=ROUND_HALF_UP)
    return valor_em_centavos(total)


@dataclass(frozen=True)
class ProvenienciaFinanceira:
    modo: ModoFinanceiro
    provedor: ProvedorFinanceiro
    ambiente: AmbienteFinanceiro
    conta_recebedora_ref: str
    aplicacao_ref: str

    def __post_init__(self):
        if (
            not isinstance(self.modo, ModoFinanceiro)
            or not isinstance(self.provedor, ProvedorFinanceiro)
            or not isinstance(self.ambiente, AmbienteFinanceiro)
            or _PROVENIENCIA_POR_MODO[self.modo] != (self.provedor, self.ambiente)
        ):
            raise ErroFinanceiro("Proveniência financeira incompatível.")
        _identificador(self.conta_recebedora_ref)
        _identificador(self.aplicacao_ref)


def elegivel_para_indicadores_reais(
    proveniencia: ProvenienciaFinanceira | None, *, producao_comprovada: bool
) -> bool:
    """Filtro de proveniência. A comprovação vem de evidência externa ao DTO."""
    return (
        producao_comprovada is True
        and proveniencia is not None
        and proveniencia.ambiente is AmbienteFinanceiro.PRODUCAO
    )


@dataclass(frozen=True)
class RecebedorAutorizado:
    empresa_id: str
    finalidade: FinalidadeFinanceira
    proveniencia: ProvenienciaFinanceira

    def __post_init__(self):
        _identificador(self.empresa_id)
        if not isinstance(self.finalidade, FinalidadeFinanceira) or not isinstance(
            self.proveniencia, ProvenienciaFinanceira
        ):
            raise ErroFinanceiro("Autorização de recebedor inválida.")


@dataclass(frozen=True)
class ObrigacaoFinanceira:
    pedido_id: str
    finalidade: FinalidadeFinanceira
    empresa_pagadora_id: str
    empresa_recebedora_id: str
    valor_centavos: int
    moeda: str = "BRL"

    def __post_init__(self):
        for identificador in (self.pedido_id, self.empresa_pagadora_id, self.empresa_recebedora_id):
            _identificador(identificador)
        if self.empresa_pagadora_id == self.empresa_recebedora_id:
            raise ErroFinanceiro("Pagador e recebedor devem ser empresas distintas.")
        if not isinstance(self.finalidade, FinalidadeFinanceira):
            raise ErroFinanceiro("Finalidade financeira inválida.")
        if self.moeda != "BRL" or not _centavos_validos(self.valor_centavos):
            raise ErroFinanceiro("Montante BRL inválido.")

    @classmethod
    def material(
        cls, *, pedido_id: str, compradora_id: str, vendedora_id: str,
        quantidade: Decimal, preco_unitario: Decimal,
    ) -> "ObrigacaoFinanceira":
        return cls(
            pedido_id, FinalidadeFinanceira.MATERIAL, compradora_id, vendedora_id,
            calcular_material_centavos(quantidade, preco_unitario),
        )

    @classmethod
    def frete(
        cls, *, pedido_id: str, pagadora_id: str, transportadora_id: str, valor_frete: Decimal
    ) -> "ObrigacaoFinanceira":
        return cls(
            pedido_id, FinalidadeFinanceira.FRETE, pagadora_id, transportadora_id,
            valor_em_centavos(valor_frete),
        )

    @property
    def comissao_zenwaste_centavos(self) -> int:
        return COMISSAO_ZENWASTE_CENTAVOS


@dataclass(frozen=True)
class ContextoFinanceiro:
    obrigacao: ObrigacaoFinanceira
    recebedor: RecebedorAutorizado
    tentativa_id: str
    referencia_externa: str
    chave_idempotencia: str
    expira_em: datetime

    def __post_init__(self):
        for identificador in (self.tentativa_id, self.referencia_externa, self.chave_idempotencia):
            _identificador(identificador)
        if (
            self.recebedor.empresa_id != self.obrigacao.empresa_recebedora_id
            or self.recebedor.finalidade is not self.obrigacao.finalidade
        ):
            raise ErroFinanceiro("Recebedor não autorizado para a obrigação financeira.")
        object.__setattr__(self, "expira_em", _data_utc(self.expira_em))

    @property
    def digest(self) -> str:
        dados = asdict(self)
        dados["expira_em"] = self.expira_em.isoformat()
        return calcular_resumo_dados(dados)

    @property
    def correlacao(self) -> "CorrelacaoFinanceira":
        return CorrelacaoFinanceira(
            self.obrigacao.pedido_id, self.tentativa_id, self.obrigacao.finalidade,
            self.recebedor.empresa_id, self.referencia_externa, self.recebedor.proveniencia,
        )


@dataclass(frozen=True)
class CorrelacaoFinanceira:
    pedido_id: str
    tentativa_id: str
    finalidade: FinalidadeFinanceira
    empresa_recebedora_id: str
    referencia_externa: str
    proveniencia: ProvenienciaFinanceira


@dataclass(frozen=True)
class RecursoFinanceiro:
    tipo: TipoRecursoFinanceiro
    identificador: str
    proveniencia: ProvenienciaFinanceira

    def __post_init__(self):
        _identificador(self.identificador)
        if not isinstance(self.tipo, TipoRecursoFinanceiro) or not isinstance(
            self.proveniencia, ProvenienciaFinanceira
        ):
            raise ErroFinanceiro("Identidade de recurso financeiro inválida.")


@dataclass(frozen=True)
class NotificacaoFinanceira:
    """Sinal autenticado pelo futuro adapter, para consulta independente do recurso."""

    evento_id: str
    recurso: RecursoFinanceiro
    tipo_evento: str = ""
    referencia_externa: str = ""

    def __post_init__(self):
        _identificador(self.evento_id)


@dataclass(frozen=True)
class ObservacaoPagamento:
    """Resultado traduzido de uma consulta confiável, antes da conciliação."""

    correlacao: CorrelacaoFinanceira
    recurso: RecursoFinanceiro
    situacao: SituacaoFinanceira | None
    situacao_original: str
    moeda: str
    valor_centavos: int
    ocorrido_em: datetime

    def __post_init__(self):
        _identificador(self.situacao_original)
        object.__setattr__(self, "ocorrido_em", _data_utc(self.ocorrido_em))


@dataclass(frozen=True)
class FatoFinanceiroConfirmado:
    correlacao: CorrelacaoFinanceira
    recurso: RecursoFinanceiro
    moeda: str
    valor_centavos: int
    confirmado_em: datetime

    def __post_init__(self):
        if (
            self.recurso.tipo is not TipoRecursoFinanceiro.PAYMENT
            or self.recurso.proveniencia != self.correlacao.proveniencia
            or self.moeda != "BRL"
            or not _centavos_validos(self.valor_centavos)
        ):
            raise ErroFinanceiro("Fato de pagamento inválido.")
        object.__setattr__(self, "confirmado_em", _data_utc(self.confirmado_em))


@dataclass(frozen=True)
class FatoFinanceiroPosterior:
    """Um reembolso ou uma contestação confirmada, vinculado ao pagamento original."""

    recurso: RecursoFinanceiro
    pagamento: RecursoFinanceiro
    moeda: str
    valor_centavos: int

    def __post_init__(self):
        if (
            self.recurso.tipo not in {TipoRecursoFinanceiro.REFUND, TipoRecursoFinanceiro.CHARGEBACK}
            or self.pagamento.tipo is not TipoRecursoFinanceiro.PAYMENT
            or self.recurso.proveniencia != self.pagamento.proveniencia
        ):
            raise ErroFinanceiro("Vínculo de reembolso ou contestação inválido.")
        if not _centavos_validos(self.valor_centavos):
            raise ErroFinanceiro("Montante de reembolso ou contestação inválido.")


@dataclass(frozen=True)
class EstadoFinanceiro:
    contexto: ContextoFinanceiro
    situacao: SituacaoFinanceira
    situacao_original: str
    conciliacao: SituacaoConciliacao = SituacaoConciliacao.REGULAR
    confirmacao: FatoFinanceiroConfirmado | None = None
    fatos_posteriores: tuple[FatoFinanceiroPosterior, ...] = ()

    @property
    def conciliacao_pendente(self) -> bool:
        return self.conciliacao is not SituacaoConciliacao.REGULAR

    @property
    def valor_confirmado_centavos(self) -> int:
        return self.confirmacao.valor_centavos if self.confirmacao else 0

    @property
    def valor_reembolsado_centavos(self) -> int:
        return sum(
            fato.valor_centavos for fato in self.fatos_posteriores
            if fato.recurso.tipo is TipoRecursoFinanceiro.REFUND
        )


@dataclass(frozen=True)
class SessaoCheckout:
    estado: EstadoFinanceiro
    recurso: RecursoFinanceiro | None
    checkout_url: str | None = None


@dataclass(frozen=True)
class ContextoComercial:
    pedido_id: str
    pedido: SituacaoPedido
    reserva: SituacaoReserva
    reserva_expira_em: datetime
    elegivel_para_cumprimento: bool
    cancelamento_solicitado: bool = False

    def __post_init__(self):
        _identificador(self.pedido_id)
        if not isinstance(self.pedido, SituacaoPedido) or not isinstance(self.reserva, SituacaoReserva):
            raise ErroFinanceiro("Situação comercial inválida.")
        object.__setattr__(self, "reserva_expira_em", _data_utc(self.reserva_expira_em))


@dataclass(frozen=True)
class ResultadoConciliacao:
    estado: EstadoFinanceiro | None
    situacao: SituacaoConciliacao
    observacao: ObservacaoPagamento | FatoFinanceiroPosterior
    aplicar_cumprimento_material: bool = False
    preservar_reserva: bool = False
    replay: bool = False


_ESTADOS_ENCERRADOS = frozenset({
    SituacaoFinanceira.REJEITADO, SituacaoFinanceira.CANCELADO, SituacaoFinanceira.EXPIRADO,
})
_ESTADOS_EM_ABERTO = frozenset({
    SituacaoFinanceira.SESSAO_CRIADA, SituacaoFinanceira.PROCESSANDO,
    SituacaoFinanceira.PENDENTE, SituacaoFinanceira.INDETERMINADO,
})
_PENDENCIAS_QUE_EXIGEM_RESOLUCAO = frozenset({
    SituacaoConciliacao.DIVERGENCIA, SituacaoConciliacao.CONFLITO,
})
_TRANSICOES = {
    SituacaoFinanceira.SESSAO_CRIADA: frozenset({
        SituacaoFinanceira.PROCESSANDO, SituacaoFinanceira.PENDENTE, *_ESTADOS_ENCERRADOS,
    }),
    SituacaoFinanceira.PROCESSANDO: frozenset({
        SituacaoFinanceira.PENDENTE, *_ESTADOS_ENCERRADOS,
    }),
    SituacaoFinanceira.PENDENTE: _ESTADOS_ENCERRADOS,
    SituacaoFinanceira.INDETERMINADO: frozenset({
        SituacaoFinanceira.SESSAO_CRIADA, SituacaoFinanceira.PROCESSANDO,
        SituacaoFinanceira.PENDENTE, *_ESTADOS_ENCERRADOS,
    }),
}


def _preservar_pendencia(
    estado: EstadoFinanceiro, proposta: SituacaoConciliacao,
) -> SituacaoConciliacao:
    """Observacoes nao resolvem divergencias; um novo conflito pode agrava-las."""
    if SituacaoConciliacao.CONFLITO in (estado.conciliacao, proposta):
        return SituacaoConciliacao.CONFLITO
    if estado.conciliacao is SituacaoConciliacao.DIVERGENCIA:
        return SituacaoConciliacao.DIVERGENCIA
    return proposta


def _decisao_comercial(
    comercial: ContextoComercial, confirmado_em: datetime, agora: datetime,
) -> SituacaoConciliacao:
    if comercial.pedido is SituacaoPedido.CANCELADO or comercial.cancelamento_solicitado:
        return SituacaoConciliacao.CANCELAMENTO_COMERCIAL
    if (
        comercial.pedido is SituacaoPedido.EXPIRADO
        or comercial.reserva is SituacaoReserva.EXPIRADA
        or max(confirmado_em, agora) >= comercial.reserva_expira_em
    ):
        return SituacaoConciliacao.RESERVA_EXPIRADA
    if (
        comercial.pedido not in {SituacaoPedido.AGUARDANDO_PAGAMENTO, SituacaoPedido.PENDENTE}
        or comercial.reserva is not SituacaoReserva.ATIVA
        or comercial.elegivel_para_cumprimento is not True
    ):
        return SituacaoConciliacao.CUMPRIMENTO_INELEGIVEL
    return SituacaoConciliacao.REGULAR


def conciliar_pagamento(
    estado: EstadoFinanceiro | None,
    observacao: ObservacaoPagamento,
    comercial: ContextoComercial,
    *,
    agora: datetime,
    vinculo_recurso: CorrelacaoFinanceira | None = None,
) -> ResultadoConciliacao:
    """Retorna uma decisão; a aplicação comercial durável cabe ao serviço futuro."""
    if estado is None:
        return ResultadoConciliacao(None, SituacaoConciliacao.SEM_CORRESPONDENCIA, observacao)

    agora = _data_utc(agora)
    contexto = estado.contexto
    obrigacao = contexto.obrigacao
    if (
        observacao.correlacao != contexto.correlacao
        or (vinculo_recurso is not None and vinculo_recurso != contexto.correlacao)
        or observacao.recurso.proveniencia != contexto.recebedor.proveniencia
        or observacao.moeda != obrigacao.moeda
        or not _centavos_validos(observacao.valor_centavos)
        or observacao.valor_centavos != obrigacao.valor_centavos
        or comercial.pedido_id != obrigacao.pedido_id
        or observacao.ocorrido_em > agora
        or (
            observacao.situacao is SituacaoFinanceira.CONFIRMADO
            and observacao.recurso.tipo is not TipoRecursoFinanceiro.PAYMENT
        )
        or observacao.recurso.tipo in {TipoRecursoFinanceiro.REFUND, TipoRecursoFinanceiro.CHARGEBACK}
    ):
        situacao = _preservar_pendencia(estado, SituacaoConciliacao.DIVERGENCIA)
        return ResultadoConciliacao(
            replace(estado, conciliacao=situacao), situacao, observacao, preservar_reserva=True,
        )

    if observacao.situacao is SituacaoFinanceira.CONFIRMADO:
        fato = FatoFinanceiroConfirmado(
            observacao.correlacao, observacao.recurso, observacao.moeda,
            observacao.valor_centavos, observacao.ocorrido_em,
        )
        if estado.confirmacao:
            if estado.confirmacao == fato:
                return ResultadoConciliacao(
                    estado, estado.conciliacao, observacao, replay=True,
                    preservar_reserva=estado.conciliacao in _PENDENCIAS_QUE_EXIGEM_RESOLUCAO,
                )
            situacao = SituacaoConciliacao.CONFLITO
            return ResultadoConciliacao(
                replace(estado, conciliacao=situacao), situacao, observacao,
                preservar_reserva=estado.conciliacao in _PENDENCIAS_QUE_EXIGEM_RESOLUCAO,
            )

        situacao = _decisao_comercial(comercial, fato.confirmado_em, agora)
        if situacao is SituacaoConciliacao.REGULAR and fato.confirmado_em >= contexto.expira_em:
            situacao = SituacaoConciliacao.CHECKOUT_EXPIRADO
        situacao = _preservar_pendencia(estado, situacao)
        novo_estado = replace(
            estado, situacao=SituacaoFinanceira.CONFIRMADO, confirmacao=fato,
            conciliacao=situacao, situacao_original=observacao.situacao_original,
        )
        return ResultadoConciliacao(
            novo_estado, situacao, observacao,
            preservar_reserva=situacao in _PENDENCIAS_QUE_EXIGEM_RESOLUCAO,
            aplicar_cumprimento_material=(
                situacao is SituacaoConciliacao.REGULAR
                and obrigacao.finalidade is FinalidadeFinanceira.MATERIAL
            ),
        )

    if not isinstance(observacao.situacao, SituacaoFinanceira) or (
        observacao.situacao is SituacaoFinanceira.INDETERMINADO
    ):
        situacao = _preservar_pendencia(estado, SituacaoConciliacao.INDETERMINADO)
        if estado.confirmacao or estado.situacao in _ESTADOS_ENCERRADOS:
            return ResultadoConciliacao(
                replace(estado, conciliacao=situacao), situacao, observacao,
                preservar_reserva=True,
            )
        novo_estado = replace(
            estado, situacao=SituacaoFinanceira.INDETERMINADO, conciliacao=situacao,
            situacao_original=observacao.situacao_original,
        )
        return ResultadoConciliacao(novo_estado, situacao, observacao, preservar_reserva=True)

    if (
        observacao.situacao is estado.situacao
        or observacao.situacao not in _TRANSICOES.get(estado.situacao, ())
    ):
        return ResultadoConciliacao(
            estado, estado.conciliacao, observacao,
            preservar_reserva=estado.conciliacao_pendente or estado.situacao in _ESTADOS_EM_ABERTO,
            replay=observacao.situacao is estado.situacao,
        )

    novo_estado = replace(
        estado, situacao=observacao.situacao, situacao_original=observacao.situacao_original,
        conciliacao=_preservar_pendencia(estado, SituacaoConciliacao.REGULAR),
    )
    return ResultadoConciliacao(
        novo_estado, novo_estado.conciliacao, observacao,
        preservar_reserva=novo_estado.conciliacao_pendente or novo_estado.situacao in _ESTADOS_EM_ABERTO,
    )


def conciliar_fato_posterior(
    estado: EstadoFinanceiro, fato: FatoFinanceiroPosterior,
) -> ResultadoConciliacao:
    confirmacao = estado.confirmacao
    if not confirmacao or confirmacao.recurso != fato.pagamento or confirmacao.moeda != fato.moeda:
        situacao = SituacaoConciliacao.SEM_CORRESPONDENCIA
    else:
        for anterior in estado.fatos_posteriores:
            if anterior.recurso == fato.recurso:
                if anterior == fato:
                    return ResultadoConciliacao(
                        estado, estado.conciliacao, fato, replay=True,
                        preservar_reserva=estado.conciliacao in _PENDENCIAS_QUE_EXIGEM_RESOLUCAO,
                    )
                situacao = SituacaoConciliacao.CONFLITO
                break
        else:
            acumulado = sum(
                anterior.valor_centavos for anterior in estado.fatos_posteriores
                if anterior.recurso.tipo is fato.recurso.tipo
            )
            if acumulado + fato.valor_centavos <= confirmacao.valor_centavos:
                novo_estado = replace(estado, fatos_posteriores=(*estado.fatos_posteriores, fato))
                return ResultadoConciliacao(
                    novo_estado, novo_estado.conciliacao, fato,
                    preservar_reserva=novo_estado.conciliacao in _PENDENCIAS_QUE_EXIGEM_RESOLUCAO,
                )
            situacao = SituacaoConciliacao.DIVERGENCIA
    situacao = _preservar_pendencia(estado, situacao)
    return ResultadoConciliacao(
        replace(estado, conciliacao=situacao), situacao, fato,
        preservar_reserva=situacao in _PENDENCIAS_QUE_EXIGEM_RESOLUCAO,
    )


class CheckoutHospedado(Protocol):
    def criar_sessao(self, contexto: ContextoFinanceiro) -> SessaoCheckout: ...

    def recuperar_sessao(self, contexto: ContextoFinanceiro) -> SessaoCheckout: ...

    def consultar_situacao(self, contexto: ContextoFinanceiro) -> EstadoFinanceiro: ...

    def cancelar_sessao(self, contexto: ContextoFinanceiro) -> SessaoCheckout: ...
