"""Agendamento de retirada própria: só a vendedora pode aprovar a data."""
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import NotFound
from app.excecoes import ErroConflito, ErroRegraNegocio
from pedidos.models import Pedido, EventoAgendamentoColeta, TentativaPagamento

FUSO_COLETA = ZoneInfo("America/Sao_Paulo")


def hoje_coleta():
    return timezone.localdate(timezone=FUSO_COLETA)


def fim_do_dia(data):
    return timezone.make_aware(datetime.combine(data + timedelta(days=1), time.min), timezone=FUSO_COLETA)


def prazo_proposta(data, criado_em=None):
    return min((criado_em or timezone.now()) + timedelta(hours=24), fim_do_dia(data))


def validar_pagamento_coleta(pedido):
    # As colunas nulas identificam os pedidos anteriores a este fluxo.
    if pedido.data_coleta is not None and pedido.situacao != Pedido.Situacao.PAGO:
        if pedido.situacao_coleta != "approved":
            raise ErroConflito("A vendedora precisa aprovar a data da coleta antes do pagamento.")
        if pedido.data_coleta < hoje_coleta():
            raise ErroConflito("O dia aprovado para coleta já passou. Inicie um novo pedido.")


def dto_coleta(pedido):
    if pedido.data_coleta is None:
        return None
    return {"date": pedido.data_coleta.isoformat(), "status": pedido.situacao_coleta,
            "version": pedido.versao_coleta, "rejectionReason": pedido.motivo_recusa_coleta,
            "respondedAt": pedido.coleta_respondida_em.isoformat() if pedido.coleta_respondida_em else None}


@transaction.atomic
def alterar_coleta(empresa, pedido_id, dados, chave, *, decisao=False):
    from pedidos.servicos import _exigir_chave_idempotencia, _calcular_resumo_dados, _sincronizar_reserva_pedido
    chave = _exigir_chave_idempotencia(chave)
    filtro = {"anuncio__produto__empresa": empresa} if decisao else {"empresa_compradora": empresa}
    pedido = Pedido.objects.select_for_update(of=("self",)).filter(pk=pedido_id, **filtro).first()
    if not pedido or not pedido.data_coleta:
        raise NotFound("Solicitação de coleta não encontrada.")
    acao = ("aprovar" if dados["approve"] else "recusar") if decisao else "propor"
    resumo = _calcular_resumo_dados({"acao": acao, **dados})
    evento = pedido.eventos_coleta.filter(empresa=empresa, chave=chave).first()
    if evento:
        if evento.resumo_dados != resumo:
            raise ErroConflito("A chave já foi utilizada com outra proposta ou decisão.")
        return pedido
    if pedido.versao_coleta != dados["version"]:
        raise ErroConflito("O agendamento mudou. Atualize a página antes de responder.")
    if (pedido.situacao != Pedido.Situacao.AGUARDANDO_PAGAMENTO or pedido.cancelamento_solicitado
            or pedido.reserva_expira_em <= timezone.now()
            or pedido.pagamentos.filter(situacao__in=[TentativaPagamento.Situacao.PROCESSANDO, TentativaPagamento.Situacao.PENDENTE, TentativaPagamento.Situacao.PAGO]).exists()):
        raise ErroConflito("Este pedido não permite alterar o agendamento. Confira o pagamento e a validade da reserva.")
    if decisao:
        if pedido.situacao_coleta != "pending":
            raise ErroConflito("Esta proposta já foi respondida. Aguarde uma nova data da compradora.")
        if pedido.data_coleta < hoje_coleta():
            raise ErroConflito("A data proposta já passou.")
        pedido.situacao_coleta = "approved" if dados["approve"] else "rejected"
        pedido.motivo_recusa_coleta = "" if dados["approve"] else dados["reason"].strip()
        pedido.coleta_respondida_em = timezone.now()
        if dados["approve"]:
            pedido.reserva_expira_em = min(timezone.now() + timedelta(minutes=getattr(settings, "MINUTOS_RESERVA_PEDIDO", 15)), fim_do_dia(pedido.data_coleta))
    else:
        if dados["date"] < hoje_coleta():
            raise ErroRegraNegocio("Escolha hoje ou uma data futura.")
        limite = prazo_proposta(dados["date"], pedido.criado_em)
        if limite <= timezone.now():
            raise ErroConflito("O prazo de agendamento terminou. Inicie um novo pedido.")
        pedido.data_coleta = dados["date"]
        pedido.situacao_coleta = "pending"
        pedido.motivo_recusa_coleta = ""
        pedido.coleta_respondida_em = None
        pedido.reserva_expira_em = limite
    pedido.versao_coleta += 1
    pedido.save(update_fields=["data_coleta", "situacao_coleta", "motivo_recusa_coleta", "coleta_respondida_em", "versao_coleta", "reserva_expira_em", "atualizado_em"])
    _sincronizar_reserva_pedido(pedido)
    EventoAgendamentoColeta.objects.create(pedido=pedido, empresa=empresa, chave=chave, resumo_dados=resumo,
                                          acao=acao, data_coleta=pedido.data_coleta, versao=pedido.versao_coleta)
    return pedido
