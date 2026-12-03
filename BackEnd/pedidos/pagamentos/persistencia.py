from decimal import Decimal, localcontext
import uuid

from django.db import IntegrityError, transaction
from django.db.models import F
from django.utils import timezone

from anuncios.models import Reserva
from pedidos.financeiro import calcular_material_centavos
from pedidos.models import (Pedido, TentativaPagamento, ObrigacaoPagamento, DespachoPagamento, RegistroFinanceiro)
from pedidos.servicos import _bloquear_anuncio_e_produto
from produtos.disponibilidade import quantidade_comprometida

from .contratos import ErroFIN02, contexto, digest, fora_de_transacao, identificador, serializar, validar_modo


def bloquear_tentativa(tentativa_id):
    ids = TentativaPagamento.objects.filter(pk=tentativa_id, obrigacao__isnull=False).values("pedido_id", "obrigacao_id").first()
    if not ids:
        raise ErroFIN02("TENTATIVA_FIN02_NAO_ENCONTRADA")
    pedido = Pedido.objects.select_for_update().get(pk=ids["pedido_id"])
    obrigacao = ObrigacaoPagamento.objects.select_for_update().get(pk=ids["obrigacao_id"])
    tentativa = TentativaPagamento.objects.select_for_update(of=("self",)).select_related("obrigacao").get(pk=tentativa_id)
    return pedido, obrigacao, tentativa


def registrar(tentativa, tipo, dados, *, recurso=None, inbox=None):
    dados = serializar(dados)
    if recurso is not None:
        dados = {**dados, "_recurso": recurso.identificador, "_tipo_recurso": recurso.tipo,
                 "_namespace": digest([recurso.provedor, recurso.ambiente, recurso.conta_recebedora_ref, recurso.aplicacao_ref])}
    campos = {"tentativa": tentativa, "tipo": tipo, "sha256": digest(dados)}
    if tentativa is None:
        campos["inbox"] = inbox
    registro, criado = RegistroFinanceiro.objects.get_or_create(**campos, defaults={
        "obrigacao": tentativa.obrigacao if tentativa else None, "dados": dados, "recurso": recurso,
        **({"inbox": inbox} if tentativa else {}),
    })
    if criado and tentativa:
        ObrigacaoPagamento.objects.filter(pk=tentativa.obrigacao_id).update(revisao=F("revisao") + 1)
    return registro


def snapshot_pedido(pedido, vendedora_id):
    with localcontext() as c:
        c.prec = 64
        material = Decimal(calcular_material_centavos(pedido.quantidade, pedido.preco_unitario)) / 100
    if pedido.modalidade_entrega == "quote":
        try:
            if pedido.transporte.valor_material != material:
                raise ErroFIN02("MATERIAL_E_FRETE_DIVERGENTES")
        except Pedido.transporte.RelatedObjectDoesNotExist:
            raise ErroFIN02("MATERIAL_NAO_DISCRIMINADO") from None
    elif pedido.valor_total != material:
        raise ErroFIN02("VALOR_COMERCIAL_DIVERGENTE")
    return serializar({"id": str(pedido.pk), "compradora_id": str(pedido.empresa_compradora_id),
        "vendedora_id": str(vendedora_id), "quantidade": pedido.quantidade, "preco_unitario": pedido.preco_unitario,
        "valor_material": material, "categoria": pedido.categoria_material_negociado,
        "material": pedido.nome_material_negociado, "unidade": pedido.unidade_material_negociado,
        "regiao": None, "qualidade": None})


