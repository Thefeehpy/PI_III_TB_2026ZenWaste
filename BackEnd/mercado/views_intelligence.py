"""Somente leitura autenticada; não herda publicidade das consultas legadas."""
from django.core import signing
from django.db import connection, transaction
from django.utils import timezone
from rest_framework.response import Response

from autenticacao.servicos import VisaoAPIZenWaste, exigir_empresa
from mercado.intelligence.interno.apresentacao import (
    SAL_CURSOR, SAL_SERIE, assinar, envelope, identidade, item, ler_assinado, metricas,
)
from mercado.intelligence.interno.servico import consultar
from mercado.intelligence.interno.financeiro import fonte_financeira_padrao
from pedidos.pagamentos.snapshot import estabelecer_snapshot_leitura


def erro(codigo, status):
    return Response({"codigo": codigo}, status=status)


class ConsultaAutenticada(VisaoAPIZenWaste):
    def get(self, request, **kwargs):
        try:
            with transaction.atomic():
                if connection.vendor != "postgresql":
                    return erro("CONSULTA_INDISPONIVEL", 503)
                # Antes da autenticação/primeira leitura: um único snapshot coerente.
                estabelecer_snapshot_leitura()
                empresa, falha = exigir_empresa(request)
                if falha is not None:
                    return falha
                permitidos = {"origem", "perspectiva", "limit", "cursor"} if not kwargs else {"origem", "perspectiva"}
                if (set(request.query_params) - permitidos or any(len(request.query_params.getlist(k)) != 1 for k in request.query_params)
                        or request.query_params.get("origem", "interno") != "interno"):
                    return erro("PARAMETROS_INVALIDOS", 400)
                perspectiva = request.query_params.get("perspectiva", "comprador")
                if perspectiva not in {"comprador", "vendedor"}:
                    return erro("PERSPECTIVA_INVALIDA", 400)
                return self.responder(request, str(empresa.pk), perspectiva, **kwargs)
        except Exception:
            # Sem detalhes SQL, tokens, dados de contrapartes ou fallback público.
            return erro("CONSULTA_INDISPONIVEL", 503)


class VisaoIndicadoresInternos(ConsultaAutenticada):
    def responder(self, request, empresa_id, perspectiva):
        try:
            limite = int(request.query_params.get("limit", "20"))
            if not 1 <= limite <= 50:
                raise ValueError
        except (ValueError, TypeError):
            return erro("LIMITE_INVALIDO", 400)
        cursor = None
        if "cursor" in request.query_params:
            try:
                cursor = ler_assinado(request.query_params["cursor"], SAL_CURSOR)
                if (set(cursor) != {"empresa", "perspectiva", "digest", "offset"}
                        or cursor["empresa"] != empresa_id or cursor["perspectiva"] != perspectiva
                        or type(cursor["offset"]) is not int or cursor["offset"] < 0):
                    raise signing.BadSignature
            except signing.BadSignature:
                return erro("CURSOR_INVALIDO", 400)
        consulta = consultar(empresa_id, perspectiva, timezone.now(), financeiro=fonte_financeira_padrao())
        if cursor and cursor["digest"] != consulta.digest:
            return erro("SNAPSHOT_DESATUALIZADO", 409)
        offset = cursor["offset"] if cursor else 0
        indicadores = consulta.resultado.indicadores
        proximo = offset + limite
        seguinte = (assinar({"empresa": empresa_id, "perspectiva": perspectiva, "digest": consulta.digest, "offset": proximo}, SAL_CURSOR)
                    if proximo < len(indicadores) else None)
        return Response({**envelope(consulta, perspectiva),
                         "resultados": [item(i, consulta, empresa_id, perspectiva) for i in indicadores[offset:proximo]],
                         "proximo_cursor": seguinte})


class VisaoHistoricoInterno(ConsultaAutenticada):
    def responder(self, request, empresa_id, perspectiva, serie_id):
        try:
            dados = ler_assinado(serie_id, SAL_SERIE)
            if dados.get("empresa") != empresa_id or dados.get("perspectiva") != perspectiva:
                raise signing.BadSignature
        except signing.BadSignature:
            return erro("RECURSO_NAO_ENCONTRADO", 404)
        consulta = consultar(empresa_id, perspectiva, timezone.now(), financeiro=fonte_financeira_padrao())
        for indicador in consulta.resultado.indicadores:
            if dados == identidade(indicador.grupo, empresa_id, perspectiva):
                return Response({**envelope(consulta, perspectiva), "serie": item(indicador, consulta, empresa_id, perspectiva),
                                 "historico": [{"dia": p.dia.isoformat(), **metricas(p.metricas)} for p in indicador.historico]})
        return erro("RECURSO_NAO_ENCONTRADO", 404)
