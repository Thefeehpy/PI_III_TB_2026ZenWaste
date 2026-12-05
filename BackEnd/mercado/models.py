"""Histórico aditivo de referências públicas; app label legado: market."""

import uuid

from django.db import models
from django.db.models import Q
from django.utils import timezone


class SerieReferenciaMercado(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    fonte = models.CharField(max_length=32)
    codigo = models.CharField(max_length=64)
    versao_definicao = models.CharField(max_length=32)
    titulo = models.CharField(max_length=160)
    natureza = models.CharField(max_length=16)
    unidade_original = models.CharField(max_length=32)
    moeda_original = models.CharField(max_length=8)
    periodicidade = models.CharField(max_length=16)
    especificacao = models.TextField()
    atribuicao = models.TextField()
    licenca = models.CharField(max_length=160)
    termos_url = models.URLField(max_length=500)
    publicacao_habilitada = models.BooleanField(default=False)
    definicao_sha256 = models.CharField(max_length=64)

    class Meta:
        constraints = [models.UniqueConstraint(
            fields=["fonte", "codigo", "versao_definicao"], name="market_serie_def_unica",
        )]


class ExecucaoImportacaoMercado(models.Model):
    class Status(models.TextChoices):
        PROCESSANDO = "processando"
        PUBLICADA = "publicada"
        FALHA = "falha"
        SEM_DADOS = "sem_dados"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    fonte = models.CharField(max_length=32)
    artefato_sha256 = models.CharField(max_length=64, null=True)
    versao_parser = models.CharField(max_length=32)
    fonte_url = models.URLField(max_length=1000)
    parametros = models.JSONField(default=dict)
    coletado_em = models.DateTimeField(default=timezone.now)
    finalizado_em = models.DateTimeField(null=True)
    status = models.CharField(max_length=16, choices=Status, default=Status.PROCESSANDO)
    codigo_falha = models.CharField(max_length=64, blank=True)
    total_validos = models.PositiveIntegerField(default=0)
    total_lacunas = models.PositiveIntegerField(default=0)
    tentativas = models.JSONField(default=list)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["fonte", "artefato_sha256", "versao_parser"],
                                    name="market_importacao_idempotente"),
            models.CheckConstraint(condition=Q(status__in=["processando", "publicada", "falha", "sem_dados"]),
                                   name="market_importacao_status_valido"),
        ]
        indexes = [models.Index(fields=["fonte", "status", "coletado_em"], name="market_lote_fonte_status")]


class ObservacaoReferenciaMercado(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    serie = models.ForeignKey(SerieReferenciaMercado, on_delete=models.PROTECT, related_name="observacoes")
    execucao = models.ForeignKey(ExecucaoImportacaoMercado, on_delete=models.PROTECT, related_name="observacoes")
    periodo_inicio = models.DateField()
    periodo_fim = models.DateField(help_text="Limite exclusivo do período econômico")
    publicado_em = models.DateField(null=True)
    valor = models.DecimalField(max_digits=38, decimal_places=18, null=True)
    metadados = models.JSONField(default=dict)
    revisao = models.PositiveIntegerField(default=1)
    revisao_anterior = models.OneToOneField("self", null=True, on_delete=models.PROTECT,
                                           related_name="revisao_seguinte")

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["serie", "periodo_inicio", "periodo_fim", "execucao"],
                                    name="market_ponto_lote_unico"),
            models.UniqueConstraint(fields=["serie", "periodo_inicio", "periodo_fim", "revisao"],
                                    name="market_ponto_revisao_unica"),
            models.CheckConstraint(condition=Q(periodo_inicio__lt=models.F("periodo_fim")),
                                   name="market_periodo_valido"),
            models.CheckConstraint(condition=Q(valor__isnull=True) | (Q(valor__gt=0) & Q(valor__lt=10**20)),
                                   name="market_valor_positivo_finito"),
        ]
        indexes = [models.Index(fields=["serie", "periodo_inicio"], name="market_serie_periodo")]
