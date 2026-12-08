"""Autenticação HML pela interface, isolada dos gates de emissão e de perfis."""
import json
import logging
import os

from cryptography.fernet import Fernet
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django.views.decorators.debug import sensitive_post_parameters, sensitive_variables
from django.utils.decorators import method_decorator
from rest_framework import serializers
from rest_framework.response import Response

from empresas.models import Empresa
from mtr.models import ConexaoSIGOR
from mtr.serializers import ContratoMTR
from mtr.servicos_mvp import ErroMTR
from mtr.views import LimiteSessaoOperador, VisaoMTR
from .leitura import ClienteSIGORLeitura, TransporteHTTPSHomologacao
from .privacidade import CredenciaisSIGOR, ErroSeguro

logger = logging.getLogger(__name__)


def falha_conexao(erro):
    # Somente metadados enumerados pelo ErroSeguro; nunca corpo, documento ou causa.
    diagnostico = erro.resumo_publico()
    categoria = erro.categoria
    logger.warning("SIGOR conexao: categoria=%s status_http=%s codigo_api=%s",
                   categoria, erro.status_http, erro.codigo_api)
    mensagens = {
        "AUTENTICACAO_REJEITADA": "O SIGOR de homologação rejeitou o acesso. Use o CPF do usuário SIGOR, a senha desse usuário e uma unidade vinculada a ele nesse ambiente. O CNPJ do empreendimento e as credenciais de produção não substituem esse acesso.",
        "ACESSO_REJEITADO": "A API SIGOR de homologação recusou o acesso. Confira se o usuário tem acesso à unidade nesse ambiente.",
        "FALHA_DE_TRANSPORTE": "O servidor não conseguiu se comunicar com o SIGOR de homologação. Falha de rede ou tempo de resposta excedido; isso não comprova erro na senha.",
        "TLS_NAO_VALIDADO": "Não foi possível validar a conexão segura com o SIGOR de homologação. A autenticação foi interrompida; a validação do certificado permanece obrigatória.",
        "CONFIGURACAO_PRIVADA_INVALIDA": "Confira o documento de acesso, a senha e o código da unidade SIGOR. Não use caracteres de controle na senha.",
        "REDE_NAO_AUTORIZADA": "A autenticação SIGOR não está habilitada no servidor deste ambiente.",
    }
    mensagem = mensagens.get(categoria, "A API SIGOR de homologação devolveu uma resposta incompatível ou indisponível. Não foi possível verificar o acesso; o diagnóstico técnico foi registrado sem credenciais.")
    return ErroMTR("SIGOR_" + categoria, mensagem, 503 if categoria == "FALHA_DE_TRANSPORTE" else 502,
                   diagnostico=diagnostico, ambiente="HOMOLOGACAO")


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


def dto(c):
    return {"id": str(c.pk), "unidade": c.unidade, "verificada_em": c.verificada_em.isoformat(),
            "estado": "REVOGADA" if c.revogada_em else "VERIFICADA", "autoriza_emissao": False}


class EntradaConexao(ContratoMTR):
    cnpj = serializers.RegexField(r"^[0-9]{14}$", write_only=True, required=False)
    cpf = serializers.RegexField(r"^[0-9]{11}$", write_only=True, required=False)
    senha = serializers.CharField(max_length=1024, trim_whitespace=False, write_only=True)
    unidade = serializers.IntegerField(min_value=1, max_value=2147483647)

    def validate(self, attrs):
        if ("cpf" in attrs) == ("cnpj" in attrs):
            raise serializers.ValidationError("Informe um único documento de acesso.")
        attrs["cpf_cnpj"] = attrs.pop("cnpj") if "cnpj" in attrs else attrs.pop("cpf")
        return attrs


