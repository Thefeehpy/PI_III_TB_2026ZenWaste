from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("pedidos", "0013_persistencia_fin02")]

    operations = [
        migrations.RemoveConstraint(
            model_name="tentativapagamento", name="fin02_tentativa_contexto_valido",
        ),
        migrations.AddConstraint(
            model_name="tentativapagamento",
            constraint=models.CheckConstraint(
                condition=(
                    models.Q(obrigacao__isnull=True, ocupa_obrigacao=False)
                    | (
                        models.Q(obrigacao__isnull=False, moeda="BRL", valor_centavos__gt=0,
                                 expira_em__isnull=False)
                        & (
                            models.Q(modo="MOCK", ambiente="mock", provedor="mock")
                            | models.Q(modo="ASAAS_PIX_SANDBOX", ambiente="sandbox", provedor="asaas")
                        )
                        & ~models.Q(referencia_externa="")
                        & ~models.Q(contexto_sha256="")
                        & ~models.Q(conta_recebedora_ref="")
                        & ~models.Q(aplicacao_ref="")
                        & models.Q(finalidade__in=["material", "frete"])
                    )
                ),
                name="fin02_tentativa_contexto_valido",
            ),
        ),
        migrations.RemoveConstraint(
            model_name="eventowebhook", name="fin02_inbox_contexto_valido",
        ),
        migrations.AddConstraint(
            model_name="eventowebhook",
            constraint=models.CheckConstraint(
                condition=(
                    models.Q(financeiro_versao__isnull=True)
                    | (
                        models.Q(financeiro_versao=2)
                        & (
                            models.Q(modo="MOCK", ambiente="mock", provedor="mock")
                            | models.Q(modo="ASAAS_PIX_SANDBOX", ambiente="sandbox", provedor="asaas")
                        )
                        & ~models.Q(conta_recebedora_ref="")
                        & ~models.Q(aplicacao_ref="")
                        & ~models.Q(topico="")
                        & ~models.Q(recurso_identificador="")
                        & ~models.Q(conteudo_sha256="")
                    )
                ),
                name="fin02_inbox_contexto_valido",
            ),
        ),
    ]
