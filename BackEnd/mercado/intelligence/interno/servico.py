"""Snapshot local e determinístico. A porta financeira padrão permanece fechada."""
from dataclasses import asdict, dataclass

from mercado.intelligence import Resultado, analisar

from .adaptadores import ler_negociacoes
from .contratos import ConsultaIndisponivel, FinanceiroPendenteFIN02, POLITICA
from .elegibilidade import avaliar, digest, evidencias_por_pedido


@dataclass(frozen=True)
class ConsultaInterna:
    resultado: Resultado
    digest: str
    situacao: str
    limitacoes: tuple[str, ...]
    rotulos: dict


def consultar(empresa_id, perspectiva, referencia, *, financeiro=None):
    if perspectiva not in {"comprador", "vendedor"}:
        raise ValueError("PERSPECTIVA_INVALIDA")
    fonte = financeiro if financeiro is not None else FinanceiroPendenteFIN02()
    vazio = analisar((), referencia=referencia)
    corte = vazio.janela_atual.fim.isoformat()
    base_digest = [empresa_id, perspectiva, POLITICA, vazio.metodologia.codigo, corte]
    if not fonte.disponivel:
        return ConsultaInterna(vazio, digest(base_digest), "aguardando_evidencia_financeira",
                               ("DEPENDENCIA_FIN02", "SEM_FALLBACK_PARA_DADOS_DEMONSTRATIVOS"), {})
    negociacoes = ler_negociacoes(empresa_id, perspectiva)
    ids = tuple(n.id for n in negociacoes)
    evidencias = tuple(fonte.ler(empresa_id=empresa_id, perspectiva=perspectiva, pedidos_ids=ids))
    por_pedido = evidencias_por_pedido(evidencias)
    if not set(por_pedido) <= set(ids):
        raise ConsultaIndisponivel("CORRELACAO_FINANCEIRA_INVALIDA")
    operacoes, motivos, rotulos, fatos = [], set(), {}, []
    for n in negociacoes:
        operacao, motivo = avaliar(n, por_pedido.get(n.id, ()), empresa_id=empresa_id,
                                  perspectiva=perspectiva, referencia=referencia)
        if operacao is None:
            # Não expor quantidade, ID ou detalhes de registros sem prova de parte.
            if motivo != "FORA_DO_ESCOPO":
                motivos.add(motivo)
            continue
        operacoes.append(operacao)
        rotulos[operacao.grupo] = {"material": n.material, "categoria": n.categoria}
        fatos.append(asdict(operacao))
    somente_mock = getattr(fonte, "somente_mock", False) is True
    if somente_mock:
        # A ponte desta etapa lê evidência MOCK, sem autoridade para liberar produção.
        operacoes, rotulos, fatos = [], {}, []
        motivos.add("PROVENIENCIA_REAL_NAO_COMPROVADA")
    if len(rotulos) > 100:
        raise ConsultaIndisponivel("LIMITE_DE_CONSULTA")
    resultado = analisar(operacoes, referencia=referencia, dimensoes_exigidas=("qualidade", "regiao"))
    # Leitura atual: estorno posterior remove o fato da janela histórica original.
    revisoes = sorted({digest(asdict(e)) for e in evidencias})
    insumos = [*base_digest, sorted({digest(f) for f in fatos}), revisoes]
    situacao = "disponivel" if resultado.indicadores else "sem_negociacoes_elegiveis"
    if somente_mock:
        situacao = "aguardando_evidencia_financeira"
    return ConsultaInterna(resultado, digest(insumos), situacao, tuple(sorted(motivos)), rotulos)