@sensitive_variables()
def autenticar_e_salvar(empresa, dados):
    if not configurada():
        raise ErroMTR("CONEXAO_INDISPONIVEL", "Conexão SIGOR indisponível neste ambiente. Contate o responsável pelo servidor.", 503)
    # Cifra ANTES da chamada; se a chave estiver inválida, não acessa a rede.
    carga = {"empresa": empresa.pk, "operador": None, "unidade": dados["unidade"],
             "cpfCnpj": dados["cpf_cnpj"], "senha": dados["senha"]}
    cifrada = cofre().encrypt(json.dumps(carga, ensure_ascii=False).encode()).decode("ascii")
    try:
        factory = getattr(settings, "MTR_SIGOR_CONEXAO_TRANSPORTE", None)
        if factory:
            transporte = factory()
            if getattr(transporte, "rede_real", True) is not False:
                raise ErroSeguro("REDE_NAO_AUTORIZADA")
        else:
            transporte = TransporteHTTPSHomologacao(autorizacao_explicita=opcao("MTR_SIGOR_CONEXAO_REDE_AUTORIZADA"))
        cliente = ClienteSIGORLeitura(CredenciaisSIGOR(dados["cpf_cnpj"], dados["senha"], str(dados["unidade"])), transporte)
        try:
            cliente.autenticar()
        finally:
            cliente.fechar()  # Token nunca é retornado nem persistido.
    except ErroSeguro as erro:
        raise falha_conexao(erro) from None
    except Exception:
        logger.error("SIGOR conexao: categoria=FALHA_INTERNA")
        raise ErroMTR("CONEXAO_NAO_CONFIRMADA", "Não foi possível confirmar o acesso ao SIGOR. Confira o documento de acesso, a senha, a unidade e a disponibilidade do ambiente.", 502) from None
    with transaction.atomic():
        if not Empresa.objects.select_for_update().filter(pk=empresa.pk, ativo=True).exists():
            raise ErroMTR("EMPRESA_INDISPONIVEL", "Entre novamente na empresa para conectar ao SIGOR.", 403)
        c, _ = ConexaoSIGOR.objects.update_or_create(empresa=empresa, operador=None, unidade=dados["unidade"],
            defaults={"segredo_cifrado": cifrada, "verificada_em": timezone.now(), "revogada_em": None})
        return dto(c)


@method_decorator(sensitive_post_parameters("cnpj", "cpf", "senha"), name="dispatch")
class ConexaoSIGORView(VisaoMTR):
    throttle_classes = [LimiteSessaoOperador]

    def get(self, request):
        dados = {"disponivel": configurada(), "ambiente": "HOMOLOGACAO", "conexoes": [], "autoriza_emissao": False}
        dados["conexoes"] = [dto(c) for c in ConexaoSIGOR.objects.filter(empresa=self.empresa, operador__isnull=True, revogada_em__isnull=True).order_by("unidade")]
        return Response(dados, headers={"Cache-Control": "no-store"})

    @sensitive_variables()
    def post(self, request):
        if not request.is_secure() and not settings.DEBUG:
            raise ErroMTR("HTTPS_NECESSARIO", "Use uma conexão HTTPS para informar o acesso ao SIGOR.", 400)
        entrada = EntradaConexao(data=request.data)
        if not entrada.is_valid():
            # DRF não ecoa valores; mensagem única evita incluir entrada sensível.
            raise ErroMTR("DADOS_CONEXAO_INVALIDOS", "Informe CNPJ com 14 dígitos (ou CPF com 11), senha e código de unidade válido.", 400)
        return Response(autenticar_e_salvar(self.empresa, entrada.validated_data), headers={"Cache-Control": "no-store"})


class RevogarConexaoSIGORView(VisaoMTR):
    def post(self, request, id):
        if request.data:
            raise ErroMTR("PARAMETRO_INVALIDO", "Esta ação não recebe dados adicionais.", 400)
        with transaction.atomic():
            c = ConexaoSIGOR.objects.select_for_update().filter(pk=id, empresa=self.empresa, operador__isnull=True).first()
            if not c:
                raise ErroMTR("NAO_ENCONTRADO", "Conexão não encontrada para esta empresa.", 404)
            c.segredo_cifrado = ""
            c.revogada_em = c.revogada_em or timezone.now()
            c.save(update_fields=["segredo_cifrado", "revogada_em"])
        return Response(dto(c), headers={"Cache-Control": "no-store"})
