"""Artefatos inteiramente sintéticos. Não são preços/câmbio reais."""

from io import BytesIO
import json

from openpyxl import Workbook

from mercado.referencias.fontes import ATRIBUICAO_WB, ESPECIFICACOES


def pink(linhas=None, *, unidade="($/mt)", especificacao=None, atribuicao=ATRIBUICAO_WB, formula=False):
    arquivo = Workbook()
    arquivo.active.title = "Nao usar primeira aba"
    planilha = arquivo.create_sheet("Monthly Prices")
    planilha.append(["World Bank Commodity Price Data (The Pink Sheet)"])
    planilha.append(["Monthly prices in nominal US dollars"])
    planilha.append([None])
    planilha.append(["Updated on June 03, 2026"])
    planilha.append([None, "Aluminum", "Copper"])
    planilha.append([None, unidade, "($/mt)"])
    for linha in linhas or [("2026M04", 100, 200), ("2026M05", 110, 220)]:
        planilha.append(linha)
    if formula:
        planilha["B7"] = "=100+1"
    descricao = arquivo.create_sheet("Description")
    for nome, texto in ESPECIFICACOES.items():
        descricao.append(["*", especificacao if especificacao is not None else texto, *([None] * 17), atribuicao])
    memoria = BytesIO()
    arquivo.save(memoria)
    arquivo.close()
    return memoria.getvalue()


def fechamento(dia="2026-05-04", venda=5, *, boletim="Fechamento", compra=4, paridade=1):
    return {"cotacaoCompra": compra, "cotacaoVenda": venda, "paridadeVenda": paridade,
            "dataHoraCotacao": dia + " 13:05:00.123456", "tipoBoletim": boletim}


def ptax(linhas=None):
    return json.dumps({"@odata.context": "https://olinda.bcb.gov.br/sintetico", "value":
                       linhas if linhas is not None else [fechamento()]}).encode("utf-8")
