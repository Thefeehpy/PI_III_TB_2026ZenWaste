import uuid

from django.db import models

from anuncios.models import Anuncio
from empresas.models import Empresa


class Pedido(models.Model):
    class Situacao(models.TextChoices):
        AGUARDANDO_PAGAMENTO = "awaiting_payment", "Aguardando pagamento"
        PENDENTE = "pending", "Pagamento pendente"
        PAGO = "paid", "Pago"
        FALHOU = "failed", "Falhou"
        CANCELADO = "canceled", "Cancelado"
        EXPIRADO = "expired", "Expirado"

    id = models.UUIDField(db_column="id_pedido", primary_key=True, default=uuid.uuid4, editable=False)
    numero = models.CharField(db_column="numero", max_length=24, unique=True)
    empresa_compradora = models.ForeignKey(
        Empresa, db_column="empresa_compradora_id",
        on_delete=models.PROTECT,
        related_name='pedidos_como_compradora',
    )
    anuncio = models.ForeignKey(
        Anuncio, db_column="anuncio_id",
        on_delete=models.PROTECT,
        related_name='pedidos',
    )
    situacao = models.CharField(db_column="situacao",
        max_length=24,
        choices=Situacao.choices,
        default=Situacao.AGUARDANDO_PAGAMENTO,
        db_index=True,
    )
    metodo = models.CharField(db_column="metodo_pagamento", max_length=12, blank=True)
    parcelas = models.PositiveSmallIntegerField(db_column="parcelas", default=1)
    quantidade = models.DecimalField(db_column="quantidade_negociada", max_digits=12, decimal_places=3)
    preco_unitario = models.DecimalField(db_column="preco_unitario_acordado", max_digits=12, decimal_places=2)
    valor_total = models.DecimalField(db_column="valor_total", max_digits=14, decimal_places=2)
    modalidade_entrega = models.CharField(db_column="modalidade_entrega", max_length=16, default="pickup")
    data_coleta = models.DateField(null=True, blank=True)
    situacao_coleta = models.CharField(max_length=12, blank=True, default="")
    versao_coleta = models.PositiveIntegerField(default=0)
    motivo_recusa_coleta = models.CharField(max_length=500, blank=True)
    coleta_respondida_em = models.DateTimeField(null=True, blank=True)
    nome_comprador = models.CharField(db_column="comprador_nome", max_length=120)
    email_comprador = models.EmailField(db_column="comprador_email", max_length=256)
    documento_comprador = models.CharField(db_column="comprador_cnpj", max_length=14)
    telefone_comprador = models.CharField(db_column="comprador_telefone", max_length=20)
    nome_material_negociado = models.CharField(db_column="item_nome_residuo", max_length=256)
    categoria_material_negociado = models.CharField(db_column="item_categoria", max_length=50)
    descricao_material_negociado = models.CharField(db_column="item_descricao", max_length=500, blank=True)
    unidade_material_negociado = models.CharField(db_column="item_unidade", max_length=12)
    imagem_material_negociado = models.TextField(db_column="item_imagem_url", blank=True)
    localizacao_material_negociado = models.CharField(db_column="item_localizacao", max_length=120, blank=True)
    razao_social_vendedora = models.CharField(db_column="vendedor_razao_social", max_length=100)
    chave_idempotencia_criacao = models.CharField(db_column="chave_criacao", max_length=128)
    resumo_dados_criacao = models.CharField(db_column="resumo_dados_criacao", max_length=64)
    reserva_expira_em = models.DateTimeField(db_column="reserva_expira_em", db_index=True)
    cancelamento_solicitado = models.BooleanField(db_column="cancelamento_solicitado", default=False)
    pago_em = models.DateTimeField(db_column="pago_em", null=True, blank=True)
    financeiro_versao = models.PositiveSmallIntegerField(null=True, default=None)
    snapshot_financeiro = models.JSONField(null=True, default=None)
    snapshot_financeiro_sha256 = models.CharField(max_length=64, blank=True, default="")
    reserva_financeira_protegida = models.BooleanField(default=False)
    material_cumprido = models.BooleanField(default=False)
    criado_em = models.DateTimeField(db_column="criado_em", auto_now_add=True)
    atualizado_em = models.DateTimeField(db_column="atualizado_em", auto_now=True)

    class Meta:
        db_table = "pedidos_order"
        ordering = ['-criado_em']
        constraints = [
            models.CheckConstraint(condition=(models.Q(financeiro_versao__isnull=True, snapshot_financeiro__isnull=True,
                snapshot_financeiro_sha256="", reserva_financeira_protegida=False, material_cumprido=False)
                | (models.Q(financeiro_versao=2, snapshot_financeiro__isnull=False) & ~models.Q(snapshot_financeiro_sha256=""))),
                name="fin02_pedido_contexto_valido"),
            models.CheckConstraint(condition=models.Q(reserva_financeira_protegida=False) | models.Q(financeiro_versao=2,
                material_cumprido=False, situacao__in=["awaiting_payment", "pending"]), name="fin02_reserva_protegida_valida"),
            models.UniqueConstraint(
                fields=['empresa_compradora', 'chave_idempotencia_criacao'],
                name='pedido_chave_criacao_unica_por_compradora',
            ),
            models.CheckConstraint(
                condition=models.Q(quantidade__gt=0),
                name='pedido_quantidade_positiva',
            ),
            models.CheckConstraint(
                condition=models.Q(valor_total__gt=0),
                name='pedido_total_positivo',
            ),
            models.CheckConstraint(
                condition=(models.Q(data_coleta__isnull=True, situacao_coleta="", versao_coleta=0)
                           | models.Q(data_coleta__isnull=False, modalidade_entrega="pickup", situacao_coleta__in=["pending", "approved", "rejected"], versao_coleta__gte=1)),
                name="pedido_coleta_coerente",
            ),
        ]

    def __str__(self):
        return self.numero


