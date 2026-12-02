"""Ponte explícita FIN-02 → INT-03, selecionada exclusivamente pelo servidor."""
from pedidos.pagamentos.consultas import EvidenciaLeitura, FonteFinanceiraPersistida

from .contratos import ConsultaIndisponivel, EvidenciaFinanceira, SNAPSHOT_COMERCIAL_VERSAO


def mapear_evidencia(leitura):
    if not isinstance(leitura, EvidenciaLeitura) or leitura.snapshot_versao != SNAPSHOT_COMERCIAL_VERSAO:
        raise ConsultaIndisponivel("CONTRATO_FINANCEIRO_INCOMPATIVEL")
    return EvidenciaFinanceira(
        fato=leitura.fato,
        pagadora_id=leitura.pagadora_id,
        producao_comprovada=leitura.producao_comprovada,
        comprovacao_ref=leitura.comprovacao_ref,
        snapshot_comercial_sha256=leitura.snapshot_comercial_sha256,
        conciliacao=leitura.conciliacao,
        eventos_completos=leitura.eventos_completos,
        fatos_posteriores=leitura.fatos_posteriores,
        revisao=leitura.revisao,
    )


class FonteFinanceiraFIN02:
    disponivel = True
    # Fonte persistida disponível não é habilitação de indicadores produtivos.
    somente_mock = True

    def ler(self, *, empresa_id, perspectiva, pedidos_ids):
        leituras = FonteFinanceiraPersistida()._ler_no_snapshot(
            empresa_id=empresa_id, perspectiva=perspectiva, pedidos_ids=pedidos_ids)
        return tuple(mapear_evidencia(e) for e in leituras)


def fonte_financeira_padrao():
    return FonteFinanceiraFIN02()
