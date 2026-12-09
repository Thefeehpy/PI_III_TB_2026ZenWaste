"""Subprocesso de teste: confere cluster, cria sessão fake e termina sem resposta."""
import os
import sys
import psycopg2

with psycopg2.connect(dbname="postgres", user="fin02_owner", host="127.0.0.1", port=55474, connect_timeout=5) as c:
    with c.cursor() as q:
        q.execute("SELECT (pg_control_system()).system_identifier::text,inet_server_port(),current_user")
        assert q.fetchone() == (os.environ["FIN02_SYSTEM_ID"], 55474, "fin02_owner")
os.environ["DJANGO_SETTINGS_MODULE"] = "pedidos.testes_fin02.configuracao"
import django
django.setup()
from django.conf import settings
from django.db import connections
settings.DATABASES["default"]["NAME"] = "test_zenwaste_fretes_fin02"
connections["default"].settings_dict["NAME"] = "test_zenwaste_fretes_fin02"
from .fake import PSPFakeDuravel
from pedidos.pagamentos.despacho import executar_despacho
fake = PSPFakeDuravel(sys.argv[2])
fake.interromper = True
executar_despacho(sys.argv[1], fake)
raise RuntimeError("INTERRUPCAO_NAO_OCORREU")
