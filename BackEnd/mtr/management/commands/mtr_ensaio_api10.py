
"""Comando local de ensaio. A transmissão exige confirmação pessoal da intenção."""
from getpass import getpass
import json
import sys
from uuid import NAMESPACE_URL, UUID, uuid5

from django.core.management.base import BaseCommand, CommandError
from django.test.utils import override_settings

from mtr.models import DespachoSIGOR
from mtr.servicos_mvp import ErroMTR, exigir_operador, hash_dados, sessao_operador
from mtr.sigor import ensaio_api10
from mtr.sigor.configuracao import diagnostico_fontes_api10, provedor_ambiente
from mtr.sigor.escrita import despachar_autorizado
from mtr.sigor.preparacao import carregar_metadata_privada
from mtr.sigor.privacidade import ErroSeguro


class Command(BaseCommand):
    help = "Confere ou executa um ensaio API10 local e individual no SIGOR HML."

    def add_arguments(self, parser):
        parser.add_argument("acao", choices=["diagnosticar", "enviar"])
        parser.add_argument("--empresa", type=int, required=True)
        parser.add_argument("--intencao", type=UUID, required=True)
        parser.add_argument("--escopo-sha256")
        parser.add_argument("--minutos", type=int, default=5)

    def handle(self, *args, **o):
        try:
            identidade = o["intencao"]
            with ensaio_api10.sessao_local(identidade):
                if not carregar_metadata_privada():
                    raise CommandError("Cadastro privado obrigatório.")
                d = DespachoSIGOR.objects.filter(pk=identidade, rascunho__empresa_id=o["empresa"]).first()
                if not d:
                    raise CommandError("Intenção indisponível para a empresa.")
                if d.estado != "PREPARADA" or d.tentativas:
                    raise CommandError("Consulte a intenção existente. Uma tentativa anterior não pode ser repetida.")
                escopo, conta = ensaio_api10._base(d)
                resumo = hash_dados(escopo)
                self.stdout.write(json.dumps({
                    "intencao": str(d.pk), "referencia": d.referencia, "snapshot_sha256": d.revisao.resumo,
                    "payload_sha256": d.resumo, "unidade_hml": conta.unidade, "escopo_sha256": resumo,
                    "fontes": diagnostico_fontes_api10(), "rotulo": "HOMOLOGAÇÃO — ENSAIO",
                }, ensure_ascii=False))
                if o["acao"] == "diagnosticar":
                    return
                if not sys.stdin.isatty() or resumo != o["escopo_sha256"] or not 1 <= o["minutos"] <= 15:
                    raise CommandError("Envio requer terminal pessoal, escopo conferido e janela de 1 a 15 minutos.")
                empresa = d.rascunho.empresa
                sessao = sessao_operador(empresa, d.operador.usuario.get_username(),
                                        getpass("Senha pessoal do operador do snapshot: "))
                op = exigir_operador(empresa, sessao["token_operador"], None)
                self.stdout.write(f"Ensaio HML com origem e aptidão simuladas, sem licença real. Prazo: {o['minutos']} minutos.")
                if input(f"Para autorizar uma tentativa no SIGOR HML, digite DESPACHAR {d.referencia}: ") != f"DESPACHAR {d.referencia}":
                    raise CommandError("Envio cancelado.")
                credencial = provedor_ambiente(conta.credencial_ref)
                if int(credencial._payload_autenticacao()["unidade"]) != conta.unidade:
                    raise CommandError("A unidade da credencial diverge da intenção.")
                ensaio_api10.registrar(empresa, identidade, op, escopo, o["minutos"])
                manifesto = {campo: escopo[campo] for campo in (
                    "intencao_id", "referencia", "snapshot_sha256", "payload_sha256",
                )}
                with override_settings(MTR_SIGOR_API10_LIBERACAO=manifesto, MTR_SIGOR_API10_REDE_EXPLICITA=True):
                    chave = uuid5(NAMESPACE_URL, f"zenwaste-api10-ensaio:{identidade}")
                    despachar_autorizado(empresa, identidade, op, str(chave))
                d.refresh_from_db()
                numero = d.resultado.get("numero_nacional") or d.resultado.get("numero_estadual")
                self.stdout.write(json.dumps({"estado": d.estado, "referencia": d.referencia,
                    "tentativas": d.tentativas, "rotulo": "HOMOLOGAÇÃO — ENSAIO",
                    "numero": numero if d.estado == "CONFIRMADA" else None}, ensure_ascii=False))
        except ErroMTR as erro:
            raise CommandError(str(erro.detail["codigo"])) from None
        except ErroSeguro:
            raise CommandError("Credencial SIGOR indisponível no runtime privado.") from None
        except (EOFError, KeyboardInterrupt):
            raise CommandError("Sessão cancelada. Consulte a intenção antes de qualquer nova ação.") from None
