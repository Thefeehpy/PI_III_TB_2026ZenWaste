"""Runner MTR local: nome de banco compatível com o gate legado do ensaio HML.

Mesmas proteções do runner de fretes, sem alterar aquele contrato ou o gate.
Em BackEnd: python -B -m mtr.executar_testes_postgresql [rótulos Django].
"""
import os
import re
import sys
from unittest.mock import patch
from uuid import uuid4
import psycopg2
from psycopg2 import sql
from psycopg2.extensions import parse_dsn


def executar():
    nome = 'test_zenwaste_fretes_mtr_' + uuid4().hex[:16]
    principal = os.environ.get('ZENWASTE_DB_NAME', '')
    if not principal or nome == principal or os.environ.get('ZENWASTE_DB_HOST') != '127.0.0.1':
        raise RuntimeError('Configure explicitamente um PostgreSQL descartável local.')
    parametros = {k: os.environ[v] for k, v in {
        'user': 'ZENWASTE_DB_USER', 'password': 'ZENWASTE_DB_PASSWORD',
        'host': 'ZENWASTE_DB_HOST', 'port': 'ZENWASTE_DB_PORT'}.items()}
    parametros.update(connect_timeout=10, application_name='zenwaste_mtr_testes_descartaveis')
    conectar = psycopg2.connect
    def protegido(dsn=None, *args, **kwargs):
        cfg = parse_dsn(dsn) if dsn else {}
        cfg.update(kwargs)
        if ((cfg.get('dbname') or cfg.get('database')) not in {nome, 'postgres'}
            or cfg.get('host') != parametros['host'] or str(cfg.get('port')) != str(parametros['port'])):
            raise RuntimeError('Conexão fora do banco descartável bloqueada.')
        return conectar(dsn, *args, **kwargs)
    criado, manutencao = False, None
    try:
        with patch('psycopg2.connect', protegido):
            manutencao = psycopg2.connect(dbname='postgres', **parametros)
            manutencao.autocommit = True
            with manutencao.cursor() as c:
                c.execute(sql.SQL('CREATE DATABASE {}').format(sql.Identifier(nome)))
            criado = True
            os.environ['ZENWASTE_DB_NAME'] = nome
            os.environ['DJANGO_SETTINGS_MODULE'] = 'app.settings'
            import django
            django.setup()
            from django.conf import settings
            from django.db import connections
            from django.test.runner import DiscoverRunner
            settings.PASSWORD_HASHERS = ['django.contrib.auth.hashers.MD5PasswordHasher']
            with manutencao.cursor() as c:
                c.execute('SELECT inet_server_port(), (pg_control_system()).system_identifier::text')
                porta, cluster = c.fetchone()
            settings.MTR_ISOLADO_ESPERADO = {'perfil': 'MTR_ISOLADO', 'database': nome,
                'host': '127.0.0.1', 'port': str(porta), 'system_id': cluster}
            connections['default'].settings_dict['TEST']['NAME'] = nome
            assert settings.DATABASES['default']['NAME'] == nome
            return DiscoverRunner(keepdb=True, interactive=False, verbosity=2).run_tests(sys.argv[1:] or ['mtr.testes', 'notificacoes'])
    finally:
        if criado:
            from django.db import connections
            connections.close_all()
            assert nome != principal and re.fullmatch(r'test_zenwaste_fretes_mtr_[a-f0-9]{16}', nome)
            with manutencao.cursor() as c:
                c.execute(sql.SQL('DROP DATABASE {}').format(sql.Identifier(nome)))
            print('PostgreSQL MTR descartável removido:', nome)
        if manutencao is not None:
            manutencao.close()


if __name__ == '__main__':
    raise SystemExit(bool(executar()))
