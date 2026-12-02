"""Runner offline: valida o cluster antes de configurar Django. Não lê .env.

python -B -m pedidos.testes_fin02.executar --system-id ID --data-dir DIRETORIO migration
python -B -m pedidos.testes_fin02.executar --system-id ID --data-dir DIRETORIO test [rotulos]
O provisionamento/start/stop do cluster é explícito e separado deste runner.
"""
import argparse
import os
from pathlib import Path
from unittest.mock import patch

import psycopg2
from psycopg2.extensions import parse_dsn


def executar():
    p = argparse.ArgumentParser()
    p.add_argument("--system-id", required=True)
    p.add_argument("--data-dir", required=True)
    p.add_argument("acao", choices=("migration", "test", "check"))
    p.add_argument("rotulos", nargs="*")
    args = p.parse_args()
    conectar = psycopg2.connect
    bloqueadas = 0

    def protegido(dsn=None, *a, **kw):
        nonlocal bloqueadas
        config = parse_dsn(dsn) if dsn else {}
        config.update(kw)
        if (config.get("dbname") not in ("postgres", "fin02_migracao", "test_zenwaste_fretes_fin02")
                or config.get("host") != "127.0.0.1" or str(config.get("port")) != "55474"
                or config.get("user") != "fin02_owner"):
            bloqueadas += 1
            raise RuntimeError("CONEXAO_FORA_DO_CLUSTER_FIN02_BLOQUEADA")
        return conectar(dsn, *a, **kw)

    with patch("psycopg2.connect", protegido):
        with psycopg2.connect(dbname="postgres", user="fin02_owner", host="127.0.0.1", port=55474, connect_timeout=5) as c:
            with c.cursor() as q:
                q.execute("SELECT (pg_control_system()).system_identifier::text,current_user,inet_server_port(),current_setting('data_directory')")
                identity = q.fetchone()
                assert identity[:3] == (args.system_id, "fin02_owner", 55474), "IDENTIDADE_DIVERGENTE"
                assert Path(identity[3]).resolve() == Path(args.data_dir).resolve(), "DIRETORIO_DIVERGENTE"
                q.execute("SELECT datname FROM pg_database WHERE NOT datistemplate")
                assert {r[0] for r in q.fetchall()} <= {"postgres", "fin02_migracao", "test_zenwaste_fretes_fin02"}
                print("CLUSTER_VERIFICADO", identity, flush=True)
        os.environ["FIN02_SYSTEM_ID"] = args.system_id
        os.environ["DJANGO_SETTINGS_MODULE"] = "pedidos.testes_fin02.configuracao"
        import django
        django.setup()
        from django.db import connections
        try:
            if args.acao == "check":
                from django.core.management import call_command
                call_command("check")
                call_command("makemigrations", "pedidos", check=True, dry_run=True)
                return 0
            if args.acao == "migration":
                from .migracao import validar
                validar()
                return 0
            from django.test.runner import DiscoverRunner
            return DiscoverRunner(keepdb=True, interactive=False, verbosity=2).run_tests(args.rotulos or ["pedidos.testes_fin02"])
        finally:
            connections.close_all()
            print("CONEXOES_FORA_DO_ESCOPO", bloqueadas, flush=True)


if __name__ == "__main__":
    raise SystemExit(bool(executar()))
