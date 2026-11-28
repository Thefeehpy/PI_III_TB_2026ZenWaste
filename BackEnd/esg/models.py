import uuid

from django.db import models
from django.db.models import Q


class RegistroReaproveitamento(models.Model):
    """Declaração da empresa; não é uma certificação de destinação."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    empresa = models.ForeignKey('empresas.Empresa', on_delete=models.PROTECT, related_name='registros_esg')
    produto = models.ForeignKey('produtos.Produto', on_delete=models.PROTECT, related_name='registros_esg')
    data = models.DateField()
    quantidade_kg = models.DecimalField(max_digits=12, decimal_places=3)
    destino = models.CharField(max_length=200)
    referencia = models.CharField(max_length=200, help_text='Documento ou outra referência informada pela empresa.')
    fator_evitado = models.DecimalField(max_digits=12, decimal_places=6, null=True, blank=True)
    fonte_evitado = models.CharField(max_length=500, blank=True, default='')
    distancia_km = models.DecimalField(max_digits=12, decimal_places=3, null=True, blank=True)
    fator_transporte = models.DecimalField(max_digits=12, decimal_places=6, null=True, blank=True)
    fonte_transporte = models.CharField(max_length=500, blank=True, default='')
    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-data', '-criado_em']
        constraints = [
            models.CheckConstraint(condition=Q(quantidade_kg__gt=0), name='esg_quantidade_positiva'),
            models.CheckConstraint(condition=Q(fator_evitado__isnull=True) | Q(fator_evitado__gte=0), name='esg_fator_evitado_nao_negativo'),
            models.CheckConstraint(condition=Q(distancia_km__isnull=True) | Q(distancia_km__gte=0), name='esg_distancia_nao_negativa'),
            models.CheckConstraint(condition=Q(fator_transporte__isnull=True) | Q(fator_transporte__gte=0), name='esg_fator_transporte_nao_negativo'),
        ]
