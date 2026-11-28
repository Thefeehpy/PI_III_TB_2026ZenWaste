"""Recebe credenciais somente em terminal pessoal, fora do repositório."""
from getpass import getpass
import json
import os
from pathlib import Path
import re
import sys
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Salva CPF/senha/unidade de homologação em arquivo privado externo; não testa nem emite MTR."

    def add_arguments(self, parser):
        parser.add_argument("--destino", required=True)
        parser.add_argument("--referencia", required=True)

    def handle(self, *args, **opcoes):
        if not sys.stdin.isatty():
            raise CommandError("Use um terminal pessoal interativo; não forneça senhas em argumentos ou no chat.")
        ref = opcoes["referencia"]
        if not re.fullmatch(r"[A-Z][A-Z0-9_]{0,63}", ref):
            raise CommandError("Referência inválida.")
        destino = Path(opcoes["destino"]).expanduser().resolve()
        repo = Path(__file__).resolve().parents[4]
        if destino.is_relative_to(repo) or not destino.parent.is_dir():
            raise CommandError("Escolha uma pasta privada existente fora do repositório.")
        cpf = getpass("CPF do usuário SIGOR de homologação (oculto): ")
        senha = getpass("Senha SIGOR de homologação (oculta): ")
        confirmacao = getpass("Confirme a senha: ")
        unidade = getpass("Código da unidade SIGOR de homologação: ")
        if not re.fullmatch(r"[0-9]{11}", cpf) or not re.fullmatch(r"[1-9][0-9]{0,11}", unidade) or senha != confirmacao:
            raise CommandError("CPF, unidade ou confirmação inválidos. Nenhum segredo foi salvo.")
        from mtr.sigor.privacidade import CredenciaisSIGOR
        try: CredenciaisSIGOR(cpf, senha, unidade)
        except Exception: raise CommandError("Credenciais inválidas.") from None
        try:
            fd = os.open(destino, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as arquivo:
                json.dump({ref:{"cpfCnpj":cpf, "senha":senha, "unidade":unidade}}, arquivo)
        except FileExistsError:
            raise CommandError("O arquivo já existe e não será sobrescrito.") from None
        self.stdout.write("Credenciais salvas fora do Git. Configure MTR_SIGOR_CREDENCIAIS_ARQUIVO no servidor e confira as permissões de acesso do arquivo. Nenhum HTTP foi executado.")
