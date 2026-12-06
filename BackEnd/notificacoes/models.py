import uuid

from django.db import models


class Notificacao(models.Model):
    class Tipo(models.TextChoices):
        PEDIDO_CRIADO = "pedido_criado", "Novo pedido"
        PEDIDO_PAGO = "pedido_pago", "Pagamento confirmado"
        ATUALIZACAO = "atualizacao", "Atualização operacional"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    empresa = models.ForeignKey("empresas.Empresa", on_delete=models.PROTECT, related_name="notificacoes")
    pedido = models.ForeignKey("pedidos.Pedido", on_delete=models.PROTECT, related_name="notificacoes", null=True, blank=True)
    origem_evento = models.CharField(max_length=100, null=True, blank=True)
    titulo = models.CharField(max_length=120, blank=True)
    descricao = models.CharField(max_length=300, blank=True)
    destino = models.CharField(max_length=250, blank=True)
    tipo = models.CharField(max_length=24, choices=Tipo.choices)
    simulada = models.BooleanField(default=False)
    criado_em = models.DateTimeField(auto_now_add=True)
    lida_em = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-criado_em", "-id"]
        constraints = [
            models.UniqueConstraint(fields=["empresa", "pedido", "tipo"], name="notificacao_pedido_tipo_unico"),
            models.UniqueConstraint(fields=["empresa", "origem_evento"], name="notificacao_evento_empresa_unico"),
        ]
        indexes = [models.Index(fields=["empresa", "lida_em", "criado_em"], name="notif_empresa_leitura_idx")]
