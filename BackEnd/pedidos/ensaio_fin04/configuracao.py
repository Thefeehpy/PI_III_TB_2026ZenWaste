"""Somente o executor de ensaio pode habilitar este perfil."""

import os
from pathlib import Path

from pedidos.testes_fin02.configuracao import *  # noqa: F403

from .dados import adapter


if not os.environ.get("FIN04_CLUSTER_VERIFICADO"):
    raise RuntimeError("Inicie o ensaio pelo módulo pedidos.ensaio_fin04.executar.")

DIRETORIO_FIN04 = Path(os.environ["FIN04_PGDATA"]).parent
DATABASES = {"default": {
    "ENGINE": "django.db.backends.postgresql",
    "HOST": "127.0.0.1", "PORT": "55479", "USER": "fin04_api_owner",
    "NAME": "fin04_checkout", "PASSWORD": "",
    "TEST": {"NAME": "test_zenwaste_fretes_fin04"},
    "OPTIONS": {"connect_timeout": 5},
}}
ROOT_URLCONF = "pedidos.testes_fin02.urls"
CORS_ALLOWED_ORIGINS = ["http://localhost:8083", "http://127.0.0.1:8083", "http://127.0.0.1:5173"]
SECRET_KEY = "sintetico-publico-para-checkout-local-fin04"
SEGREDO_NOTIFICACAO_PAGAMENTO = ""
FIN04_MOCK_ADAPTER = adapter
MTR_ISOLADO_ESPERADO = {
    "perfil": "MTR_ISOLADO", "database": "test_zenwaste_fretes_fin04", "host": "127.0.0.1",
    "port": "55479", "system_id": os.environ["FIN04_CLUSTER_VERIFICADO"],
}
