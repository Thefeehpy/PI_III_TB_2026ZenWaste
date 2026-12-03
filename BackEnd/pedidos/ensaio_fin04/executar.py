"""Valida o PostgreSQL descartável antes de importar configuração ou models Django."""

import argparse
from contextlib import ExitStack, closing
import os
from pathlib import Path
import socket
from unittest.mock import patch

import psycopg2
from psycopg2 import sql
from psycopg2.extensions import parse_dsn

from .perfis import PERFIS


def executar():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--system-id", required=True)
    parser.add_argument("--data-dir", required=True, type=Path)
    parser.add_argument("--perfil", choices=PERFIS, default="fin04")
    parser.add_argument("acao", choices=("preparar", "servir", "servir-orders", "check", "test", "evento", "revisar", "auditar"))
    parser.add_argument("args", nargs="*")
    op = parser.parse_args()
    oficial = op.acao == "servir-orders"
    if oficial and (op.perfil != "fin05" or len(op.args) != 1):
        parser.error("servir-orders requer o perfil fin05 e o caminho do manifesto sem segredos")
    perfil = PERFIS[op.perfil]
    endereco_pg = perfil.endereco_pg
    permitido = ("127.0.0.1", perfil.porta_pg)
    conectar = psycopg2.connect
    bloqueadas = 0

    def protegido(dsn=None, *args, **kwargs):
        nonlocal bloqueadas
        config = parse_dsn(dsn) if dsn else {}
        config.update(kwargs)
        if (config.get("dbname") not in perfil.bancos_permitidos or any(str(config.get(k)) != v for k, v in endereco_pg.items())
                or config.get("hostaddr") or config.get("service")):
            bloqueadas += 1
            raise RuntimeError("Conexão fora do cluster descartável recusada.")
        return conectar(dsn, *args, **kwargs)

    def rede_local(conectar_socket):
        def limitado(sock, endereco):
            if endereco != permitido:
                raise RuntimeError("Rede externa bloqueada no ensaio offline.")
            return conectar_socket(sock, endereco)
        return limitado

    resolver = socket.getaddrinfo

    def resolver_local(host, porta, *args, **kwargs):
        if host != permitido[0] or str(porta) not in {str(perfil.porta_pg), str(perfil.porta_django)}:
            raise RuntimeError("Resolução externa bloqueada no ensaio offline.")
        return resolver(host, porta, *args, **kwargs)

    with ExitStack() as guardas:
        guardas.enter_context(patch("psycopg2.connect", protegido))
        if op.perfil == "fin05" and not oficial:
            guardas.enter_context(patch("socket.socket.connect", rede_local(socket.socket.connect)))
            guardas.enter_context(patch("socket.socket.connect_ex", rede_local(socket.socket.connect_ex)))
            guardas.enter_context(patch("socket.getaddrinfo", resolver_local))
        with closing(protegido(dbname="postgres", connect_timeout=5, **endereco_pg)) as conn:
            conn.autocommit = True
            with conn.cursor() as cursor:
                cursor.execute(
                    "SELECT (pg_control_system()).system_identifier::text, current_user, inet_server_port(), "
                    "current_setting('data_directory'), host(inet_server_addr())"
                )
                system_id, usuario, porta, diretorio, host = cursor.fetchone()
                if (system_id != op.system_id or usuario != perfil.usuario_pg or porta != perfil.porta_pg
                        or host != permitido[0] or Path(diretorio).resolve() != op.data_dir.resolve()):
                    raise RuntimeError("Identidade do cluster de ensaio divergente.")
                cursor.execute("SELECT datname FROM pg_database WHERE NOT datistemplate")
                bancos = {r[0] for r in cursor.fetchall()}
                if not bancos <= perfil.bancos_permitidos:
                    raise RuntimeError("Bancos fora da lista do ensaio.")
                print(f"Cluster {op.perfil} verificado: {system_id}, {usuario}, {host}:{porta}, {diretorio}", flush=True)
                if op.acao == "preparar" and perfil.banco not in bancos:
                    cursor.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(perfil.banco)))

        os.environ.update(FIN04_CLUSTER_VERIFICADO=system_id, FIN04_PGDATA=str(op.data_dir.resolve()),
                          FIN04_PERFIL=op.perfil, DJANGO_SETTINGS_MODULE="pedidos.ensaio_fin04.configuracao")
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
                call_command("runserver", f"127.0.0.1:{perfil.porta_django}", use_reloader=False)
            elif oficial:
                from .servir_orders import servir

                servir(Path(op.args[0]), perfil.porta_django)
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
