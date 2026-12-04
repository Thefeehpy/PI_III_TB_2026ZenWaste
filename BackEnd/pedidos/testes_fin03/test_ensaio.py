from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from decimal import Decimal
import json
from pathlib import Path
import ssl
from tempfile import TemporaryDirectory
from threading import Barrier
from unittest.mock import Mock, patch
from urllib.parse import urlencode
from uuid import uuid4

from django.db import close_old_connections
from django.test import SimpleTestCase, TransactionTestCase, override_settings
from django.utils import timezone

from fretes.models import CotacaoFrete
from fretes.test_integracao import CenarioFretes
from pedidos.ensaio_fin04.servir_orders import conferir_recebedora, ler_autorizacao
from pedidos.fluxo_frete import criar_transporte
from pedidos.models import DespachoPagamento, EventoWebhook, TentativaPagamento
from pedidos.pagamentos.orders.adapter import ConfiguracaoOrders
from pedidos.pagamentos.orders.ensaio import AdapterOrdersEnsaio, AutorizacaoEnsaio
from pedidos.pagamentos.orders.http import ErroOrders
from pedidos.pagamentos.orders.tls import TransporteOrdersTLS
from .fake import HTTPOrdersFake, SEGREDO, TOKEN, assinatura


class ContratoTLS(SimpleTestCase):
    @patch("pedidos.pagamentos.orders.tls.http.client.HTTPSConnection")
    def test_registra_201_mesmo_com_corpo_perdido_e_nunca_repete_post(self, conectar):
        observar = Mock()
        conexao = conectar.return_value
        resposta = conexao.getresponse.return_value
        resposta.status = 201
        resposta.read.side_effect = TimeoutError()
        with self.assertRaises(TimeoutError):
            TransporteOrdersTLS(observar).requisitar(
                "POST", "https://api.mercadopago.com/v1/orders", cabecalhos={}, corpo=b"{}",
                timeout=10, limite_bytes=1024,
            )
        observar.assert_called_once_with(201, "ORDERS_CREDENCIAL_ACEITA")
        conexao.request.assert_called_once()

    @patch("pedidos.pagamentos.orders.tls.http.client.HTTPSConnection")
    def test_invalid_credentials_so_repassa_codigo_fixo(self, conectar):
        observar = Mock()
        resposta = conectar.return_value.getresponse.return_value
        resposta.status = 401
        resposta.read.return_value = b'{"errors":[{"code":"invalid_credentials","message":"valor-ficticio"}]}'
        retorno = TransporteOrdersTLS(observar).requisitar(
            "POST", "https://api.mercadopago.com/v1/orders", cabecalhos={}, corpo=b"{}", timeout=10, limite_bytes=1024,
        )
        observar.assert_called_once_with(401, "ORDERS_INVALID_CREDENTIALS")
        self.assertEqual(retorno.corpo, b"")
        conectar.return_value.request.assert_called_once()

    @patch("pedidos.pagamentos.orders.tls.http.client.HTTPSConnection")
    def test_tls_conexao_fixa_sem_seguir_redirect(self, conectar):
        c = conectar.return_value
        c.getresponse.return_value.status = 302
        c.getresponse.return_value.getheader.return_value = None
        resposta = TransporteOrdersTLS().requisitar(
            "POST", "https://api.mercadopago.com/v1/orders", cabecalhos={}, corpo=b"{}", timeout=10, limite_bytes=16,
        )
        self.assertEqual(resposta.status, 302)
        self.assertEqual(conectar.call_args.args, ("api.mercadopago.com",))
        contexto_tls = conectar.call_args.kwargs["context"]
        self.assertTrue(contexto_tls.check_hostname)
        self.assertEqual(contexto_tls.verify_mode, ssl.CERT_REQUIRED)
        c.request.assert_called_once()
        c.close.assert_called_once()
        c.getresponse.return_value.read.assert_not_called()

    @patch("pedidos.pagamentos.orders.tls.http.client.HTTPSConnection")
    def test_recusa_host_rota_e_resposta_grande(self, conectar):
        transporte = TransporteOrdersTLS()
        opcoes = {"cabecalhos": {}, "corpo": None, "timeout": 10, "limite_bytes": 4}
        for url in ("https://example.test/v1/orders", "https://api.mercadopago.com/v1/orders/qualquer/cancel"):
            with self.assertRaisesMessage(ErroOrders, "ORDERS_REQUISICAO_INVALIDA"):
                transporte.requisitar("GET", url, **opcoes)
        conectar.assert_not_called()
        resposta = conectar.return_value.getresponse.return_value
        resposta.status = 200
        resposta.read.return_value = b"12345"
        with self.assertRaisesMessage(ErroOrders, "ORDERS_TAMANHO_INVALIDO"):
            transporte.requisitar("GET", "https://api.mercadopago.com/v1/orders", **opcoes)
        resposta.read.assert_called_once_with(5)
        conectar.return_value.close.assert_called_once()


