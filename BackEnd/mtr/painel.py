"""Fila empresarial do MTR e descarte auditável de rascunhos independentes."""
from django.core.paginator import Paginator, InvalidPage
from django.db.models import Exists, OuterRef, Q
from django.db.models.functions import Coalesce
from django.utils import timezone

from fretes.models import Frete
from mtr import servicos_mvp as s
from mtr.models import RascunhoMTR, RevisaoMTR, RevisaoAmbientalSIGOR, DespachoSIGOR, IntencaoMTR


def rascunhos(empresa):
    return RascunhoMTR.objects.filter(empresa=empresa, ambiente="HOMOLOGACAO", excluido_em__isnull=True).annotate(
        tem_revisao=Exists(RevisaoMTR.objects.filter(rascunho_id=OuterRef("pk"))),
        tem_revisao_ambiental=Exists(RevisaoAmbientalSIGOR.objects.filter(rascunho_id=OuterRef("pk"))),
        tem_despacho=Exists(DespachoSIGOR.objects.filter(rascunho_id=OuterRef("pk"))),
        tem_intencao=Exists(IntencaoMTR.objects.filter(revisao__rascunho_id=OuterRef("pk"))),
    )


def condicao_rascunho():
    return Q(frete__isnull=True, estado="RASCUNHO", tem_revisao=False,
             tem_revisao_ambiental=False, tem_despacho=False, tem_intencao=False)


def excluir(empresa, id, dados):
    r = s.rascunho_da_empresa(empresa, id, True)
    s.versao(r, dados["versao"])
    if not rascunhos(empresa).filter(pk=r.pk).filter(condicao_rascunho()).exists():
        raise s.ErroMTR("EXCLUSAO_NAO_PERMITIDA", "Somente rascunhos de teste sem revisão ou emissão podem ser excluídos.")
    r.excluido_em = timezone.now()
    r.versao += 1
    r.save(update_fields=["excluido_em", "versao", "atualizado_em"])
    s.evento(r, "rascunho_excluido", empresa_id=empresa.pk, historico_preservado=True)
    return {"id": str(r.pk), "excluido": True}, 200


def cargas_pendentes(empresa):
    oficial = DespachoSIGOR.objects.filter(rascunho__frete_id=OuterRef("pk"), simulado=False, estado="CONFIRMADA")
    pagas = Q(contratacao_pedido__situacao="contratado", pedido__situacao="paid") | Q(modalidade='retirada_cliente', pedido__modalidade_entrega='pickup', pedido__situacao='paid', pedido__situacao_coleta='approved', pedido__cancelamento_solicitado=False)
    pagamento = Q(contratacao_pedido__situacao="aguardando_pagamento", pedido__situacao__in=["awaiting_payment", "pending", "failed"],
                  pedido__reserva_expira_em__gt=timezone.now(), pedido__cancelamento_solicitado=False)
    return Frete.objects.filter(empresa_vendedora=empresa).exclude(situacao="cancelado").annotate(
        mtr_oficial=Exists(oficial)).filter(pagas | pagamento).filter(mtr_oficial=False)


def _resumo(r):
    from mtr.sigor.despacho import ensaio_homologacao
    d = getattr(r, "despachosigor", None)
    f = r.frete
    pode_excluir = bool(not f and r.estado == "RASCUNHO" and not (r.tem_revisao or r.tem_revisao_ambiental or r.tem_despacho or r.tem_intencao))
    return {
        "id": str(r.pk), "rascunho_id": str(r.pk), "frete_id": str(f.pk) if f else None,
        "versao": r.versao, "referencia": f.numero_pedido if f else d.referencia if d else f"Rascunho {str(r.pk)[:8]}",
        "material": f.material if f else str(r.dados.get("resCodigoIbama") or "Resíduo a definir"),
        "quantidade": str(f.quantidade) if f else str(r.dados.get("marQuantidade") or ""),
        "unidade": f.unidade if f else str(r.contexto.get("descricoes", {}).get("uniCodigo") or ""),
        "compradora": f.empresa_compradora.razao_social if f else None,
        "transportadora": f.transportadora.razao_social if f and f.transportadora else None,
        "situacao": "rascunho" if pode_excluir else "processado",
        "processamento": d.estado if d else r.estado,
        **({"homologacao_ensaio": True} if ensaio_homologacao(r) and not (d and d.simulado) else {}),
        "simulado": bool(r.contexto.get('dados_simulados') or d and d.simulado), "emissao_oficial": bool(d and not d.simulado and d.estado == "CONFIRMADA"),
        "pode_excluir": pode_excluir,
        "atualizado_em": r.atualizado_em.isoformat(),
    }


def _filtrar(q, dados):
    secao, operacao, situacao = dados["secao"], dados.get("operacao"), dados.get("situacao")
    if secao == "cargas":
        if operacao == "independente" or situacao not in (None, "pagamento", "emissao"):
            return q.none()
        if situacao:
            q = q.filter(pedido__situacao="paid") if situacao == "emissao" else q.exclude(pedido__situacao="paid")
        q = q.annotate(data_painel=Coalesce("rascunho_mtr__atualizado_em", "criado_em"))
        campo_data = "data_painel"
    else:
        if operacao:
            q = q.filter(frete__isnull=operacao == "independente")
        if secao == "rascunhos" and situacao not in (None, "rascunho"):
            return q.none()
        if secao == "historico" and situacao:
            if situacao not in {"confirmada", "indeterminada", "rejeitada", "preparada"}:
                return q.none()
            q = q.filter(despachosigor__estado=situacao.upper(), despachosigor__simulado=False)
        campo_data = "atualizado_em"
    if dados.get("de"):
        q = q.filter(**{f"{campo_data}__date__gte": dados["de"]})
    if dados.get("ate"):
        q = q.filter(**{f"{campo_data}__date__lte": dados["ate"]})
    return q


