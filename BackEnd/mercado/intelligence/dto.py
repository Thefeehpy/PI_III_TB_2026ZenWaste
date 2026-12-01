"""Contratos internos imutáveis da metodologia zw-intelligence-v1."""
from dataclasses import dataclass, fields, is_dataclass
from datetime import date, datetime
from decimal import Decimal


@dataclass(frozen=True)
class Grupo:
    # Contexto é uma chave opaca fornecida pelo futuro adaptador autorizado.
    # Deve distinguir empresa, perspectiva e origem; não é autorização de acesso.
    contexto: str
    material: str
    moeda: str
    unidade: str
    qualidade: str | None = None
    regiao: str | None = None


@dataclass(frozen=True)
class Operacao:
    id: str
    grupo: Grupo
    instante: datetime
    preco_unitario: Decimal | str
    quantidade: Decimal | str


@dataclass(frozen=True)
class Rejeicao:
    operacao_id: str | None
    motivo: str
    registros: int = 1


@dataclass(frozen=True)
class Janela:
    inicio: datetime
    fim: datetime


@dataclass(frozen=True)
class Metricas:
    operacoes: int
    media: Decimal | None
    mediana: Decimal | None
    volume: Decimal | None
    atipicas: tuple[str, ...] = ()


@dataclass(frozen=True)
class PontoHistorico:
    dia: date
    metricas: Metricas


@dataclass(frozen=True)
class Indicador:
    grupo: Grupo
    atual: Metricas
    anterior: Metricas
    variacao_percentual: Decimal | None
    tendencia: str
    situacao_dados: str
    limitacoes: tuple[str, ...]
    historico: tuple[PontoHistorico, ...]


@dataclass(frozen=True)
class Metodologia:
    codigo: str = 'zw-intelligence-v1'
    timezone: str = 'America/Sao_Paulo'
    dias_janela: int = 30
    dias_historico: int = 90
    minimo_tendencia: int = 10
    limite_percentual: str = '2'
    atipicos: str = 'IQR_1.5_quartis_inclusivos_minimo_10'
    precisao_decimal: int = 64
    arredondamento_calculo: str = 'ROUND_HALF_EVEN'
    arredondamento_exibicao: str = 'ROUND_HALF_UP'
    casas_exibicao_padrao: int = 2


@dataclass(frozen=True)
class Resultado:
    metodologia: Metodologia
    referencia: datetime
    janela_atual: Janela
    janela_anterior: Janela
    janela_historico: Janela
    indicadores: tuple[Indicador, ...]
    rejeicoes: tuple[Rejeicao, ...]
    duplicatas_descartadas: int
    fora_do_historico: int

    def para_dict(self) -> dict:
        """Projeção JSON sem float; não arredonda fatos calculados."""
        return _serializar(self)


def _serializar(valor):
    if is_dataclass(valor):
        return {f.name: _serializar(getattr(valor, f.name)) for f in fields(valor)}
    if isinstance(valor, Decimal):
        return format(valor, 'f')
    if isinstance(valor, (date, datetime)):
        return valor.isoformat()
    if isinstance(valor, tuple):
        return [_serializar(item) for item in valor]
    return valor
