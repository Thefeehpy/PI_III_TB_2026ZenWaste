from datetime import datetime, date, timedelta, timezone as fuso
from unittest.mock import patch
from decimal import Decimal
from uuid import uuid4
from django.test import TestCase, override_settings
from django.utils import timezone
from fretes.test_integracao import CenarioFretes
from pedidos.models import Pedido, TentativaPagamento, EventoAgendamentoColeta
from produtos.disponibilidade import quantidade_comprometida
from produtos.models import MovimentacaoEstoque
from fretes.models import Frete
from mtr.models import RascunhoMTR


@override_settings(DEBUG=True, INTEGRACAO_PAGAMENTO="sandbox", MINUTOS_RESERVA_PEDIDO=15)
class TestesAgendamentoColeta(CenarioFretes, TestCase):
    def test_data_civil_e_limite_do_dia_usam_brasilia_mesmo_com_servidor_utc(self):
        from pedidos.coleta import hoje_coleta, fim_do_dia
        from pedidos.serializers import validar_data_coleta
        with patch("django.utils.timezone.now", return_value=datetime(2026, 11, 29, 1, 30, tzinfo=fuso.utc)):
            self.assertEqual(hoje_coleta(), date(2026, 11, 28))
            self.assertEqual(validar_data_coleta(date(2026, 11, 28)), date(2026, 11, 28))
        self.assertEqual(fim_do_dia(date(2026, 11, 28)).astimezone(fuso.utc), datetime(2026, 11, 29, 3, tzinfo=fuso.utc))

    def nova_compra(self, **campos):
        dados = {"listingId": self.anuncio.pk, "quantity": "2.000", "fulfillment": "pickup",
                 "pickupDate": (timezone.localdate() + timedelta(days=2)).isoformat(),
                 "buyer": {"name": self.compradora.razao_social, "email": self.compradora.email,
                           "document": self.compradora.cnpj, "phone": self.compradora.telefone_whatsapp}, **campos}
        return self.cliente(self.compradora).post("/api/orders/", dados, format="json", HTTP_IDEMPOTENCY_KEY=str(uuid4()))

    def novo(self):
        r = self.nova_compra()
        self.assertEqual(r.status_code, 201, r.data)
        return r.data

    def decidir(self, p, approve=True, *, empresa=None, chave=None, version=None, reason="Não há equipe neste dia"):
        return self.cliente(empresa or self.vendedora).post(f'/api/orders/{p["id"]}/pickup/decision/',
            {"approve": approve, "version": version or p["pickup"]["version"], "reason": reason},
            format="json", HTTP_IDEMPOTENCY_KEY=chave or str(uuid4()))

    def propor(self, p, **dados):
        return self.cliente(self.compradora).post(f'/api/orders/{p["id"]}/pickup/propose/',
            {"date": (timezone.localdate()+timedelta(days=3)).isoformat(), "version": p["pickup"]["version"], **dados},
            format="json", HTTP_IDEMPOTENCY_KEY=str(uuid4()))

    def pix(self, p):
        return self.cliente(self.compradora).post(f'/api/orders/{p["id"]}/pix/', {}, format="json", HTTP_IDEMPOTENCY_KEY=str(uuid4()))

    def test_exige_data_valida_inclusive_quando_modalidade_omitida(self):
        for data in (None, "2000-01-01", "2026-99-99"):
            r = self.nova_compra(pickupDate=data)
            self.assertEqual(r.status_code, 400, r.data)
        self.assertEqual(self.nova_compra(fulfillment=None).status_code, 400)
        self.assertEqual(Pedido.objects.count(), 1)  # somente o pedido legado da fixture

    def test_reserva_24h_sem_transportadora_frete_ou_mtr(self):
        p = self.novo()
        self.assertEqual(p["pickup"]["status"], "pending")
        self.assertNotIn("shipping", p)
        pedido = Pedido.objects.get(pk=p["id"])
        self.assertGreater(pedido.reserva_expira_em, timezone.now()+timedelta(hours=23))
        self.assertEqual(quantidade_comprometida(self.produto.pk), Decimal("2.000"))
        self.assertFalse(Frete.objects.exists())
        self.assertFalse(RascunhoMTR.objects.exists())
        self.assertEqual(EventoAgendamentoColeta.objects.filter(pedido=pedido).count(), 1)

    def test_somente_vendedora_correta_ve_e_decide_sem_acesso_da_transportadora(self):
        p = self.novo()
        for empresa in (self.compradora, self.transportadora, self.terceira):
            r = self.cliente(empresa).get("/api/orders/pickup-requests/")
            self.assertEqual(r.data["items"], [])
            self.assertEqual(self.decidir(p, empresa=empresa).status_code, 404)
        r = self.cliente(self.vendedora).get("/api/orders/pickup-requests/")
        self.assertEqual([v["id"] for v in r.data["items"]], [p["id"]])
        self.assertEqual(self.cliente().get("/api/orders/pickup-requests/").status_code, 401)

    def test_bloqueia_pix_e_cartao_antes_da_aprovacao(self):
        p = self.novo()
        self.assertEqual(self.pix(p).status_code, 409)
        r = self.cliente(self.compradora).post(f'/api/orders/{p["id"]}/payments/',
            {"method": "credit", "token": "demo_approved_fixture", "installments": 1}, format="json", HTTP_IDEMPOTENCY_KEY=str(uuid4()))
        self.assertEqual(r.status_code, 409, r.data)
        self.assertFalse(TentativaPagamento.objects.exists())

    def test_recusa_exige_motivo_e_nova_data_volta_para_aprovacao(self):
        p = self.novo()
        self.assertEqual(self.decidir(p, False, reason="").status_code, 400)
        r = self.decidir(p, False)
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data["pickup"]["status"], "rejected")
        self.assertEqual(self.pix(p).status_code, 409)
        p = r.data
        r = self.propor(p)
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data["pickup"]["status"], "pending")
        self.assertEqual(r.data["pickup"]["rejectionReason"], "")
        self.assertEqual(self.pix(p).status_code, 409)

    def test_aprovacao_idempotente_nao_duplica_reserva_e_so_entao_paga(self):
        p = self.novo(); chave = str(uuid4())
        r = self.decidir(p, chave=chave)
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(self.decidir(p, chave=chave).status_code, 200)
        self.assertEqual(self.decidir(p, False, chave=chave).status_code, 409)
        pedido = Pedido.objects.get(pk=p["id"])
        self.assertLessEqual(pedido.reserva_expira_em, timezone.now()+timedelta(minutes=16))
        self.assertEqual(pedido.eventos_coleta.count(), 2)
        self.assertEqual(quantidade_comprometida(self.produto.pk), Decimal("2.000"))
        self.assertEqual(self.pix(p).status_code, 200)
        dados_vendedora = self.cliente(self.vendedora).get("/api/orders/pickup-requests/").data["items"][0]
        self.assertNotIn("pix", dados_vendedora)
        self.assertNotIn("card", dados_vendedora)
        self.assertEqual(self.propor(r.data).status_code, 409)  # Pix já iniciado
        pago = self.cliente(self.compradora).post(f'/api/orders/{p["id"]}/sandbox-result/', {"result": "paid"}, format="json")
        self.assertEqual(pago.status_code, 200, pago.data)
        self.produto.refresh_from_db()
        self.assertEqual(self.produto.quantidade, Decimal("98.000"))
        self.assertEqual(MovimentacaoEstoque.objects.count(), 1)
        self.assertFalse(Frete.objects.exists())

    def test_nova_proposta_invalida_aprovacao_e_resposta_desatualizada(self):
        p = self.novo(); aprovado = self.decidir(p).data
        r = self.propor(aprovado)
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(self.decidir(p).status_code, 409)
        self.assertEqual(self.pix(p).status_code, 409)
        self.assertEqual(self.decidir(r.data).status_code, 200)

    def test_expiracao_cancelamento_e_renegociacao_nao_prorrogam_indefinidamente(self):
        p = self.novo()
        Pedido.objects.filter(pk=p["id"]).update(criado_em=timezone.now()-timedelta(hours=25))
        self.assertEqual(self.propor(p).status_code, 409)
        Pedido.objects.filter(pk=p["id"]).update(reserva_expira_em=timezone.now()-timedelta(seconds=1))
        self.assertEqual(self.decidir(p).status_code, 409)
        self.assertEqual(quantidade_comprometida(self.produto.pk), 0)
        p = self.novo()
        self.cliente(self.compradora).post(f'/api/orders/{p["id"]}/cancel/', {}, format="json")
        self.assertEqual(self.decidir(p).status_code, 409)
        self.assertEqual(quantidade_comprometida(self.produto.pk), 0)

    def test_pedido_legado_permanece_sem_agendamento(self):
        self.pedido.situacao = "awaiting_payment"
        self.pedido.save(update_fields=["situacao"])
        r = self.pix({"id": str(self.pedido.pk)})
        self.assertEqual(r.status_code, 200, r.data)
        self.assertNotIn("pickup", r.data)
