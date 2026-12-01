from django.core.management.base import BaseCommand, CommandError

from mercado.referencias.contratos import FalhaImportacao
from mercado.referencias.fontes import PINK
from mercado.referencias.importacao import importar


class Command(BaseCommand):
    help = "Importa referências mensais do Pink Sheet; séries pendentes não são liberadas para publicação."

    def handle(self, *args, **options):
        try:
            execucao = importar(PINK)
        except FalhaImportacao as erro:
            raise CommandError(erro.codigo) from None
        self.stdout.write(f"{execucao.pk} {execucao.status} validos={execucao.total_validos} lacunas={execucao.total_lacunas}")
