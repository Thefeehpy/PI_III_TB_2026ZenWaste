"""Uso: python -m mercado.testes_indicadores_internos.runner_postgresql
--pgdata <DIRETORIO_NOVO> --system-id <PG_CONTROLDATA_ID> [rotulos...]
"""
import argparse
import json
import os
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--pgdata", required=True)
    parser.add_argument("--system-id", required=True)
    parser.add_argument("rotulos", nargs="*")
    argumentos = parser.parse_args()
    import psycopg2
    from psycopg2.extensions import parse_dsn
    conectar_original = psycopg2.connect
    caminho = Path(argumentos.pgdata).resolve(strict=True)
    conexao = conectar_original(host="127.0.0.1", port=55473, user="int03_owner", dbname="postgres", connect_timeout=5)
    try:
        with conexao.cursor() as cursor:
            cursor.execute("SELECT (pg_control_system()).system_identifier::text, current_setting('data_directory'), inet_server_port(), current_user")
            sistema, diretorio, porta, usuario = cursor.fetchone()
            if (sistema != argumentos.system_id or Path(diretorio).resolve() != caminho
                    or porta != 55473 or usuario != "int03_owner"):
                raise RuntimeError("IDENTIDADE_CLUSTER_INT03_DIVERGENTE")
            cursor.execute("SELECT datname FROM pg_database WHERE NOT datistemplate AND datname<>'postgres'")
            if cursor.fetchall():
                raise RuntimeError("CLUSTER_DESCARTAVEL_NAO_VAZIO")
            cursor.execute("SELECT tablename FROM pg_tables WHERE schemaname='public'")
            if cursor.fetchall():
                raise RuntimeError("SCHEMA_DESCARTAVEL_NAO_VAZIO")
    finally:
        conexao.close()

    def conectar(*args, **kwargs):
        dsn = parse_dsn(args[0]) if args else {}
        dsn.update(kwargs)
        if (dsn.get("host") != "127.0.0.1" or str(dsn.get("port")) != "55473"
                or dsn.get("user") != "int03_owner" or dsn.get("password")
                or dsn.get("dbname") not in {"postgres", "test_zenwaste_fretes_int03"}):
            raise RuntimeError("CONEXAO_FORA_DO_POSTGRESQL_INT03")
        return conectar_original(*args, **kwargs)

    psycopg2.connect = conectar
    os.environ["DJANGO_SETTINGS_MODULE"] = "mercado.testes_indicadores_internos.configuracao"
    os.environ["ZENWASTE_INT03_CLUSTER"] = json.dumps({"port": porta, "user": usuario, "system_id": sistema})
    print(f"INT03 cluster verificado: {sistema}; {diretorio}; 127.0.0.1:{porta}; {usuario}")
    import django
    django.setup()
    from django.core.management import call_command
    call_command("check")
    call_command("test", *(argumentos.rotulos or ["mercado"]), verbosity=2, interactive=False)


if __name__ == "__main__":
    main()
