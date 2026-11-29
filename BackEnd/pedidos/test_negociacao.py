from decimal import Decimal
from uuid import uuid4

from django.utils import timezone
from datetime import timedelta
from fretes.models import Frete, EventoNegociacaoFrete
from pedidos.models import Pedido, TentativaPagamento
from pedidos.test_fluxo_frete import TestesCompraComFrete


class TestesNegociacaoFrete(TestesCompraComFrete):
    def responder(self, frete, acao, dados, empresa=None, chave=None):
        return self.cliente(empresa or self.compradora).post(f"/api/fretes/{frete.pk}/{acao}/", dados,
            format="json", HTTP_IDEMPOTENCY_KEY=chave or str(uuid4()))

    def contra(self, c, valor="110.00", versao=None):
        return {"cotacao_id": str(c.pk), "versao": c.versao_negociacao if versao is None else versao,
            "valor": valor, "prazo_dias": 2, "observacao": "Podemos fechar neste valor?"}

    def test_convites_preparados_no_checkout_so_aparecem_apos_confirmacao_carga(self):
        p = self.comprar(freightBudget="100.00", carrierIds=[self.transportadora.pk])
        self.assertEqual(p["shipping"]["suggestedFreightCents"], 10000)
        f = Frete.objects.get(pk=p["shipping"]["freightId"])
        self.assertEqual(f.convites.count(), 1)
        url = "/api/fretes/portal-transportadora/?secao=oportunidades"
        self.assertEqual(self.cliente(self.transportadora).get(url).data["paginacao"]["total"], 0)
        self.carga(p)
        r = self.cliente(self.transportadora).get(url)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data["paginacao"]["total"], 1)
        self.assertEqual(r.data["resultados"][0]["contratacao_compra"]["valor_sugerido"], "100.00")
        self.assertEqual(self.cliente(self.concorrente).get(url).data["paginacao"]["total"], 1)

    def test_valida_sugestao_e_transportadoras_sem_criar_pedidos_invalidos(self):
        pedidos_antes = Pedido.objects.count()
        for dados in ({"freightBudget": "0"}, {"freightBudget": "1.001"}, {"carrierIds": [self.terceira.pk]},
                      {"carrierIds": [self.vendedora.pk]}, {"carrierIds": [self.transportadora.pk] * 2}):
            self.comprar(codigo=400, **dados)
        self.assertEqual(Pedido.objects.count(), pedidos_antes)

    def test_negociacao_alternada_aceite_e_pagamento_do_valor_final(self):
        p, f, c = self.cotado()
        r = self.responder(f, "negociar-cotacao", self.contra(c))
        self.assertEqual(r.status_code, 200, r.data)
        c.refresh_from_db()
        self.assertEqual(self.selecionar(p, c).status_code, 409)
        self.assertEqual(self.pix(p).status_code, 409)
        self.assertEqual(TentativaPagamento.objects.count(), 0)
        r = self.responder(f, "negociar-cotacao", self.contra(c, "115.00"), self.transportadora)
        self.assertEqual(r.status_code, 200, r.data)
        c.refresh_from_db()
        self.assertEqual(self.responder(f, "negociar-cotacao", self.contra(c, "112.00")).status_code, 200)
        c.refresh_from_db()
        r = self.responder(f, "aceitar-contraproposta", {"cotacao_id": str(c.pk), "versao": c.versao_negociacao}, self.transportadora)
        self.assertEqual(r.status_code, 200, r.data)
        c.refresh_from_db()
        self.assertEqual(list(c.negociacao.values_list("valor", flat=True)), list(map(Decimal, ["125.50", "110", "115", "112", "112"])))
        r = self.selecionar(p, c)
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data["totalCents"], 11600)
        self.assertEqual(self.pagar(r.data).status_code, 200)
        self.produto.refresh_from_db()
        self.assertEqual(self.produto.quantidade, Decimal("98"))

    def test_permissoes_e_privacidade_de_negociacao(self):
        p, f, c = self.cotado()
        self.comando(f, "convidar-transportadoras", {"transportadoras_ids": [self.concorrente.pk]}, empresa=self.compradora)
        for empresa in (self.vendedora, self.concorrente, self.terceira):
            self.assertIn(self.responder(f, "negociar-cotacao", self.contra(c), empresa).status_code, (403, 404))
        self.assertEqual(self.responder(f, "negociar-cotacao", self.contra(c)).status_code, 200)
        r = self.cliente(self.concorrente).get(f"/api/fretes/{f.pk}/")
        self.assertEqual(r.data["cotacoes"], [])
        self.assertFalse(any(e["tipo"] == "negociar-cotacao" for e in r.data["historico"]))

    def test_replay_versao_e_bloqueio_de_alteracao_apos_selecao(self):
        p, f, c = self.cotado()
        chave = str(uuid4()); dados = self.contra(c)
        self.assertEqual(self.responder(f, "negociar-cotacao", dados, chave=chave).status_code, 200)
        self.assertEqual(self.responder(f, "negociar-cotacao", dados, chave=chave).status_code, 200)
        self.assertEqual(c.negociacao.count(), 2)
        self.assertEqual(self.responder(f, "negociar-cotacao", {**dados, "valor": "1"}, chave=chave).status_code, 409)
        self.assertEqual(self.responder(f, "negociar-cotacao", dados, self.transportadora).status_code, 409)
        c.refresh_from_db()
        self.assertEqual(self.responder(f, "negociar-cotacao", self.contra(c)).status_code, 409)
        aceite = {"cotacao_id": str(c.pk), "versao": c.versao_negociacao}
        self.assertEqual(self.responder(f, "aceitar-contraproposta", aceite, self.transportadora).status_code, 200)
        c.refresh_from_db()
        self.assertEqual(self.selecionar(p, c).status_code, 200)
        self.assertEqual(self.responder(f, "negociar-cotacao", self.contra(c)).status_code, 409)

    def test_pedido_anterior_pode_preparar_convites_e_sugerir_valor(self):
        p = self.comprar(); f = Frete.objects.get(pk=p["shipping"]["freightId"])
        self.assertEqual(self.responder(f, "sugerir-valor", {"valor": "90.00"}).status_code, 200)
        self.assertEqual(self.responder(f, "convidar-transportadoras", {"transportadoras_ids": [self.transportadora.pk]}).status_code, 200)
        self.carga(p)
        self.comando(f, "enviar-cotacao", {"valor": "95.00", "prazo_dias": 1}, empresa=self.transportadora)
        self.assertEqual(self.responder(f, "sugerir-valor", {"valor": "80"}).status_code, 409)

    def test_expiracao_e_versao_atual_obrigatoria_na_confirmacao(self):
        p, f, c = self.cotado()
        r = self.cliente(self.compradora).post(f'/api/orders/{p["id"]}/shipping/select/',
            {"cotacao_id": str(c.pk), "versao_cotacao": 0, "confirmar_total": True, "total_centavos": 12950},
            format="json", HTTP_IDEMPOTENCY_KEY=str(uuid4()))
        self.assertEqual(r.status_code, 409)
        Pedido.objects.filter(pk=p["id"]).update(reserva_expira_em=timezone.now() - timedelta(seconds=1))
        self.assertEqual(self.responder(f, "negociar-cotacao", self.contra(c)).status_code, 409)
        self.assertEqual(EventoNegociacaoFrete.objects.count(), 1)