class EventoAgendamentoColeta(models.Model):
    pedido = models.ForeignKey(Pedido, on_delete=models.PROTECT, related_name="eventos_coleta")
    empresa = models.ForeignKey(Empresa, on_delete=models.PROTECT)
    chave = models.CharField(max_length=128)
    resumo_dados = models.CharField(max_length=64)
    acao = models.CharField(max_length=16)
    data_coleta = models.DateField()
    versao = models.PositiveIntegerField()
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["pedido", "empresa", "chave"], name="coleta_comando_unico_por_empresa")]


class TransportePedido(models.Model):
    """Contratação pela compradora. Valores e reserva são fixados pelo servidor."""
    pedido = models.OneToOneField(Pedido, on_delete=models.PROTECT, related_name="transporte")
    frete = models.OneToOneField("fretes.Frete", on_delete=models.PROTECT, related_name="contratacao_pedido")
    cotacao = models.ForeignKey("fretes.CotacaoFrete", on_delete=models.PROTECT, null=True, blank=True)
    situacao = models.CharField(max_length=32, default="aguardando_carga")
    valor_material = models.DecimalField(max_digits=14, decimal_places=2)
    valor_frete = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    valor_sugerido_frete = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    cotacao_publica = models.BooleanField(default=False)
    motivo_recusa_carga = models.CharField(max_length=500, blank=True, default="")
    cotacoes_expiram_em = models.DateTimeField()
    condicoes_carga = models.CharField(max_length=1000, blank=True)
    entrega_informada_em = models.DateTimeField(null=True, blank=True)
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(valor_frete__gte=0), name="transporte_pedido_frete_nao_negativo"),
            models.CheckConstraint(condition=models.Q(valor_sugerido_frete__isnull=True) | models.Q(valor_sugerido_frete__gt=0), name="transporte_sugestao_positiva"),
            models.CheckConstraint(condition=models.Q(situacao__in=["aguardando_carga", "cotando", "aguardando_pagamento", "contratado", "cancelado"]), name="transporte_pedido_situacao_valida"),
        ]


