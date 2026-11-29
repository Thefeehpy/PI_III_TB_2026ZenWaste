from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("mtr", "0007_responsavel_declarado_empresa")]
    operations = [migrations.AddField(
        model_name="rascunhomtr", name="excluido_em",
        field=models.DateTimeField(blank=True, editable=False, null=True),
    )]
