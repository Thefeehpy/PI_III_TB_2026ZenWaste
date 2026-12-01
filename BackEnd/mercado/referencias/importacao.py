"""Publicação atômica com lock PostgreSQL por fonte e auditoria fora do rollback."""

from datetime import date
import hashlib
import uuid

from django.db import connection, transaction
from django.utils import timezone

from mercado.models import ExecucaoImportacaoMercado as Execucao
from mercado.models import ObservacaoReferenciaMercado as Observacao
from mercado.models import SerieReferenciaMercado as Serie

from .contratos import FalhaImportacao
from .fontes import PARSER_PINK, PARSER_PTAX, PINK, PTAX
from .parsers import parse_pink, parse_ptax
from .transporte import baixar, url_fonte


def _bloquear_fonte(fonte):
    if connection.vendor != "postgresql":
        raise FalhaImportacao("POSTGRESQL_OBRIGATORIO")
    chave = int.from_bytes(hashlib.sha256(fonte.encode("ascii")).digest()[:8], "big", signed=True)
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(%s)", [chave])


def _evento(execucao, resultado, codigo="", tentativa=""):
    execucao.tentativas = [*execucao.tentativas, {"tentativa": tentativa, "em": timezone.now().isoformat(),
                                               "resultado": resultado, "codigo": codigo}]


def _iniciar(fonte, digest, versao, url, parametros, coletado, tentativa=""):
    with transaction.atomic():
        _bloquear_fonte(fonte)
        campos = dict(fonte=fonte, artefato_sha256=digest, versao_parser=versao)
        defaults = dict(fonte_url=url, parametros=parametros, coletado_em=coletado)
        if digest is None:
            execucao = Execucao.objects.create(**campos, **defaults)
        else:
            execucao, _ = Execucao.objects.get_or_create(**campos, defaults=defaults)
        if execucao.status == Execucao.Status.PUBLICADA:
            return execucao
        execucao.status = Execucao.Status.PROCESSANDO
        _evento(execucao, "iniciada", tentativa=tentativa)
        execucao.save(update_fields=["status", "tentativas"])
        return execucao


def _concluir_auditoria(execucao, status, codigo="", tentativa=""):
    execucao.status = status
    execucao.codigo_falha = codigo
    execucao.finalizado_em = timezone.now()
    _evento(execucao, status, codigo, tentativa)
    execucao.save(update_fields=["status", "codigo_falha", "finalizado_em", "tentativas",
                                "total_validos", "total_lacunas"])


def _falhar(execucao, codigo, tentativa=""):
    with transaction.atomic():
        _bloquear_fonte(execucao.fonte)
        atual = Execucao.objects.select_for_update().get(pk=execucao.pk)
        if atual.status != Execucao.Status.PUBLICADA:
            _concluir_auditoria(atual, Execucao.Status.FALHA, codigo, tentativa)
        else:
            _evento(atual, "falha", codigo, tentativa)
            atual.save(update_fields=["tentativas"])


def _publicar(execucao, lote, tentativa=""):
    with transaction.atomic():
        _bloquear_fonte(execucao.fonte)
        atual = Execucao.objects.select_for_update().get(pk=execucao.pk)
        if atual.status == Execucao.Status.PUBLICADA:
            _evento(atual, "reutilizada", tentativa=tentativa)
            atual.save(update_fields=["tentativas"])
            return atual
        atual.total_validos = sum(p.valor is not None for p in lote.pontos)
        atual.total_lacunas = len(lote.pontos) - atual.total_validos
        if not atual.total_validos:
            _concluir_auditoria(atual, Execucao.Status.SEM_DADOS, "SEM_OBSERVACOES_VALIDAS", tentativa)
            return atual
        if Execucao.objects.filter(fonte=atual.fonte, status=Execucao.Status.PUBLICADA,
                                   coletado_em__gt=atual.coletado_em).exists():
            raise FalhaImportacao("LOTE_ANTERIOR_A_ATUAL")
        series = {}
        for definicao in sorted(lote.definicoes, key=lambda d: d.codigo):
            campos = definicao.campos()
            chave = {k: campos[k] for k in ("fonte", "codigo", "versao_definicao")}
            serie, _ = Serie.objects.get_or_create(**chave, defaults={k: v for k, v in campos.items() if k not in chave})
            if serie.definicao_sha256 != campos["definicao_sha256"]:
                raise FalhaImportacao("DEFINICAO_REQUER_NOVA_VERSAO")
            series[definicao.codigo] = serie
        # Lock de fonte cobre séries/períodos em todas as execuções concorrentes.
        anteriores = {}
        for observacao in Observacao.objects.filter(serie__in=series.values(), execucao__status=Execucao.Status.PUBLICADA).order_by(
                "serie_id", "periodo_inicio", "periodo_fim", "-revisao").distinct("serie_id", "periodo_inicio", "periodo_fim"):
            anteriores.setdefault((observacao.serie_id, observacao.periodo_inicio, observacao.periodo_fim), observacao)
        if atual.fonte == PINK:
            # O recurso é um histórico completo, não uma consulta parcial como PTAX.
            # Um arquivo cortado não pode deixar preços antigos parecendo atuais.
            chaves_recebidas = {(series[p.codigo].pk, p.inicio, p.fim) for p in lote.pontos}
            if not set(anteriores) <= chaves_recebidas:
                raise FalhaImportacao("HISTORICO_PINK_TRUNCADO")
        for ponto in lote.pontos:
            serie = series[ponto.codigo]
            anterior = anteriores.get((serie.pk, ponto.inicio, ponto.fim))
            Observacao.objects.create(
                serie=serie, execucao=atual, periodo_inicio=ponto.inicio, periodo_fim=ponto.fim,
                publicado_em=ponto.publicado_em, valor=ponto.valor, metadados=dict(ponto.metadados),
                revisao_anterior=anterior, revisao=anterior.revisao + 1 if anterior else 1,
            )
        _concluir_auditoria(atual, Execucao.Status.PUBLICADA, tentativa=tentativa)
        return atual


def importar(fonte, parametros=None, *, coletor=baixar):
    """Entrada de comandos operacionais. Não aceita URL, parser ou corpo do usuário."""
    parametros = {} if parametros is None else parametros
    url = url_fonte(fonte, parametros)  # allowlist/intervalo antes de qualquer I/O
    versao = {PINK: PARSER_PINK, PTAX: PARSER_PTAX}[fonte]
    coletado = timezone.now()
    tentativa = str(uuid.uuid4())
    execucao = None
    try:
        conteudo = coletor(fonte, parametros)
        if not isinstance(conteudo, bytes):
            raise FalhaImportacao("ARTEFATO_INVALIDO")
        digest = hashlib.sha256(conteudo).hexdigest()
        execucao = _iniciar(fonte, digest, versao, url, parametros, coletado, tentativa)
        if execucao.status == Execucao.Status.PUBLICADA:
            return execucao
        lote = (parse_pink(conteudo) if fonte == PINK else
                parse_ptax(conteudo, date.fromisoformat(parametros["inicio"]), date.fromisoformat(parametros["fim"])))
        return _publicar(execucao, lote, tentativa)
    except Exception as erro:
        codigo = erro.codigo if isinstance(erro, FalhaImportacao) else "IMPORTACAO_INTERROMPIDA"
        if execucao is None:
            execucao = _iniciar(fonte, None, versao, url, parametros, coletado, tentativa)
        _falhar(execucao, codigo, tentativa)
        raise FalhaImportacao(codigo) from None