class TentativaPagamento(models.Model):
    class Situacao(models.TextChoices):
        PROCESSANDO = "processing", "Processando"
        PENDENTE = "pending", "Pendente"
        PAGO = "paid", "Pago"
        FALHOU = "failed", "Falhou"
        CANCELADO = "canceled", "Cancelado"
        EXPIRADO = "expired", "Expirado"

    id = models.UUIDField(db_column="id_tentativa_pagamento", primary_key=True, default=uuid.uuid4, editable=False)
    pedido = models.ForeignKey(
        Pedido, db_column="pedido_id", on_delete=models.PROTECT, related_name='pagamentos')
    provedor = models.CharField(db_column="provedor", max_length=40)
    metodo = models.CharField(db_column="metodo", max_length=12)
    situacao = models.CharField(db_column="situacao", max_length=16, choices=Situacao.choices, db_index=True)
    chave_idempotencia = models.CharField(db_column="chave_idempotencia", max_length=128)
    resumo_dados_requisicao = models.CharField(db_column="resumo_dados_requisicao", max_length=64)
    referencia_provedor = models.CharField(db_column="referencia_provedor", max_length=160, blank=True)
    valor_centavos = models.PositiveBigIntegerField(db_column="valor_centavos")
    parcelas = models.PositiveSmallIntegerField(db_column="parcelas", default=1)
    bandeira_cartao = models.CharField(db_column="cartao_bandeira", max_length=32, blank=True)
    final_cartao = models.CharField(db_column="cartao_final", max_length=4, blank=True)
    pix_copia_cola = models.TextField(db_column="pix_copia_cola", blank=True)
    pix_expira_em = models.DateTimeField(db_column="pix_expira_em", null=True, blank=True)
    obrigacao = models.ForeignKey("ObrigacaoPagamento", null=True, default=None, on_delete=models.PROTECT, related_name="tentativas")
    modo = models.CharField(max_length=32, default="desconhecido")
    ambiente = models.CharField(max_length=16, default="desconhecido")
    finalidade = models.CharField(max_length=16, default="", blank=True)
    moeda = models.CharField(max_length=3, default="", blank=True)
    conta_recebedora_ref = models.CharField(max_length=128, default="", blank=True)
    aplicacao_ref = models.CharField(max_length=128, default="", blank=True)
    referencia_externa = models.CharField(max_length=128, default="", blank=True)
    contexto_sha256 = models.CharField(max_length=64, default="", blank=True)
    expira_em = models.DateTimeField(null=True, default=None)
    financeiro_situacao = models.CharField(max_length=32, default="", blank=True)
    conciliacao = models.CharField(max_length=32, default="", blank=True)
    ocupa_obrigacao = models.BooleanField(default=False)
    confirmacao = models.ForeignKey("RegistroFinanceiro", null=True, default=None, on_delete=models.PROTECT, related_name="confirmacoes_aceitas")
    checkpoint = models.ForeignKey("RegistroFinanceiro", null=True, default=None, on_delete=models.PROTECT, related_name="checkpoints_aceitos")
    criado_em = models.DateTimeField(db_column="criado_em", auto_now_add=True)
    atualizado_em = models.DateTimeField(db_column="atualizado_em", auto_now=True)

    class Meta:
        db_table = "pedidos_paymentattempt"
        ordering = ['-criado_em']
        constraints = [
            models.UniqueConstraint(fields=["obrigacao"], condition=models.Q(ocupa_obrigacao=True), name="fin02_tentativa_responsavel_unica"),
            models.UniqueConstraint(fields=["provedor", "ambiente", "conta_recebedora_ref", "aplicacao_ref", "referencia_externa"],
                condition=models.Q(obrigacao__isnull=False), name="fin02_referencia_externa_unica"),
            models.UniqueConstraint(fields=["provedor", "ambiente", "conta_recebedora_ref", "aplicacao_ref", "chave_idempotencia"],
                condition=models.Q(obrigacao__isnull=False), name="fin02_chave_namespace_unica"),
            models.CheckConstraint(condition=models.Q(obrigacao__isnull=True, ocupa_obrigacao=False) | (
                models.Q(obrigacao__isnull=False, moeda="BRL", valor_centavos__gt=0, expira_em__isnull=False)
                & (models.Q(modo="MOCK", ambiente="mock", provedor="mock")
                   | models.Q(modo="MERCADO_PAGO_HOMOLOG", ambiente="homologacao", provedor="mercado_pago", finalidade="material"))
                & ~models.Q(referencia_externa="") & ~models.Q(contexto_sha256="")
                & ~models.Q(conta_recebedora_ref="") & ~models.Q(aplicacao_ref="")
                & models.Q(finalidade__in=["material", "frete"])), name="fin02_tentativa_contexto_valido"),
            models.UniqueConstraint(
                fields=['pedido', 'chave_idempotencia'],
                name='pagamento_chave_unica_por_pedido',
            ),
            models.UniqueConstraint(
                fields=['provedor', 'referencia_provedor'],
                condition=~models.Q(referencia_provedor=""),
                name='pagamento_referencia_unica_por_provedor',
            ),
        ]

    def __str__(self):
        return f"{self.pedido.numero} · {self.metodo} · {self.situacao}"


