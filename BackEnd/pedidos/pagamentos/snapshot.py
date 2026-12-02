"""Fronteira de leitura compartilhada; nenhum acesso a outra conexão/banco."""
from contextlib import contextmanager

from django.db import connection, transaction

from .contratos import ErroFIN02, fora_de_transacao


def estabelecer_snapshot_leitura():
    """Primeiro comando da transação, antes de autenticação ou consulta de dados."""
    if connection.vendor != "postgresql" or not connection.in_atomic_block:
        raise ErroFIN02("SNAPSHOT_POSTGRESQL_OBRIGATORIO")
    with connection.cursor() as cursor:
        cursor.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")


def exigir_snapshot_leitura():
    if connection.vendor != "postgresql" or not connection.in_atomic_block:
        raise ErroFIN02("SNAPSHOT_POSTGRESQL_OBRIGATORIO")
    with connection.cursor() as cursor:
        cursor.execute("SHOW transaction_isolation")
        isolamento = cursor.fetchone()[0]
        cursor.execute("SHOW transaction_read_only")
        somente_leitura = cursor.fetchone()[0]
    if isolamento != "repeatable read" or somente_leitura != "on":
        raise ErroFIN02("SNAPSHOT_FINANCEIRO_INCOMPATIVEL")


@contextmanager
def novo_snapshot_leitura():
    fora_de_transacao()
    with transaction.atomic():
        estabelecer_snapshot_leitura()
        yield
