"""Leitura ORM delimitada por empresa; não consulta PSP ou Gemini."""
from django.db.models import Case, Value, When, BooleanField, Exists, OuterRef

from fretes.models import Frete
from pedidos.models import Pedido

from .contratos import ConsultaIndisponivel, Negociacao, Remessa

MAX_PEDIDOS = 5000
MAX_REMESSAS = 20000


def ler_negociacoes(empresa_id, perspectiva):
    filtro = ({"empresa_compradora_id": empresa_id} if perspectiva == "comprador"
              else {"anuncio__produto__empresa_id": empresa_id})
    # Lê snapshots do pedido; não usa preço/categoria/unidade atuais do anúncio.
    consulta = Pedido.objects.filter(**filtro)
    if perspectiva == "vendedor":
        # A titularidade atual do produto sozinha não comprova uma venda passada.
        consulta = consulta.filter(Exists(Frete.objects.filter(
            pedido_id=OuterRef("pk"), origem_cadastro="pedido", empresa_vendedora_id=empresa_id,
            empresa_compradora_id=OuterRef("empresa_compradora_id"),
        )))
    pedidos = list(consulta.order_by("pk").values(
        "id", "empresa_compradora_id", "anuncio__produto__empresa_id", "situacao", "cancelamento_solicitado",
        "quantidade", "preco_unitario", "valor_total", "categoria_material_negociado", "nome_material_negociado",
        "unidade_material_negociado", "pago_em",
        "modalidade_entrega", "transporte__valor_material",
    )[:MAX_PEDIDOS + 1])
    if len(pedidos) > MAX_PEDIDOS:
        raise ConsultaIndisponivel("LIMITE_DE_CONSULTA")
    ids = [p["id"] for p in pedidos]
    remessas = list(Frete.objects.filter(pedido_id__in=ids, origem_cadastro="pedido").annotate(
        tem_ressalva=Case(When(entrega__ressalva="", then=Value(False)), default=Value(True), output_field=BooleanField()),
    ).order_by("pk").values(
        "id", "pedido_id", "quantidade", "unidade", "empresa_vendedora_id", "empresa_compradora_id", "situacao",
        "entrega__empresa_confirmadora_id", "entrega__tipo_recebimento", "entrega__confirmado_em", "tem_ressalva",
    )[:MAX_REMESSAS + 1])
    if len(remessas) > MAX_REMESSAS:
        raise ConsultaIndisponivel("LIMITE_DE_CONSULTA")
    por_pedido = {}
    for r in remessas:
        por_pedido.setdefault(r["pedido_id"], []).append(Remessa(
            str(r["id"]), r["quantidade"], r["unidade"], str(r["empresa_vendedora_id"]), str(r["empresa_compradora_id"]),
            r["situacao"] == "cancelado", str(r["entrega__empresa_confirmadora_id"]) if r["entrega__empresa_confirmadora_id"] else None,
            r["entrega__tipo_recebimento"], r["tem_ressalva"], r["entrega__confirmado_em"],
        ))
    return tuple(Negociacao(
        str(p["id"]), str(p["empresa_compradora_id"]), str(p["anuncio__produto__empresa_id"]), p["situacao"],
        p["cancelamento_solicitado"], p["quantidade"], p["preco_unitario"],
        # Pedido.valor_total inclui frete após selecionar cotação no fluxo quote.
        p["transporte__valor_material"] if p["modalidade_entrega"] == "quote" else p["valor_total"],
        p["categoria_material_negociado"], p["nome_material_negociado"], p["unidade_material_negociado"],
        # Localização livre não é uma região estruturada nem prova de qualidade.
        None, None, p["pago_em"], tuple(por_pedido.get(p["id"], ())),
    ) for p in pedidos)
