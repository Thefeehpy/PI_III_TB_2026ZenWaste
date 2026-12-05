"""Leituras locais sem HTTP ou IA; lacunas e moeda original permanecem explícitas."""

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal, localcontext
import re

from mercado.models import ExecucaoImportacaoMercado as Execucao
from mercado.models import ObservacaoReferenciaMercado as Observacao

from .contratos import proximo_mes
from .fontes import CATALOGO_PTAX, PTAX, SERIE_PTAX


def ultimo_lote_valido(fonte):
    return Execucao.objects.filter(fonte=fonte, status=Execucao.Status.PUBLICADA).order_by("-coletado_em", "-id").first()


def historico_serie(serie):
    """Uma edição vigente por período, inclusive o null que revisou um valor antigo."""
    return Observacao.objects.filter(serie=serie, execucao__status=Execucao.Status.PUBLICADA).order_by(
        "periodo_inicio", "periodo_fim", "-revisao",
    ).distinct("periodo_inicio", "periodo_fim")


def comparar_mensal(serie):
    if serie.periodicidade != "mensal":
        raise ValueError("SERIE_NAO_MENSAL")
    pontos = list(historico_serie(serie))
    atual = next((p for p in reversed(pontos) if p.valor is not None), None)
    if atual is None:
        return {"atual": None, "anterior": None, "variacao_percentual": None}
    mes_anterior = (atual.periodo_inicio - timedelta(days=1)).replace(day=1)
    anterior = next((p for p in pontos if p.periodo_inicio == mes_anterior), None)
    with localcontext() as contexto:
        contexto.prec = 64
        variacao = ((atual.valor / anterior.valor - 1) * 100) if anterior and anterior.valor else None
    return {"atual": atual, "anterior": anterior, "variacao_percentual": variacao}


def observacoes_publicaveis(serie):
    # A importação validada não equivale à liberação de redistribuição de uma série.
    return historico_serie(serie) if serie.publicacao_habilitada else Observacao.objects.none()


@dataclass(frozen=True)
class CalendarioValidado:
    """Atestado operacional revisado, não derivado de weekdays nem da própria PTAX.

    A INT-02 não obtém/atesta calendários automaticamente. A integração futura deve
    fornecer dias de fechamento esperados do mês e hash da evidência revisada.
    """

    mes: date
    dias_esperados: frozenset[date]
    fonte: str
    evidencia_sha256: str

    def valido(self, mes):
        return (self.mes == mes and mes.day == 1 and self.fonte == CATALOGO_PTAX
                and bool(re.fullmatch(r"[a-f0-9]{64}", self.evidencia_sha256))
                and bool(self.dias_esperados)
                and all(type(d) is date and mes <= d < proximo_mes(mes) for d in self.dias_esperados))


def conversao_mensal_indicativa(observacao, *, calendario=None):
    original = {"valor_original": observacao.valor, "moeda_original": observacao.serie.moeda_original,
                "unidade_original": observacao.serie.unidade_original, "valor_brl": None,
                "media_ptax_venda": None, "execucoes_ptax": (), "motivo": "COBERTURA_NAO_VALIDADA"}
    mes = observacao.periodo_inicio
    if (observacao.valor is None or observacao.serie.moeda_original != "USD"
            or observacao.serie.unidade_original != "USD/mt" or mes.day != 1
            or observacao.periodo_fim != proximo_mes(mes)):
        return {**original, "motivo": "REFERENCIA_INCOMPATIVEL"}
    if not isinstance(calendario, CalendarioValidado) or not calendario.valido(mes):
        return original
    # Versão de definição exata: não misturar fechamento com compra ou outra moeda.
    pontos = list(Observacao.objects.filter(
        serie__fonte=PTAX, serie__codigo=SERIE_PTAX.codigo,
        serie__versao_definicao=SERIE_PTAX.versao_definicao, serie__publicacao_habilitada=True,
        execucao__status=Execucao.Status.PUBLICADA, periodo_inicio__gte=mes, periodo_inicio__lt=proximo_mes(mes),
    ).order_by("periodo_inicio", "-revisao").distinct("periodo_inicio"))
    fechamentos = {p.periodo_inicio: p for p in pontos if p.valor is not None}
    if set(fechamentos) != set(calendario.dias_esperados):
        return {**original, "motivo": "COBERTURA_INCOMPLETA_OU_DIVERGENTE"}
    with localcontext() as contexto:
        contexto.prec = 64
        media = sum((p.valor for p in fechamentos.values()), Decimal(0)) / Decimal(len(fechamentos))
        convertido = observacao.valor * media
    return {**original, "valor_brl": convertido, "unidade_brl": "BRL/mt", "media_ptax_venda": media,
            "execucoes_ptax": tuple(sorted({str(p.execucao_id) for p in fechamentos.values()})),
            "calendario_sha256": calendario.evidencia_sha256, "motivo": "CONVERSAO_INDICATIVA"}
