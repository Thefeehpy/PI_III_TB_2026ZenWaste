from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("empresas", "0004_padronizar_colunas_preservando_pks"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]
    operations = [
        migrations.CreateModel(
            name="VinculoUsuarioEmpresa",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("ativo", models.BooleanField(default=True)),
                ("empresa", models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, related_name="acesso_usuario", to="empresas.empresa")),
                ("usuario", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="acessos_empresariais", to=settings.AUTH_USER_MODEL)),
            ],
        ),
    ]
