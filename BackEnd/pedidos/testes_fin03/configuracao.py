"""Configuração offline exclusiva FIN-03. Não importa app.settings/.env."""
import os
from pedidos.testes_fin02.configuracao import *  # noqa: F403

DATABASES = {"default": {"ENGINE": "django.db.backends.postgresql", "HOST": "127.0.0.1", "PORT": "55477",
    "USER": "fin03_owner", "NAME": "fin03_migracao", "PASSWORD": "",
    "TEST": {"NAME": "test_zenwaste_fretes_fin03"}, "OPTIONS": {"connect_timeout": 5}}}
MTR_ISOLADO_ESPERADO = {"perfil": "MTR_ISOLADO", "database": "test_zenwaste_fretes_fin03", "host": "127.0.0.1",
    "port": "55477", "system_id": os.environ.get("FIN03_SYSTEM_ID", "nao-verificado")}