def validar_reserva(pedido, produto, anuncio, agora, *, permitir_material_cumprido=False):
    if pedido.cancelamento_solicitado or pedido.situacao in ("canceled", "expired"):
        raise ErroFIN02("CANCELAMENTO_COMERCIAL")
    if pedido.reserva_expira_em <= agora:
        raise ErroFIN02("RESERVA_EXPIRADA")
    if pedido.material_cumprido:
        if permitir_material_cumprido:
            return
        raise ErroFIN02("MATERIAL_JA_CUMPRIDO")
    if not pedido.empresa_compradora.ativo or not produto.ativo or not produto.empresa.ativo or anuncio.situacao_anuncio != "ativo":
        raise ErroFIN02("OFERTA_INDISPONIVEL")
    reserva = Reserva.objects.select_for_update().filter(pedido=pedido).first()
    if (not reserva or reserva.situacao not in ("pronta", "em_captacao")
            or reserva.produto_id != produto.pk or reserva.empresa_compradora_id != pedido.empresa_compradora_id
            or reserva.quantidade_reservada != pedido.quantidade or reserva.preco_unitario != pedido.preco_unitario):
        raise ErroFIN02("RESERVA_DIVERGENTE")
    livre_produto = produto.quantidade - quantidade_comprometida(produto.pk, id_pedido_excluido=pedido.pk, agora=agora)
    livre_anuncio = anuncio.nr_qtd - quantidade_comprometida(produto.pk, id_anuncio=anuncio.pk, id_pedido_excluido=pedido.pk, agora=agora)
    if pedido.quantidade > min(livre_produto, livre_anuncio):
        raise ErroFIN02("SALDO_INSUFICIENTE")


def validar_condicoes_comerciais(pedido, *, adapter=None):
    try:
        from pedidos.coleta import validar_pagamento_coleta
        validar_pagamento_coleta(pedido)
        if pedido.modalidade_entrega == "quote":
            from pedidos.fluxo_frete import validar_cotacao_para_pagamento, validar_pagamento
            from .orders.ensaio import AdapterOrdersEnsaio
            if type(adapter) is AdapterOrdersEnsaio:
                adapter.validar_pedido(pedido)
                validar_cotacao_para_pagamento(pedido)
            else:
                validar_pagamento(pedido)
    except Exception:
        raise ErroFIN02("PRECONDICAO_COMERCIAL_INVALIDA") from None


def criar_intencao(pedido_id, empresa, chave, *, modo="MOCK", finalidade="material", snapshot_esperado=None, adapter=None):
    try:
        return _criar_intencao(
            pedido_id, empresa, chave, modo=modo, finalidade=finalidade,
            snapshot_esperado=snapshot_esperado, adapter=adapter,
        )
    except IntegrityError:
        raise ErroFIN02("CHAVE_OU_RECURSO_JA_RESERVADO") from None


