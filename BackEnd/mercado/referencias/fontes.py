"""Registro fechado, versionado e revisável somente por código/revisão."""

from .contratos import DefinicaoSerie

PINK = "banco_mundial_pink"
PTAX = "bcb_ptax"
PARSER_PINK = "pink-mensal-v1"
PARSER_PTAX = "ptax-fechamento-v1"
PINK_URL = (
    "https://thedocs.worldbank.org/en/doc/74e8be41ceb20fa0da750cda2f6b9e4e-0050012026/"
    "related/CMO-Historical-Data-Monthly.xlsx"
)
PTAX_BASE = "https://olinda.bcb.gov.br/olinda/servico/PTAX/versao/v1/odata/"
TERMOS_WB = "https://www.worldbank.org/ext/en/legal/terms-conditions/datasets"
CATALOGO_PTAX = "https://dadosabertos.bcb.gov.br/dataset/dolar-americano-usd-todos-os-boletins-diarios"
ATRIBUICAO_WB = (
    "Bloomberg Finance L.P.; Engineering and Mining Journal; Platts Metals Week; "
    "Thomson Reuters Datastream; World Bank."
)
ESPECIFICACOES = {
    "Aluminum": "Aluminum (LME) London Metal Exchange, unalloyed primary ingots, high grade, "
                "minimum 99.7% purity, settlement price beginning 2005; previously cash price",
    "Copper": "Copper (LME), grade A, minimum 99.9935% purity, cathodes and wire bar shapes, settlement price",
}
SERIES_PINK = tuple(
    DefinicaoSerie(PINK, codigo, "2026-12-v1", f"{nome} — referência econômica internacional",
                   "commodity", "USD/mt", "USD", "mensal", ESPECIFICACOES[nome],
                   ATRIBUICAO_WB, "Pendente: exceções de terceiros ao padrão CC BY 4.0", TERMOS_WB)
    for codigo, nome in (("aluminum", "Aluminum"), ("copper", "Copper"))
)
SERIE_PTAX = DefinicaoSerie(
    PTAX, "usd_brl_venda_fechamento", "2026-12-v1", "PTAX USD/BRL — venda de fechamento",
    "cambio", "BRL/USD", "BRL", "diaria",
    "CotacaoMoedaPeriodo USD; tipoBoletim=Fechamento; cotacaoVenda. Data econômica de dataHoraCotacao.",
    "Banco Central do Brasil — PTAX. Base pública sob ODbL; atribuir a fonte e observar obrigações da licença.",
    "Open Data Commons Open Database License (ODbL)", CATALOGO_PTAX, True,
)
