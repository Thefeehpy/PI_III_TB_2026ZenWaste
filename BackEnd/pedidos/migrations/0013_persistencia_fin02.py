import django.db.models.deletion
import uuid
from django.db import migrations, models
from ._fin02_sql import CRIAR, REMOVER


class Migration(migrations.Migration):

    dependencies = [
        ('anuncios', '0014_padronizar_colunas_preservando_pks'),
        ('empresas', '0004_padronizar_colunas_preservando_pks'),
        ('pedidos', '0012_cotacao_aberta_confirmacao_carga'),
        ('produtos', '0012_padronizar_colunas_preservando_pks'),
    ]

    operations = [
        migrations.CreateModel(
            name='DespachoPagamento',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('operacao', models.CharField(default='criar', max_length=16)),
                ('estado', models.CharField(default='novo', max_length=24)),
                ('tentativas', models.PositiveSmallIntegerField(default=0)),
                ('lease_token', models.UUIDField(default=None, null=True)),
                ('lease_ate', models.DateTimeField(default=None, null=True)),
                ('proxima_tentativa_em', models.DateTimeField(default=None, null=True)),
                ('codigo_erro', models.CharField(blank=True, default='', max_length=64)),
                ('criado_em', models.DateTimeField(auto_now_add=True)),
            ],
        ),
        migrations.CreateModel(
            name='EfeitoComercialPagamento',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('estado', models.CharField(default='pendente', max_length=16)),
                ('tentativas', models.PositiveSmallIntegerField(default=0)),
                ('codigo_erro', models.CharField(blank=True, default='', max_length=64)),
                ('aplicado_em', models.DateTimeField(default=None, null=True)),
            ],
        ),
        migrations.CreateModel(
            name='ObrigacaoPagamento',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('finalidade', models.CharField(max_length=16)),
                ('valor_centavos', models.PositiveBigIntegerField()),
                ('moeda', models.CharField(default='BRL', max_length=3)),
                ('snapshot', models.JSONField()),
                ('snapshot_sha256', models.CharField(max_length=64)),
                ('snapshot_versao', models.CharField(default='zw-int-snapshot-v1', max_length=32)),
                ('revisao', models.PositiveBigIntegerField(default=0)),
                ('criado_em', models.DateTimeField(auto_now_add=True)),
            ],
        ),
        migrations.CreateModel(
            name='RecursoPagamento',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('provedor', models.CharField(max_length=40)),
                ('ambiente', models.CharField(max_length=16)),
                ('conta_recebedora_ref', models.CharField(max_length=128)),
                ('aplicacao_ref', models.CharField(max_length=128)),
                ('tipo', models.CharField(max_length=16)),
                ('identificador', models.CharField(max_length=128)),
                ('criado_em', models.DateTimeField(auto_now_add=True)),
            ],
        ),
        migrations.CreateModel(
            name='RegistroFinanceiro',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('tipo', models.CharField(max_length=24)),
                ('sha256', models.CharField(max_length=64)),
                ('dados', models.JSONField()),
                ('criado_em', models.DateTimeField(auto_now_add=True)),
            ],
        ),
        migrations.RemoveConstraint(
            model_name='eventowebhook',
            name='webhook_evento_unico_por_provedor',
        ),
        migrations.AddField(
            model_name='eventowebhook',
            name='ambiente',
            field=models.CharField(default='desconhecido', max_length=16),
        ),
        migrations.AddField(
            model_name='eventowebhook',
            name='aplicacao_ref',
            field=models.CharField(blank=True, default='', max_length=128),
        ),
        migrations.AddField(
            model_name='eventowebhook',
            name='codigo_erro',
            field=models.CharField(blank=True, default='', max_length=64),
        ),
        migrations.AddField(
            model_name='eventowebhook',
            name='conta_recebedora_ref',
            field=models.CharField(blank=True, default='', max_length=128),
        ),
        migrations.AddField(
            model_name='eventowebhook',
            name='conteudo_sha256',
            field=models.CharField(blank=True, default='', max_length=64),
        ),
        migrations.AddField(
            model_name='eventowebhook',
            name='estado',
            field=models.CharField(default='legado', max_length=24),
        ),
        migrations.AddField(
            model_name='eventowebhook',
            name='financeiro_versao',
            field=models.PositiveSmallIntegerField(default=None, null=True),
        ),
        migrations.AddField(
            model_name='eventowebhook',
            name='lease_ate',
            field=models.DateTimeField(default=None, null=True),
        ),
        migrations.AddField(
            model_name='eventowebhook',
            name='lease_token',
            field=models.UUIDField(default=None, null=True),
        ),
        migrations.AddField(
            model_name='eventowebhook',
            name='modo',
            field=models.CharField(default='desconhecido', max_length=32),
        ),
        migrations.AddField(
            model_name='eventowebhook',
            name='recurso_identificador',
            field=models.CharField(blank=True, default='', max_length=128),
        ),
        migrations.AddField(
            model_name='eventowebhook',
            name='recurso_tipo',
            field=models.CharField(blank=True, default='', max_length=16),
        ),
        migrations.AddField(
            model_name='eventowebhook',
            name='referencia_externa',
            field=models.CharField(blank=True, default='', max_length=128),
        ),
        migrations.AddField(
            model_name='eventowebhook',
            name='tentativas',
            field=models.PositiveSmallIntegerField(default=0),
        ),
        migrations.AddField(
            model_name='eventowebhook',
            name='topico',
            field=models.CharField(blank=True, default='', max_length=32),
        ),
        migrations.AddField(
            model_name='pedido',
            name='financeiro_versao',
            field=models.PositiveSmallIntegerField(default=None, null=True),
        ),
        migrations.AddField(
            model_name='pedido',
            name='material_cumprido',
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name='pedido',
            name='reserva_financeira_protegida',
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name='pedido',
            name='snapshot_financeiro',
            field=models.JSONField(default=None, null=True),
        ),
        migrations.AddField(
            model_name='pedido',
            name='snapshot_financeiro_sha256',
            field=models.CharField(blank=True, default='', max_length=64),
        ),
        migrations.AddField(
            model_name='tentativapagamento',
            name='ambiente',
            field=models.CharField(default='desconhecido', max_length=16),
        ),
        migrations.AddField(
            model_name='tentativapagamento',
            name='aplicacao_ref',
            field=models.CharField(blank=True, default='', max_length=128),
        ),
        migrations.AddField(
            model_name='tentativapagamento',
            name='conciliacao',
            field=models.CharField(blank=True, default='', max_length=32),
        ),
        migrations.AddField(
            model_name='tentativapagamento',
            name='conta_recebedora_ref',
            field=models.CharField(blank=True, default='', max_length=128),
        ),
        migrations.AddField(
            model_name='tentativapagamento',
            name='contexto_sha256',
            field=models.CharField(blank=True, default='', max_length=64),
        ),
        migrations.AddField(
            model_name='tentativapagamento',
            name='expira_em',
            field=models.DateTimeField(default=None, null=True),
        ),
        migrations.AddField(
            model_name='tentativapagamento',
            name='finalidade',
            field=models.CharField(blank=True, default='', max_length=16),
        ),
        migrations.AddField(
            model_name='tentativapagamento',
            name='financeiro_situacao',
            field=models.CharField(blank=True, default='', max_length=32),
        ),
        migrations.AddField(
            model_name='tentativapagamento',
            name='modo',
            field=models.CharField(default='desconhecido', max_length=32),
        ),
        migrations.AddField(
            model_name='tentativapagamento',
            name='moeda',
            field=models.CharField(blank=True, default='', max_length=3),
        ),
        migrations.AddField(
            model_name='tentativapagamento',
            name='ocupa_obrigacao',
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name='tentativapagamento',
            name='referencia_externa',
            field=models.CharField(blank=True, default='', max_length=128),
        ),
        migrations.AddConstraint(
            model_name='eventowebhook',
            constraint=models.UniqueConstraint(condition=models.Q(('financeiro_versao__isnull', True)), fields=('provedor', 'identificador_externo'), name='webhook_evento_unico_por_provedor'),
        ),
        migrations.AddConstraint(
            model_name='eventowebhook',
            constraint=models.UniqueConstraint(condition=models.Q(('financeiro_versao', 2)), fields=('provedor', 'ambiente', 'conta_recebedora_ref', 'aplicacao_ref', 'topico', 'identificador_externo'), name='fin02_inbox_namespace_unico'),
        ),
        migrations.AddConstraint(
            model_name='eventowebhook',
            constraint=models.CheckConstraint(condition=models.Q(('financeiro_versao__isnull', True), models.Q(('ambiente', 'mock'), ('financeiro_versao', 2), ('modo', 'MOCK'), ('provedor', 'mock'), models.Q(('conta_recebedora_ref', ''), _negated=True), models.Q(('aplicacao_ref', ''), _negated=True), models.Q(('topico', ''), _negated=True), models.Q(('recurso_identificador', ''), _negated=True), models.Q(('conteudo_sha256', ''), _negated=True)), _connector='OR'), name='fin02_inbox_contexto_valido'),
        ),
        migrations.AddConstraint(
            model_name='pedido',
            constraint=models.CheckConstraint(condition=models.Q(models.Q(('financeiro_versao__isnull', True), ('material_cumprido', False), ('reserva_financeira_protegida', False), ('snapshot_financeiro__isnull', True), ('snapshot_financeiro_sha256', '')), models.Q(('financeiro_versao', 2), ('snapshot_financeiro__isnull', False), models.Q(('snapshot_financeiro_sha256', ''), _negated=True)), _connector='OR'), name='fin02_pedido_contexto_valido'),
        ),
        migrations.AddConstraint(
            model_name='pedido',
            constraint=models.CheckConstraint(condition=models.Q(('reserva_financeira_protegida', False), models.Q(('financeiro_versao', 2), ('material_cumprido', False), ('situacao__in', ['awaiting_payment', 'pending'])), _connector='OR'), name='fin02_reserva_protegida_valida'),
        ),
        migrations.AddField(
            model_name='despachopagamento',
            name='tentativa',
            field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='despachos_financeiros', to='pedidos.tentativapagamento'),
        ),
        migrations.AddField(
            model_name='efeitocomercialpagamento',
            name='movimentacao',
            field=models.OneToOneField(null=True, on_delete=django.db.models.deletion.PROTECT, to='produtos.movimentacaoestoque'),
        ),
        migrations.AddField(
            model_name='efeitocomercialpagamento',
            name='tentativa',
            field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='efeitos_financeiros', to='pedidos.tentativapagamento'),
        ),
        migrations.AddField(
            model_name='obrigacaopagamento',
            name='pagadora',
            field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='obrigacoes_a_pagar', to='empresas.empresa'),
        ),
        migrations.AddField(
            model_name='obrigacaopagamento',
            name='pedido',
            field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='obrigacoes_financeiras', to='pedidos.pedido'),
        ),
        migrations.AddField(
            model_name='obrigacaopagamento',
            name='recebedora',
            field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='obrigacoes_a_receber', to='empresas.empresa'),
        ),
        migrations.AddField(
            model_name='efeitocomercialpagamento',
            name='obrigacao',
            field=models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, related_name='efeito', to='pedidos.obrigacaopagamento'),
        ),
        migrations.AddField(
            model_name='tentativapagamento',
            name='obrigacao',
            field=models.ForeignKey(default=None, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='tentativas', to='pedidos.obrigacaopagamento'),
        ),
        migrations.AddField(
            model_name='recursopagamento',
            name='tentativa',
            field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='recursos_financeiros', to='pedidos.tentativapagamento'),
        ),
        migrations.AddField(
            model_name='registrofinanceiro',
            name='inbox',
            field=models.ForeignKey(null=True, on_delete=django.db.models.deletion.PROTECT, related_name='registros_financeiros', to='pedidos.eventowebhook'),
        ),
        migrations.AddField(
            model_name='registrofinanceiro',
            name='obrigacao',
            field=models.ForeignKey(null=True, on_delete=django.db.models.deletion.PROTECT, related_name='registros', to='pedidos.obrigacaopagamento'),
        ),
        migrations.AddField(
            model_name='registrofinanceiro',
            name='recurso',
            field=models.ForeignKey(null=True, on_delete=django.db.models.deletion.PROTECT, related_name='registros', to='pedidos.recursopagamento'),
        ),
        migrations.AddField(
            model_name='registrofinanceiro',
            name='tentativa',
            field=models.ForeignKey(null=True, on_delete=django.db.models.deletion.PROTECT, related_name='registros_financeiros', to='pedidos.tentativapagamento'),
        ),
        migrations.AddField(
            model_name='efeitocomercialpagamento',
            name='confirmacao',
            field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='efeitos', to='pedidos.registrofinanceiro'),
        ),
        migrations.AddField(
            model_name='tentativapagamento',
            name='checkpoint',
            field=models.ForeignKey(default=None, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='checkpoints_aceitos', to='pedidos.registrofinanceiro'),
        ),
        migrations.AddField(
            model_name='tentativapagamento',
            name='confirmacao',
            field=models.ForeignKey(default=None, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='confirmacoes_aceitas', to='pedidos.registrofinanceiro'),
        ),
        migrations.AddConstraint(
            model_name='tentativapagamento',
            constraint=models.UniqueConstraint(condition=models.Q(('ocupa_obrigacao', True)), fields=('obrigacao',), name='fin02_tentativa_responsavel_unica'),
        ),
        migrations.AddConstraint(
            model_name='tentativapagamento',
            constraint=models.UniqueConstraint(condition=models.Q(('obrigacao__isnull', False)), fields=('provedor', 'ambiente', 'conta_recebedora_ref', 'aplicacao_ref', 'referencia_externa'), name='fin02_referencia_externa_unica'),
        ),
        migrations.AddConstraint(
            model_name='tentativapagamento',
            constraint=models.CheckConstraint(condition=models.Q(models.Q(('obrigacao__isnull', True), ('ocupa_obrigacao', False)), models.Q(('ambiente', 'mock'), ('expira_em__isnull', False), ('modo', 'MOCK'), ('moeda', 'BRL'), ('obrigacao__isnull', False), ('provedor', 'mock'), ('valor_centavos__gt', 0), models.Q(('referencia_externa', ''), _negated=True), models.Q(('contexto_sha256', ''), _negated=True), models.Q(('conta_recebedora_ref', ''), _negated=True), models.Q(('aplicacao_ref', ''), _negated=True), ('finalidade__in', ['material', 'frete'])), _connector='OR'), name='fin02_tentativa_contexto_valido'),
        ),
        migrations.AddConstraint(
            model_name='despachopagamento',
            constraint=models.UniqueConstraint(fields=('tentativa', 'operacao'), name='fin02_despacho_operacao_unica'),
        ),
        migrations.AddConstraint(
            model_name='despachopagamento',
            constraint=models.CheckConstraint(condition=models.Q(('operacao__in', ['criar', 'cancelar'])), name='fin02_operacao_valida'),
        ),
        migrations.AddConstraint(
            model_name='obrigacaopagamento',
            constraint=models.UniqueConstraint(fields=('pedido', 'finalidade'), name='fin02_obrigacao_pedido_finalidade'),
        ),
        migrations.AddConstraint(
            model_name='obrigacaopagamento',
            constraint=models.CheckConstraint(condition=models.Q(('finalidade__in', ['material', 'frete']), ('moeda', 'BRL'), ('valor_centavos__gt', 0), models.Q(('pagadora', models.F('recebedora')), _negated=True)), name='fin02_obrigacao_valida'),
        ),
        migrations.AddConstraint(
            model_name='recursopagamento',
            constraint=models.UniqueConstraint(fields=('provedor', 'ambiente', 'conta_recebedora_ref', 'aplicacao_ref', 'tipo', 'identificador'), name='fin02_recurso_namespace_unico'),
        ),
        migrations.AddConstraint(
            model_name='recursopagamento',
            constraint=models.CheckConstraint(condition=models.Q(('tipo__in', ['sessao', 'order', 'preference', 'payment', 'refund', 'chargeback']), models.Q(('identificador', ''), _negated=True)), name='fin02_recurso_tipo_valido'),
        ),
        migrations.AddConstraint(
            model_name='registrofinanceiro',
            constraint=models.UniqueConstraint(condition=models.Q(('tentativa__isnull', False)), fields=('tentativa', 'tipo', 'sha256'), name='fin02_registro_idempotente'),
        ),
        migrations.AddConstraint(
            model_name='registrofinanceiro',
            constraint=models.UniqueConstraint(condition=models.Q(('tentativa__isnull', True)), fields=('inbox', 'tipo', 'sha256'), name='fin02_registro_orfao_unico'),
        ),
        migrations.AddConstraint(
            model_name='registrofinanceiro',
            constraint=models.CheckConstraint(condition=models.Q(('tipo__in', ['observacao', 'confirmacao', 'posterior', 'checkpoint', 'auditoria'])), name='fin02_registro_tipo_valido'),
        ),
        migrations.AddConstraint(
            model_name='efeitocomercialpagamento',
            constraint=models.CheckConstraint(condition=models.Q(models.Q(('aplicado_em__isnull', True), ('estado__in', ['pendente', 'falha', 'excecao']), ('movimentacao__isnull', True)), models.Q(('aplicado_em__isnull', False), ('estado', 'aplicado'), ('movimentacao__isnull', False)), _connector='OR'), name='fin02_efeito_estado_valido'),
        ),
        migrations.AddConstraint(
            model_name='tentativapagamento',
            constraint=models.UniqueConstraint(fields=['provedor', 'ambiente', 'conta_recebedora_ref', 'aplicacao_ref', 'chave_idempotencia'],
                condition=models.Q(obrigacao__isnull=False), name='fin02_chave_namespace_unica'),
        ),
        migrations.RunSQL(CRIAR, REMOVER),
    ]
