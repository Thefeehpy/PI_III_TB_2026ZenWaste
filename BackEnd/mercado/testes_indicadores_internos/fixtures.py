"""Evidências fictícias injetadas somente pelos testes; nenhuma PSP é chamada."""
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from mercado.intelligence.interno.contratos import EvidenciaFinanceira, Negociacao, Remessa
from mercado.intelligence.interno.elegibilidade import snapshot_comercial
from pedidos.financeiro import (AmbienteFinanceiro, CorrelacaoFinanceira, FatoFinanceiroConfirmado,
    FinalidadeFinanceira, ModoFinanceiro, ProvenienciaFinanceira, ProvedorFinanceiro,
    RecursoFinanceiro, SituacaoConciliacao, TipoRecursoFinanceiro, calcular_material_centavos)

REFERENCIA = datetime(2026, 12, 2, 15, tzinfo=timezone.utc)


def negociacao(id="ficticio-1", *, preco=Decimal(100), quantidade=Decimal(2), data=None):
    recebido = data or datetime(2026, 11, 20, 12, tzinfo=timezone.utc)
    return Negociacao(id, "compradora-ficticia", "vendedora-ficticia", "paid", False,
        quantidade, preco, (preco * quantidade).quantize(Decimal(".01")), "Metais", "Aluminio ficticio", "kg",
        "regiao-ficticia", "qualidade-ficticia", recebido - timedelta(days=1),
        (Remessa("remessa-" + id, quantidade, "kg", "vendedora-ficticia", "compradora-ficticia", False,
                 "compradora-ficticia", "completo", False, recebido),))


def evidencia(n, **campos):
    proveniencia = ProvenienciaFinanceira(ModoFinanceiro.MERCADO_PAGO_PROD, ProvedorFinanceiro.MERCADO_PAGO,
        AmbienteFinanceiro.PRODUCAO, "CONTA-FICTICIA-SEM-PROVEDOR", "APP-FICTICIA-SEM-PROVEDOR")
    correlacao = CorrelacaoFinanceira(n.id, "tentativa-" + n.id, FinalidadeFinanceira.MATERIAL,
                                    n.vendedora_id, "referencia-ficticia-" + n.id, proveniencia)
    fato = FatoFinanceiroConfirmado(correlacao,
        RecursoFinanceiro(TipoRecursoFinanceiro.PAYMENT, "pagamento-ficticio-" + n.id, proveniencia),
        "BRL", calcular_material_centavos(n.quantidade, n.preco_unitario), n.pago_em)
    return replace(EvidenciaFinanceira(fato, n.compradora_id, True, "EVIDENCIA-FICTICIA-DE-TESTE",
        snapshot_comercial(n), SituacaoConciliacao.REGULAR, True, (), "REVISAO-FICTICIA-1"), **campos)


class FonteSintetica:
    disponivel = True

    def __init__(self, evidencias):
        self.evidencias = tuple(evidencias)
        self.chamadas = []

    def ler(self, **kwargs):
        self.chamadas.append(kwargs)
        return tuple(e for e in self.evidencias if e.fato.correlacao.pedido_id in kwargs["pedidos_ids"])
