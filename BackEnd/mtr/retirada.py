"""Preparacao ambiental de pedidos pagos com retirada pela compradora."""
from django.db import transaction
from django.db.models import Exists, OuterRef
from fretes.models import Frete
from pedidos.models import Pedido
from mtr.models import RascunhoMTR
from mtr import servicos_mvp as s


def pedidos_pendentes(empresa):
    remessa = Frete.objects.filter(pedido_id=OuterRef('pk'))
    return Pedido.objects.filter(anuncio__produto__empresa=empresa, modalidade_entrega='pickup',
        situacao='paid', situacao_coleta='approved', cancelamento_solicitado=False).annotate(
            tem_remessa=Exists(remessa)).filter(tem_remessa=False)


@transaction.atomic
def preparar(empresa, pedido_id):
    # Mesmo lock empresarial dos comandos MTR, seguido do pedido: uma remessa por compra.
    from mtr.sigor.despacho import empresa_lock
    empresa_lock(empresa)
    p = Pedido.objects.select_for_update().filter(pk=pedido_id, anuncio__produto__empresa=empresa).first()
    if not p:
        raise s.ErroMTR('NAO_ENCONTRADO', 'Pedido não encontrado.', 404)
    if (p.modalidade_entrega != 'pickup' or p.situacao != 'paid'
            or p.situacao_coleta != 'approved' or p.cancelamento_solicitado):
        raise s.ErroMTR('RETIRADA_PENDENTE', 'Confirme pagamento e aprovação da coleta própria antes do MTR.', 422)
    existentes = list(Frete.objects.filter(pedido=p).order_by('criado_em')[:2])
    if len(existentes) > 1 or existentes and existentes[0].modalidade != 'retirada_cliente':
        raise s.ErroMTR('REMESSA_DIVERGENTE', 'Confira as remessas já vinculadas a este pedido.', 409)
    if existentes:
        f = existentes[0]
    else:
        f = Frete.objects.create(pedido=p, empresa_vendedora=empresa, empresa_compradora=p.empresa_compradora,
            numero_pedido=p.numero, origem_cadastro='pedido', material=p.nome_material_negociado,
            unidade=p.unidade_material_negociado, quantidade=p.quantidade,
            origem=p.localizacao_material_negociado or 'A confirmar pela vendedora',
            destino='A confirmar com a compradora', modalidade='retirada_cliente',
            previsao_entrega=p.data_coleta, situacao='aguardando_conferencia')
    if f.situacao == 'cancelado':
        raise s.ErroMTR('REMESSA_CANCELADA', 'A remessa está cancelada.', 409)
    from mtr.pedido import criar_rascunho_pago
    r = criar_rascunho_pago(p, f)
    return s.rascunho_dto(r), 200 if existentes else 201


def item_pendente(p):
    return {'id': str(p.pk), 'pedido_id': str(p.pk), 'frete_id': None, 'rascunho_id': None,
        'versao': None, 'referencia': p.numero, 'material': p.nome_material_negociado,
        'quantidade': str(p.quantidade), 'unidade': p.unidade_material_negociado,
        'compradora': p.empresa_compradora.razao_social, 'transportadora': None,
        'retirada_propria': True, 'situacao': 'aguardando_emissao', 'processamento': 'PEDIDO_PAGO',
        'simulado': False, 'emissao_oficial': False, 'pode_excluir': False,
        'atualizado_em': p.atualizado_em.isoformat()}
