from datetime import timedelta
from decimal import Decimal
from uuid import uuid4
from django.test import TestCase, override_settings
from django.utils import timezone
from empresas.models import Empresa, EmpresaPapel, PapelEmpresa
from fretes.models import Frete, HistoricoFrete
from fretes.test_integracao import CenarioFretes
from pedidos.models import Pedido
from pedidos.test_fluxo_frete import TestesCompraComFrete
from produtos.catalogos import resolver_unidade
from produtos.models import MovimentacaoEstoque
from produtos.disponibilidade import quantidade_comprometida


@override_settings(DEBUG=True, INTEGRACAO_PAGAMENTO="sandbox")
class TestesCotacaoAberta(CenarioFretes, TestCase):
    comprar = TestesCompraComFrete.comprar

    def setUp(self):
        super().setUp()
        self.anuncio.localizacao = "Rua de coleta, 100 - São Paulo/SP"
        self.anuncio.save(update_fields=["localizacao"])

    def criar(self):
        pedido = self.comprar(freightBudget="100.00")
        return pedido, Frete.objects.get(pk=pedido["shipping"]["freightId"])

    def post(self, frete, acao, dados=None, empresa=None, chave=None):
        return self.cliente(empresa or self.vendedora).post(f"/api/fretes/{frete.pk}/{acao}/", dados or {},
            format="json", HTTP_IDEMPOTENCY_KEY=chave or str(uuid4()))

    def portal(self, empresa):
        return self.cliente(empresa).get("/api/fretes/portal-transportadora/?secao=oportunidades")

    def test_confirmacao_simples_publica_para_todas_sem_criar_convites_em_lote(self):
        p, f = self.criar()
        self.assertEqual(self.portal(self.transportadora).data["paginacao"]["total"], 0)
        self.assertEqual(self.cliente(self.transportadora).get(f"/api/fretes/{f.pk}/").status_code, 404)
        r = self.post(f, "confirmar-carga")
        self.assertEqual(r.status_code, 200, r.data)
        f.refresh_from_db()
        self.assertEqual(f.peso_toneladas, Decimal("0.002"))
        self.assertIsNone(f.cubagem_m3)
        self.assertIsNone(f.quantidade_volumes)
        self.assertEqual(f.convites.count(), 0)
        for transportadora in (self.transportadora, self.concorrente):
            resposta = self.portal(transportadora)
            self.assertEqual(resposta.data["paginacao"]["total"], 1)
            self.assertTrue(resposta.data["resultados"][0]["pode_enviar_cotacao"])
        self.assertEqual(self.cliente(self.terceira).get(f"/api/fretes/{f.pk}/").status_code, 404)

    def test_transportadora_cadastrada_depois_tambem_encontra_a_oportunidade(self):
        p, f = self.criar(); self.assertEqual(self.post(f, "confirmar-carga").status_code, 200)
        # Não há limite herdado dos 50 convites do fluxo anterior.
        papel = PapelEmpresa.objects.get(codigo="transportadora")
        novas = Empresa.objects.bulk_create([Empresa(cnpj=f"{100+i:014d}", razao_social=f"Transportadora nova {i}",
            telefone_whatsapp=f"1200000{i:04d}", email=f"nova-{i}@example.test", senha="sem-login") for i in range(55)])
        EmpresaPapel.objects.bulk_create([EmpresaPapel(empresa=e, papel=papel) for e in novas])
        self.assertEqual(self.portal(novas[-1]).data["paginacao"]["total"], 1)
        self.assertEqual(f.convites.count(), 0)

    def test_propostas_e_historico_continuam_privados_entre_transportadoras(self):
        p, f = self.criar(); self.post(f, "confirmar-carga")
        self.assertEqual(self.post(f, "enviar-cotacao", {"valor": "90.00", "prazo_dias": 2}, self.transportadora).status_code, 200)
        self.assertEqual(f.convites.count(), 1)
        resposta = self.cliente(self.concorrente).get(f"/api/fretes/{f.pk}/")
        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta.data["cotacoes"], [])
        self.assertFalse(any(e["tipo"] == "enviar-cotacao" for e in resposta.data["historico"]))
        self.assertEqual(self.post(f, "enviar-cotacao", {"valor": "95", "prazo_dias": 3}, self.concorrente).status_code, 200)
        self.assertEqual(f.cotacoes.count(), 2)

    def test_recusa_notifica_compradora_libera_reserva_e_preserva_estoque(self):
        p, f = self.criar()
        self.assertEqual(quantidade_comprometida(self.produto.pk), Decimal("2"))
        chave = str(uuid4())
        for _ in range(2):
            r = self.post(f, "recusar-carga", {"motivo": "Material indisponível para coleta."}, chave=chave)
            self.assertEqual(r.status_code, 200, r.data)
        pedido = Pedido.objects.get(pk=p["id"])
        self.assertEqual(pedido.situacao, "canceled")
        self.assertEqual(pedido.reserva.situacao, "cancelada")
        self.assertEqual(quantidade_comprometida(self.produto.pk), 0)
        self.produto.refresh_from_db(); self.assertEqual(self.produto.quantidade, Decimal("100"))
        self.assertEqual(MovimentacaoEstoque.objects.count(), 0)
        self.assertEqual(HistoricoFrete.objects.filter(frete=f, acao="recusar-carga").count(), 1)
        resposta = self.cliente(self.compradora).get(f'/api/orders/{p["id"]}/')
        self.assertEqual(resposta.data["shipping"]["loadRejectionReason"], "Material indisponível para coleta.")
        self.assertEqual(self.portal(self.transportadora).data["paginacao"]["total"], 0)

    def test_somente_vendedora_pode_confirmar_ou_recusar(self):
        p, f = self.criar()
        for empresa in (self.compradora, self.transportadora, self.terceira):
            for acao, dados in (("confirmar-carga", {}), ("recusar-carga", {"motivo": "teste"})):
                self.assertIn(self.post(f, acao, dados, empresa).status_code, (403, 404))
        self.assertEqual(self.post(f, "recusar-carga", {"motivo": " "}).status_code, 400)

    def test_confirmacao_idempotente_e_expiracao_impede_decisao(self):
        p, f = self.criar(); chave = str(uuid4())
        for _ in range(2): self.assertEqual(self.post(f, "confirmar-carga", chave=chave).status_code, 200)
        self.assertEqual(HistoricoFrete.objects.filter(frete=f, acao="confirmar-carga").count(), 1)
        self.assertEqual(self.post(f, "recusar-carga", {"motivo": "tarde"}).status_code, 409)
        Pedido.objects.filter(pk=p["id"]).update(reserva_expira_em=timezone.now()-timedelta(seconds=1))
        self.assertEqual(self.portal(self.transportadora).data["paginacao"]["total"], 0)
        self.assertEqual(self.post(f, "enviar-cotacao", {"valor": "100", "prazo_dias": 1}, self.transportadora).status_code, 404)

    def test_dados_minimos_so_sao_exigidos_quando_ausentes(self):
        self.anuncio.localizacao = ""; self.anuncio.save(update_fields=["localizacao"])
        self.produto.unidade_medida = resolver_unidade("un"); self.produto.save(update_fields=["unidade_medida"])
        p, f = self.criar()
        self.assertEqual(self.post(f, "confirmar-carga").status_code, 400)
        self.assertEqual(self.post(f, "confirmar-carga", {"origem": "Rua 100"}).status_code, 400)
        r = self.post(f, "confirmar-carga", {"origem": "Rua 100", "peso_toneladas": "0.020"})
        self.assertEqual(r.status_code, 200, r.data)
        f.refresh_from_db(); self.assertEqual(f.peso_toneladas, Decimal("0.020"))

    def test_empresa_comercial_mesmo_com_papel_de_transportadora_nao_cota_proprio_frete(self):
        papel = PapelEmpresa.objects.get(codigo="transportadora")
        for empresa in (self.vendedora, self.compradora): EmpresaPapel.objects.create(empresa=empresa, papel=papel)
        p, f = self.criar(); self.post(f, "confirmar-carga")
        for empresa in (self.vendedora, self.compradora):
            self.assertEqual(self.portal(empresa).data["paginacao"]["total"], 0)
            self.assertEqual(self.post(f, "enviar-cotacao", {"valor": "100", "prazo_dias": 1}, empresa).status_code, 403)
