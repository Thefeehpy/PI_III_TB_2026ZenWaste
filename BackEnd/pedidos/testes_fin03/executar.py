"""Verifica cluster antes de configurar Django; testes com rede externa bloqueada."""
import argparse
from contextlib import ExitStack
import os
from pathlib import Path
import socket
from unittest.mock import patch

import psycopg2
from psycopg2.extensions import parse_dsn


def executar():
    p = argparse.ArgumentParser()
    p.add_argument("--system-id", required=True)
    p.add_argument("--data-dir", required=True)
    p.add_argument("acao", choices=("migration", "gerar-migration", "test", "check"))
    p.add_argument("rotulos", nargs="*")
    args = p.parse_args()
    conectar = psycopg2.connect
    bloqueadas = 0

    def protegido(dsn=None, *a, **kw):
        nonlocal bloqueadas
        config = parse_dsn(dsn) if dsn else {}
        config.update(kw)
        if (config.get("dbname") not in ("postgres", "fin03_migracao", "test_zenwaste_fretes_fin03")
                or config.get("host") != "127.0.0.1" or str(config.get("port")) != "55477"
                or config.get("user") != "fin03_owner"):
            bloqueadas += 1
            raise RuntimeError("CONEXAO_FORA_DO_CLUSTER_FIN03_BLOQUEADA")
        return conectar(dsn, *a, **kw)

    connect_socket = socket.socket.connect
    getaddrinfo = socket.getaddrinfo

    def conectar_socket(sock, endereco):
        if not isinstance(endereco, tuple) or endereco[:2] != ("127.0.0.1", 55477):
            raise RuntimeError("REDE_EXTERNA_FIN03_BLOQUEADA")
        return connect_socket(sock, endereco)

    def resolver(host, port, *a, **kw):
        if host != "127.0.0.1" or int(port) != 55477:
            raise RuntimeError("REDE_EXTERNA_FIN03_BLOQUEADA")
        return getaddrinfo(host, port, *a, **kw)

    with ExitStack() as stack:
        stack.enter_context(patch("psycopg2.connect", protegido))
        stack.enter_context(patch("socket.socket.connect", conectar_socket))
        stack.enter_context(patch("socket.getaddrinfo", resolver))
        with psycopg2.connect(dbname="postgres", user="fin03_owner", host="127.0.0.1", port=55477, connect_timeout=5) as c:
            with c.cursor() as q:
                q.execute("SELECT (pg_control_system()).system_identifier::text,current_user,inet_server_port(),current_setting('data_directory')")
                identity = q.fetchone()
                assert identity[:3] == (args.system_id, "fin03_owner", 55477), "IDENTIDADE_DIVERGENTE"
                assert Path(identity[3]).resolve() == Path(args.data_dir).resolve(), "DIRETORIO_DIVERGENTE"
                q.execute("SELECT datname FROM pg_database WHERE NOT datistemplate")
                assert {r[0] for r in q.fetchall()} <= {"postgres", "fin03_migracao", "test_zenwaste_fretes_fin03"}
                print("CLUSTER_VERIFICADO", identity, flush=True)
        os.environ["FIN03_SYSTEM_ID"] = args.system_id
        os.environ["DJANGO_SETTINGS_MODULE"] = "pedidos.testes_fin03.configuracao"
        import django
        django.setup()
        from django.db import connections
        from django.core.management import call_command
        try:
            if args.acao == "gerar-migration":
                call_command("makemigrations", "pedidos", name="checkout_pro_orders_fin03")
            elif args.acao == "check":
                call_command("check")
                call_command("makemigrations", "pedidos", check=True, dry_run=True)
            elif args.acao == "migration":
                from .migracao import validar
                validar()
            else:
                from django.test.runner import DiscoverRunner
                return DiscoverRunner(keepdb=True, interactive=False, verbosity=2).run_tests(args.rotulos or ["pedidos.testes_fin03"])
            return 0
        finally:
            connections.close_all()
            print("CONEXOES_FORA_DO_ESCOPO", bloqueadas, flush=True)


if __name__ == "__main__":
    raise SystemExit(bool(executar()))
