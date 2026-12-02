"""Settings exclusivamente de testes, sem .env ou configuração de produção."""
import json
import os

from corsheaders.defaults import default_headers
from mtr.configuracao_testes import *  # noqa: F403

INSTALLED_APPS = [*INSTALLED_APPS, "mercado.apps.ConfiguracaoMercado", "notificacoes", "esg"]  # noqa: F405
ROOT_URLCONF = "mercado.testes_indicadores_internos.urls"
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
ALLOWED_HOSTS = ["testserver"]
TIME_ZONE = "America/Sao_Paulo"
DEBUG = True
INTEGRACAO_PAGAMENTO = "sandbox"
CLASSE_INTEGRACAO_PAGAMENTO = ""
REST_FRAMEWORK = {"EXCEPTION_HANDLER": "app.erros_api.tratar_excecao"}
MIDDLEWARE = ["corsheaders.middleware.CorsMiddleware"]
CORS_ALLOWED_ORIGINS = ["http://127.0.0.1:5173"]
CORS_ALLOW_HEADERS = (*default_headers, "idempotency-key", "x-mtr-actor-token")
if os.environ.get("ZENWASTE_INT03_CLUSTER"):
    esperado = json.loads(os.environ["ZENWASTE_INT03_CLUSTER"])
    if esperado["port"] != 55473 or esperado["user"] != "int03_owner":
        raise RuntimeError("CLUSTER_INT03_DIVERGENTE")
    DATABASES = {"default": {"ENGINE": "django.db.backends.postgresql", "NAME": "postgres",
                 "HOST": "127.0.0.1", "PORT": "55473", "USER": "int03_owner", "PASSWORD": "",
                 "TEST": {"NAME": "test_zenwaste_fretes_int03"}}}
    MTR_ISOLADO_ESPERADO = {"perfil": "MTR_ISOLADO", "database": "test_zenwaste_fretes_int03",
                           "host": "127.0.0.1", "port": "55473", "system_id": esperado["system_id"]}
