from .models import Notificacao


def registrar_notificacao_pedido(pedido, tipo, *, simulada=False):
    if tipo not in Notificacao.Tipo.values:
        raise ValueError("Tipo de notificação inválido.")
    return Notificacao.objects.get_or_create(
        empresa_id=pedido.anuncio.produto.empresa_id,
        pedido=pedido,
        tipo=tipo,
        defaults={"simulada": simulada},
    )
