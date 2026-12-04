"""Compra com frete em homologação; sem repasse financeiro ou emissão presumida."""
from datetime import timedelta
from decimal import Decimal
import hashlib
import json

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from rest_framework import serializers

from app.excecoes import ErroConflito, ErroRegraNegocio
from fretes.models import Frete, HistoricoFrete, CotacaoFrete
from fretes.permissoes import ErroFreteNaoEncontrado
from pedidos.models import Pedido, TransportePedido


def exigir_homologacao():
    if not settings.DEBUG or getattr(settings, "INTEGRACAO_PAGAMENTO", "disabled") != "sandbox":
        raise ErroConflito("A compra com cotação de frete está disponível somente em homologação com pagamento sandbox.")


def criar_transporte(pedido, destino, valor_sugerido=None, transportadoras_ids=()):
    frete = Frete.objects.create(
        pedido=pedido, empresa_vendedora=pedido.anuncio.produto.empresa,
        empresa_compradora=pedido.empresa_compradora, numero_pedido=pedido.numero,
        origem_cadastro="pedido", material=pedido.nome_material_negociado,
        unidade=pedido.unidade_material_negociado, quantidade=pedido.quantidade,
        origem=pedido.localizacao_material_negociado or "A confirmar pela vendedora",
        destino=destino, modalidade="cotar",
    )
    TransportePedido.objects.create(pedido=pedido, frete=frete, valor_material=pedido.valor_total, valor_sugerido_frete=valor_sugerido, cotacao_publica=True,
        cotacoes_expiram_em=pedido.reserva_expira_em)
    if transportadoras_ids:
        from fretes.servicos import _convidar_transportadoras
        _convidar_transportadoras(frete, pedido.empresa_compradora, {"transportadoras_ids": transportadoras_ids})


def exigir_cotacao_aberta(frete):
    t = getattr(frete, "contratacao_pedido", None)
    if t and (t.situacao != "cotando" or t.cotacoes_expiram_em <= timezone.now()
              or t.pedido.reserva_expira_em <= timezone.now() or t.pedido.cancelamento_solicitado
              or t.pedido.situacao not in ("awaiting_payment", "failed")):
        raise ErroConflito("A cotação está encerrada, expirada ou já foi selecionada para pagamento.")


class EntradaCarga(serializers.Serializer):
    origem = serializers.CharField(max_length=255)
    peso_toneladas = serializers.DecimalField(max_digits=12, decimal_places=3, min_value=Decimal("0.001"))
    cubagem_m3 = serializers.DecimalField(max_digits=12, decimal_places=3, min_value=Decimal("0.001"))
    quantidade_volumes = serializers.IntegerField(min_value=1)
    condicoes_carga = serializers.CharField(max_length=1000)


class EntradaEscolha(serializers.Serializer):
    cotacao_id = serializers.UUIDField()
    confirmar_total = serializers.BooleanField()
    total_centavos = serializers.IntegerField(min_value=1)
    versao_cotacao = serializers.IntegerField(min_value=0, required=False)


class EntradaConfirmacaoCarga(serializers.Serializer):
    origem = serializers.CharField(max_length=255, required=False)
    peso_toneladas = serializers.DecimalField(max_digits=12, decimal_places=3, min_value=Decimal("0.001"), required=False)
    cubagem_m3 = serializers.DecimalField(max_digits=12, decimal_places=3, min_value=Decimal("0.001"), required=False)
    quantidade_volumes = serializers.IntegerField(min_value=1, required=False)
    condicoes_carga = serializers.CharField(max_length=1000, allow_blank=True, required=False)


class EntradaRecusaCarga(serializers.Serializer):
    motivo = serializers.CharField(max_length=500)


def confirmar_carga(frete, autora, dados):
    if not getattr(frete, "contratacao_pedido", None):
        raise ErroConflito("A confirmação de carga pertence a um pedido do marketplace.")
    origem = dados.get("origem", frete.origem).strip()
    if not origem or origem == "A confirmar pela vendedora":
        raise ErroRegraNegocio({"origem": "Informe o endereço de coleta que falta no anúncio."})
    peso = dados.get("peso_toneladas", frete.peso_toneladas)
    unidade = frete.unidade.strip().lower()
    if peso is None and unidade in ("kg", "t"):
        calculado = frete.quantidade / (1000 if unidade == "kg" else 1)
        # Mantém a massa original na quantidade/unidade quando não cabe no campo de toneladas.
        if calculado == calculado.quantize(Decimal("0.001")) and calculado > 0:
            peso = calculado
    if (peso is None or peso <= 0) and unidade not in ("kg", "t"):
        raise ErroRegraNegocio({"peso_toneladas": "Informe o peso da carga; a unidade do anúncio não permite calculá-lo."})
    return preparar_carga(frete, autora, {
        "origem": origem, "peso_toneladas": peso,
        "cubagem_m3": dados.get("cubagem_m3", frete.cubagem_m3),
        "quantidade_volumes": dados.get("quantidade_volumes", frete.quantidade_volumes),
        "condicoes_carga": dados.get("condicoes_carga", frete.contratacao_pedido.condicoes_carga),
    })


