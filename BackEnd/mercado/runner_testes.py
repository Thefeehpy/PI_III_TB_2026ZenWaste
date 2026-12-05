"""Preflight obrigatório de PostgreSQL descartável, antes de carregar o Django.

Não lê settings da aplicação ou .env. Diretório e identidade devem ser fornecidos
explicitamente pelo operador e conferidos com pg_controldata independente.
"""

import argparse
import json
import os
from pathlib import Path
import subprocess

from django.test.runner import DiscoverRunner


class RunnerIsolado(DiscoverRunner):
    def setup_databases(self, **kwargs):
        if not os.environ.get("ZENWASTE_INT02_ATTESTED"):
            raise RuntimeError("POSTGRESQL_DESCARTAVEL_NAO_ATESTADO")
        return super().setup_databases(**kwargs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pgdata", required=True)
    parser.add_argument("--system-id", required=True)
    parser.add_argument("--controldata", required=True)
    parser.add_argument("comando", choices=["migrar", "testar", "verificar", "reversibilidade"])
    parser.add_argument("labels", nargs="*")
    args = parser.parse_args()
    # Estas variáveis não são autorização; o runner substitui as configurações.
    os.environ.pop("ZENWASTE_INT02_ATTESTED", None)
    os.environ["DJANGO_SETTINGS_MODULE"] = "mercado.configuracao_testes"
    pgdata = Path(args.pgdata).resolve(strict=True)
    resultado = subprocess.run([args.controldata, str(pgdata)], capture_output=True, text=True, check=True)
    if args.system_id not in resultado.stdout or len(args.system_id) < 16:
        raise RuntimeError("IDENTIDADE_CONTROLDATA_DIVERGENTE")
    import psycopg2
    conectar = psycopg2.connect
    with conectar(host="127.0.0.1", port=55472, user="int02_owner", dbname="postgres", connect_timeout=5) as conexao:
        with conexao.cursor() as cursor:
            cursor.execute("SELECT system_identifier::text FROM pg_control_system()")
            identificador = cursor.fetchone()[0]
            cursor.execute("SELECT current_setting('data_directory'), inet_server_port(), current_user")
            diretorio, porta, usuario = cursor.fetchone()
            if (identificador != args.system_id or Path(diretorio).resolve() != pgdata
                    or porta != 55472 or usuario != "int02_owner"):
                raise RuntimeError("IDENTIDADE_CLUSTER_DIVERGENTE")
            cursor.execute("SELECT datname FROM pg_database WHERE NOT datistemplate AND datname <> 'postgres'")
            if not {r[0] for r in cursor.fetchall()} <= {"int02_migracao", "test_zenwaste_fretes_int02"}:
                raise RuntimeError("CLUSTER_NAO_EXCLUSIVO_INT02")
    conexao.close()
    # Só depois da identidade validada é possível criar os bancos descartáveis.
    conexao = conectar(host="127.0.0.1", port=55472, user="int02_owner", dbname="postgres", connect_timeout=5)
    conexao.autocommit = True
    try:
        with conexao.cursor() as cursor:
            cursor.execute("SELECT 1 FROM pg_database WHERE datname='int02_migracao'")
            if cursor.fetchone() is None:
                cursor.execute('CREATE DATABASE "int02_migracao"')
    finally:
        conexao.close()

    def conectar_protegido(*posicionais, **opcoes):
        from psycopg2.extensions import parse_dsn
        dsn = parse_dsn(posicionais[0]) if posicionais else {}
        dsn.update(opcoes)
        if (dsn.get("host") != "127.0.0.1" or str(dsn.get("port")) != "55472"
                or dsn.get("user") != "int02_owner" or dsn.get("password")
                or dsn.get("dbname") not in {"postgres", "int02_migracao", "test_zenwaste_fretes_int02"}):
            raise RuntimeError("CONEXAO_FORA_DO_CLUSTER_DESCARTAVEL")
        return conectar(*posicionais, **opcoes)

    psycopg2.connect = conectar_protegido
    os.environ["ZENWASTE_INT02_ATTESTED"] = json.dumps({
        "host": "127.0.0.1", "port": 55472, "user": "int02_owner", "database": "int02_migracao",
        "system_id": identificador, "pgdata": str(pgdata),
    })
    print(f"Cluster descartável verificado: id={identificador}; porta={porta}; data_directory={pgdata}")
    import django
    django.setup()
    from django.core.management import call_command
    if args.comando == "migrar":
        from django.db import connection
        with connection.cursor() as cursor:
            cursor.execute("SELECT tablename FROM pg_tables WHERE schemaname='public'")
            if cursor.fetchall():
                raise RuntimeError("BANCO_DE_MIGRACAO_NAO_VAZIO")
        call_command("migrate", "market", verbosity=1, interactive=False)
    elif args.comando == "testar":
        call_command("test", *(args.labels or ["mercado.tests", "mercado.testes_referencias"]),
                     verbosity=2, interactive=False)
    elif args.comando == "reversibilidade":
        from mercado.models import ExecucaoImportacaoMercado, ObservacaoReferenciaMercado, SerieReferenciaMercado
        if any(model.objects.exists() for model in (ExecucaoImportacaoMercado, ObservacaoReferenciaMercado, SerieReferenciaMercado)):
            raise RuntimeError("ROLLBACK_DESTRUTIVO_PROIBIDO_EM_HISTORICO_POPULADO")
        call_command("migrate", "market", "zero", verbosity=1, interactive=False)
        call_command("migrate", "market", verbosity=1, interactive=False)
    else:
        call_command("check")
        call_command("makemigrations", "market", check=True, dry_run=True)


if __name__ == "__main__":
    main()
