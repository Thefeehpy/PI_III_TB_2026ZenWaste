from django.apps import AppConfig


class ConfiguracaoNotificacoes(AppConfig):
    name = "notificacoes"

    def ready(self):
        from . import eventos  # noqa: F401
