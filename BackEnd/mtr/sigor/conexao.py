"""Autenticação HML pela interface, isolada dos gates de emissão e de perfis."""
import json
import os

from cryptography.fernet import Fernet
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django.views.decorators.debug import sensitive_post_parameters, sensitive_variables
from django.utils.decorators import method_decorator
from rest_framework import serializers
from rest_framework.response import Response

from mtr.models import ConexaoSIGOR, OperadorMTR
from mtr.serializers import ContratoMTR
from mtr.servicos_mvp import ErroMTR
from mtr.views import LimiteSessaoOperador, VisaoMTR
from .leitura import ClienteSIGORLeitura, TransporteHTTPSHomologacao
from .privacidade import CredenciaisSIGOR, ErroSeguro


def opcao(nome):
    return getattr(settings, nome, os.environ.get(nome, "").lower() in {"1", "true", "yes"}) is True


@sensitive_variables()
def cofre():
    try:
        chave = getattr(settings, "MTR_SIGOR_CONEXAO_CHAVE", os.environ.get("MTR_SIGOR_CONEXAO_CHAVE", ""))
        return Fernet(chave.encode("ascii"))
    except Exception:
        raise ErroMTR("COFRE_INDISPONIVEL", "A conexão SIGOR ainda não foi configurada no servidor. Contate o responsável pelo ambiente.", 503) from None


def configurada():
    if not opcao("MTR_SIGOR_CONEXAO_HML_HABILITADA"):
        return False
    if not getattr(settings, "MTR_SIGOR_CONEXAO_TRANSPORTE", None) and not opcao("MTR_SIGOR_CONEXAO_REDE_AUTORIZADA"):
        return False
    try:
        cofre()
        return True
    except ErroMTR:
        return False


def operador_individual(visao):
    op = visao.operador(None)
    if not op.usuario_id:
        raise ErroMTR("PESSOA_INDIVIDUAL_NECESSARIA", "Entre com sua conta pessoal para conectar ao SIGOR.", 403)
    return op


def dto(c):
    return {"id": str(c.pk), "unidade": c.unidade, "verificada_em": c.verificada_em.isoformat(),
            "estado": "REVOGADA" if c.revogada_em else "VERIFICADA", "autoriza_emissao": False}


class EntradaConexao(ContratoMTR):
    cpf = serializers.RegexField(r"^[0-9]{11}$", write_only=True)
    senha = serializers.CharField(max_length=1024, trim_whitespace=False, write_only=True)
    unidade = serializers.IntegerField(min_value=1, max_value=2147483647)


@sensitive_variables()
def autenticar_e_salvar(empresa, op, dados):
    if not configurada():
        raise ErroMTR("CONEXAO_INDISPONIVEL", "Conexão SIGOR indisponível neste ambiente. Contate o responsável pelo servidor.", 503)
    # Cifra ANTES da chamada; se a chave estiver inválida, não acessa a rede.
    carga = {"empresa": empresa.pk, "operador": op.pk, "unidade": dados["unidade"],
             "cpfCnpj": dados["cpf"], "senha": dados["senha"]}
    cifrada = cofre().encrypt(json.dumps(carga, ensure_ascii=False).encode()).decode("ascii")
    try:
        factory = getattr(settings, "MTR_SIGOR_CONEXAO_TRANSPORTE", None)
        if factory:
            transporte = factory()
            if getattr(transporte, "rede_real", True) is not False:
                raise ErroSeguro("REDE_NAO_AUTORIZADA")
        else:
            transporte = TransporteHTTPSHomologacao(autorizacao_explicita=opcao("MTR_SIGOR_CONEXAO_REDE_AUTORIZADA"))
        cliente = ClienteSIGORLeitura(CredenciaisSIGOR(dados["cpf"], dados["senha"], str(dados["unidade"])), transporte)
        try:
            cliente.autenticar()
        finally:
            cliente.fechar()  # Token nunca é retornado nem persistido.
    except Exception:
        raise ErroMTR("CONEXAO_NAO_CONFIRMADA", "Não foi possível confirmar o acesso ao SIGOR. Confira CPF, senha, unidade e a disponibilidade do ambiente.", 502) from None
    with transaction.atomic():
        atual = OperadorMTR.objects.select_for_update().filter(pk=op.pk, empresa=empresa, ativo=True, usuario__is_active=True).first()
        if not atual or atual.usuario_id != op.usuario_id:
            raise ErroMTR("OPERADOR_INDISPONIVEL", "Identifique o responsável novamente.", 403)
        c, _ = ConexaoSIGOR.objects.update_or_create(empresa=empresa, operador=atual, unidade=dados["unidade"],
            defaults={"segredo_cifrado": cifrada, "verificada_em": timezone.now(), "revogada_em": None})
        return dto(c)


@method_decorator(sensitive_post_parameters("cpf", "senha"), name="dispatch")
class ConexaoSIGORView(VisaoMTR):
    throttle_classes = [LimiteSessaoOperador]

    def get(self, request):
        dados = {"disponivel": configurada(), "ambiente": "HOMOLOGACAO", "conexoes": [], "autoriza_emissao": False}
        if request.headers.get("X-MTR-Actor-Token"):
            op = operador_individual(self)
            dados["conexoes"] = [dto(c) for c in ConexaoSIGOR.objects.filter(empresa=self.empresa, operador=op, revogada_em__isnull=True).order_by("unidade")]
        return Response(dados, headers={"Cache-Control": "no-store"})

    @sensitive_variables()
    def post(self, request):
        if not request.is_secure() and not settings.DEBUG:
            raise ErroMTR("HTTPS_NECESSARIO", "Use uma conexão HTTPS para informar o acesso ao SIGOR.", 400)
        op = operador_individual(self)
        entrada = EntradaConexao(data=request.data)
        if not entrada.is_valid():
            # DRF não ecoa valores; mensagem única evita incluir entrada sensível.
            raise ErroMTR("DADOS_CONEXAO_INVALIDOS", "Informe CPF com 11 dígitos, senha e código de unidade válido.", 400)
        return Response(autenticar_e_salvar(self.empresa, op, entrada.validated_data), headers={"Cache-Control": "no-store"})


class RevogarConexaoSIGORView(VisaoMTR):
    def post(self, request, id):
        op = operador_individual(self)
        if request.data:
            raise ErroMTR("PARAMETRO_INVALIDO", "Esta ação não recebe dados adicionais.", 400)
        with transaction.atomic():
            c = ConexaoSIGOR.objects.select_for_update().filter(pk=id, empresa=self.empresa, operador=op).first()
            if not c:
                raise ErroMTR("NAO_ENCONTRADO", "Conexão não encontrada para este responsável.", 404)
            c.segredo_cifrado = ""
            c.revogada_em = c.revogada_em or timezone.now()
            c.save(update_fields=["segredo_cifrado", "revogada_em"])
        return Response(dto(c), headers={"Cache-Control": "no-store"})
