
"""Autoridade local exclusivamente para revisar e preparar um manifesto independente."""
from hashlib import sha256
from pathlib import Path
import re

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.utils import timezone

from empresas.models import Empresa
from mtr.models import AprovacaoOperadorHomologacao, OperadorMTR, RevisaoAmbientalSIGOR, RevogacaoOperadorHomologacao
from mtr.servicos_mvp import ErroMTR, hash_dados, rascunho_da_empresa
from mtr.sigor.preparacao import cnpj_completo, exigir_ambiente_mtr05, metadata
from mtr.sigor_contrato import identificador, inteiro

ACOES = {"pode_revisar", "pode_preparar_intencao"}
PERMISSAO = "aprovar_operador_homologacao"
PAPEIS = ("gerador", "transportador", "destinador")
LIMITE_EVIDENCIA = 10 * 1024 * 1024


def negar():
    return ErroMTR("APROVACAO_OPERADOR_NECESSARIA", "Confira a aprovação vigente deste rascunho e operador.", 403)


def conferir_autoridade(aprovador, operador):
    filtros = {"content_type__app_label": "mtr", "codename": PERMISSAO}
    if aprovador.pk == operador.usuario_id:
        raise ErroMTR("AUTOAPROVACAO_PROIBIDA", "O operador não pode aprovar ou revogar sua própria designação.", 403)
    if not aprovador.is_active or not (
        aprovador.user_permissions.filter(**filtros).exists()
        or aprovador.groups.filter(permissions__content_type__app_label="mtr",
                                   permissions__codename=PERMISSAO).exists()
    ):
        raise ErroMTR("APROVADOR_SEM_AUTORIDADE", "A permissão específica do piloto é obrigatória.", 403)


def conferir_arquivo(raiz, nome):
    try:
        relativo = Path(nome)
        if relativo.is_absolute() or relativo.anchor or ".." in relativo.parts:
            raise ValueError
        arquivo = (raiz / relativo).resolve(strict=True)
        if not arquivo.is_relative_to(raiz) or not arquivo.is_file():
            raise ValueError
        with arquivo.open("rb") as entrada:
            conteudo = entrada.read(LIMITE_EVIDENCIA + 1)
        if not 0 < len(conteudo) <= LIMITE_EVIDENCIA:
            raise ValueError
    except (OSError, RuntimeError, ValueError):
        raise ErroMTR("EVIDENCIA_PRIVADA_INVALIDA", "Informe um arquivo de evidência válido na pasta privada.", 422) from None
    return sha256(conteudo).hexdigest()


def cenario_sha256(rascunho):
    return hash_dados({
        "formato": "MTR_HOMOLOGACAO_INDEPENDENTE_V1",
        "empresa": rascunho.empresa_id,
        "ambiente": rascunho.ambiente,
        "dados": rascunho.dados,
        "contexto": rascunho.contexto,
    })


def escopo_atual(rascunho, operador):
    dados = metadata()
    if (not dados or not rascunho.empresa.ativo or rascunho.ambiente != "HOMOLOGACAO" or rascunho.frete_id
            or rascunho.empresa_id != operador.empresa_id or not operador.usuario_id
            or not operador.ativo or not operador.identificacao_valida):
        raise negar()
    empresa = rascunho.empresa
    if (not cnpj_completo(dados["cnpj_informado"]) or str(dados["empresa_email"]).casefold() != empresa.email.casefold()
            or dados["responsavel_usuario"] != operador.usuario.get_username()
            or dados["responsavel_nome"] != operador.nome_responsavel
            or not dados["representacao_confirmada"] or not dados["evidencia_representacao_sha256"]
            or not dados["ambiental_confirmada"] or not dados["evidencia_ambiental_sha256"]):
        raise negar()
    try:
        documento = identificador(empresa.cnpj)
        if documento != dados["cnpj_informado"] or any(
            identificador(rascunho.dados[papel + "_cnpj"]) != documento
            or inteiro(rascunho.dados[papel + "_unidade"]) != dados["unidade"]
            for papel in PAPEIS
        ):
            raise ValueError
    except (KeyError, ValueError):
        raise negar() from None
    if (rascunho.contexto.get("evidencia_participantes") != dados["evidencia_representacao_sha256"]
            or rascunho.contexto.get("evidencia_classificacao") != dados["evidencia_ambiental_sha256"]):
        raise negar()
    return {
        "unidade": dados["unidade"],
        "cenario_sha256": cenario_sha256(rascunho),
        "representacao_sha256": dados["evidencia_representacao_sha256"],
        "ambiental_sha256": dados["evidencia_ambiental_sha256"],
    }


def _versao_base(rascunho):
    # A revisão incrementa a versão sem mudar o cenário que o aprovador conferiu.
    return rascunho.versao if rascunho.estado == "RASCUNHO" else rascunho.versao - 1


