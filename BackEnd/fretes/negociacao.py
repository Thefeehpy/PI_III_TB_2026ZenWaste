"""Ofertas alternadas entre compradora e transportadora, sob o lock do frete."""
from app.excecoes import ErroConflito
from fretes.models import CotacaoFrete, EventoNegociacaoFrete
from fretes.permissoes import ErroAcessoFrete, exigir_transportadora
from pedidos.fluxo_frete import exigir_cotacao_aberta


def registrar_evento(cotacao, autora, tipo="oferta"):
    EventoNegociacaoFrete.objects.create(cotacao=cotacao, autora=autora, tipo=tipo,
        versao=cotacao.versao_negociacao, valor=cotacao.valor,
        prazo_dias=cotacao.prazo_dias, observacao=cotacao.observacao)


def negociar(frete, autora, dados, *, aceitar=False):
    if not getattr(frete, "contratacao_pedido", None):
        raise ErroConflito("A negociação está disponível para fretes de pedidos do marketplace.")
    exigir_cotacao_aberta(frete)
    cotacao = CotacaoFrete.objects.select_for_update().filter(pk=dados["cotacao_id"], frete=frete).first()
    if not cotacao or autora.pk not in (frete.empresa_compradora_id, cotacao.transportadora_id):
        raise ErroAcessoFrete("Somente a compradora e a transportadora desta proposta podem negociar.")
    exigir_transportadora(cotacao.transportadora)
    if cotacao.versao_negociacao != dados["versao"]:
        raise ErroConflito("A negociação mudou. Atualize a proposta antes de responder.")
    ofertante = cotacao.ofertada_por_id or cotacao.transportadora_id
    if autora.pk == ofertante:
        raise ErroConflito("Sua oferta aguarda resposta da outra empresa.")
    if aceitar:
        if autora.pk != cotacao.transportadora_id or ofertante != frete.empresa_compradora_id:
            raise ErroAcessoFrete("Somente a transportadora pode aceitar a contraproposta da compradora.")
    else:
        cotacao.valor = dados["valor"]
        cotacao.prazo_dias = dados["prazo_dias"]
        cotacao.observacao = dados["observacao"]
    cotacao.ofertada_por = autora
    cotacao.versao_negociacao += 1
    cotacao.save(update_fields=["valor", "prazo_dias", "observacao", "ofertada_por", "versao_negociacao"])
    registrar_evento(cotacao, autora, "aceite" if aceitar else "oferta")
    return {"cotacao_id": str(cotacao.pk), "transportadora_id": cotacao.transportadora_id, "versao": cotacao.versao_negociacao}


def sugerir_valor(frete, autora, dados):
    from django.utils import timezone
    t = getattr(frete, "contratacao_pedido", None)
    if not t or autora.pk != frete.empresa_compradora_id:
        raise ErroAcessoFrete("Somente a compradora pode sugerir o valor deste frete.")
    if (t.situacao not in ("aguardando_carga", "cotando") or t.cotacoes_expiram_em <= timezone.now()
            or t.pedido.reserva_expira_em <= timezone.now() or t.pedido.situacao not in ("awaiting_payment", "failed")
            or t.pedido.cancelamento_solicitado or frete.cotacoes.exists()):
        raise ErroConflito("Após receber propostas, negocie diretamente na cotação de cada transportadora.")
    t.valor_sugerido_frete = dados["valor"]
    t.save(update_fields=["valor_sugerido_frete"])
    return {"valor_sugerido": str(t.valor_sugerido_frete)}
