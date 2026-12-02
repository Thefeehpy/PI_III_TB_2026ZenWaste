
"""Habilitação privada por intenção. Cada decisão fica em evento imutável do despacho."""
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from hashlib import sha256
import re

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import connection, transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from mtr.models import ConcessaoEmissaoSIGOR, EventoDespachoSIGOR, SolicitacaoEmissaoSIGOR
from mtr.servicos_mvp import ErroMTR, hash_dados
from mtr.sigor.autoridade_api10 import assinar_habilitacao
from mtr.sigor.configuracao import conta_escopo_api10
from mtr.sigor.preparacao import exigir_ambiente_mtr05
from mtr.sigor.privacidade import ErroSeguro
from mtr.sigor.ambiental import obter_vinculo
from mtr.sigor.leitura import BASE_HOMOLOGACAO

GRUPO_CONCEDENTE = "MTR_API10_CONCEDENTES_HML"
HABILITADA = "API10_HML_HABILITADA"
LIBERADA = "API10_HML_ENVIO_LIBERADO"
REVOGADA = "API10_HML_REVOGADA"
EVENTOS_PRIVADOS = {HABILITADA, LIBERADA, REVOGADA}
ENSAIO = "ENSAIO_EM_HOMOLOGACAO"
_transmissao = ContextVar("mtr_api10_transmissao", default=None)


@dataclass
class Transmissao:
    despacho_id: object
    trabalhador_id: object
    iniciada: bool = False


def marcar_envio():
    atual = _transmissao.get()
    if atual is not None:
        if atual.iniciada:
            raise negar("TENTATIVA_API10_JA_CONSUMIDA")
        atual.iniciada = True


def negar(codigo="ESCOPO_API10_NEGADO"):
    return ErroMTR(codigo, "Confira a autoridade, a vigência e o escopo da intenção de homologação.", 403)


def restrita(despacho):
    return despacho.eventos.filter(acao=HABILITADA).exists()


def concedente_autorizado(usuario, operador):
    nome = " ".join(usuario.get_full_name().casefold().split()) if usuario else ""
    responsavel = " ".join(operador.nome_responsavel.casefold().split())
    if (not usuario or not usuario.is_active or usuario.pk == operador.usuario_id or not nome
            or nome == responsavel or not usuario.groups.filter(name=GRUPO_CONCEDENTE).exists()):
        raise negar("CONCEDENTE_API10_INVALIDO")
    return usuario


def _base(despacho):
    rascunho = despacho.rascunho
    empresa = rascunho.empresa
    op = despacho.operador
    snapshot = despacho.revisao.snapshot
    if (despacho.simulado or rascunho.frete_id or rascunho.excluido_em or rascunho.ambiente != "HOMOLOGACAO"
            or rascunho.contexto.get("dados_simulados") or not rascunho.contexto.get("licencas_ficticias_homologacao")
            or not empresa.ativo or not op.ativo or not op.usuario_id or not op.identificacao_valida
            or op.empresa_id != empresa.pk or snapshot["responsavel"]["usuario_id"] != op.usuario_id
            or snapshot["responsavel"]["operador_id"] != op.pk or snapshot["responsavel"]["nome"] != op.nome_responsavel
            or despacho.revisao.operador_id != op.pk or hash_dados(snapshot) != despacho.revisao.resumo
            or sha256(despacho.payload_wire.encode()).hexdigest() != despacho.resumo
            or snapshot["contexto_operacional"] != rascunho.contexto
            or snapshot["dados"] != rascunho.dados or snapshot["versao_rascunho"] != rascunho.versao):
        raise negar("INTENCAO_API10_DIVERGENTE")
    vinculos = {
        papel: obter_vinculo(empresa, item["id"], papel)
        for papel, item in snapshot["vinculos"].items()
    }
    if set(vinculos) != {"GERADOR", "TRANSPORTADOR", "DESTINADOR"}:
        raise negar("PARTICIPANTES_API10_DIVERGENTES")
    try:
        conta = conta_escopo_api10(empresa, vinculos["GERADOR"], op, rascunho.contexto)
    except ErroSeguro:
        raise negar("CONTA_API10_DIVERGENTE") from None
    if any(v.unidade != conta.unidade or v.cpf_cnpj != conta.gerador_cnpj for v in vinculos.values()):
        raise negar("PARTICIPANTES_API10_DIVERGENTES")
    executor = getattr(settings, "MTR_SIGOR_EXECUTOR_REFERENCIA", None)
    if not isinstance(executor, str) or not executor or len(executor) > 120:
        raise negar("EXECUTOR_API10_DIVERGENTE")
    return {
        "finalidade": "API10_EMISSAO_HOMOLOGACAO",
        "tipo_ensaio": ENSAIO,
        "origem_simulada": True, "aptidao_simulada": True, "licenca_real": False,
        "intencao_id": str(despacho.pk), "referencia": despacho.referencia,
        "snapshot_sha256": despacho.revisao.resumo, "payload_sha256": despacho.resumo,
        "empresa_id": empresa.pk, "cnpj": conta.gerador_cnpj, "unidade": conta.unidade,
        "conta_ref": conta.credencial_ref, "responsavel_usuario_id": op.usuario_id,
        "executor": executor, "max_tentativas": 1,
        "ambiente": BASE_HOMOLOGACAO, "metodo": "POST", "rota": "/salvarManifestoLote",
    }, conta