def aprovacao_vigente(rascunho, operador, capacidade):
    if capacidade not in ACOES or rascunho.frete_id or rascunho.ambiente != "HOMOLOGACAO" or not operador.usuario_id:
        return None
    if rascunho.estado not in {"RASCUNHO", "APROVADO", "PREPARADA"}:
        return None
    agora = timezone.now()
    candidata = AprovacaoOperadorHomologacao.objects.filter(
        rascunho=rascunho, operador=operador, versao_rascunho=_versao_base(rascunho),
        valida_desde__lte=agora, valida_ate__gt=agora, revogacao__isnull=True,
        escopo=AprovacaoOperadorHomologacao.REVISAO_E_PREPARACAO,
    ).order_by("-criada_em").first()
    if candidata is None:
        return None
    if capacidade == 'pode_preparar_intencao' and not RevisaoAmbientalSIGOR.objects.filter(
        rascunho=rascunho, operador=operador,
    ).exists():
        return None
    exigir_ambiente_mtr05()
    escopo = escopo_atual(rascunho, operador)
    return candidata if all(getattr(candidata, campo) == valor for campo, valor in escopo.items()) else None


def _identidades(empresa, usuario, aprovador):
    op = OperadorMTR.objects.select_for_update(of=('self',)).filter(empresa=empresa, usuario__username=usuario).first()
    if not op:
        raise negar()
    pessoas = get_user_model().objects.select_for_update().filter(pk__in=[op.usuario_id, aprovador.pk]).order_by("pk").in_bulk()
    op.usuario = pessoas[op.usuario_id]
    autor = pessoas.get(aprovador.pk)
    if not autor or autor.get_session_auth_hash() != aprovador.get_session_auth_hash():
        raise negar()
    conferir_autoridade(autor, op)
    return op, autor


def _empresa_bloqueada(empresa_id):
    empresa = Empresa.objects.select_for_update().filter(pk=empresa_id).first()
    if not empresa:
        raise negar()
    return empresa


@transaction.atomic
def aprovar(*, empresa_id, rascunho_id, usuario, aprovador, chave, inicio, fim, escopo_conferido,
            versao_conferida, operador_conferido):
    from mtr.operacional import validar

    exigir_ambiente_mtr05()
    empresa = _empresa_bloqueada(empresa_id)
    operador, autor = _identidades(empresa, usuario, aprovador)
    if (operador.pk, operador.usuario_id) != operador_conferido:
        raise negar()
    rascunho = rascunho_da_empresa(empresa, rascunho_id, True)
    escopo = escopo_atual(rascunho, operador)
    if escopo != escopo_conferido:
        raise ErroMTR("ESCOPO_DIVERGENTE", "O cenário ou as evidências mudaram durante a conferência.", 422)
    dados = {
        "rascunho": rascunho, "operador": operador, "aprovador": autor,
        "valida_desde": inicio, "valida_ate": fim, "versao_rascunho": _versao_base(rascunho), **escopo,
    }
    anterior = AprovacaoOperadorHomologacao.objects.filter(chave=chave).first()
    if anterior:
        if any(getattr(anterior, campo) != valor for campo, valor in dados.items()):
            raise ErroMTR("CHAVE_REUTILIZADA", "A chave já representa outra decisão.")
        return anterior, False
    if rascunho.versao != versao_conferida:
        raise ErroMTR("ESTADO_DESATUALIZADO", "O rascunho mudou. Confira o escopo novamente.", 412)
    revisado_pelo_vinculo = rascunho.estado == "APROVADO" and RevisaoAmbientalSIGOR.objects.filter(
        rascunho=rascunho, operador=operador,
    ).exists()
    if (rascunho.estado != "RASCUNHO" and not revisado_pelo_vinculo
            or rascunho.contexto.get("dados_simulados") or not validar(rascunho)["valido_para_preparacao"]):
        raise ErroMTR("RASCUNHO_INAPTO", "Confira o rascunho independente e a autoria da revisão existente.", 422)
    if timezone.is_naive(inicio) or timezone.is_naive(fim) or not inicio <= timezone.now() < fim:
        raise ErroMTR("VIGENCIA_INVALIDA", "Informe início e fim com fuso e vigência atual.", 422)
    if AprovacaoOperadorHomologacao.objects.filter(
        rascunho=rascunho, operador=operador, versao_rascunho=_versao_base(rascunho),
        valida_desde__lt=fim, valida_ate__gt=inicio, revogacao__isnull=True,
    ).exists():
        raise ErroMTR("APROVACAO_EXISTENTE", "Revogue a aprovação sobreposta antes de registrar outra.")
    try:
        with transaction.atomic():
            return AprovacaoOperadorHomologacao.objects.create(chave=chave, **dados), True
    except IntegrityError:
        if AprovacaoOperadorHomologacao.objects.filter(chave=chave).exists():
            raise ErroMTR("CHAVE_REUTILIZADA", "A chave já representa outra decisão.") from None
        raise


@transaction.atomic
def revogar(*, empresa_id, usuario, aprovador, aprovacao_id):
    exigir_ambiente_mtr05()
    empresa = _empresa_bloqueada(empresa_id)
    operador, autor = _identidades(empresa, usuario, aprovador)
    aprovacao = AprovacaoOperadorHomologacao.objects.filter(
        pk=aprovacao_id, rascunho__empresa=empresa, operador=operador,
    ).first()
    if not aprovacao:
        raise negar()
    return RevogacaoOperadorHomologacao.objects.get_or_create(aprovacao=aprovacao, defaults={"aprovador": autor})