def consultar(empresa, dados):
    from mtr.retirada import pedidos_pendentes
    retiradas = pedidos_pendentes(empresa)
    cargas = cargas_pendentes(empresa)
    todos = rascunhos(empresa)
    iniciais = todos.filter(condicao_rascunho()).filter(
        Q(contexto__dados_simulados=False) | ~Q(contexto__has_key='dados_simulados')
    ).exclude(despachosigor__simulado=True)
    historico = todos.exclude(pk__in=iniciais.values('pk')).exclude(frete_id__in=cargas.values("pk"))
    contagens = {"aguardando_pagamento": cargas.exclude(pedido__situacao="paid").count(),
                 "aguardando_emissao": cargas.filter(pedido__situacao="paid").count() + retiradas.count(),
                 "rascunhos": iniciais.count(), "historico": historico.count()}
    secao = dados["secao"]
    if secao == 'cargas':
        return consultar_cargas(cargas, retiradas, dados, contagens)
    q = (iniciais if secao == "rascunhos" else historico).select_related("frete", "frete__empresa_compradora", "frete__transportadora", "despachosigor").order_by("-atualizado_em", "-id")
    if dados.get("busca"):
        q = q.filter(Q(frete__numero_pedido__icontains=dados["busca"]) | Q(dados__resCodigoIbama__icontains=dados["busca"]) | Q(despachosigor__referencia__icontains=dados["busca"]))
    paginador = Paginator(_filtrar(q, dados), dados["tamanho_pagina"])
    try:
        pagina = paginador.page(dados["pagina"])
    except InvalidPage:
        raise s.ErroMTR("PAGINA_INVALIDA", "Página não disponível.", 400) from None
    resultados = [_resumo(item) for item in pagina]
    return {"resultados": resultados, "contagens": contagens,
            "paginacao": {"pagina": pagina.number, "tamanho_pagina": paginador.per_page, "total": paginador.count, "total_paginas": paginador.num_pages}}


def consultar_cargas(cargas, retiradas, dados, contagens):
    from mtr.retirada import item_pendente
    q = _filtrar(cargas, dados).select_related('pedido', 'empresa_compradora', 'transportadora', 'rascunho_mtr', 'rascunho_mtr__despachosigor', 'contratacao_pedido__cotacao__transportadora')
    if dados.get('busca'):
        busca = dados['busca']
        q = q.filter(Q(numero_pedido__icontains=busca) | Q(material__icontains=busca) | Q(empresa_compradora__razao_social__icontains=busca))
        retiradas = retiradas.filter(Q(numero__icontains=busca) | Q(nome_material_negociado__icontains=busca) | Q(empresa_compradora__razao_social__icontains=busca))
    if dados.get('operacao') == 'independente' or dados.get('situacao') not in (None, 'emissao'):
        retiradas = retiradas.none()
    for filtro, lookup in [('de', 'gte'), ('ate', 'lte')]:
        if dados.get(filtro): retiradas = retiradas.filter(**{f'atualizado_em__date__{lookup}': dados[filtro]})
    # Busca apenas o prefixo necessario de cada origem para intercalar a pagina.
    limite = dados['pagina'] * dados['tamanho_pagina']
    itens = []
    for f in q.order_by('-data_painel', '-id')[:limite]:
        r = getattr(f, 'rascunho_mtr', None)
        d = getattr(r, 'despachosigor', None) if r else None
        t = getattr(f, 'contratacao_pedido', None)
        transportadora = f.transportadora or (t.cotacao.transportadora if t and t.cotacao_id else None)
        pago = f.pedido.situacao == 'paid'
        itens.append({'id':str(f.pk), 'frete_id':str(f.pk), 'rascunho_id':str(r.pk) if r else None,
            'versao':r.versao if r else None, 'referencia':f.numero_pedido, 'material':f.material,
            'quantidade':str(f.quantidade), 'unidade':f.unidade, 'compradora':f.empresa_compradora.razao_social,
            'transportadora':transportadora.razao_social if transportadora else None,
            'retirada_propria':f.modalidade == 'retirada_cliente',
            **({'pedido_id':str(f.pedido_id)} if f.modalidade == 'retirada_cliente' else {}),
            'situacao':'aguardando_emissao' if pago else 'aguardando_pagamento',
            'processamento':d.estado if d else r.estado if r else 'PAGAMENTO_PENDENTE',
            'simulado':bool(d and d.simulado), 'emissao_oficial':False, 'pode_excluir':False,
            'atualizado_em':(r.atualizado_em if r else f.criado_em).isoformat()})
    itens.extend(item_pendente(p) for p in retiradas.select_related('empresa_compradora').order_by('-atualizado_em', '-id')[:limite])
    itens.sort(key=lambda i:(i['atualizado_em'], i['id']), reverse=True)
    total = q.count() + retiradas.count()
    paginas = max(1, (total + dados['tamanho_pagina'] - 1) // dados['tamanho_pagina'])
    if dados['pagina'] > paginas:
        raise s.ErroMTR('PAGINA_INVALIDA', 'Página não disponível.', 400)
    return {'resultados':itens[limite-dados['tamanho_pagina']:limite], 'contagens':contagens,
        'paginacao':{'pagina':dados['pagina'], 'tamanho_pagina':dados['tamanho_pagina'], 'total':total, 'total_paginas':paginas}}
