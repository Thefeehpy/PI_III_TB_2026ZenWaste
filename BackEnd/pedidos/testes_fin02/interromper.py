"""Subprocesso de teste: confere cluster, cria sessão fake e termina sem resposta."""
import os
import sys
import json
from pathlib import Path
import psycopg2

ponte = json.loads(os.environ.get("ZENWASTE_PONTE_CLUSTER", "{}"))
if ponte:
    assert ponte["port"] == 55475 and ponte["user"] == "finint_owner"
porta, usuario = (55475, "finint_owner") if ponte else (55474, "fin02_owner")
with psycopg2.connect(dbname="postgres", user=usuario, host="127.0.0.1", port=porta, connect_timeout=5) as c:
    with c.cursor() as q:
        q.execute("SELECT (pg_control_system()).system_identifier::text,inet_server_port(),current_user,current_setting('data_directory')")
        identidade = q.fetchone()
        assert identidade[:3] == (os.environ["FIN02_SYSTEM_ID"], porta, usuario)
        if ponte:
            assert identidade[0] == ponte["system_id"] and Path(identidade[3]).resolve() == Path(ponte["data_dir"]).resolve()
os.environ["DJANGO_SETTINGS_MODULE"] = "mercado.testes_ponte_financeira.configuracao" if ponte else "pedidos.testes_fin02.configuracao"
import django
django.setup()
from django.conf import settings
from django.db import connections
nome = "test_zenwaste_fretes_finint" if ponte else "test_zenwaste_fretes_fin02"
settings.DATABASES["default"]["NAME"] = nome
connections["default"].settings_dict["NAME"] = nome
from .fake import PSPFakeDuravel
from pedidos.pagamentos.despacho import executar_despacho
fake = PSPFakeDuravel(sys.argv[2])
fake.interromper = True
executar_despacho(sys.argv[1], fake)
raise RuntimeError("INTERRUPCAO_NAO_OCORREU")
