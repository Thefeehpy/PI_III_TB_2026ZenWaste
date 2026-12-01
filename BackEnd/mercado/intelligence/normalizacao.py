"""Validação matemática; elegibilidade comercial pertence ao futuro adaptador."""
from datetime import datetime, timezone
from decimal import Context, Decimal, InvalidOperation, ROUND_HALF_EVEN, ROUND_HALF_UP, localcontext
import re

from .dto import Grupo, Operacao

PRECISAO = 64
UNIDADES = frozenset({'kg', 't', 'm3', 'un', 'l', 'folha', 'oz_t', 'dmtu'})


class DadoInvalido(ValueError):
    """Código seguro, sem incluir o conteúdo recebido na mensagem."""


def texto(valor, campo, *, opcional=False):
    if opcional and valor is None:
        return None
    if not isinstance(valor, str) or not valor.strip() or len(valor) > 160:
        raise DadoInvalido(campo + '_INVALIDO')
    return valor.strip()


def numero(valor):
    # Floats e bools são recusados; o chamador deve preservar o decimal original.
    if not isinstance(valor, (str, Decimal)) or isinstance(valor, str) and len(valor) > 64:
        raise DadoInvalido('NUMERO_INVALIDO')
    try:
        numero = Decimal(valor)
    except InvalidOperation:
        raise DadoInvalido('NUMERO_INVALIDO') from None
    if not numero.is_finite() or numero <= 0:
        raise DadoInvalido('NUMERO_NAO_POSITIVO_OU_NAO_FINITO')
    if numero >= Decimal('1e18') or numero.as_tuple().exponent < -12:
        raise DadoInvalido('NUMERO_FORA_DOS_LIMITES')
    return numero


def normalizar_grupo(grupo):
    if not isinstance(grupo, Grupo):
        raise DadoInvalido('GRUPO_INVALIDO')
    unidade = texto(grupo.unidade, 'UNIDADE').lower()
    moeda = texto(grupo.moeda, 'MOEDA').upper()
    if unidade not in UNIDADES:
        raise DadoInvalido('UNIDADE_NAO_SUPORTADA')
    if not re.fullmatch(r'[A-Z]{3}', moeda):
        raise DadoInvalido('MOEDA_INVALIDA')
    return Grupo(texto(grupo.contexto, 'CONTEXTO'), texto(grupo.material, 'MATERIAL'),
                 moeda, 'kg' if unidade == 't' else unidade,
                 texto(grupo.qualidade, 'QUALIDADE', opcional=True),
                 texto(grupo.regiao, 'REGIAO', opcional=True))


def normalizar(operacao: Operacao) -> Operacao:
    if not isinstance(operacao, Operacao):
        raise DadoInvalido('OPERACAO_INVALIDA')
    identificador = texto(operacao.id, 'ID')
    grupo = normalizar_grupo(operacao.grupo)
    instante = operacao.instante
    if not isinstance(instante, datetime) or instante.tzinfo is None or instante.utcoffset() is None:
        raise DadoInvalido('INSTANTE_SEM_TIMEZONE_OU_INVALIDO')
    preco, quantidade = numero(operacao.preco_unitario), numero(operacao.quantidade)
    with localcontext(Context(prec=PRECISAO, rounding=ROUND_HALF_EVEN)):
        if operacao.grupo.unidade.strip().lower() == 't':
            preco /= 1000
            quantidade *= 1000
    # A conversão também precisa respeitar os limites do contrato canônico.
    return Operacao(identificador, grupo, instante.astimezone(timezone.utc), numero(preco), numero(quantidade))


def arredondar_exibicao(valor: Decimal | None, casas=2) -> str | None:
    if valor is None:
        return None
    if not isinstance(valor, Decimal) or not valor.is_finite():
        raise DadoInvalido('NUMERO_INVALIDO')
    if type(casas) is not int or not 0 <= casas <= 12:
        raise DadoInvalido('CASAS_INVALIDAS')
    with localcontext(Context(prec=PRECISAO, rounding=ROUND_HALF_EVEN)):
        try:
            return format(valor.quantize(Decimal(1).scaleb(-casas), rounding=ROUND_HALF_UP), 'f')
        except InvalidOperation:
            raise DadoInvalido('NUMERO_FORA_DOS_LIMITES') from None
