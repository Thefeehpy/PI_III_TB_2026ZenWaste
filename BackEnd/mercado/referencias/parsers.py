"""Contratos oficiais fixos. Mudança de layout falha sem substituir lote válido."""

from datetime import date, datetime, timedelta
from decimal import Decimal
from io import BytesIO
import json
import re
from zipfile import BadZipFile, ZipFile

from openpyxl import load_workbook

from .contratos import FalhaImportacao, Lote, Ponto, decimal_positivo, proximo_mes
from .fontes import ATRIBUICAO_WB, ESPECIFICACOES, SERIE_PTAX, SERIES_PINK
from .transporte import LIMITE_BYTES, parametros_ptax

MARCADORES_AUSENCIA = {None, "", "...", "…", "NA", "N/A", "-"}
MESES_INGLES = {nome: n for n, nome in enumerate(("January", "February", "March", "April", "May", "June",
                                                "July", "August", "September", "October", "November", "December"), 1)}


def _validar_zip(conteudo):
    if not isinstance(conteudo, bytes) or not 0 < len(conteudo) <= LIMITE_BYTES:
        raise FalhaImportacao("ARTEFATO_EXCESSIVO")
    try:
        with ZipFile(BytesIO(conteudo)) as arquivo:
            itens = arquivo.infolist()
            if len(itens) > 512 or len({i.filename for i in itens}) != len(itens):
                raise FalhaImportacao("ZIP_INVALIDO")
            if sum(i.file_size for i in itens) > 64 * 1024 * 1024:
                raise FalhaImportacao("ZIP_EXCESSIVO")
            for item in itens:
                nome = item.filename.lower()
                if (item.flag_bits & 1 or item.file_size > 16 * 1024 * 1024
                        or item.file_size > max(1, item.compress_size) * 250):
                    raise FalhaImportacao("ZIP_EXCESSIVO")
                if "externallinks/" in nome or "vbaproject" in nome or "../" in nome:
                    raise FalhaImportacao("CONTEUDO_ATIVO_RECUSADO")
                if nome.endswith((".xml", ".rels")):
                    xml = arquivo.read(item).replace(b"\x00", b"").lower()
                    if b"<!doctype" in xml or b"<!entity" in xml or b'targetmode="external"' in xml:
                        raise FalhaImportacao("CONTEUDO_ATIVO_RECUSADO")
    except (BadZipFile, OSError, RuntimeError):
        raise FalhaImportacao("XLSX_INVALIDO") from None


def parse_pink(conteudo):
    _validar_zip(conteudo)
    try:
        arquivo = load_workbook(BytesIO(conteudo), read_only=True, data_only=False, keep_links=False)
        try:
            if not {"Monthly Prices", "Description"} <= set(arquivo.sheetnames):
                raise FalhaImportacao("ABAS_INVALIDAS")
            planilha = arquivo["Monthly Prices"]
            if planilha.max_row > 10000 or planilha.max_column > 128:
                raise FalhaImportacao("PLANILHA_EXCESSIVA")
            linhas = list(planilha.iter_rows())
            if len(linhas) < 7 or not str(linhas[0][0].value).startswith("World Bank Commodity Price Data"):
                raise FalhaImportacao("CABECALHO_INVALIDO")
            if any(c.data_type == "f" for linha in linhas for c in linha):
                raise FalhaImportacao("FORMULA_RECUSADA")
            publicacao = None
            atualizado = re.fullmatch(r"Updated on ([A-Za-z]+) (\d{2}), (\d{4})", str(linhas[3][0].value).strip())
            if atualizado:
                mes, dia, ano = atualizado.groups()
                if mes not in MESES_INGLES:
                    raise FalhaImportacao("PUBLICACAO_INVALIDA")
                publicacao = date(int(ano), MESES_INGLES[mes], int(dia))
            elif linhas[3][0].value is not None:
                raise FalhaImportacao("PUBLICACAO_INVALIDA")
            headers = [str(c.value).strip() for c in linhas[4]]
            colunas = {}
            for nome in ESPECIFICACOES:
                if headers.count(nome) != 1:
                    raise FalhaImportacao("CABECALHO_INVALIDO")
                coluna = headers.index(nome)
                if linhas[5][coluna].value != "($/mt)":
                    raise FalhaImportacao("UNIDADE_INVALIDA")
                colunas[nome.lower()] = coluna
            descricao = arquivo["Description"]
            if descricao.max_row > 1000 or descricao.max_column > 128:
                raise FalhaImportacao("PLANILHA_EXCESSIVA")
            especificacoes = {}
            for linha in descricao.iter_rows():
                if any(c.data_type == "f" for c in linha):
                    raise FalhaImportacao("FORMULA_RECUSADA")
                valores = [c.value for c in linha]
                for nome, texto in ESPECIFICACOES.items():
                    if texto in valores:
                        if nome in especificacoes or len(valores) < 20 or valores[19] != ATRIBUICAO_WB:
                            raise FalhaImportacao("ATRIBUICAO_INVALIDA")
                        especificacoes[nome] = texto
            if set(especificacoes) != set(ESPECIFICACOES):
                raise FalhaImportacao("ESPECIFICACAO_INVALIDA")
            pontos, anterior = [], None
            for linha in linhas[6:]:
                if all(c.value is None for c in linha):
                    continue
                periodo = str(linha[0].value)
                if not re.fullmatch(r"\d{4}M(0[1-9]|1[0-2])", periodo):
                    raise FalhaImportacao("PERIODO_INVALIDO")
                inicio = date(int(periodo[:4]), int(periodo[5:]), 1)
                if anterior is not None and inicio <= anterior:
                    raise FalhaImportacao("PERIODO_DUPLICADO_OU_FORA_DE_ORDEM")
                if publicacao is not None and proximo_mes(inicio) > publicacao:
                    raise FalhaImportacao("PERIODO_NAO_PUBLICADO")
                # Preservar meses omitidos explicitamente, sem preencher preços.
                faltante = proximo_mes(anterior) if anterior else inicio
                while faltante < inicio:
                    for codigo in colunas:
                        pontos.append(Ponto(codigo, faltante, proximo_mes(faltante), None, publicacao))
                    faltante = proximo_mes(faltante)
                for codigo, coluna in colunas.items():
                    valor = linha[coluna].value
                    if isinstance(valor, str):
                        valor = valor.strip()
                    numero = None if valor in MARCADORES_AUSENCIA else decimal_positivo(valor)
                    pontos.append(Ponto(codigo, inicio, proximo_mes(inicio), numero, publicacao))
                anterior = inicio
            return Lote(SERIES_PINK, tuple(pontos))
        finally:
            arquivo.close()
    except FalhaImportacao:
        raise
    except (KeyError, ValueError, TypeError, IndexError, OverflowError, BadZipFile):
        raise FalhaImportacao("XLSX_INVALIDO") from None


