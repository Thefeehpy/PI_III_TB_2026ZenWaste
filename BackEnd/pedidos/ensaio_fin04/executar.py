"""Valida o PostgreSQL descartável antes de importar configuração ou models Django."""

import argparse
from contextlib import closing
import os
from pathlib import Path
from unittest.mock import patch

import psycopg2
from psycopg2.extensions import parse_dsn


ENDERECO = {"host": "127.0.0.1", "port": "55479", "user": "fin04_api_owner"}
BANCO = "fin04_checkout"
BANCOS = {"postgres", BANCO, "test_zenwaste_fretes_fin04"}


def executar():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--system-id", required=True)
    parser.add_argument("--data-dir", required=True, type=Path)
    parser.add_argument("acao", choices=("preparar", "servir", "check", "test", "evento", "revisar", "auditar"))
    parser.add_argument("args", nargs="*")
    op = parser.parse_args()
    conectar = psycopg2.connect
    bloqueadas = 0

    def protegido(dsn=None, *args, **kwargs):
        nonlocal bloqueadas
        config = parse_dsn(dsn) if dsn else {}
        config.update(kwargs)
        if (config.get("dbname") not in BANCOS or any(str(config.get(k)) != v for k, v in ENDERECO.items())
                or config.get("hostaddr") or config.get("service")):
            bloqueadas += 1
            raise RuntimeError("Conexão fora do cluster descartável recusada.")
        return conectar(dsn, *args, **kwargs)

    with patch("psycopg2.connect", protegido):
        with closing(protegido(dbname="postgres", connect_timeout=5, **ENDERECO)) as conn:
            conn.autocommit = True
            with conn.cursor() as cursor:
                cursor.execute(
                    "SELECT (pg_control_system()).system_identifier::text, current_user, inet_server_port(), "
                    "current_setting('data_directory'), host(inet_server_addr())"
                )
                system_id, usuario, porta, diretorio, host = cursor.fetchone()
                if (system_id != op.system_id or usuario != ENDERECO["user"] or str(porta) != ENDERECO["port"]
                        or host != ENDERECO["host"] or Path(diretorio).resolve() != op.data_dir.resolve()):
                    raise RuntimeError("Identidade do cluster FIN-04 divergente.")
                cursor.execute("SELECT datname FROM pg_database WHERE NOT datistemplate")
                bancos = {r[0] for r in cursor.fetchall()}
                if not bancos <= BANCOS:
                    raise RuntimeError("Bancos fora da lista do ensaio.")
                print(f"Cluster FIN-04 verificado: {system_id}, {usuario}, {host}:{porta}, {diretorio}", flush=True)
                if op.acao == "preparar" and BANCO not in bancos:
                    cursor.execute("CREATE DATABASE fin04_checkout")

        os.environ.update(FIN04_CLUSTER_VERIFICADO=system_id, FIN04_PGDATA=str(op.data_dir.resolve()),
                          DJANGO_SETTINGS_MODULE="pedidos.ensaio_fin04.configuracao")
        import django
        from django.core.management import call_command
        from django.db import connections

        django.setup()
        from django.db.backends.postgresql.base import Database

        if Database is not psycopg2:
            raise RuntimeError("O executor exige o driver psycopg2 protegido.")
        from . import dados

        try:
            if op.acao == "preparar":
                if len(op.args) > 1 or (op.args and not op.args[0].isdecimal()):
                    parser.error("preparar aceita um número de lote sintético")
                call_command("migrate", interactive=False)
                dados.preparar(int(op.args[0]) if op.args else 0)
            elif op.acao == "servir":
                call_command("runserver", "127.0.0.1:8003", use_reloader=False)
            elif op.acao == "check":
                call_command("check")
                call_command("makemigrations", "pedidos", check=True, dry_run=True)
            elif op.acao == "test":
                from django.test.runner import DiscoverRunner

                return DiscoverRunner(keepdb=True, interactive=False, verbosity=2).run_tests(
                    op.args or ["pedidos.ensaio_fin04.test_api"],
                )
            elif op.acao == "evento":
                if len(op.args) != 2 or op.args[1] not in {"receber", "confirmar"}:
                    parser.error("evento requer ID do pedido e receber|confirmar")
                dados.evento(*op.args)
            elif op.acao == "revisar":
                if len(op.args) != 1:
                    parser.error("revisar requer ID do pedido de teste")
                dados.alterar_revisao(op.args[0])
            else:
                if len(op.args) != 1:
                    parser.error("auditar requer ID do pedido de teste")
                dados.auditar(op.args[0])
        finally:
            connections.close_all()
            print(f"Conexões recusadas fora do escopo: {bloqueadas}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(bool(executar()))
