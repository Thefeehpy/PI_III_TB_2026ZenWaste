
"""Transporte consultivo HML de uma intenção independente, sem autoridade de emissão."""
from getpass import getpass
import json
import os
import sys
from uuid import UUID

from django.core.management.base import BaseCommand, CommandError
from django.test.utils import override_settings

from mtr.models import DespachoSIGOR
from mtr.servicos_mvp import ErroMTR, exigir_operador, sessao_operador
from mtr.sigor import ensaio_api10, leituras_independentes as leituras
from mtr.sigor.preparacao import carregar_metadata_privada
from mtr.sigor.privacidade import ErroSeguro


class Command(BaseCommand):
    help = "Consulta o estado local ou realiza uma operação de leitura HML por confirmação no terminal."

    def add_arguments(self, parser):
        parser.add_argument("acao", choices=["status", "pdf", "consulta"])
        parser.add_argument("--empresa", type=int, required=True)
        parser.add_argument("--intencao", type=UUID, required=True)
        parser.add_argument("--numero", required=True)

    def handle(self, *args, **opcoes):
        try:
            self.executar(opcoes)
        except ErroMTR as erro:
            raise CommandError(str(erro.detail["codigo"])) from None
        except ErroSeguro as erro:
            raise CommandError(erro.categoria) from None
        except (OSError, EOFError, KeyboardInterrupt):
            raise CommandError("LEITURA_INTERROMPIDA") from None

    def executar(self, o):
        ensaio_api10.exigir_perfil(o["intencao"])
        if not carregar_metadata_privada():
            raise CommandError("CADASTRO_PRIVADO_OBRIGATORIO")
        d = DespachoSIGOR.objects.filter(pk=o["intencao"], rascunho__empresa_id=o["empresa"]).first()
        if not d:
            raise CommandError("MANIFESTO_INDISPONIVEL")
        identidade = leituras.identidade(d)
        if identidade["numero_nacional"] != o["numero"]:
            raise CommandError("NUMERO_DIVERGENTE")
        if o["acao"] == "status":
            self.stdout.write(json.dumps({**identidade, **leituras.projecao(d)}))
            return
        if not sys.stdin.isatty() or os.getenv("MTR_SIGOR_LEITURA_ENSAIO_OPERACAO") != o["acao"]:
            raise CommandError("LEITURA_NAO_AUTORIZADA")
        vinculo, conta = leituras.conferir(d)
        empresa = d.rascunho.empresa
        sessao = sessao_operador(empresa, d.operador.usuario.get_username(),
                                 getpass("Senha pessoal do operador do manifesto: "))
        operador = exigir_operador(empresa, sessao["token_operador"], None)
        self.stdout.write(f"HOMOLOGAÇÃO — ENSAIO | unidade {conta.unidade} | manifesto {o['numero']} | referência {d.referencia}")
        frase = f"{o['acao'].upper()} {o['numero']}"
        if input(f"Digite {frase} para confirmar exclusivamente esta leitura: ") != frase:
            raise CommandError("LEITURA_CANCELADA")
        # API11 usa o cliente existente. A API20 não precisa do gate de documentos.
        with override_settings(MTR_SIGOR_DOCUMENTOS_REDE_AUTORIZADA=o["acao"] == "pdf"):
            resultado = leituras.executar(d, operador, o["acao"], vinculo)
        self.stdout.write(json.dumps(resultado))
