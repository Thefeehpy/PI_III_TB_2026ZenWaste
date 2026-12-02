
"""Autorização local de um ensaio HML. Independente da concessão segregada."""
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import timedelta
from hmac import compare_digest
import os
import re

from django.conf import settings
from django.db import connection, transaction
from django.utils import timezone

from mtr.models import ConcessaoEmissaoSIGOR, EventoDespachoSIGOR, SolicitacaoEmissaoSIGOR
from mtr.servicos_mvp import operador_transacional
from mtr.sigor import habilitacao_api10 as h
from mtr.sigor.autoridade_api10 import assinar_habilitacao
from mtr.sigor.preparacao import exigir_ambiente_mtr05

AUTORIZADA = "API10_ENSAIO_LOCAL_AUTORIZADA"
_sessao = ContextVar("mtr_api10_ensaio_local", default=None)


@dataclass(frozen=True)
class AutorizacaoEnsaio:
    pk: object
    valida_ate: object


def exigir_perfil(intencao_id):
    nome = connection.settings_dict.get("NAME", "")
    if (not settings.DEBUG or connection.vendor != "postgresql"
            or not re.fullmatch(r"(?:mtr_hom_[a-z0-9_]+|test_zenwaste_fretes_mtr_[a-z0-9_]+)", nome)
            or os.getenv("MTR_SIGOR_ENSAIO_LOCAL_INTENCAO") != str(intencao_id)):
        raise h.negar("PERFIL_ENSAIO_HML_INDISPONIVEL")
    exigir_ambiente_mtr05()


@contextmanager
def sessao_local(intencao_id):
    exigir_perfil(intencao_id)
    token = _sessao.set(str(intencao_id))
    try:
        yield
    finally:
        _sessao.reset(token)


def registrada(despacho):
    return despacho.eventos.filter(acao=AUTORIZADA).exists()


def _base(despacho):
    from mtr.aprovacao_homologacao import aprovacao_vigente

    base, conta = h._base(despacho)
    if (h.restrita(despacho) or SolicitacaoEmissaoSIGOR.objects.filter(despacho=despacho).exists()
            or ConcessaoEmissaoSIGOR.objects.filter(solicitacao__despacho=despacho).exists()):
        raise h.negar("INTENCAO_PERTENCE_AO_FLUXO_SEGREGADO")
    if not aprovacao_vigente(despacho.rascunho, despacho.operador, "pode_preparar_intencao"):
        raise h.negar("OPERADOR_ENSAIO_SEM_APROVACAO_VIGENTE")
    return base, conta


def conferir(despacho, operador=None):
    exigir_perfil(despacho.pk)
    if (_sessao.get() != str(despacho.pk) or despacho.estado not in {"PREPARADA", "EM_DESPACHO"}
            or operador is not None and operador.pk != despacho.operador_id):
        raise h.negar("SESSAO_ENSAIO_HML_INVALIDA")
    base, conta = _base(despacho)
    eventos = list(despacho.eventos.filter(acao=AUTORIZADA)[:2])
    if len(eventos) != 1:
        raise h.negar("AUTORIZACAO_ENSAIO_AUSENTE")
    evento = eventos[0]
    corpo = evento.detalhes.get("decisao")
    assinatura = evento.detalhes.get("assinatura")
    if (not isinstance(corpo, dict) or not isinstance(assinatura, str)
            or not compare_digest(assinatura, assinar_habilitacao(AUTORIZADA, corpo))
            or corpo.get("escopo") != base or corpo.get("acoes") != ["DESPACHAR_ENSAIO"]
            or corpo.get("operador_id") != despacho.operador_id
            or corpo.get("usuario_id") != despacho.operador.usuario_id):
        raise h.negar("AUTORIZACAO_ENSAIO_DIVERGENTE")
    inicio, fim = h._datas(corpo)
    if not inicio <= timezone.now() < fim or fim - inicio > timedelta(minutes=15):
        raise h.negar("AUTORIZACAO_ENSAIO_EXPIRADA")
    return AutorizacaoEnsaio(evento.pk, fim), conta


@transaction.atomic
def registrar(empresa, id, operador, escopo, minutos):
    from mtr.sigor.despacho import conferir as conferir_snapshot, empresa_lock, obter

    exigir_perfil(id)
    if _sessao.get() != str(id) or type(minutos) is not int or not 1 <= minutos <= 15:
        raise h.negar()
    empresa_lock(empresa)
    atual = operador_transacional(operador, empresa, None)
    despacho = obter(empresa, id, True)
    if despacho.operador_id != atual.pk or despacho.estado != "PREPARADA" or despacho.tentativas:
        raise h.negar("INTENCAO_ENSAIO_INDISPONIVEL")
    conferir_snapshot(despacho, empresa)
    base, _ = _base(despacho)
    if base != escopo:
        raise h.negar("ESCOPO_ENSAIO_DIVERGENTE")
    if registrada(despacho):
        return conferir(despacho, atual)[0]
    agora = timezone.now()
    corpo = {"escopo": base, "acoes": ["DESPACHAR_ENSAIO"], "usuario_id": atual.usuario_id,
             "operador_id": atual.pk, "inicio": agora.isoformat(),
             "fim": (agora + timedelta(minutes=minutos)).isoformat(),
             "confirmacao": "AUTORIZACAO_PESSOAL_TERMINAL"}
    return EventoDespachoSIGOR.objects.create(
        despacho=despacho, acao=AUTORIZADA,
        detalhes={"decisao": corpo, "assinatura": assinar_habilitacao(AUTORIZADA, corpo)},
    )