class EventoWebhook(models.Model):
    id = models.BigAutoField(primary_key=True, db_column="id_evento_webhook")
    provedor = models.CharField(db_column="provedor", max_length=40)
    identificador_externo = models.CharField(db_column="identificador_externo", max_length=160)
    pagamento = models.ForeignKey(
        TentativaPagamento, db_column="pagamento_id",
        on_delete=models.PROTECT,
        related_name='eventos_webhook',
        null=True,
        blank=True,
    )
    processado = models.BooleanField(db_column="processado", default=False)
    financeiro_versao = models.PositiveSmallIntegerField(null=True, default=None)
    modo = models.CharField(max_length=32, default="desconhecido")
    ambiente = models.CharField(max_length=16, default="desconhecido")
    conta_recebedora_ref = models.CharField(max_length=128, blank=True, default="")
    aplicacao_ref = models.CharField(max_length=128, blank=True, default="")
    topico = models.CharField(max_length=32, blank=True, default="")
    recurso_tipo = models.CharField(max_length=16, blank=True, default="")
    recurso_identificador = models.CharField(max_length=128, blank=True, default="")
    referencia_externa = models.CharField(max_length=128, blank=True, default="")
    conteudo_sha256 = models.CharField(max_length=64, blank=True, default="")
    estado = models.CharField(max_length=24, default="legado")
    codigo_erro = models.CharField(max_length=64, blank=True, default="")
    tentativas = models.PositiveSmallIntegerField(default=0)
    lease_token = models.UUIDField(null=True, default=None)
    lease_ate = models.DateTimeField(null=True, default=None)
    recebido_em = models.DateTimeField(db_column="recebido_em", auto_now_add=True)

    class Meta:
        db_table = "pedidos_webhookevent"
        constraints = [
            models.UniqueConstraint(
                fields=['provedor', 'identificador_externo'],
                condition=models.Q(financeiro_versao__isnull=True),
                name='webhook_evento_unico_por_provedor',
            ),
            models.UniqueConstraint(fields=["provedor", "ambiente", "conta_recebedora_ref", "aplicacao_ref", "topico", "identificador_externo"],
                condition=models.Q(financeiro_versao=2), name="fin02_inbox_namespace_unico"),
            models.CheckConstraint(condition=models.Q(financeiro_versao__isnull=True) | (
                models.Q(financeiro_versao=2)
                & (models.Q(modo="MOCK", ambiente="mock", provedor="mock")
                   | models.Q(modo="MERCADO_PAGO_HOMOLOG", ambiente="homologacao", provedor="mercado_pago", topico="order", recurso_tipo="order"))
                & ~models.Q(conta_recebedora_ref="") & ~models.Q(aplicacao_ref="") & ~models.Q(topico="")
                & ~models.Q(recurso_identificador="") & ~models.Q(conteudo_sha256="")), name="fin02_inbox_contexto_valido"),
        ]

    def __str__(self):
        return f"{self.provedor}:{self.identificador_externo}"


class ObrigacaoPagamento(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    pedido = models.ForeignKey(Pedido, on_delete=models.PROTECT, related_name="obrigacoes_financeiras")
    finalidade = models.CharField(max_length=16)
    pagadora = models.ForeignKey(Empresa, on_delete=models.PROTECT, related_name="obrigacoes_a_pagar")
    recebedora = models.ForeignKey(Empresa, on_delete=models.PROTECT, related_name="obrigacoes_a_receber")
    valor_centavos = models.PositiveBigIntegerField()
    moeda = models.CharField(max_length=3, default="BRL")
    snapshot = models.JSONField()
    snapshot_sha256 = models.CharField(max_length=64)
    snapshot_versao = models.CharField(max_length=32, default="zw-int-snapshot-v1")
    revisao = models.PositiveBigIntegerField(default=0)
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["pedido", "finalidade"], name="fin02_obrigacao_pedido_finalidade"),
            models.CheckConstraint(condition=models.Q(valor_centavos__gt=0, moeda="BRL", finalidade__in=["material", "frete"])
                & ~models.Q(pagadora=models.F("recebedora")), name="fin02_obrigacao_valida"),
        ]