def _criar_intencao(pedido_id, empresa, chave, *, modo, finalidade, snapshot_esperado, adapter):
    validar_modo(modo, adapter)
    fora_de_transacao()
    identificador(chave)
    if modo != "MOCK":
        from .orders.adapter import validar_chave
        validar_chave(chave)
    if finalidade != "material":
        raise ErroFIN02("DESPACHO_DE_FRETE_NAO_HABILITADO")
    with transaction.atomic():
        pedido = Pedido.objects.select_for_update().filter(pk=pedido_id, empresa_compradora=empresa, empresa_compradora__ativo=True).first()
        if not pedido:
            raise ErroFIN02("PEDIDO_NAO_ENCONTRADO")
        ensaio = modo != "MOCK" and hasattr(adapter, "validar_pedido")
        if ensaio:
            adapter.validar_pedido(pedido)
        existente = pedido.pagamentos.filter(chave_idempotencia=chave).select_related("obrigacao").first()
        if existente:
            if existente.obrigacao_id and existente.finalidade == finalidade and existente.modo == modo:
                if modo != "MOCK":
                    adapter.validar_contexto(contexto(existente))
                if snapshot_esperado is not None:
                    _, produto = _bloquear_anuncio_e_produto(pedido.anuncio_id)
                    sha = digest(snapshot_pedido(pedido, produto.empresa_id))
                    if snapshot_esperado != sha or existente.obrigacao.snapshot_sha256 != sha:
                        raise ErroFIN02("SNAPSHOT_COMERCIAL_ALTERADO")
                return existente
            raise ErroFIN02("CHAVE_REUTILIZADA")
        if ensaio and pedido.pagamentos.exists():
            raise ErroFIN02("OBRIGACAO_JA_RESERVADA")
        if pedido.pagamentos.filter(obrigacao__isnull=True).exists():
            raise ErroFIN02("LEGADO_FINANCEIRO_NAO_CONVERTIVEL")
        if pedido.pagamentos.filter(ocupa_obrigacao=True).exists():
            raise ErroFIN02("OBRIGACAO_JA_RESERVADA")
        if pedido.situacao not in ("awaiting_payment", "pending"):
            raise ErroFIN02("PEDIDO_INELEGIVEL")
        validar_condicoes_comerciais(pedido, adapter=adapter)
        anuncio, produto = _bloquear_anuncio_e_produto(pedido.anuncio_id)
        agora = timezone.now()
        validar_reserva(pedido, produto, anuncio, agora)
        snapshot = snapshot_pedido(pedido, produto.empresa_id)
        sha = digest(snapshot)
        if snapshot_esperado is not None and snapshot_esperado != sha:
            raise ErroFIN02("SNAPSHOT_COMERCIAL_ALTERADO")
        if pedido.snapshot_financeiro_sha256 and pedido.snapshot_financeiro_sha256 != sha:
            raise ErroFIN02("SNAPSHOT_COMERCIAL_ALTERADO")
        obrigacao, _ = ObrigacaoPagamento.objects.get_or_create(pedido=pedido, finalidade=finalidade, defaults={
            "pagadora_id": pedido.empresa_compradora_id, "recebedora_id": produto.empresa_id,
            "valor_centavos": calcular_material_centavos(pedido.quantidade, pedido.preco_unitario),
            "snapshot": snapshot, "snapshot_sha256": sha,
        })
        if obrigacao.snapshot_sha256 != sha:
            raise ErroFIN02("OBRIGACAO_DIVERGENTE")
        if modo != "MOCK" and adapter.configuracao.empresa_recebedora_id != str(obrigacao.recebedora_id):
            raise ErroFIN02("RECEBEDORA_NAO_AUTORIZADA")
        p = adapter.proveniencia if modo != "MOCK" else None
        t = TentativaPagamento(pedido=pedido, obrigacao=obrigacao, provedor=p.provedor.value if p else "mock",
            modo=modo, ambiente=p.ambiente.value if p else "mock",
            finalidade=finalidade, moeda="BRL", metodo="checkout", situacao="processing", financeiro_situacao="sessao_criada",
            conciliacao="regular", chave_idempotencia=chave, resumo_dados_requisicao=sha, valor_centavos=obrigacao.valor_centavos,
            conta_recebedora_ref=p.conta_recebedora_ref if p else f"mock-conta-{obrigacao.recebedora_id}",
            aplicacao_ref=p.aplicacao_ref if p else "zenwaste-fin02-mock",
            referencia_externa="fin02-" + uuid.uuid4().hex, expira_em=pedido.reserva_expira_em, ocupa_obrigacao=True)
        t.contexto_sha256 = contexto(t, verificar=False).digest
        t.save(force_insert=True)
        DespachoPagamento.objects.create(tentativa=t)
        pedido.financeiro_versao = 2
        pedido.snapshot_financeiro = snapshot
        pedido.snapshot_financeiro_sha256 = sha
        pedido.reserva_financeira_protegida = True
        pedido.situacao = "pending"
        pedido.save(update_fields=["financeiro_versao", "snapshot_financeiro", "snapshot_financeiro_sha256", "reserva_financeira_protegida", "situacao", "atualizado_em"])
        registrar(t, "auditoria", {"codigo": "INTENCAO_RESERVADA", "contexto_sha256": t.contexto_sha256})
        return t
