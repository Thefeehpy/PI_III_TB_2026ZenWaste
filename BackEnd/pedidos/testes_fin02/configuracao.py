"""Configuração offline. Nunca importa app.settings nem lê .env."""
import os
from corsheaders.defaults import default_headers
from mtr.configuracao_testes import *  # noqa: F403

INSTALLED_APPS = [*INSTALLED_APPS, "notificacoes", "esg", "mercado.apps.ConfiguracaoMercado"]  # noqa: F405
DATABASES = {"default": {"ENGINE": "django.db.backends.postgresql", "HOST": "127.0.0.1", "PORT": "55474",
    "USER": "fin02_owner", "NAME": "fin02_migracao", "PASSWORD": "",
    "TEST": {"NAME": "test_zenwaste_fretes_fin02"}, "OPTIONS": {"connect_timeout": 5}}}
SECRET_KEY = "publico-sintetico-fin02-nao-producao"
DEBUG = True
ALLOWED_HOSTS = ["testserver", "localhost", "127.0.0.1"]
ROOT_URLCONF = "pedidos.testes_fin02.urls"
TIME_ZONE = "UTC"
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
INTEGRACAO_PAGAMENTO = "sandbox"
CLASSE_INTEGRACAO_PAGAMENTO = ""
SEGREDO_NOTIFICACAO_PAGAMENTO = "teste-fin02-sem-credencial"
MINUTOS_RESERVA_PEDIDO = 30
MINUTOS_COTACAO_PEDIDO = 1440
REST_FRAMEWORK = {"EXCEPTION_HANDLER": "app.erros_api.tratar_excecao"}
MIDDLEWARE = ["corsheaders.middleware.CorsMiddleware"]
CORS_ALLOWED_ORIGINS = ["http://127.0.0.1:5173"]
CORS_ALLOW_HEADERS = (*default_headers, "idempotency-key", "x-mtr-actor-token")
MTR_ISOLADO_ESPERADO = {"perfil": "MTR_ISOLADO", "database": "test_zenwaste_fretes_fin02", "host": "127.0.0.1",
    "port": "55474", "system_id": os.environ.get("FIN02_SYSTEM_ID", "nao-verificado")}
