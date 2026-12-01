"""Agregação determinística, sem relógio implícito ou qualquer I/O."""
from collections import defaultdict
from datetime import datetime, time, timedelta, timezone
from decimal import Context, Decimal, ROUND_HALF_EVEN, localcontext
from zoneinfo import ZoneInfo

from .dto import Indicador, Janela, Metodologia, Metricas, Operacao, PontoHistorico, Rejeicao, Resultado
from .normalizacao import DadoInvalido, PRECISAO, normalizar, normalizar_grupo

ZONA = ZoneInfo('America/Sao_Paulo')
METODOLOGIA = Metodologia()
VAZIAS = Metricas(0, None, None, None)


def _inicio(dia):
    # Normaliza meia-noite inexistente nas transições históricas de horário de verão.
    return datetime.combine(dia, time.min, ZONA).astimezone(timezone.utc).astimezone(ZONA)


def _dentro(instante, janela):
    return janela.inicio.astimezone(timezone.utc) <= instante < janela.fim.astimezone(timezone.utc)


def _quartil(valores, multiplicador):
    indice, resto = divmod((len(valores) - 1) * multiplicador, 4)
    return valores[indice] if not resto else valores[indice] + (valores[indice + 1] - valores[indice]) * Decimal(resto) / 4


def _metricas(operacoes):
    if not operacoes:
        return VAZIAS
    valores = sorted(o.preco_unitario for o in operacoes)
    n = len(valores)
    meio = n // 2
    mediana = valores[meio] if n % 2 else (valores[meio - 1] + valores[meio]) / 2
    atipicas = ()
    if n >= METODOLOGIA.minimo_tendencia:
        q1, q3 = _quartil(valores, 1), _quartil(valores, 3)
        margem = (q3 - q1) * Decimal('1.5')
        atipicas = tuple(sorted(o.id for o in operacoes if o.preco_unitario < q1 - margem or o.preco_unitario > q3 + margem))
    return Metricas(n, sum(valores, Decimal(0)) / n, mediana,
                    sum((o.quantidade for o in operacoes), Decimal(0)), atipicas)


def _chave_registro(operacao):
    """Retém o identificador de uma entrada inválida para impedir cherry-picking."""
    if isinstance(operacao, Operacao) and isinstance(operacao.id, str) and operacao.id.strip() and len(operacao.id) <= 160:
        contexto = getattr(operacao.grupo, 'contexto', None)
        if isinstance(contexto, str) and contexto.strip() and len(contexto) <= 160:
            return contexto.strip(), operacao.id.strip()
    return None


def analisar(operacoes, *, referencia: datetime, grupos=(), dimensoes_exigidas=()) -> Resultado:
    """Analisa fatos fornecidos pelo chamador, sem decidir se um pagamento é real.

    `grupos` permite informar recortes esperados mesmo quando não existem fatos.
    `dimensoes_exigidas` bloqueia comparação se qualidade/região exigida estiver ausente.
    """
    if not isinstance(referencia, datetime) or referencia.tzinfo is None or referencia.utcoffset() is None:
        raise DadoInvalido('REFERENCIA_SEM_TIMEZONE_OU_INVALIDA')
    dimensoes = frozenset(dimensoes_exigidas)
    if not dimensoes <= {'qualidade', 'regiao'}:
        raise DadoInvalido('DIMENSAO_NAO_SUPORTADA')
    dia = referencia.astimezone(ZONA).date()
    atual = Janela(_inicio(dia - timedelta(days=30)), _inicio(dia))
    anterior = Janela(_inicio(dia - timedelta(days=60)), atual.inicio)
    historico = Janela(_inicio(dia - timedelta(days=90)), atual.fim)
    esperados = {normalizar_grupo(g) for g in grupos}
    candidatos, rejeicoes, chaves_invalidas = defaultdict(list), [], set()
    for entrada in operacoes:
        try:
            operacao = normalizar(entrada)
        except DadoInvalido as erro:
            chave = _chave_registro(entrada)
            rejeicoes.append(Rejeicao(chave[1] if chave else None, str(erro)))
            if chave:
                chaves_invalidas.add(chave)
            continue
        candidatos[(operacao.grupo.contexto, operacao.id)].append(operacao)
    agrupados = defaultdict(list)
    duplicatas = fora = 0
    for chave, registros in candidatos.items():
        if chave in chaves_invalidas or len(set(registros)) != 1:
            rejeicoes.append(Rejeicao(chave[1], 'OPERACAO_DUPLICADA_CONFLITANTE', len(registros)))
            continue
        duplicatas += len(registros) - 1
        operacao = registros[0]
        esperados.add(operacao.grupo)
        if not _dentro(operacao.instante, historico):
            fora += 1
            continue
        agrupados[operacao.grupo].append(operacao)
    indicadores = []
    ordem = lambda g: (g.contexto, g.material, g.moeda, g.unidade, g.qualidade or '', g.regiao or '')
    with localcontext(Context(prec=PRECISAO, rounding=ROUND_HALF_EVEN)):
        for grupo in sorted(esperados, key=ordem):
            registros = agrupados[grupo]
            comparavel = not any(getattr(grupo, d) is None for d in dimensoes)
            presentes = [o for o in registros if _dentro(o.instante, atual)]
            passadas = [o for o in registros if _dentro(o.instante, anterior)]
            m_atual = _metricas(presentes) if comparavel else Metricas(len(presentes), None, None, None)
            m_anterior = _metricas(passadas) if comparavel else Metricas(len(passadas), None, None, None)
            variacao, tendencia = None, 'indeterminada'
            limites = []
            if not comparavel:
                situacao = 'nao_comparavel'
                limites.append('DIMENSOES_EXIGIDAS_AUSENTES')
            elif m_atual.operacoes == m_anterior.operacoes == 0:
                situacao = 'indisponivel'
                limites.append('SEM_OPERACOES_NAS_JANELAS')
            elif min(m_atual.operacoes, m_anterior.operacoes) < METODOLOGIA.minimo_tendencia:
                situacao = 'insuficiente'
                limites.append('AMOSTRA_MENOR_QUE_10_POR_JANELA')
            else:
                situacao = 'disponivel'
                # Razão entre somas/contagens evita arredondar médias antes da comparação.
                numerador = sum((o.preco_unitario for o in presentes), Decimal(0)) * len(passadas)
                denominador = sum((o.preco_unitario for o in passadas), Decimal(0)) * len(presentes)
                diferenca = (numerador - denominador) * 100
                variacao = diferenca / denominador
                tendencia = 'alta' if diferenca > 2 * denominador else 'queda' if diferenca < -2 * denominador else 'estavel'
            if m_atual.atipicas or m_anterior.atipicas:
                limites.append('OBSERVACOES_ATIPICAS_MANTIDAS')
            por_dia = defaultdict(list)
            for o in registros:
                por_dia[o.instante.astimezone(ZONA).date()].append(o)
            pontos = tuple(PontoHistorico(d, _metricas(por_dia[d]) if comparavel else Metricas(len(por_dia[d]), None, None, None))
                           for d in (dia - timedelta(days=i) for i in range(90, 0, -1)))
            indicadores.append(Indicador(grupo, m_atual, m_anterior, variacao, tendencia, situacao, tuple(limites), pontos))
    return Resultado(METODOLOGIA, referencia.astimezone(ZONA), atual, anterior, historico,
                     tuple(indicadores), tuple(sorted(rejeicoes, key=lambda r: (r.operacao_id or '', r.motivo, r.registros))), duplicatas, fora)
