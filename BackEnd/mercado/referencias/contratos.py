from dataclasses import asdict, dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
import hashlib
import json


class FalhaImportacao(ValueError):
    """Código público fixo, sem corpos HTTP, URLs arbitrárias ou credenciais."""

    def __init__(self, codigo):
        self.codigo = codigo
        super().__init__(codigo)


@dataclass(frozen=True)
class DefinicaoSerie:
    fonte: str
    codigo: str
    versao_definicao: str
    titulo: str
    natureza: str
    unidade_original: str
    moeda_original: str
    periodicidade: str
    especificacao: str
    atribuicao: str
    licenca: str
    termos_url: str
    publicacao_habilitada: bool = False

    def campos(self):
        campos = asdict(self)
        campos["definicao_sha256"] = hashlib.sha256(
            json.dumps(campos, ensure_ascii=False, sort_keys=True).encode("utf-8")
        ).hexdigest()
        return campos


@dataclass(frozen=True)
class Ponto:
    codigo: str
    inicio: date
    fim: date
    valor: Decimal | None
    publicado_em: date | None = None
    metadados: tuple = ()


@dataclass(frozen=True)
class Lote:
    definicoes: tuple[DefinicaoSerie, ...]
    pontos: tuple[Ponto, ...]


def decimal_positivo(valor):
    if isinstance(valor, bool) or not isinstance(valor, (int, float, Decimal)):
        raise FalhaImportacao("VALOR_INVALIDO")
    try:
        numero = Decimal(str(valor))
    except InvalidOperation:
        raise FalhaImportacao("VALOR_INVALIDO") from None
    if not numero.is_finite() or not 0 < numero < Decimal(10**20) or numero.as_tuple().exponent < -18:
        raise FalhaImportacao("VALOR_INVALIDO")
    return numero


def proximo_mes(inicio):
    return date(inicio.year + (inicio.month == 12), inicio.month % 12 + 1, 1)
