from datetime import date

from django.core.management.base import BaseCommand, CommandError

from mercado.referencias.contratos import FalhaImportacao
from mercado.referencias.fontes import PTAX
from mercado.referencias.importacao import importar
from mercado.referencias.transporte import parametros_ptax


class Command(BaseCommand):
    help = "Importa PTAX USD venda/fechamento, em intervalo inclusivo de até 31 dias."

    def add_arguments(self, parser):
        parser.add_argument("--inicio", required=True, type=date.fromisoformat)
        parser.add_argument("--fim", required=True, type=date.fromisoformat)

    def handle(self, *args, **options):
        try:
            execucao = importar(PTAX, parametros_ptax(options["inicio"], options["fim"]))
        except FalhaImportacao as erro:
            raise CommandError(erro.codigo) from None
        self.stdout.write(f"{execucao.pk} {execucao.status} validos={execucao.total_validos} lacunas={execucao.total_lacunas}")
