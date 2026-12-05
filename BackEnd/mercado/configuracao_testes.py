"""Offline, sem .env. Conexão real somente após atestado do runner isolado."""

import json
import os
from corsheaders.defaults import default_headers

from mtr.configuracao_testes import *  # noqa: F403

INSTALLED_APPS = [*INSTALLED_APPS, "mercado.apps.ConfiguracaoMercado", "notificacoes", "esg"]  # noqa: F405
TEST_RUNNER = "mercado.runner_testes.RunnerIsolado"
ROOT_URLCONF = "mercado.urls_testes"
DEBUG = True
INTEGRACAO_PAGAMENTO = "sandbox"
CLASSE_INTEGRACAO_PAGAMENTO = ""
ALLOWED_HOSTS = ["testserver"]
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
REST_FRAMEWORK = {"EXCEPTION_HANDLER": "app.erros_api.tratar_excecao"}
MIDDLEWARE = ["corsheaders.middleware.CorsMiddleware"]
CORS_ALLOWED_ORIGINS = ["http://127.0.0.1:5173"]
CORS_ALLOW_HEADERS = (*default_headers, "idempotency-key", "x-mtr-actor-token")
if os.environ.get("ZENWASTE_INT02_ATTESTED"):
    atestado = json.loads(os.environ["ZENWASTE_INT02_ATTESTED"])
    if (atestado.get("host") != "127.0.0.1" or atestado.get("port") != 55472
            or atestado.get("user") != "int02_owner" or atestado.get("database") != "int02_migracao"):
        raise RuntimeError("ATESTADO_INT02_INVALIDO")
    DATABASES = {"default": {
        "ENGINE": "django.db.backends.postgresql", "HOST": "127.0.0.1", "PORT": "55472",
        "USER": "int02_owner", "NAME": "int02_migracao", "PASSWORD": "",
        "TEST": {"NAME": "test_zenwaste_fretes_int02"},
    }}
    MTR_ISOLADO_ESPERADO = {
        "perfil": "MTR_ISOLADO", "database": "test_zenwaste_fretes_int02", "host": "127.0.0.1",
        "port": "55472", "system_id": atestado["system_id"],
    }