class AutorizacaoCredencialEnsaio(SimpleTestCase):
    def test_autorizacao_nao_e_confirmacao_antecipada(self):
        agora = timezone.now()
        dados = {"pedido_id": str(uuid4()), "compradora_id": "11111111", "vendedora_id": "22222222",
                 "conta_compradora_teste": "33333333", "conta_recebedora_teste": "44444444",
                 "aplicacao_id": "55555555", "origem_zenwaste": "https://fin05.example.test",
                 "inicio": agora.isoformat(), "fim": (agora + timedelta(minutes=30)).isoformat(),
                 "registro_painel_teste": "autorizacao-operador", "credencial_teste_orders_confirmada": False}
        with TemporaryDirectory() as pasta:
            manifesto = Path(pasta) / "manifesto.json"
            manifesto.write_text(json.dumps(dados), encoding="utf-8")
            with self.assertRaises(ValueError):
                ler_autorizacao(manifesto)
            dados["verificacao_unica_orders_autorizada"] = True
            manifesto.write_text(json.dumps(dados), encoding="utf-8")
            _, lido = ler_autorizacao(manifesto)
            self.assertIs(lido["credencial_teste_orders_confirmada"], False)
            dados["credencial_teste_orders_confirmada"] = True
            manifesto.write_text(json.dumps(dados), encoding="utf-8")
            with self.assertRaises(ValueError):
                ler_autorizacao(manifesto)

    @patch("pedidos.ensaio_fin04.servir_orders.HTTPSConnection")
    def test_exige_recebedora_id_site_e_tag_de_teste(self, conectar):
        config = ConfiguracaoOrders("empresa-fixture", "44444444", "55555555", TOKEN, SEGREDO)
        resposta = conectar.return_value.getresponse.return_value
        resposta.status = 200
        conta = {"id": 44444444, "site_id": "MLB", "tags": ["test_user"]}
        resposta.read.return_value = json.dumps(conta).encode()
        conferir_recebedora(config)
        self.assertEqual(conectar.call_args.args, ("api.mercadolibre.com",))
        self.assertEqual(conectar.return_value.request.call_args.args, ("GET", "/users/me"))
        for valores in ({"id": 99}, {"site_id": "MLA"}, {"tags": []}):
            resposta.read.return_value = json.dumps({**conta, **valores}).encode()
            with self.assertRaisesMessage(ErroOrders, "FIN05_RECEBEDORA_TESTE_NAO_COMPROVADA"):
                conferir_recebedora(config)


