"""Configuração offline autorizada para FIN02-INT03; não lê .env."""
import json
import os
from pedidos.testes_fin02.configuracao import *  # noqa: F403

perfil = json.loads(os.environ.get("ZENWASTE_PONTE_CLUSTER", "{}"))
DATABASES = {"default": {"ENGINE": "django.db.backends.postgresql", "HOST": "127.0.0.1", "PORT": "55475",
    "USER": "finint_owner", "NAME": "fin02_migracao", "PASSWORD": "", "OPTIONS": {"connect_timeout": 5},
    "TEST": {"NAME": "test_zenwaste_fretes_finint"}}}
MTR_ISOLADO_ESPERADO = {"perfil": "MTR_ISOLADO", "database": "test_zenwaste_fretes_finint", "host": "127.0.0.1",
    "port": "55475", "system_id": perfil.get("system_id", "nao-verificado")}
