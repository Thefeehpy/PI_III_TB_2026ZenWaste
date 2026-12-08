import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("mtr", "0010_conexaosigor")]

    operations = [
        migrations.AlterField(
            model_name="conexaosigor",
            name="operador",
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, to="mtr.operadormtr"),
        ),
        migrations.AddConstraint(
            model_name="conexaosigor",
            constraint=models.UniqueConstraint(fields=("empresa", "unidade"), condition=models.Q(operador__isnull=True), name="mtr_conexao_empresa_unica"),
        ),
    ]
