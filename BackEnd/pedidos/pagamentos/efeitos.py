"""A confirmação financeira já foi commitada. Aqui só há efeitos locais atômicos."""
from datetime import datetime

from django.db import transaction
from django.utils import timezone

from anuncios.models import Reserva
from pedidos.models import EfeitoComercialPagamento
from pedidos.servicos import _bloquear_anuncio_e_produto
from produtos.servicos import registrar_movimentacao_estoque

from .contratos import ErroFIN02, MAX_TENTATIVAS, digest, fora_de_transacao
from .persistencia import bloquear_tentativa, registrar, snapshot_pedido, validar_reserva, validar_condicoes_comerciais


def aplicar_material(tentativa_id, *, agora=None):
    fora_de_transacao()
    agora = agora or timezone.now()
    with transaction.atomic():
        _, o, t = bloquear_tentativa(tentativa_id)
        if t.modo != "MOCK":
            raise ErroFIN02("FIN03_CUMPRIMENTO_NAO_HABILITADO")
        efeito = EfeitoComercialPagamento.objects.select_for_update().filter(obrigacao=o).first()
        if not efeito or not t.confirmacao_id:
            raise ErroFIN02("CONFIRMACAO_FINANCEIRA_AUSENTE")
        if efeito.estado == "aplicado":
            return efeito
        if efeito.tentativas >= MAX_TENTATIVAS:
            raise ErroFIN02("EFEITO_EXIGE_REVISAO_MANUAL")
        efeito.tentativas += 1
        efeito.save(update_fields=["tentativas"])
        registrar(t, "auditoria", {"codigo": "EFEITO_RESERVADO", "numero": efeito.tentativas})
    try:
        with transaction.atomic():
            pedido, o, t = bloquear_tentativa(tentativa_id)
            efeito = EfeitoComercialPagamento.objects.select_for_update().get(obrigacao=o)
            if efeito.estado == "aplicado":
                return efeito
            if (o.finalidade != "material" or t.financeiro_situacao != "confirmado" or t.conciliacao != "regular"
                    or efeito.tentativa_id != t.pk or efeito.confirmacao_id != t.confirmacao_id
                    or t.registros_financeiros.filter(tipo="posterior").exists()):
                raise ErroFIN02("CONCILIACAO_COMERCIAL_PENDENTE")
            anuncio, produto = _bloquear_anuncio_e_produto(pedido.anuncio_id)
            validar_reserva(pedido, produto, anuncio, agora)
            validar_condicoes_comerciais(pedido)
            if digest(snapshot_pedido(pedido, produto.empresa_id)) != o.snapshot_sha256:
                raise ErroFIN02("SNAPSHOT_COMERCIAL_ALTERADO")
            # Excluir o próprio compromisso do cálculo de saldo antes da baixa,
            # dentro da mesma transação que cria a movimentação e o recibo.
            pedido.material_cumprido = True
            pedido.reserva_financeira_protegida = False
            if pedido.modalidade_entrega != "quote":
                pedido.situacao = "paid"
                pedido.pago_em = datetime.fromisoformat(t.confirmacao.dados["confirmado_em"])
            pedido.save(update_fields=["material_cumprido", "reserva_financeira_protegida", "situacao", "pago_em", "atualizado_em"])
            movimento = registrar_movimentacao_estoque(produto, produto.empresa,
                {"type": "saida", "quantity": pedido.quantidade, "note": f"FIN02 material {o.pk}"})
            anuncio.nr_qtd -= pedido.quantidade
            if anuncio.nr_qtd <= 0:
                anuncio.situacao_anuncio = "vendido"
                anuncio.data_final = timezone.localdate(agora)
            anuncio.save(update_fields=["nr_qtd", "situacao_anuncio", "data_final"])
            Reserva.objects.filter(pedido=pedido).update(situacao="finalizada", data_finalizacao=agora)
            efeito.movimentacao = movimento
            efeito.estado = "aplicado"
            efeito.aplicado_em = agora
            efeito.codigo_erro = ""
            efeito.save(update_fields=["movimentacao", "estado", "aplicado_em", "codigo_erro"])
            registrar(t, "auditoria", {"codigo": "MATERIAL_CUMPRIDO", "efeito": str(efeito.pk)})
            return efeito
    except Exception as erro:
        codigo = erro.codigo if isinstance(erro, ErroFIN02) else "FALHA_NA_BAIXA_COMERCIAL"
        with transaction.atomic():
            _, o, t = bloquear_tentativa(tentativa_id)
            efeito = EfeitoComercialPagamento.objects.select_for_update().get(obrigacao=o)
            if efeito.estado != "aplicado":
                efeito.estado = "excecao" if isinstance(erro, ErroFIN02) else "falha"
                efeito.codigo_erro = codigo
                efeito.save(update_fields=["estado", "codigo_erro"])
                registrar(t, "auditoria", {"codigo": codigo, "numero": efeito.tentativas})
        raise ErroFIN02(codigo) from None
