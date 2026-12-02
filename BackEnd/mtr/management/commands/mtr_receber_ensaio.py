"""Prepara e recebe uma intenção de ensaio HML no terminal pessoal."""
from getpass import getpass
import json
import os
import sys
from uuid import UUID

from django.core.management.base import BaseCommand, CommandError
from django.test.utils import override_settings
from django.db import OperationalError
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from rest_framework.exceptions import ValidationError

from mtr.models import DespachoSIGOR, DocumentoHomologacaoMTR
from mtr.servicos_mvp import ErroMTR, exigir_operador, sessao_operador
from mtr.sigor import ensaio_api10, leituras_independentes as leituras, recebimento_ensaio as recebimento
from mtr.sigor.preparacao import carregar_metadata_privada
from mtr.sigor.privacidade import ErroSeguro


class Command(BaseCommand):
    help = "Prepara, verifica e, após autorização específica, recebe um único manifesto de ensaio HML."

    def add_arguments(self, parser):
        parser.add_argument("acao", choices=("preparar", "receber", "status"))
        parser.add_argument("--empresa", type=int, required=True)
        parser.add_argument("--intencao", type=UUID, required=True)
        parser.add_argument("--numero", required=True)

    def handle(self, *args, **opcoes):
        try:
            self.proceder(opcoes)
        except ErroMTR as erro:
            raise CommandError(str(erro.detail["codigo"])) from None
        except ErroSeguro as erro:
            raise CommandError(erro.categoria) from None
        except ValidationError as erro:
            raise CommandError("DADOS_INVALIDOS: " + ", ".join(erro.detail)) from None
        except OperationalError:
            raise CommandError("POSTGRESQL_ISOLADO_INDISPONIVEL") from None
        except (OSError, ValueError, EOFError, KeyboardInterrupt):
            raise CommandError("RECEBIMENTO_INTERROMPIDO") from None

    def proceder(self, o):
        ensaio_api10.exigir_perfil(o["intencao"])
        if not carregar_metadata_privada():
            raise CommandError("CADASTRO_PRIVADO_OBRIGATORIO")
        d = DespachoSIGOR.objects.filter(pk=o["intencao"], rascunho__empresa_id=o["empresa"]).first()
        if not d or leituras.identidade(d)["numero_nacional"] != o["numero"]:
            raise CommandError("MANIFESTO_DIVERGENTE")
        doc = DocumentoHomologacaoMTR.objects.filter(rascunho=d.rascunho).first()
        estado = doc.recebimento_estado if doc else "pendente"
        if o["acao"] == "status":
            self.stdout.write(json.dumps({"estado_recebimento": estado, "manifesto": o["numero"]}))
            return
        if not sys.stdin.isatty():
            raise CommandError("TERMINAL_PESSOAL_OBRIGATORIO")
        arquivo = leituras.raiz_privada() / f"{d.pk}-api14-pendente.json"
        if arquivo.is_symlink():
            raise CommandError("CADASTRO_PRIVADO_DIVERGENTE")
        empresa = d.rascunho.empresa
        sessao = sessao_operador(empresa, d.operador.usuario.get_username(), getpass("Senha pessoal ZenWaste: "))
        op = exigir_operador(empresa, sessao["token_operador"], None)
        _, conta = recebimento.conferir(d, op)
        self.stdout.write(f"HOMOLOGAÇÃO — ENSAIO | unidade destinadora {conta.unidade} | MTR {o['numero']}")
        if o["acao"] == "preparar":
            if estado != "pendente":
                raise CommandError("TENTATIVA_EXISTENTE")
            perfil = input("Confira o perfil no HML e digite DESTINADOR se possui autoridade: ") == "DESTINADOR"
            if not perfil:
                raise CommandError("DESTINADOR_NAO_CONFIRMADO")
            while True:
                data = input("Data e hora declaradas do recebimento (AAAA-MM-DDThh:mm:ss-03:00): ").strip()
                if not data:
                    raise CommandError("RECEBIMENTO_CANCELADO")
                try:
                    instante = parse_datetime(data)
                except ValueError:
                    instante = None
                if instante and timezone.is_aware(instante) and instante <= timezone.now():
                    break
                self.stdout.write("Informe uma data com fuso, já ocorrida. Enter vazio cancela.")
            dados = {
                "perfilDestinador": perfil,
                "dataRecebimento": data,
                "nomeMotorista": input("Nome do motorista declarado para o ensaio: "),
                "placaVeiculo": input("Placa declarada, sete caracteres sem hífen: ").strip().upper(),
                "nomeResponsavelRecebimento": input("Seu nome exatamente como cadastrado no SIGOR HML: "),
                "unidade": input("Unidade do manifesto consultado (2 kg, 3 t): ").strip().lower().replace("3 t", "3").replace("2 kg", "2"),
                "quantidadeManifesto": input("Quantidade no manifesto nessa unidade: ").strip().replace(",", "."),
                "quantidadeRecebida": input("Quantidade recebida no ensaio nessa unidade: ").strip().replace(",", "."),
                "justificativa": input("Justificativa da diferença, se houver: "),
                "confirmar": input("Digite CONFERI se os valores correspondem às evidências do ensaio: ") == "CONFERI",
            }
            resumo, _, _ = recebimento.preparar(d, op, dados)
            fd = os.open(arquivo, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as destino:
                json.dump({"dados": dados, "resumo": resumo}, destino, ensure_ascii=False)
            self.stdout.write("Recebimento preparado localmente.")
            return
        if arquivo.stat().st_size > 8192:
            raise CommandError("CADASTRO_PRIVADO_DIVERGENTE")
        privado = json.loads(arquivo.read_text(encoding="utf-8"))
        dados = privado["dados"]
        resumo, _, _ = recebimento.preparar(d, op, dados)
        if resumo != privado["resumo"] or resumo != os.getenv("MTR_SIGOR_RECEBIMENTO_ENSAIO_CONFIRMADO"):
            raise CommandError("RECEBIMENTO_NAO_AUTORIZADO")
        referencia = f"RECEBER {o['numero']}"
        if input(f"Confirme somente este recebimento simulado digitando {referencia}: ") != referencia:
            raise CommandError("RECEBIMENTO_CANCELADO")
        with override_settings(MTR_SIGOR_DOCUMENTOS_REDE_AUTORIZADA=True):
            estado = recebimento.executar(d, op, dados, resumo)
        self.stdout.write(json.dumps({"estado_recebimento": estado}))
