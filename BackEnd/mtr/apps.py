from django.apps import AppConfig


class ConfiguracaoMTR(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "mtr"
    verbose_name = "Preparação ambiental MTR"

    def ready(self):
        from mtr.sigor.runtime import carregar_configuracao
        carregar_configuracao()