def _objeto_sem_chaves_duplicadas(pares):
    resultado = {}
    for chave, valor in pares:
        if chave in resultado:
            raise FalhaImportacao("JSON_CHAVE_DUPLICADA")
        resultado[chave] = valor
    return resultado


def parse_ptax(conteudo, inicio, fim):
    parametros_ptax(inicio, fim)
    if not isinstance(conteudo, bytes) or not 0 < len(conteudo) <= LIMITE_BYTES:
        raise FalhaImportacao("ARTEFATO_EXCESSIVO")
    try:
        dados = json.loads(conteudo.decode("utf-8"), parse_float=Decimal,
                           object_pairs_hook=_objeto_sem_chaves_duplicadas)
        if (not isinstance(dados, dict) or not set(dados) <= {"@odata.context", "value"}
                or not isinstance(dados.get("value"), list) or len(dados["value"]) > 1000):
            raise FalhaImportacao("CONTRATO_PTAX_INVALIDO")
        fechamentos = {}
        for linha in dados["value"]:
            if not isinstance(linha, dict) or linha.get("tipoBoletim") not in {"Abertura", "Intermediário", "Fechamento"}:
                raise FalhaImportacao("BOLETIM_INVALIDO")
            horario = linha.get("dataHoraCotacao")
            if not isinstance(horario, str) or not re.fullmatch(r"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d(?:\.\d{1,6})?", horario):
                raise FalhaImportacao("DATA_PTAX_INVALIDA")
            dia = datetime.fromisoformat(horario).date()
            if not inicio <= dia <= fim:
                raise FalhaImportacao("DATA_FORA_DO_INTERVALO")
            if linha["tipoBoletim"] != "Fechamento":
                continue
            if decimal_positivo(linha.get("paridadeVenda")) != 1:
                raise FalhaImportacao("MOEDA_PTAX_INVALIDA")
            if dia in fechamentos:
                raise FalhaImportacao("FECHAMENTO_DUPLICADO")
            fechamentos[dia] = (decimal_positivo(linha.get("cotacaoVenda")), horario)
        pontos, dia = [], inicio
        while dia <= fim:
            valor, horario = fechamentos.get(dia, (None, None))
            # Horário sem timezone não é convertido em instante de publicação presumido.
            metadados = (("data_hora_fonte", horario), ("tipo_boletim", "Fechamento" if valor else None))
            pontos.append(Ponto(SERIE_PTAX.codigo, dia, dia + timedelta(days=1), valor, None, metadados))
            dia += timedelta(days=1)
        return Lote((SERIE_PTAX,), tuple(pontos))
    except FalhaImportacao:
        raise
    except (UnicodeError, ValueError, TypeError, KeyError, RecursionError):
        raise FalhaImportacao("JSON_PTAX_INVALIDO") from None