def _datas(decisao):
    try:
        inicio, fim = (parse_datetime(decisao[campo]) for campo in ("inicio", "fim"))
        if not inicio or not fim or timezone.is_naive(inicio) or timezone.is_naive(fim) or not inicio < fim:
            raise ValueError
        return inicio, fim
    except (KeyError, TypeError, ValueError):
        raise negar("VIGENCIA_API10_INVALIDA") from None


def _evento(despacho, acao):
    registros = list(despacho.eventos.filter(acao=acao)[:2])
    if len(registros) != 1:
        raise negar()
    evento = registros[0]
    from hmac import compare_digest
    decisao, assinatura = evento.detalhes.get("decisao"), evento.detalhes.get("assinatura")
    if not isinstance(decisao, dict) or not isinstance(assinatura, str) or not compare_digest(
        assinatura, assinar_habilitacao(acao, decisao)
    ):
        raise negar("ASSINATURA_API10_INVALIDA")
    return evento, decisao


def conferir(despacho, acao, *, operador=None, concedente=None):
    exigir_ambiente_mtr05()
    if despacho.eventos.filter(acao=REVOGADA).exists():
        raise negar("HABILITACAO_API10_REVOGADA")
    evento, decisao = _evento(despacho, HABILITADA)
    base, conta = _base(despacho)
    if (not isinstance(decisao.get("escopo"), dict) or decisao["escopo"] != base
            or decisao.get("acoes") != ["SOLICITAR", "CONCEDER"]
            or (operador is not None and operador.pk != despacho.operador_id)):
        raise negar()
    inicio, fim = _datas(decisao)
    agora = timezone.now()
    if not inicio <= agora < fim:
        raise negar("HABILITACAO_API10_EXPIRADA")
    autor = get_user_model().objects.filter(pk=decisao.get("concedente_id")).first()
    concedente_autorizado(autor, despacho.operador)
    if concedente is not None and concedente.pk != autor.pk:
        raise negar("CONCEDENTE_API10_INVALIDO")
    if acao == "DESPACHAR":
        _, envio = _evento(despacho, LIBERADA)
        inicio_envio, fim_envio = _datas(envio)
        if (envio.get("escopo") != base or envio.get("habilitacao_id") != str(evento.pk)
                or envio.get("concedente_id") != autor.pk or envio.get("acoes") != ["DESPACHAR"]
                or not inicio <= inicio_envio <= agora < fim_envio <= fim):
            raise negar("ENVIO_API10_NAO_AUTORIZADO")
        concessao = ConcessaoEmissaoSIGOR.objects.filter(solicitacao__despacho=despacho).first()
        if (not concessao or envio.get("concessao_id") != str(concessao.pk)
                or not concessao.valida_desde <= agora < concessao.valida_ate
                or fim_envio > concessao.valida_ate):
            raise negar("ENVIO_API10_NAO_AUTORIZADO")
    elif acao not in ("SOLICITAR", "CONCEDER"):
        raise negar()
    return evento, decisao, conta