class FluxosEnsaioOrders(CenarioFretes, TransactionTestCase):
    def setUp(self):
        super().setUp()
        self.pedido.situacao = "awaiting_payment"
        self.pedido.modalidade_entrega = "quote"
        self.pedido.save(update_fields=["situacao", "modalidade_entrega"])
        self.reserva.situacao = "pronta"
        self.reserva.save(update_fields=["situacao"])
        criar_transporte(self.pedido, "Destino sintético")
        tr = self.pedido.transporte
        tr.cotacao = CotacaoFrete.objects.create(
            frete=tr.frete, transportadora=self.transportadora, valor=Decimal("125.50"), prazo_dias=2,
        )
        tr.valor_frete, tr.situacao = Decimal("125.50"), "aguardando_pagamento"
        tr.save(update_fields=["cotacao", "valor_frete", "situacao"])
        self.pedido.valor_total = Decimal("145.50")
        self.pedido.save(update_fields=["valor_total"])
        self.psp = HTTPOrdersFake()
        self.host = "fin05.example.test"
        agora = timezone.now()
        autorizacao = AutorizacaoEnsaio(
            self.pedido.pk, str(self.compradora.pk), "33333333", f"https://{self.host}",
            agora - timedelta(seconds=1), agora + timedelta(minutes=20), "registro-sintetico-fin05",
        )
        config = ConfiguracaoOrders(str(self.vendedora.pk), "11111111", "22222222", TOKEN, SEGREDO)
        self.adapter = AdapterOrdersEnsaio(config, self.psp, autorizacao)
        cfg = override_settings(
            DEBUG=False, ALLOWED_HOSTS=[self.host], ROOT_URLCONF="pedidos.pagamentos.orders.rotas_ensaio",
            FIN05_ORDERS_ENSAIO=self.adapter, INTEGRACAO_PAGAMENTO="disabled",
        )
        cfg.enable()
        self.addCleanup(cfg.disable)
        self.http = self.cliente(self.compradora)
        self.endereco = {"secure": True, "HTTP_HOST": self.host}
        self.base = f"/api/orders/{self.pedido.pk}"
        revisao = self.http.get(self.base + "/checkout-review/", **self.endereco)
        self.assertEqual(revisao.status_code, 200)
        self.chave = str(uuid4())
        self.comando = {"finalidade": "material", "snapshot_digest": revisao.json()["snapshot_digest"]}

    def criar(self, chave=None, http=None):
        return (http or self.http).post(self.base + "/checkout/", self.comando, format="json",
            HTTP_IDEMPOTENCY_KEY=chave or self.chave, **self.endereco)

    def status(self):
        return self.http.get(self.base + "/payment-status/?approved=true", **self.endereco).json()

    def sincronizar(self):
        return self.http.post(f"/api/fin05/orders/{self.pedido.pk}/consultar/", **self.endereco)

    def notificar(self, ordem, *, live=False, ts=None):
        cabecalhos, parametros, corpo = assinatura(ordem, ts=ts)
        dados = json.loads(corpo)
        dados["live_mode"] = live
        return self.http.post(
            "/api/fin05/webhook/orders/?" + urlencode(parametros), json.dumps(dados), content_type="application/json",
            HTTP_X_SIGNATURE=cabecalhos["x-signature"], HTTP_X_REQUEST_ID=cabecalhos["x-request-id"], **self.endereco,
        )

    def test_contexto_compra_url_validada_e_status_sem_efeito(self):
        resposta = self.criar()
        self.assertEqual(resposta.status_code, 200, resposta.json())
        self.assertTrue(resposta.json()["redirect_confirmado"])
        self.assertEqual(self.status()["valor_confirmado_centavos"], 0)
        corpo = json.loads(self.psp.chamadas[0][3])
        self.assertEqual(corpo["total_amount"], "20.00")
        self.assertEqual(corpo["config"]["online"]["success_url"], self.adapter.autorizacao.retorno())
        self.assertFalse(corpo["config"]["online"]["retries"]["allowed"])
        self.criar()
        self.assertEqual([req[0] for req in self.psp.chamadas].count("POST"), 1)

    def test_post_concorrente_e_nova_chave_nao_criam_outra_ordem(self):
        barreira = Barrier(2)

        def enviar(_):
            close_old_connections()
            try:
                barreira.wait(timeout=10)
                r = self.criar(http=self.cliente(self.compradora))
                return r.status_code, r.json().get("tentativa_id")
            finally:
                close_old_connections()

        with ThreadPoolExecutor(max_workers=2) as pool:
            respostas = list(pool.map(enviar, range(2)))
        self.assertEqual({t for _, t in respostas}, {str(TentativaPagamento.objects.get().pk)})
        self.assertTrue(all(status in (200, 202) for status, _ in respostas))
        self.assertEqual(self.criar(str(uuid4())).status_code, 409)
        self.assertEqual([req[0] for req in self.psp.chamadas].count("POST"), 1)

    def test_resposta_perdida_requer_consulta_e_preserva_ordem_e_chave(self):
        self.psp.perder_resposta = True
        resposta = self.criar()
        self.assertEqual(resposta.status_code, 202, resposta.json())
        t = TentativaPagamento.objects.get()
        self.assertEqual(self.criar().json()["tentativa_id"], str(t.pk))
        DespachoPagamento.objects.update(proxima_tentativa_em=timezone.now())
        recuperada = self.sincronizar()
        self.assertEqual(recuperada.status_code, 200, recuperada.json())
        self.assertTrue(recuperada.json()["tentativa"]["redirect_confirmado"])
        self.assertEqual([req[0] for req in self.psp.chamadas].count("POST"), 1)
        self.assertEqual(list(self.psp.chaves), [self.chave])

    def test_webhook_aceito_como_sinal_e_pagamento_incompleto_permanece_pendente(self):
        self.assertEqual(self.criar().status_code, 200)
        ordem = next(iter(self.psp.orders))
        self.psp.pagar(ordem)
        self.assertEqual(self.notificar(ordem).status_code, 202)
        self.assertEqual(self.notificar(ordem).status_code, 202)
        self.assertEqual(EventoWebhook.objects.count(), 1)
        self.assertFalse(self.status()["tentativa"]["redirect_confirmado"])
        self.assertEqual(self.sincronizar().status_code, 200)
        self.assertEqual(self.status()["valor_confirmado_centavos"], 0)
        self.assertTrue(self.status()["tentativa"]["conciliacao_pendente"])
        self.assertIsNone(TentativaPagamento.objects.get().confirmacao_id)
        self.pedido.refresh_from_db()
        self.assertFalse(self.pedido.material_cumprido)

    def test_https_escopo_e_assinatura_invalida_fecham_acesso(self):
        self.assertEqual(self.http.get(self.base + "/checkout-review/", HTTP_HOST=self.host).status_code, 404)
        outro = self.cliente(self.terceira)
        self.assertEqual(self.criar(http=outro).status_code, 404)
        self.assertEqual(self.criar().status_code, 200)
        ordem = next(iter(self.psp.orders))
        self.assertEqual(self.notificar(ordem, ts=int(timezone.now().timestamp() * 1000)).status_code, 401)
        self.assertEqual(EventoWebhook.objects.count(), 0)
        self.assertEqual(self.notificar(ordem, live=True).status_code, 401)
        self.assertFalse(self.status()["tentativa"]["redirect_confirmado"])
        self.assertEqual(self.sincronizar().status_code, 409)

    @override_settings(ROOT_URLCONF="pedidos.testes_fin02.urls")
    def test_o_webhook_do_ensaio_nao_existe_na_urlconf_normal(self):
        r = self.http.post("/api/fin05/webhook/orders/", b"{}", content_type="application/json", **self.endereco)
        self.assertEqual(r.status_code, 404)
        self.assertEqual(self.psp.chamadas, [])
