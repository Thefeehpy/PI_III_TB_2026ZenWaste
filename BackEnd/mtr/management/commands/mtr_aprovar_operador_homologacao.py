
"""Conferência, aprovação e revogação locais. Não utiliza o transporte SIGOR."""
from getpass import getpass
import sys
from uuid import UUID

from django.contrib.auth import authenticate
from django.core.management.base import BaseCommand, CommandError
from django.db import connection
from django.utils.dateparse import parse_datetime

from empresas.models import Empresa
from mtr import aprovacao_homologacao as piloto
from mtr.models import OperadorMTR
from mtr.servicos_mvp import ErroMTR, rascunho_da_empresa
from mtr.sigor.preparacao import carregar_metadata_privada, exigir_ambiente_mtr05


class Command(BaseCommand):
    help = "Inspeciona, aprova ou revoga revisão e preparo de um rascunho no PostgreSQL isolado."

    def add_arguments(self, parser):
        parser.add_argument("acao", choices=["conferir", "aprovar", "revogar"])
        parser.add_argument("--empresa", type=int, required=True)
        parser.add_argument("--operador", required=True)
        parser.add_argument("--rascunho", type=UUID)
        parser.add_argument("--aprovacao", type=UUID)
        parser.add_argument("--aprovador")
        parser.add_argument("--chave", type=UUID)
        parser.add_argument("--inicio")
        parser.add_argument("--fim")
        parser.add_argument("--cenario-sha256")
        parser.add_argument("--versao", type=int)
        parser.add_argument("--evidencia-representacao")
        parser.add_argument("--evidencia-ambiental")

    def handle(self, *args, **opcoes):
        try:
            if connection.vendor != "postgresql":
                raise CommandError("PostgreSQL isolado obrigatório.")
            exigir_ambiente_mtr05()
            self.executar(opcoes)
        except ErroMTR as erro:
            raise CommandError(str(erro.detail["codigo"])) from None
        except (EOFError, KeyboardInterrupt):
            raise CommandError("Operação cancelada.") from None

    def executar(self, opcoes):
        acao = opcoes["acao"]
        if acao != "conferir" and (not sys.stdin.isatty() or not opcoes["aprovador"]):
            raise CommandError("A decisão exige terminal pessoal e identificação do aprovador.")
        if acao == "revogar" and not opcoes["aprovacao"]:
            raise CommandError("Informe --aprovacao.")
        if acao == "aprovar" and not all(opcoes[campo] for campo in ("cenario_sha256", "versao", "chave", "inicio", "fim")):
            raise CommandError("Informe --cenario-sha256, --versao, --chave, --inicio e --fim.")
        empresa = Empresa.objects.filter(pk=opcoes["empresa"]).first()
        operador = OperadorMTR.objects.select_related("usuario").filter(
            empresa=empresa, usuario__username=opcoes["operador"]
        ).first()
        if not operador:
            raise CommandError("Vínculo individual não encontrado.")

        if acao != "revogar":
            escopo, versao = self.conferir(empresa, operador, opcoes)
            if acao == "conferir":
                return
            if opcoes["cenario_sha256"] != escopo["cenario_sha256"] or opcoes["versao"] != versao:
                raise CommandError("O SHA-256 ou a versão do cenário diverge da prévia conferida.")
            try:
                inicio, fim = (parse_datetime(opcoes[campo]) for campo in ("inicio", "fim"))
                if not inicio or not fim:
                    raise ValueError
            except (TypeError, ValueError):
                raise CommandError("Use datas ISO 8601 com fuso explícito.") from None
            self.stdout.write(f"Vigência apresentada: {inicio.isoformat()} a {fim.isoformat()}")
            alvo = opcoes["rascunho"]
        else:
            alvo = opcoes["aprovacao"]
            self.stdout.write(f"Revogação da aprovação {alvo} para o vínculo {operador.pk}.")

        aprovador = authenticate(username=opcoes["aprovador"], password=getpass("Senha pessoal do aprovador: "))
        if not aprovador:
            raise CommandError("Identidade administrativa não confirmada.")
        piloto.conferir_autoridade(aprovador, operador)
        confirmacao = f"{acao.upper()} {alvo}"
        if input(f"Digite {confirmacao} para confirmar: ") != confirmacao:
            raise CommandError("Decisão cancelada.")
        dados = {"empresa_id": empresa.pk, "usuario": opcoes["operador"], "aprovador": aprovador}
        if acao == "aprovar":
            # Compare as duas evidências novamente após a confirmação interativa.
            if self.hashes(self.raiz_privada(), opcoes) != {k: escopo[k] for k in ("representacao_sha256", "ambiental_sha256")}:
                raise CommandError("As evidências mudaram após a conferência.")
            aprovacao, criada = piloto.aprovar(
                rascunho_id=alvo, chave=opcoes["chave"], inicio=inicio, fim=fim,
                escopo_conferido=escopo, versao_conferida=versao,
                operador_conferido=(operador.pk, operador.usuario_id), **dados
            )
            self.stdout.write(f"Aprovação {aprovacao.pk}. Registro novo: {criada}.")
        else:
            revogacao, criada = piloto.revogar(aprovacao_id=alvo, **dados)
            self.stdout.write(f"Revogação {revogacao.pk}. Registro novo: {criada}.")

    @staticmethod
    def raiz_privada():
        caminho = carregar_metadata_privada()
        if caminho is None:
            raise CommandError("Configure MTR_SIGOR_CADASTRO_API10 no runtime privado.")
        return caminho.resolve().parent

    @staticmethod
    def hashes(raiz, opcoes):
        return {
            "representacao_sha256": piloto.conferir_arquivo(raiz, opcoes["evidencia_representacao"]),
            "ambiental_sha256": piloto.conferir_arquivo(raiz, opcoes["evidencia_ambiental"]),
        }

    def conferir(self, empresa, operador, opcoes):
        if not all(opcoes[campo] for campo in ("rascunho", "evidencia_representacao", "evidencia_ambiental")):
            raise CommandError("Informe --rascunho e os dois arquivos de evidência.")
        raiz = self.raiz_privada()
        rascunho = rascunho_da_empresa(empresa, opcoes["rascunho"])
        escopo = piloto.escopo_atual(rascunho, operador)
        if any(escopo[k] != hash_arquivo for k, hash_arquivo in self.hashes(raiz, opcoes).items()):
            raise CommandError("SHA-256 das evidências divergente do cadastro privado.")
        self.stdout.write(
            f"Empresa {empresa.pk}; unidade {escopo['unidade']}; vínculo {operador.pk}; "
            f"rascunho {rascunho.pk} v{rascunho.versao}; ações REVISAR e PREPARAR_INTENCAO."
        )
        self.stdout.write(f"Cenário SHA-256: {escopo['cenario_sha256']}")
        self.stdout.write(f"Representação SHA-256: {escopo['representacao_sha256']}")
        self.stdout.write(f"Evidência ambiental SHA-256: {escopo['ambiental_sha256']}")
        return escopo, rascunho.versao
