
"""Registra decisões privadas da API10 HML, sem carregar credenciais SIGOR ou fazer HTTP."""
from getpass import getpass
from pathlib import Path
import sys
from uuid import UUID

from django.contrib.auth import authenticate
from django.core.management.base import BaseCommand, CommandError

from mtr.aprovacao_homologacao import conferir_arquivo
from mtr.models import DespachoSIGOR
from mtr.servicos_mvp import ErroMTR, hash_dados
from mtr.sigor import habilitacao_api10 as h
from mtr.sigor.configuracao import diagnostico_fontes_api10
from mtr.sigor.preparacao import carregar_metadata_privada, exigir_ambiente_mtr05

ACOES = {"habilitar": h.HABILITADA, "liberar-envio": h.LIBERADA, "revogar": h.REVOGADA}


class Command(BaseCommand):
    help = "Diagnostica ou registra decisões de emissão API10 para uma intenção independente de homologação."

    def add_arguments(self, parser):
        parser.add_argument("acao", choices=["diagnosticar", *ACOES])
        parser.add_argument("--intencao", required=True, type=UUID)
        parser.add_argument("--empresa", required=True, type=int)
        parser.add_argument("--concedente")
        parser.add_argument("--evidencia")
        parser.add_argument("--escopo-sha256")
        parser.add_argument("--inicio")
        parser.add_argument("--fim")

    def handle(self, *args, **opcoes):
        try:
            exigir_ambiente_mtr05()
            caminho = carregar_metadata_privada()
            d = DespachoSIGOR.objects.filter(pk=opcoes["intencao"], rascunho__empresa_id=opcoes["empresa"]).first()
            if not d:
                raise CommandError("Intenção não encontrada no escopo empresarial.")
            acao = opcoes["acao"]
            if acao == "diagnosticar":
                self.diagnosticar(d)
                return
            if not caminho or not sys.stdin.isatty() or not opcoes["concedente"] or not opcoes["evidencia"]:
                raise CommandError("Decisão requer cadastro privado, terminal pessoal, concedente e evidência.")
            raiz = Path(caminho).resolve().parent
            sha = conferir_arquivo(raiz, opcoes["evidencia"])
            base, _ = h._base(d) if acao != "revogar" else (None, None)
            resumo = hash_dados(base) if base else None
            if base and opcoes["escopo_sha256"] != resumo:
                raise CommandError("Use o SHA-256 de escopo conferido no diagnóstico.")
            concedente = authenticate(username=opcoes["concedente"], password=getpass("Senha pessoal do concedente: "))
            h.concedente_autorizado(concedente, d.operador)
            self.stdout.write(f"Intenção {d.pk} | referência {d.referencia} | empresa {opcoes['empresa']}")
            self.stdout.write(f"Snapshot {d.revisao.resumo} | payload {d.resumo} | evidência {sha}")
            if base:
                self.stdout.write(f"Unidade {base['unidade']} | operador {base['responsavel_usuario_id']} | concedente {concedente.pk}")
                self.stdout.write(f"Referência privada {base['conta_ref']} | executor {base['executor']} | escopo {resumo}")
                self.stdout.write(f"Janela {opcoes['inicio']} a {opcoes['fim']} | ENSAIO EM HOMOLOGAÇÃO, origem e aptidão simuladas.")
                self.stdout.write("A decisão vale para uma tentativa e não comprova licença ambiental.")
            frase = f"{acao.upper()} {d.referencia}"
            if input(f"Digite {frase} para confirmar: ") != frase:
                raise CommandError("Decisão cancelada.")
            if conferir_arquivo(raiz, opcoes["evidencia"]) != sha:
                raise CommandError("A evidência mudou após a conferência.")
            carregar_metadata_privada()
            evento = h.registrar(d.pk, opcoes["empresa"], concedente, ACOES[acao], sha, opcoes["inicio"],
                                 opcoes["fim"], escopo_conferido=resumo)
            self.stdout.write(f"Decisão {evento.pk} registrada. Nenhuma operação SIGOR executada.")
        except ErroMTR as erro:
            raise CommandError(str(erro.detail["codigo"])) from None
        except (EOFError, KeyboardInterrupt):
            raise CommandError("Decisão cancelada.") from None

    def diagnosticar(self, d):
        import json

        estado = diagnostico_fontes_api10()
        estado["conta_estrutural_compativel"] = False
        try:
            base, _ = h._base(d)
            estado["conta_estrutural_compativel"] = True
            estado["escopo_sha256"] = hash_dados(base)
        except ErroMTR as erro:
            estado["pendencia"] = str(erro.detail["codigo"])
        estado["habilitacao_registrada"] = h.restrita(d)
        estado["revogada"] = d.eventos.filter(acao=h.REVOGADA).exists()
        self.stdout.write(json.dumps(estado, ensure_ascii=False))