def recusar_carga(frete, autora, dados):
    t = getattr(frete, "contratacao_pedido", None)
    if (not t or t.situacao != "aguardando_carga" or t.pedido.situacao != "awaiting_payment"
            or t.pedido.reserva_expira_em <= timezone.now() or t.pedido.cancelamento_solicitado
            or t.pedido.pagamentos.exists()):
        raise ErroConflito("Somente uma carga ainda aguardando confirmação pode ser recusada.")
    t.motivo_recusa_carga = dados["motivo"]
    t.save(update_fields=["motivo_recusa_carga"])
    pedido = t.pedido
    pedido.situacao = "canceled"
    pedido.save(update_fields=["situacao", "atualizado_em"])
    from pedidos.servicos import _sincronizar_reserva_pedido
    _sincronizar_reserva_pedido(pedido)
    encerrar_transporte(pedido)
    frete.refresh_from_db()
    frete.justificativa_cancelamento = "Carga recusada: " + dados["motivo"]
    frete.save(update_fields=["justificativa_cancelamento"])
    return {"carga_recusada": True, "motivo": dados["motivo"]}


def preparar_carga(frete, autora, dados):
    t = getattr(frete, "contratacao_pedido", None)
    if not t or t.situacao != "aguardando_carga" or t.cotacoes_expiram_em <= timezone.now():
        raise ErroConflito("Esta solicitação não está aguardando os dados da carga.")
    if t.pedido.situacao != "awaiting_payment" or t.pedido.cancelamento_solicitado or t.pedido.reserva_expira_em <= timezone.now():
        raise ErroConflito("O pedido não está disponível para cotação.")
    for campo in ("origem", "peso_toneladas", "cubagem_m3", "quantidade_volumes"):
        setattr(frete, campo, dados[campo])
    frete.situacao = "em_cotacao"
    frete.save()
    t.condicoes_carga = dados["condicoes_carga"]
    t.situacao = "cotando"
    t.cotacao_publica = True
    t.save()
    return {"carga_confirmada": True}


@transaction.atomic
def selecionar_cotacao(empresa, pedido_id, entrada, chave):
    exigir_homologacao()
    from pedidos.servicos import _exigir_chave_idempotencia
    chave = _exigir_chave_idempotencia(chave)
    s = EntradaEscolha(data=entrada)
    s.is_valid(raise_exception=True)
    dados = s.validated_data
    if not dados["confirmar_total"]:
        raise ErroRegraNegocio("Revise e confirme o total com frete antes de continuar.")
    pedido = Pedido.objects.select_for_update().filter(pk=pedido_id, empresa_compradora=empresa).first()
    if not pedido:
        raise ErroFreteNaoEncontrado("Pedido não encontrado.")
    t = TransportePedido.objects.select_related("frete").filter(pedido=pedido).first()
    if not t:
        raise ErroConflito("Este pedido não solicita cotação de frete.")
    frete = Frete.objects.select_for_update().get(pk=t.frete_id)
    resumo = hashlib.sha256(json.dumps({"pedido":str(pedido.pk), "cotacao":str(dados["cotacao_id"]), "total_centavos":dados["total_centavos"], "versao":dados.get("versao_cotacao")}).encode()).hexdigest()
    anterior = HistoricoFrete.objects.filter(autora=empresa, acao="selecionar-cotacao", chave_idempotencia=chave).first()
    if anterior:
        if anterior.resumo_dados != resumo:
            raise ErroConflito("A chave já foi usada para outra seleção.")
        return pedido
    exigir_cotacao_aberta(frete)
    cotacao = CotacaoFrete.objects.select_related("transportadora").filter(pk=dados["cotacao_id"], frete=frete).first()
    if not cotacao or not cotacao.transportadora.ativo or cotacao.valor <= 0:
        raise ErroRegraNegocio("Escolha uma cotação válida deste pedido.")
    if cotacao.ofertada_por_id and cotacao.ofertada_por_id != cotacao.transportadora_id:
        raise ErroConflito("A transportadora precisa aceitar sua contraproposta antes da confirmação.")
    if cotacao.versao_negociacao and dados.get("versao_cotacao") != cotacao.versao_negociacao:
        raise ErroConflito("A proposta mudou. Atualize e revise o valor, prazo e condições antes de confirmar.")
    if dados["total_centavos"] != int((t.valor_material + cotacao.valor) * 100):
        raise ErroConflito("O total mudou. Atualize as propostas e revise o valor antes de confirmar.")
    if t.valor_material + cotacao.valor > Decimal("999999999999.99"):
        raise ErroRegraNegocio("O total com frete ultrapassa o limite do pedido.")
    t.cotacao, t.valor_frete, t.situacao = cotacao, cotacao.valor, "aguardando_pagamento"
    t.save()
    pedido.valor_total = t.valor_material + t.valor_frete
    pedido.reserva_expira_em = min(t.cotacoes_expiram_em, timezone.now() + timedelta(minutes=getattr(settings, "MINUTOS_RESERVA_PEDIDO", 30)))
    pedido.save(update_fields=["valor_total", "reserva_expira_em", "atualizado_em"])
    from pedidos.servicos import _sincronizar_reserva_pedido
    _sincronizar_reserva_pedido(pedido)
    HistoricoFrete.objects.create(frete=frete, autora=empresa, acao="selecionar-cotacao", chave_idempotencia=chave,
        resumo_dados=resumo, situacao_anterior=frete.situacao, situacao_nova=frete.situacao,
        detalhes={"cotacao_id":str(cotacao.pk), "transportadora_id":cotacao.transportadora_id, "contratada":False})
    return pedido


