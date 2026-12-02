"""python -B -m mercado.testes_ponte_financeira.executar --system-id ID --data-dir DIR check|migration|test [rotulos]"""
import argparse
import json
import os
from pathlib import Path
from unittest.mock import patch

import psycopg2
from psycopg2.extensions import parse_dsn


def executar():
    parser = argparse.ArgumentParser()
    parser.add_argument("--system-id", required=True)
    parser.add_argument("--data-dir", required=True)
    parser.add_argument("acao", choices=("check", "migration", "test"))
    parser.add_argument("rotulos", nargs="*")
    args = parser.parse_args()
    conectar = psycopg2.connect
    bloqueadas = 0
    bancos = {"postgres", "fin02_migracao", "test_zenwaste_fretes_finint"}

    def protegido(dsn=None, *a, **kw):
        nonlocal bloqueadas
        config = parse_dsn(dsn) if dsn else {}
        config.update(kw)
        if (config.get("dbname") not in bancos or config.get("host") != "127.0.0.1"
                or str(config.get("port")) != "55475" or config.get("user") != "finint_owner" or config.get("password")):
            bloqueadas += 1
            raise RuntimeError("CONEXAO_FORA_DO_CLUSTER_PONTE")
        return conectar(dsn, *a, **kw)

    with patch("psycopg2.connect", protegido):
        c = psycopg2.connect(dbname="postgres", host="127.0.0.1", port=55475, user="finint_owner", connect_timeout=5)
        c.autocommit = True
        try:
            with c.cursor() as q:
                q.execute("SELECT (pg_control_system()).system_identifier::text,current_setting('data_directory'),inet_server_port(),current_user")
                identidade = q.fetchone()
                assert identidade[0] == args.system_id and Path(identidade[1]).resolve() == Path(args.data_dir).resolve(strict=True)
                assert identidade[2:] == (55475, "finint_owner")
                q.execute("SELECT datname FROM pg_database WHERE NOT datistemplate")
                existentes = {r[0] for r in q.fetchall()}
                assert existentes <= bancos
                q.execute("SELECT count(*) FROM pg_tables WHERE schemaname='public'")
                assert q.fetchone()[0] == 0
                print("CLUSTER_PONTE_VERIFICADO", identidade, flush=True)
                if "fin02_migracao" not in existentes:
                    q.execute("CREATE DATABASE fin02_migracao")
        finally:
            c.close()
        perfil = {"system_id": identidade[0], "data_dir": identidade[1], "port": 55475, "user": "finint_owner"}
        os.environ["ZENWASTE_PONTE_CLUSTER"] = json.dumps(perfil)
        os.environ["FIN02_SYSTEM_ID"] = identidade[0]
        os.environ["DJANGO_SETTINGS_MODULE"] = "mercado.testes_ponte_financeira.configuracao"
        import django
        django.setup()
        from django.db import connections
        from django.core.management import call_command
        try:
            if args.acao == "check":
                call_command("check")
                call_command("makemigrations", check=True, dry_run=True)
                return 0
            if args.acao == "migration":
                from pedidos.testes_fin02.migracao import validar
                validar()
                return 0
            from django.test.runner import DiscoverRunner
            return DiscoverRunner(keepdb=True, interactive=False, verbosity=2).run_tests(args.rotulos or ["mercado", "pedidos"])
        finally:
            connections.close_all()
            print("CONEXOES_FORA_DO_ESCOPO", bloqueadas, flush=True)


if __name__ == "__main__":
    raise SystemExit(bool(executar()))
