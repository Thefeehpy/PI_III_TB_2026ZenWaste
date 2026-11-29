"""Consultas compartilhadas da auditoria, sempre limitadas à participação da empresa."""

from decimal import Decimal

from django.db.models import DecimalField, Exists, F, OuterRef, Prefetch, Q, Sum, Value
from django.db.models.functions import Coalesce
from django.utils import timezone

from empresas.models import Empresa, PapelEmpresa
from pedidos.models import Pedido, TransportePedido

from fretes.models import ConviteCotacaoFrete, CotacaoFrete, Frete, HistoricoFrete
from fretes.permissoes import ErroFreteNaoEncontrado


def condicao_remessa_alocada(prefixo=""):
    return ~Q(**{prefixo + "situacao": Frete.Situacao.CANCELADO}) | Q(**{prefixo + "retirado_em__isnull": False}) | Q(**{prefixo + "entrega__isnull": False})


def quantidade_alocada_pedido(pedido):
    return Frete.objects.filter(pedido=pedido).filter(condicao_remessa_alocada()).aggregate(total=Sum("quantidade"))["total"] or Decimal("0.000")


def condicao_cotacao_publica():
    return Q(contratacao_pedido__cotacao_publica=True, contratacao_pedido__situacao="cotando",
        contratacao_pedido__cotacoes_expiram_em__gt=timezone.now(), pedido__reserva_expira_em__gt=timezone.now(),
        pedido__situacao__in=("awaiting_payment", "failed"), pedido__cancelamento_solicitado=False,
        modalidade="cotar", situacao="em_cotacao")


def listar_fretes_empresa(empresa):
    consulta = Frete.objects.all()
    if not empresa or not empresa.ativo:
        return consulta.none()
    publica = Q(pk__in=[])
    if empresa.papeis.filter(codigo=PapelEmpresa.Codigo.TRANSPORTADORA).exists():
        publica = condicao_cotacao_publica() & ~Q(empresa_vendedora=empresa) & ~Q(empresa_compradora=empresa)
    consulta = consulta.filter(
        Q(empresa_vendedora=empresa) | Q(empresa_compradora=empresa)
        | Q(transportadora=empresa) | Q(cotacoes__transportadora=empresa)
        | Q(convites__transportadora=empresa, convites__transportadora__papeis__codigo=PapelEmpresa.Codigo.TRANSPORTADORA) | publica,
        # A relação de convite não torna a transportadora gestora do processo.
    ).distinct()
    return consulta.select_related("pedido", "empresa_vendedora", "empresa_compradora", "transportadora", "entrega", "entrega__empresa_confirmadora").prefetch_related(
        Prefetch("cotacoes", queryset=CotacaoFrete.objects.select_related("transportadora")),
        Prefetch("convites", queryset=ConviteCotacaoFrete.objects.select_related("transportadora")),
        "documentos", "divergencias", "divergencias__empresa_resolvedora", "demandas",
        Prefetch("historico", queryset=HistoricoFrete.objects.select_related("autora")),
    )


def condicao_aprovacao_carga(empresa):
    return Q(empresa_vendedora=empresa, contratacao_pedido__situacao="aguardando_carga",
        situacao=Frete.Situacao.AGUARDANDO_CLASSIFICACAO, pedido__situacao__in=("awaiting_payment", "failed"),
        pedido__reserva_expira_em__gt=timezone.now(), pedido__cancelamento_solicitado=False)


def separar_secao_auditoria(consulta, empresa, secao):
    if secao == "aguardando_aprovacao":
        return consulta.filter(condicao_aprovacao_carga(empresa))
    if secao == "acompanhamento":
        return consulta.exclude(condicao_aprovacao_carga(empresa))
    return consulta


