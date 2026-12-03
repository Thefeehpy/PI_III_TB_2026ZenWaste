"""Pedidos, contas e notificações sintéticas do ensaio local."""

from datetime import timedelta
from decimal import Decimal
from uuid import UUID

from django.conf import settings
from django.db import transaction
from django.utils import timezone


SENHA_FIXTURE = "ZenWaste-FIN04-local!"
CENARIOS = ("principal", "concorrencia", "resposta_perdida", "revisao", "empresa_b", "pix", "cartao", "recarga", "manual")
PREFIXO = "00000000-0000-4000-8000-"


def ids_do_lote(lote):
    if not 0 <= lote <= 0xffffffff:
        raise ValueError("Lote sintético inválido.")
    return {nome: UUID(f"{PREFIXO}{lote:08x}04{n:02d}") for n, nome in enumerate(CENARIOS, 1)}


def cenario(pedido_id):
    texto = str(pedido_id)
    if texto.startswith(PREFIXO):
        lote = int(texto[len(PREFIXO):][:8], 16)
        return next((nome for nome, pk in ids_do_lote(lote).items() if pk == pedido_id), None)
    return None


def adapter(pedido_id):
    from pedidos.testes_fin02.fake import PSPFakeDuravel

    class FakeComRetornoLento(PSPFakeDuravel):
        def criar_sessao(self, contexto):
            from time import sleep

            sessao = super().criar_sessao(contexto)
            sleep(3)
            return sessao

    nome = cenario(pedido_id)
    classe = FakeComRetornoLento if nome == "recarga" else PSPFakeDuravel
    psp = classe(settings.DIRETORIO_FIN04 / "provedor-ficticio.sqlite3")
    psp.perder_resposta = nome == "resposta_perdida"
    return psp


def preparar(lote=0):
    from anuncios.models import Anuncio, Reserva
    from empresas.models import Empresa, EmpresaPapel, PapelEmpresa
    from fretes.models import CotacaoFrete
    from pedidos.fluxo_frete import criar_transporte
    from pedidos.models import Pedido
    from produtos.models import CategoriaResiduo, Produto, UnidadeMedida

    pedidos = ids_do_lote(lote)
    with transaction.atomic():
        empresas = {}
        perfis = (("a", "compradora"), ("b", "compradora"), ("vende", "vendedora"), ("frete", "transportadora"))
        for indice, (nome, papel) in enumerate(perfis, 1):
            empresa, nova = Empresa.objects.get_or_create(email=f"fin04-{nome}@example.test", defaults={
                "razao_social": f"FIN-04 {nome.upper()} sintética", "cnpj": f"{9000+indice:014d}",
                "telefone_whatsapp": f"110000040{indice:02d}",
            })
            if nova:
                empresa.definir_senha(SENHA_FIXTURE)
                empresa.save(update_fields=["senha"])
            cargo, _ = PapelEmpresa.objects.get_or_create(codigo=papel, defaults={"descricao": papel})
            EmpresaPapel.objects.get_or_create(empresa=empresa, papel=cargo)
            empresas[nome] = empresa

        categoria, _ = CategoriaResiduo.objects.get_or_create(nome_material="Categoria sintética FIN-04")
        unidade, _ = UnidadeMedida.objects.get_or_create(sigla="KG", defaults={"descricao": "Quilograma"})
        for nome, pk in pedidos.items():
            if Pedido.objects.filter(pk=pk).exists():
                continue
            comprador = empresas["b" if nome == "empresa_b" else "a"]
            produto = Produto.objects.create(
                empresa=empresas["vende"], categoria=categoria, unidade_medida=unidade,
                nome_residuo=f"Papelão sintético {nome}", quantidade=Decimal("100.000"), situacao="disponivel",
            )
            anuncio = Anuncio.objects.create(produto=produto, preco_final=Decimal("2.00"), nr_qtd=Decimal("100.000"))
            com_frete = nome in ("principal", "manual")
            pedido = Pedido.objects.create(
                pk=pk, numero=f"FIN04-{pk.hex[-12:]}", empresa_compradora=comprador, anuncio=anuncio,
                situacao="awaiting_payment", modalidade_entrega="quote" if com_frete else "pickup",
                quantidade=Decimal("10.000"), preco_unitario=Decimal("2.00"), valor_total=Decimal("20.00"),
                nome_comprador=comprador.razao_social, email_comprador=comprador.email,
                documento_comprador=comprador.cnpj, telefone_comprador=comprador.telefone_whatsapp,
                nome_material_negociado=produto.nome_residuo, categoria_material_negociado=categoria.nome_material,
                unidade_material_negociado="KG", razao_social_vendedora=empresas["vende"].razao_social,
                chave_idempotencia_criacao=f"fin04-{pk.hex[-12:]}", resumo_dados_criacao="a" * 64,
                reserva_expira_em=timezone.now() + timedelta(days=1),
            )
            Reserva.objects.create(
                pedido=pedido, produto=produto, empresa_compradora=comprador, modalidade="compromisso",
                situacao="pronta", quantidade_reservada=10, preco_unitario=2,
                nome_comprador=comprador.razao_social, numero_comprador=comprador.telefone_whatsapp,
            )
            if com_frete:
                criar_transporte(pedido, "Destino sintético")
                transporte = pedido.transporte
                transporte.cotacao = CotacaoFrete.objects.create(
                    frete=transporte.frete, transportadora=empresas["frete"], valor=Decimal("125.50"), prazo_dias=2,
                )
                transporte.valor_frete = Decimal("125.50")
                transporte.situacao = "aguardando_pagamento"
                transporte.save(update_fields=["cotacao", "valor_frete", "situacao"])
                pedido.valor_total = Decimal("145.50")
                pedido.save(update_fields=["valor_total"])
    for nome, pk in pedidos.items():
        print(f"{nome}: {pk}", flush=True)