class RecursoPagamento(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    tentativa = models.ForeignKey(TentativaPagamento, on_delete=models.PROTECT, related_name="recursos_financeiros")
    provedor = models.CharField(max_length=40)
    ambiente = models.CharField(max_length=16)
    conta_recebedora_ref = models.CharField(max_length=128)
    aplicacao_ref = models.CharField(max_length=128)
    tipo = models.CharField(max_length=16)
    identificador = models.CharField(max_length=128)
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["provedor", "ambiente", "conta_recebedora_ref", "aplicacao_ref", "tipo", "identificador"], name="fin02_recurso_namespace_unico"),
            models.CheckConstraint(condition=models.Q(tipo__in=["sessao", "order", "preference", "payment", "refund", "chargeback"])
                & ~models.Q(identificador=""), name="fin02_recurso_tipo_valido"),
        ]


class DespachoPagamento(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    tentativa = models.ForeignKey(TentativaPagamento, on_delete=models.PROTECT, related_name="despachos_financeiros")
    operacao = models.CharField(max_length=16, default="criar")
    estado = models.CharField(max_length=24, default="novo")
    tentativas = models.PositiveSmallIntegerField(default=0)
    lease_token = models.UUIDField(null=True, default=None)
    lease_ate = models.DateTimeField(null=True, default=None)
    proxima_tentativa_em = models.DateTimeField(null=True, default=None)
    codigo_erro = models.CharField(max_length=64, blank=True, default="")
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["tentativa", "operacao"], name="fin02_despacho_operacao_unica"),
            models.CheckConstraint(condition=models.Q(operacao__in=["criar", "cancelar"]), name="fin02_operacao_valida"),
        ]


class RegistroFinanceiro(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    obrigacao = models.ForeignKey(ObrigacaoPagamento, null=True, on_delete=models.PROTECT, related_name="registros")
    tentativa = models.ForeignKey(TentativaPagamento, null=True, on_delete=models.PROTECT, related_name="registros_financeiros")
    inbox = models.ForeignKey(EventoWebhook, null=True, on_delete=models.PROTECT, related_name="registros_financeiros")
    recurso = models.ForeignKey(RecursoPagamento, null=True, on_delete=models.PROTECT, related_name="registros")
    tipo = models.CharField(max_length=24)
    sha256 = models.CharField(max_length=64)
    dados = models.JSONField()
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["tentativa", "tipo", "sha256"], condition=models.Q(tentativa__isnull=False), name="fin02_registro_idempotente"),
            models.UniqueConstraint(fields=["inbox", "tipo", "sha256"], condition=models.Q(tentativa__isnull=True), name="fin02_registro_orfao_unico"),
            models.CheckConstraint(condition=models.Q(tipo__in=["observacao", "confirmacao", "posterior", "checkpoint", "auditoria"]), name="fin02_registro_tipo_valido"),
        ]


class EfeitoComercialPagamento(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    obrigacao = models.OneToOneField(ObrigacaoPagamento, on_delete=models.PROTECT, related_name="efeito")
    tentativa = models.ForeignKey(TentativaPagamento, on_delete=models.PROTECT, related_name="efeitos_financeiros")
    confirmacao = models.ForeignKey(RegistroFinanceiro, on_delete=models.PROTECT, related_name="efeitos")
    movimentacao = models.OneToOneField("produtos.MovimentacaoEstoque", null=True, on_delete=models.PROTECT)
    estado = models.CharField(max_length=16, default="pendente")
    tentativas = models.PositiveSmallIntegerField(default=0)
    codigo_erro = models.CharField(max_length=64, blank=True, default="")
    aplicado_em = models.DateTimeField(null=True, default=None)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(estado__in=["pendente", "falha", "excecao"], movimentacao__isnull=True, aplicado_em__isnull=True)
                | models.Q(estado="aplicado", movimentacao__isnull=False, aplicado_em__isnull=False), name="fin02_efeito_estado_valido"),
        ]