def listar_fretes_portal_transportadora(empresa):
    """Uma linha por frete; Exists evita multiplicar contagens por convites/propostas."""
    return Frete.objects.annotate(
        publica_disponivel=Exists(TransportePedido.objects.filter(frete_id=OuterRef("pk"), cotacao_publica=True,
            situacao="cotando", cotacoes_expiram_em__gt=timezone.now(), pedido__reserva_expira_em__gt=timezone.now(),
            pedido__situacao__in=("awaiting_payment", "failed"), pedido__cancelamento_solicitado=False)
            .exclude(Q(frete__empresa_vendedora=empresa) | Q(frete__empresa_compradora=empresa))),
        convite_proprio=Exists(ConviteCotacaoFrete.objects.filter(frete_id=OuterRef("pk"), transportadora=empresa)),
        tem_cotacao_propria=Exists(CotacaoFrete.objects.filter(frete_id=OuterRef("pk"), transportadora=empresa)),
    ).filter(Q(convite_proprio=True) | Q(tem_cotacao_propria=True) | Q(transportadora=empresa) | Q(publica_disponivel=True)).select_related(
        "empresa_vendedora", "empresa_compradora", "transportadora", "entrega",
    ).prefetch_related(
        Prefetch("cotacoes", queryset=CotacaoFrete.objects.filter(transportadora=empresa).select_related("transportadora"), to_attr="cotacoes_proprias"),
        "documentos", "divergencias",
    )


def secoes_portal_transportadora(empresa):
    atribuida = Q(transportadora=empresa)
    encerrado = Q(situacao=Frete.Situacao.CANCELADO) | Q(entrega__isnull=False)
    disponivel = Q(contratacao_pedido__isnull=True) | Q(contratacao_pedido__situacao="cotando", contratacao_pedido__cotacoes_expiram_em__gt=timezone.now(), pedido__reserva_expira_em__gt=timezone.now(), pedido__cancelamento_solicitado=False, pedido__situacao__in=("awaiting_payment", "failed"))
    return {
        "oportunidades": (Q(convite_proprio=True) | Q(publica_disponivel=True)) & Q(tem_cotacao_propria=False, modalidade=Frete.Modalidade.COTAR, situacao=Frete.Situacao.EM_COTACAO) & disponivel,
        "cotacoes": Q(tem_cotacao_propria=True, situacao=Frete.Situacao.EM_COTACAO) & (disponivel | Q(contratacao_pedido__situacao="aguardando_pagamento", pedido__reserva_expira_em__gt=timezone.now(), pedido__situacao__in=("awaiting_payment", "pending", "failed"))),
        "contratados": atribuida & ~encerrado,
        # Recebimento físico e encerramento da auditoria são independentes.
        "historico": (atribuida & encerrado) | (Q(tem_cotacao_propria=True) & ~atribuida & (~Q(situacao=Frete.Situacao.EM_COTACAO) | Q(contratacao_pedido__pedido__reserva_expira_em__lte=timezone.now()) | Q(pedido__situacao__in=("canceled", "expired")))),
        "recebimentos_pendentes": atribuida & Q(retirado_em__isnull=False, entrega__isnull=True) & ~Q(situacao=Frete.Situacao.CANCELADO),
    }


def obter_frete_empresa(empresa, identificador):
    try:
        return listar_fretes_empresa(empresa).get(pk=identificador)
    except (Frete.DoesNotExist, ValueError, TypeError) as erro:
        raise ErroFreteNaoEncontrado("Frete não encontrado para esta empresa.") from erro


def listar_pedidos_disponiveis(empresa):
    consulta = Pedido.objects.filter(anuncio__produto__empresa=empresa).exclude(
        situacao__in=(Pedido.Situacao.CANCELADO, Pedido.Situacao.EXPIRADO),
    )
    if not empresa or not empresa.ativo:
        return consulta.none()
    campo_decimal = DecimalField(max_digits=12, decimal_places=3)
    return consulta.select_related("empresa_compradora", "anuncio", "anuncio__produto", "anuncio__produto__empresa").annotate(
        quantidade_alocada=Coalesce(
            Sum("fretes__quantidade", filter=condicao_remessa_alocada("fretes__")),
            Value(Decimal("0.000")), output_field=campo_decimal,
        ),
    ).annotate(
        quantidade_disponivel_frete=F("quantidade") - F("quantidade_alocada"),
    ).filter(quantidade_disponivel_frete__gt=0).order_by("-criado_em", "-id")


def listar_transportadoras():
    return Empresa.objects.filter(ativo=True, papeis__codigo=PapelEmpresa.Codigo.TRANSPORTADORA).distinct().order_by("razao_social", "id_empresa")