def escopo_solicitacao(despacho, operador):
    evento, decisao, _ = conferir(despacho, "SOLICITAR", operador=operador)
    return _escopo_do_pedido(evento, decisao)


def _escopo_do_pedido(evento, decisao):
    return {
        **decisao["escopo"], "habilitacao_id": str(evento.pk), "concedente_id": decisao["concedente_id"],
        "inicio": None, "fim": None, "aprovador": None, "evidencia_aprovacao": None,
    }


def conferir_concessao(solicitacao, escopo, concedente):
    evento, decisao, _ = conferir(solicitacao.despacho, "CONCEDER", operador=solicitacao.operador,
                                  concedente=concedente)
    coletado = _escopo_do_pedido(evento, decisao)
    inicio, fim = _datas(escopo)
    inicio_autorizado, limite = _datas(decisao)
    if (coletado != solicitacao.escopo or str(evento.pk) != escopo.get("habilitacao_id")
            or not concedente or escopo.get("aprovador") != f"django:{concedente.pk}"
            or not inicio_autorizado <= inicio < fim <= limite or (fim - inicio).total_seconds() > 3600):
        raise negar("CONCESSAO_API10_DIVERGENTE")


def conta_para_despacho(concessao, operador):
    from mtr.sigor.autoridade_api10 import AutoridadeHMACAPI10
    from hmac import compare_digest

    pedido = concessao.solicitacao
    despacho = pedido.despacho
    evento, decisao, conta = conferir(despacho, "DESPACHAR", operador=operador)
    escopo = concessao.escopo
    esperado = _escopo_do_pedido(evento, decisao)
    if (pedido.operador_id != operador.pk or pedido.escopo != esperado
            or hash_dados(pedido.escopo) != pedido.resumo
            or any(escopo.get(k) != v for k, v in esperado.items()
                   if k not in {"inicio", "fim", "aprovador", "evidencia_aprovacao"})
            or escopo.get("aprovador") != f"django:{decisao['concedente_id']}"
            or _datas(escopo) != (concessao.valida_desde, concessao.valida_ate)):
        raise negar("CONCESSAO_API10_DIVERGENTE")
    assinatura = AutoridadeHMACAPI10().assinar(escopo)
    if not compare_digest(sha256(assinatura.encode()).hexdigest(), concessao.assinatura_sha256):
        raise negar("ASSINATURA_API10_INVALIDA")
    return conta


def _chave_lock(despacho_id):
    return int.from_bytes(sha256(b"mtr-api10-hml:" + despacho_id.bytes).digest()[:8], "big", signed=True)


@contextmanager
def _serializar_transporte(despacho_id):
    if connection.in_atomic_block or not connection.get_autocommit():
        raise negar("TRANSPORTE_API10_EM_TRANSACAO")
    chave = _chave_lock(despacho_id)
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_lock(%s)", [chave])
    try:
        yield
    finally:
        with connection.cursor() as cursor:
            cursor.execute("SELECT pg_advisory_unlock(%s)", [chave])


@contextmanager
def transmissao(despacho, trabalhador, *, validar=None):
    """Serializa a revogação com o transporte sem manter transação SQL aberta."""
    with _serializar_transporte(despacho.pk):
        token = _transmissao.set(Transmissao(despacho.pk, trabalhador))
        try:
            if validar is None:
                conferir(despacho, "DESPACHAR")
            else:
                validar(despacho)
            yield
        finally:
            _transmissao.reset(token)


def tem_transmissao(despacho):
    atual = _transmissao.get()
    return (atual is not None and despacho.estado == "EM_DESPACHO" and despacho.tentativas == 1
            and despacho.trabalhador is not None and despacho.limite_trabalhador > timezone.now()
            and (atual.despacho_id, atual.trabalhador_id) == (despacho.pk, despacho.trabalhador))


