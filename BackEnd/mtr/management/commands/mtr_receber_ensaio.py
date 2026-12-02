"""Prepara e recebe uma intenção de ensaio HML no terminal pessoal."""
from getpass import getpass
import json
import os
import sys
from uuid import UUID

from django.core.management.base import BaseCommand, CommandError
from django.test.utils import override_settings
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
            dados = {
                "perfilDestinador": input("Confira o perfil no HML e digite DESTINADOR se possui autoridade: ") == "DESTINADOR",
                "dataRecebimento": input("Data e hora declaradas do recebimento do ensaio (AAAA-MM-DDThh:mm:ss-03:00): "),
                "nomeMotorista": input("Nome do motorista declarado para o ensaio: "),
                "placaVeiculo": input("Placa declarada, sete caracteres sem hífen: ").strip().upper(),
                "nomeResponsavelRecebimento": input("Seu nome exatamente como cadastrado no SIGOR HML: "),
                "unidade": input("Código SIGOR da unidade no manifesto consultado (2 kg, 3 t): "),
                "quantidadeManifesto": input("Quantidade que consta no manifesto nessa unidade (use ponto): "),
                "quantidadeRecebida": input("Quantidade recebida no ensaio nessa unidade (use ponto): "),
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