def _pedido_sintetico(pedido_id):
    from pedidos.models import Pedido

    pk = UUID(str(pedido_id))
    if cenario(pk) is None:
        raise ValueError("A ação aceita somente pedidos sintéticos FIN-04.")
    return Pedido.objects.get(pk=pk)


def alterar_revisao(pedido_id):
    pedido = _pedido_sintetico(pedido_id)
    if cenario(pedido.pk) != "revisao" or pedido.pagamentos.exists():
        raise ValueError("A alteração exige o pedido de revisão sem tentativa.")
    pedido.nome_material_negociado = "Papelão sintético com revisão alterada"
    pedido.save(update_fields=["nome_material_negociado"])


def evento(pedido_id, acao):
    from pedidos.pagamentos.contratos import contexto
    from pedidos.pagamentos.inbox import processar_notificacao, receber_notificacao

    pedido = _pedido_sintetico(pedido_id)
    t = pedido.pagamentos.get(obrigacao__isnull=False, modo="MOCK", finalidade="material")
    psp = adapter(pedido.pk)
    c = contexto(t)
    if acao == "receber":
        if t.confirmacao_id:
            raise ValueError("A tentativa já foi confirmada neste ensaio.")
        if psp.consultar(c).observacao.situacao.value != "confirmado":
            psp.definir(c, "confirmado")
        n = psp.notificacao(c, evento=f"fin04-confirma-{t.pk}")
        e = receber_notificacao(n, referencia_externa=t.referencia_externa)
    else:
        e = t.eventos_webhook.filter(identificador_externo=f"fin04-confirma-{t.pk}").first()
        if e is None:
            from pedidos.models import EventoWebhook

            e = EventoWebhook.objects.get(
                referencia_externa=t.referencia_externa, identificador_externo=f"fin04-confirma-{t.pk}",
            )
        e = processar_notificacao(e.pk, psp)
    print(f"Evento MOCK {e.pk}: {e.estado}", flush=True)


def auditar(pedido_id):
    import json

    from pedidos.financeiro import elegivel_para_indicadores_reais
    from pedidos.pagamentos.consultas import FonteFinanceiraPersistida
    from pedidos.pagamentos.contratos import contexto

    pedido = _pedido_sintetico(pedido_id)
    ps = pedido.pagamentos.filter(obrigacao__isnull=False)
    t = ps.first()
    evidencias = FonteFinanceiraPersistida().ler(
        empresa_id=str(pedido.empresa_compradora_id), perspectiva="comprador", pedidos_ids=(str(pedido.pk),),
    )
    sessoes = 0
    if t:
        from pedidos.pagamentos.contratos import RecursoMockDesconhecido

        try:
            adapter(pedido.pk).recuperar_sessao(contexto(t))
        except RecursoMockDesconhecido:
            pass
        else:
            sessoes = 1
    print(json.dumps({
        "pedido": str(pedido.pk), "tentativas": ps.count(), "sessao_fake": sessoes,
        "tentativa": str(t.pk) if t else None, "material_centavos": t.valor_centavos if t else None,
        "total_pedido_centavos": int(pedido.valor_total * 100),
        "valor_frete_centavos": int(pedido.transporte.valor_frete * 100) if pedido.modalidade_entrega == "quote" else None,
        "despachos": t.despachos_financeiros.get(operacao="criar").tentativas if t else 0,
        "confirmacoes": len(evidencias),
        "producao_comprovada": any(e.producao_comprovada for e in evidencias),
        "elegivel_intelligence": any(elegivel_para_indicadores_reais(
            e.fato.recurso.proveniencia, producao_comprovada=e.producao_comprovada,
        ) for e in evidencias),
    }), flush=True)
