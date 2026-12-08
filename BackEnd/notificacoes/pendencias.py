from django.db.models import Exists, OuterRef, Q
from django.utils import timezone

from fretes.consultas import condicao_aprovacao_carga
from fretes.models import Frete
from pedidos.coleta import hoje_coleta
from pedidos.models import Pedido, TentativaPagamento


def contar_pendencias(empresa, token_operador=""):
    pagamentos = TentativaPagamento.objects.filter(
        pedido_id=OuterRef("pk"), situacao__in=["processing", "pending", "paid"],
    )
    coletas = Pedido.objects.filter(
        anuncio__produto__empresa=empresa, modalidade_entrega="pickup", situacao="awaiting_payment",
        situacao_coleta="pending", data_coleta__gte=hoje_coleta(),
        reserva_expira_em__gt=timezone.now(), cancelamento_solicitado=False,
    ).annotate(pagamento_bloqueia=Exists(pagamentos)).filter(pagamento_bloqueia=False)
    fretes = Frete.objects.filter(
        condicao_aprovacao_carga(empresa)
        | Q(empresa_vendedora=empresa, situacao=Frete.Situacao.COM_DIVERGENCIA,
            divergencias__pk__isnull=False, divergencias__resolvida_em__isnull=True),
    ).distinct()
    resultado = {"coletas": coletas.count(), "fretes": fretes.count()}
    from mtr.destinadora import vinculos_permitidos
    from mtr.models import RecebimentoDestinadora
    unidades = vinculos_permitidos(empresa, 'DESTINADOR').filter(
        operador__verificado_homologacao=True).values('unidade')
    resultado['mtr'] = RecebimentoDestinadora.objects.filter(empresa=empresa,
        unidade__in=unidades, original__situacao__iexact='Ativo').exclude(estado__in=['CONFIRMADO', 'SIMULADO']).count()
    if token_operador:
        from mtr.models import RascunhoMTR
        from mtr.servicos_mvp import ErroMTR, exigir_operador
        try:
            operador = exigir_operador(empresa, token_operador, None)
        except ErroMTR:
            return resultado
        # Os manifestos independentes têm permissões por vínculo de piloto.
        # Esta contagem reutiliza somente o fluxo vinculado a frete.
        estados = []
        if operador.pode_revisar:
            estados.append("RASCUNHO")
        if operador.pode_autorizar:
            estados.append("APROVADO")
        resultado["mtr"] += RascunhoMTR.objects.filter(
            empresa=empresa, excluido_em__isnull=True, frete__isnull=False, estado__in=estados,
        ).count()
    return resultado