def validar_pagamento(pedido):
    exigir_homologacao()
    validar_cotacao_para_pagamento(pedido)


def validar_cotacao_para_pagamento(pedido):
    """Pré-condições da cotação, após a seleção do ambiente de pagamento."""
    t = pedido.transporte
    if pedido.situacao == "paid":
        return  # O replay de um pagamento confirmado continua idempotente.
    if (t.situacao != "aguardando_pagamento" or not t.cotacao_id
            or t.cotacoes_expiram_em <= timezone.now() or pedido.reserva_expira_em <= timezone.now()
            or t.cotacao.frete_id != t.frete_id or not t.cotacao.transportadora.ativo
            or t.cotacao.valor != t.valor_frete or pedido.valor_total != t.valor_material + t.valor_frete):
        raise ErroConflito("Selecione uma proposta válida e revise o pedido antes do pagamento. Reservas expiradas exigem um novo pedido.")


def sincronizar_pagamento(pedido):
    t = pedido.transporte
    frete = Frete.objects.select_for_update().get(pk=t.frete_id)
    if pedido.situacao == "paid" and t.situacao != "contratado":
        cotacao = t.cotacao
        cotacao.aprovada = True
        cotacao.save(update_fields=["aprovada"])
        frete.transportadora = cotacao.transportadora
        frete.valor_referencia = t.valor_frete
        frete.situacao = "aguardando_conferencia"
        frete.save()
        t.situacao = "contratado"
        t.save(update_fields=["situacao"])
        HistoricoFrete.objects.create(frete=frete, autora=pedido.empresa_compradora, acao="pagamento-confirmado",
            chave_idempotencia=f"pagamento-{pedido.pk}", resumo_dados=hashlib.sha256(str(pedido.pk).encode()).hexdigest(),
            situacao_anterior="em_cotacao", situacao_nova=frete.situacao,
            detalhes={"cotacao_id":str(cotacao.pk), "transportadora_id":cotacao.transportadora_id, "homologacao":True, "repasse_realizado":False})
        from mtr.pedido import criar_rascunho_pago
        criar_rascunho_pago(pedido, frete)
    elif pedido.situacao in ("canceled", "expired") and t.situacao != "contratado":
        encerrar_transporte(pedido)


def encerrar_transporte(pedido):
    if pedido.modalidade_entrega != "quote":
        return
    t = pedido.transporte
    if t.situacao in ("contratado", "cancelado"):
        return
    t.situacao = "cancelado"
    t.save(update_fields=["situacao"])
    frete = Frete.objects.select_for_update().get(pk=t.frete_id)
    frete.situacao = "cancelado"
    frete.cancelado_em = timezone.now()
    frete.justificativa_cancelamento = "Pedido cancelado ou reserva expirada."
    frete.save()


def transporte_dto(pedido):
    t = pedido.transporte
    f = t.frete
    encerrado = pedido.situacao in ("canceled", "expired") or (pedido.situacao != "paid" and pedido.reserva_expira_em <= timezone.now())
    from mtr.pedido import status_mtr
    return {
        "freightId":str(f.pk), "status":"cancelado" if encerrado else t.situacao,
        "materialCents":int(t.valor_material * 100), "freightCents":int(t.valor_frete * 100),
        "origin":f.origem, "destination":f.destino, "loadConditions":t.condicoes_carga,
        "expiresAt":t.cotacoes_expiram_em.isoformat(), "selectedQuoteId":str(t.cotacao_id) if t.cotacao_id else None,
        "payoutStatus":"em_aberto_homologacao", "mtr":status_mtr(f),
        "suggestedFreightCents":int(t.valor_sugerido_frete * 100) if t.valor_sugerido_frete is not None else None,
        "publicQuote":t.cotacao_publica, "loadRejectionReason":t.motivo_recusa_carga,
        "pickupAt":f.retirado_em.isoformat() if f.retirado_em else None,
        "carrierDeliveredAt":t.entrega_informada_em.isoformat() if t.entrega_informada_em else None,
        "received":f.recebimento_confirmado,
        "quotes":[{"id":str(c.pk), "carrier":c.transportadora.razao_social,
            "amountCents":int(c.valor * 100), "days":c.prazo_dias, "conditions":c.observacao,
            "version":c.versao_negociacao, "awaitingCarrier":bool(c.ofertada_por_id and c.ofertada_por_id != c.transportadora_id)}
            for c in f.cotacoes.select_related("transportadora").order_by("valor", "criada_em")],
    }
