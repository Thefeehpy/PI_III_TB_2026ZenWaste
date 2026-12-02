"""Política conservadora de conclusão comercial; nenhum efeito de pagamento."""
from collections import defaultdict
from datetime import datetime
from decimal import Decimal, localcontext
import hashlib
import json

from mercado.intelligence import Grupo, Operacao, normalizar
from mercado.intelligence.normalizacao import DadoInvalido
from pedidos.financeiro import (
    ErroFinanceiro, FinalidadeFinanceira, SituacaoConciliacao,
    calcular_material_centavos, elegivel_para_indicadores_reais,
)


def _serializar(valor):
    if isinstance(valor, Decimal):
        texto = format(valor, "f")
        return texto.rstrip("0").rstrip(".") if "." in texto else texto
    return str(valor)


def digest(valor):
    return hashlib.sha256(json.dumps(valor, sort_keys=True, ensure_ascii=False,
                                      default=_serializar, separators=(",", ":")).encode("utf-8")).hexdigest()


def snapshot_comercial(negociacao):
    # Exatamente os fatos que uma confirmação financeira precisa vincular.
    dados = {k: getattr(negociacao, k) for k in (
        "id", "compradora_id", "vendedora_id", "quantidade", "preco_unitario",
        "valor_material", "categoria", "material", "unidade", "regiao", "qualidade",
    )}
    for k in ("id", "compradora_id", "vendedora_id"):
        if dados[k] is not None:
            dados[k] = str(dados[k])
    return digest(dados)


def evidencias_por_pedido(evidencias):
    grupos = defaultdict(list)
    for evidencia in evidencias:
        grupos[evidencia.fato.correlacao.pedido_id].append(evidencia)
    return grupos


def _data_valida(instante, referencia):
    return isinstance(instante, datetime) and instante.utcoffset() is not None and instante <= referencia


def avaliar(negociacao, evidencias, *, empresa_id, perspectiva, referencia):
    """Retorna (Operacao ou None, motivo). Nunca soma pagamentos/remessas como pedidos."""
    n = negociacao
    lado = n.compradora_id if perspectiva == "comprador" else n.vendedora_id
    if lado != empresa_id or n.compradora_id == n.vendedora_id:
        return None, "FORA_DO_ESCOPO"
    if n.situacao != "paid" or n.cancelamento_solicitado:
        return None, "NEGOCIACAO_NAO_CONCLUIDA"
    distintas = []
    for evidencia in evidencias:
        if evidencia not in distintas:
            distintas.append(evidencia)
    if not distintas:
        return None, "PROVENIENCIA_FINANCEIRA_AUSENTE"
    if len(distintas) != 1:
        return None, "EVIDENCIAS_FINANCEIRAS_CONFLITANTES"
    e = distintas[0]
    fato = e.fato
    c = fato.correlacao
    if (c.pedido_id != n.id or c.finalidade is not FinalidadeFinanceira.MATERIAL
            or c.empresa_recebedora_id != n.vendedora_id or e.pagadora_id != n.compradora_id
            or not c.tentativa_id or not c.referencia_externa):
        return None, "CORRELACAO_FINANCEIRA_INVALIDA"
    if (e.snapshot_comercial_sha256 != snapshot_comercial(n)
            or fato.recurso.proveniencia != c.proveniencia):
        return None, "SNAPSHOT_COMERCIAL_DIVERGENTE"
    if (not elegivel_para_indicadores_reais(c.proveniencia, producao_comprovada=e.producao_comprovada)
            or not e.comprovacao_ref.strip() or not e.revisao.strip()):
        return None, "PROVENIENCIA_REAL_NAO_COMPROVADA"
    if e.eventos_completos is not True or e.conciliacao is not SituacaoConciliacao.REGULAR:
        return None, "CONCILIACAO_FINANCEIRA_PENDENTE"
    if not _data_valida(n.pago_em, referencia) or not _data_valida(fato.confirmado_em, referencia):
        return None, "DATA_PAGAMENTO_NAO_COMPROVADA"
    if e.fatos_posteriores:
        # Vínculo também precisa corresponder. Replays não mudam a exclusão.
        if any(p.pagamento != fato.recurso or p.moeda != fato.moeda for p in e.fatos_posteriores):
            return None, "EVENTO_FINANCEIRO_DIVERGENTE"
        return None, "ESTORNO_OU_CONTESTACAO"
    try:
        with localcontext() as contexto_decimal:
            contexto_decimal.prec = 64
            if (fato.moeda != "BRL" or calcular_material_centavos(n.quantidade, n.preco_unitario) != fato.valor_centavos
                    or n.valor_material != Decimal(fato.valor_centavos) / 100):
                return None, "VALOR_MATERIAL_DIVERGENTE"
        if not n.categoria.strip() or not n.material.strip():
            return None, "MATERIAL_NAO_IDENTIFICADO"
        contexto = f"{empresa_id}:{perspectiva}:interno"
        material = digest([n.categoria.strip().casefold(), n.material.strip().casefold()])
        grupo = Grupo(contexto, material, "BRL", n.unidade, n.qualidade, n.regiao)
        operacao = normalizar(Operacao(n.id, grupo, fato.confirmado_em, n.preco_unitario, n.quantidade))
        remessas = {}
        for remessa in n.remessas:
            if remessa.cancelada and remessa.confirmado_em is not None:
                return None, "REMESSA_CANCELADA_COM_RECEBIMENTO"
            if remessa.id in remessas and remessas[remessa.id] != remessa:
                return None, "REMESSAS_CONFLITANTES"
            remessas[remessa.id] = remessa
        ativas = [r for r in remessas.values() if not r.cancelada]
        if not ativas:
            return None, "RECEBIMENTO_COMERCIAL_AUSENTE"
        quantidade = Decimal(0)
        datas = [fato.confirmado_em]
        with localcontext() as contexto_decimal:
            contexto_decimal.prec = 64
            for r in ativas:
                if r.compradora_id != n.compradora_id or r.vendedora_id != n.vendedora_id:
                    return None, "PARTES_DA_REMESSA_DIVERGENTES"
                if r.confirmadora_id != n.compradora_id or not _data_valida(r.confirmado_em, referencia):
                    return None, "RECEBIMENTO_COMERCIAL_PENDENTE"
                if r.tipo_recebimento != "completo" or r.ressalva:
                    return None, "RECEBIMENTO_COM_RESSALVA"
                remessa_normal = normalizar(Operacao(r.id, Grupo("remessa", material, "BRL", r.unidade),
                                                    r.confirmado_em, Decimal(1), r.quantidade))
                if remessa_normal.grupo.unidade != operacao.grupo.unidade:
                    return None, "UNIDADE_DA_REMESSA_INCOMPATIVEL"
                quantidade += remessa_normal.quantidade
                datas.append(r.confirmado_em)
            if quantidade != operacao.quantidade:
                return None, "RECEBIMENTO_INTEGRAL_NAO_COMPROVADO"
        concluido_em = max(datas)
        return Operacao(n.id, operacao.grupo, concluido_em, operacao.preco_unitario, operacao.quantidade), "ELEGIVEL"
    except (DadoInvalido, ErroFinanceiro, ValueError, TypeError):
        return None, "DADOS_COMERCIAIS_INVALIDOS"
