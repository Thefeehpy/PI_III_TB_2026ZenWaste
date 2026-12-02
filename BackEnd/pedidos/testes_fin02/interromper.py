"""Subprocesso de teste: confere cluster, cria sessão fake e termina sem resposta."""
import os
import sys
import psycopg2

# Whitelist explícita para reusar a regressão no cluster novo da FIN-03.
fin03 = os.environ.get("DJANGO_SETTINGS_MODULE") == "pedidos.testes_fin03.configuracao"
porta, usuario = (55477, "fin03_owner") if fin03 else (55474, "fin02_owner")
variavel = "FIN03_SYSTEM_ID" if fin03 else "FIN02_SYSTEM_ID"
config = "pedidos.testes_fin03.configuracao" if fin03 else "pedidos.testes_fin02.configuracao"
banco = "test_zenwaste_fretes_fin03" if fin03 else "test_zenwaste_fretes_fin02"
with psycopg2.connect(dbname="postgres", user=usuario, host="127.0.0.1", port=porta, connect_timeout=5) as c:
    with c.cursor() as q:
        q.execute("SELECT (pg_control_system()).system_identifier::text,inet_server_port(),current_user")
        assert q.fetchone() == (os.environ[variavel], porta, usuario)
os.environ["DJANGO_SETTINGS_MODULE"] = config
import django
django.setup()
from django.conf import settings
from django.db import connections
settings.DATABASES["default"]["NAME"] = banco
connections["default"].settings_dict["NAME"] = banco
from .fake import PSPFakeDuravel
from pedidos.pagamentos.despacho import executar_despacho
fake = PSPFakeDuravel(sys.argv[2])
fake.interromper = True
executar_despacho(sys.argv[1], fake)
raise RuntimeError("INTERRUPCAO_NAO_OCORREU")
