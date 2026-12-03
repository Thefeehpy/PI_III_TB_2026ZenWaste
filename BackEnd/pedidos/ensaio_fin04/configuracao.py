"""Somente o executor de ensaio pode habilitar este perfil."""

import os
from pathlib import Path

from pedidos.testes_fin02.configuracao import *  # noqa: F403

from .dados import adapter
from .perfis import PERFIS


if not os.environ.get("FIN04_CLUSTER_VERIFICADO"):
    raise RuntimeError("Inicie o ensaio pelo módulo pedidos.ensaio_fin04.executar.")

DIRETORIO_FIN04 = Path(os.environ["FIN04_PGDATA"]).parent
PERFIL_ENSAIO = PERFIS[os.environ["FIN04_PERFIL"]]
DATABASES = {"default": {
    "ENGINE": "django.db.backends.postgresql",
    "HOST": "127.0.0.1", "PORT": str(PERFIL_ENSAIO.porta_pg), "USER": PERFIL_ENSAIO.usuario_pg,
    "NAME": PERFIL_ENSAIO.banco, "PASSWORD": "",
    "TEST": {"NAME": PERFIL_ENSAIO.banco_testes},
    "OPTIONS": {"connect_timeout": 5},
}}
ROOT_URLCONF = "pedidos.testes_fin02.urls"
CORS_ALLOWED_ORIGINS = [
    f"http://localhost:{PERFIL_ENSAIO.porta_web}", f"http://127.0.0.1:{PERFIL_ENSAIO.porta_web}", "http://127.0.0.1:5173",
]
SECRET_KEY = "sintetico-publico-para-checkout-local-fin04"
SEGREDO_NOTIFICACAO_PAGAMENTO = ""
FIN04_MOCK_ADAPTER = adapter
MTR_ISOLADO_ESPERADO = {
    "perfil": "MTR_ISOLADO", "database": PERFIL_ENSAIO.banco_testes, "host": "127.0.0.1",
    "port": str(PERFIL_ENSAIO.porta_pg), "system_id": os.environ["FIN04_CLUSTER_VERIFICADO"],
}