def registrar(despacho_id, empresa_id, autor, acao, evidencia, inicio=None, fim=None, *, escopo_conferido):
    argumentos = (despacho_id, empresa_id, autor, acao, evidencia, inicio, fim, escopo_conferido)
    exigir_ambiente_mtr05()
    if acao == REVOGADA:
        with _serializar_transporte(despacho_id):
            return _registrar(*argumentos)
    return _registrar(*argumentos)


@transaction.atomic
def _registrar(despacho_id, empresa_id, autor, acao, evidencia, inicio, fim, escopo_conferido):
    from mtr.sigor.despacho import conferir as conferir_snapshot, empresa_lock, obter
    from empresas.models import Empresa

    if acao not in EVENTOS_PRIVADOS or not isinstance(evidencia, str) or not re.fullmatch("[0-9a-f]{64}", evidencia):
        raise negar()
    empresa = Empresa.objects.filter(pk=empresa_id).first()
    if not empresa:
        raise negar()
    empresa_lock(empresa)
    despacho = obter(empresa, despacho_id, True)
    ator = get_user_model().objects.select_for_update().filter(pk=autor.pk).first()
    concedente_autorizado(ator, despacho.operador)
    if ator.get_session_auth_hash() != autor.get_session_auth_hash():
        raise negar("CONCEDENTE_API10_INVALIDO")
    if acao == REVOGADA:
        anterior, decisao = _evento(despacho, HABILITADA)
        corpo = {"habilitacao_id": str(anterior.pk), "concedente_id": ator.pk, "escopo": decisao["escopo"],
                 "evidencia_sha256": evidencia, "acoes": ["REVOGAR"]}
    else:
        if despacho.estado != "PREPARADA" or despacho.tentativas:
            raise negar("INTENCAO_API10_DIVERGENTE")
        conferir_snapshot(despacho, empresa)
        base, _ = _base(despacho)
        if hash_dados(base) != escopo_conferido:
            raise negar("ESCOPO_API10_DIVERGENTE")
        corpo = {"escopo": base, "concedente_id": ator.pk, "evidencia_sha256": evidencia,
                 "inicio": inicio, "fim": fim, "acoes": ["SOLICITAR", "CONCEDER"]}
        de, ate = _datas(corpo)
        agora = timezone.now()
        if not de <= agora < ate:
            raise negar("VIGENCIA_API10_INVALIDA")
        from mtr.sigor.ensaio_api10 import registrada as ensaio_registrado
        if ensaio_registrado(despacho):
            raise negar("INTENCAO_PERTENCE_AO_ENSAIO_LOCAL")
        if acao == HABILITADA and not restrita(despacho) and SolicitacaoEmissaoSIGOR.objects.filter(despacho=despacho).exists():
            raise negar("SOLICITACAO_API10_EXISTENTE")
        if acao == LIBERADA:
            anterior, decisao, _ = conferir(despacho, "CONCEDER", concedente=ator)
            concessao = ConcessaoEmissaoSIGOR.objects.filter(solicitacao__despacho=despacho).first()
            if (not concessao or not concessao.valida_desde <= de <= agora < ate <= concessao.valida_ate
                    or ate > _datas(decisao)[1] or concessao.escopo.get("aprovador") != f"django:{ator.pk}"
                    or evidencia == decisao.get("evidencia_sha256") or evidencia == concessao.escopo.get("evidencia_aprovacao")):
                raise negar("ENVIO_API10_NAO_AUTORIZADO")
            conferir_concessao(concessao.solicitacao, concessao.escopo, ator)
            corpo.update(acoes=["DESPACHAR"], habilitacao_id=str(anterior.pk), concessao_id=str(concessao.pk))
    if despacho.eventos.filter(acao=acao).exists():
        anterior, decisao = _evento(despacho, acao)
        if corpo == decisao:
            return anterior
        raise negar("DECISAO_API10_IMUTAVEL")
    return EventoDespachoSIGOR.objects.create(
        despacho=despacho, acao=acao, detalhes={"decisao": corpo, "assinatura": assinar_habilitacao(acao, corpo)}
    )
