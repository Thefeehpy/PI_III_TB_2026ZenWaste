import uuid

from django.db import models


class Notificacao(models.Model):
    class Tipo(models.TextChoices):
        PEDIDO_CRIADO = "pedido_criado", "Novo pedido"
        PEDIDO_PAGO = "pedido_pago", "Pagamento confirmado"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    empresa = models.ForeignKey("empresas.Empresa", on_delete=models.PROTECT, related_name="notificacoes")
    pedido = models.ForeignKey("pedidos.Pedido", on_delete=models.PROTECT, related_name="notificacoes")
    tipo = models.CharField(max_length=24, choices=Tipo.choices)
    simulada = models.BooleanField(default=False)
    criado_em = models.DateTimeField(auto_now_add=True)
    lida_em = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-criado_em", "-id"]
        constraints = [models.UniqueConstraint(fields=["empresa", "pedido", "tipo"], name="notificacao_pedido_tipo_unico")]
        indexes = [models.Index(fields=["empresa", "lida_em", "criado_em"], name="notif_empresa_leitura_idx")]
