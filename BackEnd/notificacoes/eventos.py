"""Notificações gravadas na mesma transação dos eventos operacionais."""
from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import Notificacao


def registrar_evento(instancia, empresas, titulo, descricao, destino):
    for empresa_id in set(empresas) - {None}:
        Notificacao.objects.get_or_create(
            empresa_id=empresa_id,
            origem_evento=f"{instancia._meta.label_lower}:{instancia.pk}",
            defaults={"tipo": "atualizacao", "titulo": titulo, "descricao": descricao, "destino": destino},
        )


@receiver(post_save, sender="pedidos.EventoAgendamentoColeta")
def coleta_alterada(sender, instance, created, raw=False, **kwargs):
    if not created or raw or instance.acao == "criar":
        return
    pedido = instance.pedido
    vendedora = pedido.anuncio.produto.empresa_id
    proposta = instance.acao == "propor"
    if proposta and instance.versao == 1:
        return
    registrar_evento(
        instance, [vendedora if proposta else pedido.empresa_compradora_id],
        "Nova proposta de coleta" if proposta else "Coleta atualizada",
        f"O agendamento do pedido {pedido.numero} foi atualizado.",
        "/dashboard/coletas" if proposta else f"/orders/{pedido.pk}",
    )


@receiver(post_save, sender="fretes.HistoricoFrete")
def frete_alterado(sender, instance, created, raw=False, **kwargs):
    if not created or raw:
        return
    frete = instance.frete
    empresas = {frete.empresa_vendedora_id, frete.empresa_compradora_id}
    empresas.discard(instance.autora_id)
    registrar_evento(
        instance, empresas, "Cotação recebida" if instance.acao == "enviar-cotacao" else "Frete atualizado",
        f"Há uma atualização no transporte de {frete.material}.",
        f"/dashboard/freight-audit?frete={frete.pk}",
    )
    if frete.transportadora_id and frete.transportadora_id != instance.autora_id:
        registrar_evento(
            instance, [frete.transportadora_id], "Frete atualizado",
            f"Há uma atualização no transporte de {frete.material}.", "/carrier/dashboard",
        )


@receiver(post_save, sender="mtr.EventoMTR")
def mtr_alterado(sender, instance, created, raw=False, **kwargs):
    if not created or raw:
        return
    registrar_evento(
        instance, [instance.rascunho.empresa_id], "MTR atualizado",
        "Há uma atualização no manifesto da empresa.",
        f"/dashboard/mtr?rascunho={instance.rascunho_id}",
    )


@receiver(post_save, sender='mtr.EventoRecebimentoMTR')
def recebimento_alterado(sender, instance, created, raw=False, **kwargs):
    if not created or raw or instance.acao not in {'CONSULTADO', 'RESULTADO_REGISTRADO', 'CONCILIACAO_RESULTADO'}:
        return
    registrar_evento(instance, [instance.recebimento.empresa_id], 'Recebimento MTR atualizado',
        'Confira a situação ambiental do recebimento da sua unidade.',
        f'/dashboard/mtr?recebimento={instance.recebimento_id}')
