from copy import deepcopy
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import json
import uuid

from django.http import QueryDict
from django.test import SimpleTestCase
from pedidos.financeiro import (ContextoFinanceiro, FinalidadeFinanceira, ObrigacaoFinanceira,
    RecebedorAutorizado, SituacaoFinanceira)
from pedidos.pagamentos.contratos import ErroFIN02, validar_adapter
from pedidos.pagamentos.orders.adapter import AdapterOrdersSimulado, ConfiguracaoOrders, centavos
from pedidos.pagamentos.orders.assinatura import verificar_notificacao
from pedidos.pagamentos.orders.http import ClienteOrders, ErroOrders, RespostaHTTP, json_limitado
from .fake import HTTPOrdersFake, ORDER, SEGREDO, TOKEN, assinatura


class ContratoOrders(SimpleTestCase):
    def setUp(self):
        self.http = HTTPOrdersFake()
        self.config = ConfiguracaoOrders("vendedora-sintetica", "11111111", "22222222", TOKEN, SEGREDO)
        obrigacao = ObrigacaoFinanceira.material(pedido_id="pedido-1", compradora_id="compradora-1",
            vendedora_id="vendedora-sintetica", quantidade=Decimal("2.345"), preco_unitario=Decimal("12.34"))
        self.c = ContextoFinanceiro(obrigacao, RecebedorAutorizado("vendedora-sintetica", FinalidadeFinanceira.MATERIAL,
            self.config.proveniencia), "tentativa-1", "fin03-referencia-1", str(uuid.uuid4()),
            datetime.now(timezone.utc)+timedelta(minutes=30))
        self.adapter = AdapterOrdersSimulado(self.config, self.http, resolver_order=lambda c: None)

    def criar(self):
        return self.adapter.criar_sessao(self.c)

    def test_criacao_online_manual_um_lote_material_centavos_sem_frete(self):
        sessao = self.criar()
        metodo, url, headers, corpo = self.http.chamadas[0]
        dados = json.loads(corpo)
        self.assertEqual((metodo, url), ("POST", "https://api.mercadopago.com/v1/orders"))
        self.assertEqual(dados["processing_mode"], "manual")
        self.assertEqual(dados["type"], "online")
        self.assertEqual(dados["total_amount"], "28.94")
        self.assertEqual(dados["items"], [{"title": "Lote de material ZenWaste", "quantity": 1, "unit_price": "28.94"}])
        self.assertEqual(headers["X-Idempotency-Key"], self.c.chave_idempotencia)
        self.assertEqual(dados["external_reference"], self.c.referencia_externa)
        self.assertNotIn("payer", dados)
        self.assertNotIn("marketplace_fee", dados)
        self.assertNotIn("privado", repr(sessao))
        self.assertTrue(sessao.checkout_url.startswith("https://www.mercadopago.com.br/checkout/"))

    def test_replay_preserva_corpo_chave_e_unica_order(self):
        a, b = self.criar(), self.criar()
        self.assertEqual(a.recurso, b.recurso)
        self.assertEqual(len(self.http.orders), 1)
        self.assertEqual(self.http.chamadas[0], self.http.chamadas[1])

    def test_resposta_perdida_recupera_por_get_sem_segundo_post(self):
        self.http.perder_resposta = True
        with self.assertRaisesMessage(ErroOrders, "INDETERMINADO"):
            self.criar()
        recuperada = self.adapter.recuperar_sessao(self.c)
        self.assertEqual(recuperada.recurso.identificador, next(iter(self.http.orders)))
        self.assertEqual([r[0] for r in self.http.chamadas], ["POST", "GET", "GET"])
        self.assertNotIn("privado", repr(recuperada))

    def test_busca_vazia_nao_autoriza_recriar_nem_trocar_chave(self):
        with self.assertRaisesMessage(ErroOrders, "RECUPERACAO_PENDENTE"):
            self.adapter.recuperar_sessao(self.c)
        self.assertTrue(all(r[0] == "GET" for r in self.http.chamadas))

    def test_paginacao_incompleta_nao_reutiliza_resultado_parcial(self):
        self.criar()
        o = next(iter(self.http.orders.values()))
        for paging in (None, {"total": "2"}, {"total": "1", "total_pages": "2"}, {"total": "1", "offset": "1"}):
            with self.subTest(paging=paging):
                self.http.respostas = [RespostaHTTP(200, json.dumps({"data": [o], "paging": paging}).encode())]
                with self.assertRaisesMessage(ErroOrders, "BUSCA_INCOMPLETA"):
                    self.adapter.recuperar_sessao(self.c)

    def test_order_vinculada_consulta_id_original_sem_busca(self):
        s = self.criar()
        outro = AdapterOrdersSimulado(self.config, self.http, resolver_order=lambda c: s.recurso.identificador)
        consulta = outro.consultar(self.c)
        self.assertEqual(self.http.chamadas[-1][1], "https://api.mercadopago.com/v1/orders/"+s.recurso.identificador)
        self.assertEqual(consulta.recurso_origem, s.recurso)

    def test_processed_consultado_preserva_observacao_mas_provas_ficam_pendentes(self):
        s = self.criar()
        self.http.pagar(s.recurso.identificador)
        consulta = self.adapter.consultar(self.c)
        self.assertEqual(consulta.observacao.situacao, SituacaoFinanceira.CONFIRMADO)
        self.assertEqual(consulta.observacao.recurso.tipo.value, "payment")
        self.assertEqual(consulta.observacao.valor_centavos, 2894)
        self.assertEqual(consulta.pagadora_id, "")
        self.assertFalse(consulta.completo)
        self.assertIn("AMBIENTE_A_CONFIRMAR_FIN05", consulta.pendencias)
        self.assertIsNone(self.adapter.consultar_situacao(self.c).confirmacao)

    def test_divergencias_de_valor_moeda_referencia_recebedora_aplicacao_ambiente_e_variante(self):
        self.criar()
        original = deepcopy(next(iter(self.http.orders.values())))
        alteracoes = [{"total_amount": "28.95"}, {"currency": "USD"}, {"external_reference": "outra"},
            {"user_id": "33333333"}, {"integration_data": {"application_id": "33333333"}},
            {"live_mode": True}, {"live_mode": "false"}, {"processing_mode": "automatic"}, {"type": "qr"}]
        for alteracao in alteracoes:
            with self.subTest(alteracao=alteracao):
                self.http.orders[original["id"]] = {**original, **alteracao}
                with self.assertRaises(ErroOrders):
                    self.adapter.consultar(self.c)

    def test_identidade_get_diferente_da_order_vinculada_e_recusada(self):
        s = self.criar()
        consulta = deepcopy(self.http.orders[s.recurso.identificador])
        consulta["id"] = "ORDTST000000000000000000000999"
        self.http.respostas = [RespostaHTTP(200, json.dumps(consulta).encode())]
        adapter = AdapterOrdersSimulado(self.config, self.http, resolver_order=lambda c: s.recurso.identificador)
        with self.assertRaisesMessage(ErroOrders, "RECURSO_DIVERGENTE"):
            adapter.consultar(self.c)

    def test_busca_e_get_devem_concordar_sobre_mesma_identidade(self):
        self.criar()
        original = deepcopy(next(iter(self.http.orders.values())))
        outro = {**original, "id": "ORDTST000000000000000000000999"}
        self.http.respostas = [RespostaHTTP(200, json.dumps({"data": [original], "paging": {"total": "1"}}).encode()),
            RespostaHTTP(200, json.dumps(outro).encode())]
        with self.assertRaisesMessage(ErroOrders, "RECURSO_DIVERGENTE"):
            self.adapter.recuperar_sessao(self.c)

    def test_valor_pago_parcial_ou_soma_de_tentativas_nao_confirma(self):
        s = self.criar()
        self.http.pagar(s.recurso.identificador)
        o = self.http.orders[s.recurso.identificador]
        original = deepcopy(o)
        for alterar in (lambda d: d.update(total_paid_amount="0.00"),
                lambda d: d["transactions"]["payments"][0].update(paid_amount="28.93"),
                lambda d: d["transactions"]["payments"].append(deepcopy(d["transactions"]["payments"][0])),
                lambda d: d.update(transactions=[])):
            d = deepcopy(original)
            alterar(d)
            self.http.orders[s.recurso.identificador] = d
            with self.assertRaises(ErroOrders):
                self.adapter.consultar(self.c)

    def test_status_desconhecido_estorno_e_contestacao_nao_promovem_confirmacao(self):
        s = self.criar()
        o = self.http.orders[s.recurso.identificador]
        for status, detalhe in (("novo", "desconhecido"), ("refunded", "refunded"), ("processed", "partially_refunded"), ("charged_back", "charged_back")):
            o.update(status=status, status_detail=detalhe)
            consulta = self.adapter.consultar(self.c)
            self.assertEqual(consulta.observacao.situacao, SituacaoFinanceira.INDETERMINADO)
            self.assertFalse(consulta.completo)

    def test_timeout_429_5xx_401_404_erros_sanitizados_sem_retry_interno(self):
        for resposta, codigo in ((TimeoutError("segredo privado"), "INDETERMINADO"),
                (RuntimeError("segredo privado"), "TRANSPORTE"), (RespostaHTTP(429, b"privado", {"Retry-After": "120"}), "LIMITE"),
                (RespostaHTTP(503, b"privado"), "INDISPONIVEL"), (RespostaHTTP(401, b"privado"), "NAO_AUTORIZADO"),
                (RespostaHTTP(404, b"privado"), "NAO_ENCONTRADO")):
            with self.subTest(codigo=codigo):
                n = len(self.http.chamadas)
                self.http.respostas = [resposta]
                with self.assertRaisesMessage(ErroOrders, codigo) as erro:
                    self.criar()
                self.assertEqual(len(self.http.chamadas), n+1)
                self.assertNotIn("privado", str(erro.exception))
                if isinstance(resposta, RespostaHTTP) and resposta.status == 429:
                    self.assertEqual(erro.exception.aguardar_segundos, 120)

    def test_json_duplicado_nao_finito_tamanho_e_corpo_invalido(self):
        for corpo in (b'{"id":1,"id":2}', b'{"a":NaN}', b'[]', b'X'*262145, b'\xff'):
            with self.assertRaises(ErroOrders):
                json_limitado(corpo)
        for valor in (1.23, "NaN", "Infinity", "-1.00", "1.001", "1e3"):
            with self.assertRaises(ErroOrders):
                centavos(valor)

    def test_url_redirect_oficial_https_mesma_order_sem_segredos(self):
        self.criar()
        original = deepcopy(next(iter(self.http.orders.values())))
        for url in ("https://evil.example/checkout/", "http://www.mercadopago.com.br/checkout/", "javascript:alert(1)",
                "https://www.mercadopago.com.br:444/checkout/", "https://usuario@www.mercadopago.com.br/checkout/",
                "https://www.mercadopago.com.br/checkout/?order_id=outro"):
            with self.assertRaises(ErroOrders):
                self.adapter._sessao({**original, "checkout_url": url}, self.c)

    def test_bloqueia_transporte_real_origem_arbitraria_frete_e_chave_invalida(self):
        self.http.sem_rede = False
        with self.assertRaisesMessage(ErroOrders, "SIMULADO"):
            AdapterOrdersSimulado(self.config, self.http)
        self.http.sem_rede = True
        with self.assertRaisesMessage(ErroOrders, "ORIGEM"):
            ClienteOrders(self.http, TOKEN, origem="https://evil.example")
        with self.assertRaises(ErroFIN02):
            self.adapter.criar_sessao(replace(self.c, chave_idempotencia="nao-uuid"))
        self.assertEqual(self.http.chamadas, [])
        with self.assertRaises(ErroFIN02):
            validar_adapter(type("Impostor", (), {"modo": "MERCADO_PAGO_HOMOLOG", "sem_rede": True})())
        self.assertNotIn(TOKEN, repr(self.config))
        self.assertNotIn(SEGREDO, repr(self.config))

    def test_cancelamento_nao_dispara_http(self):
        with self.assertRaisesMessage(ErroOrders, "FORA_DO_ESCOPO"):
            self.adapter.cancelar_sessao(self.c)
        self.assertEqual(self.http.chamadas, [])

    def test_assinatura_valida_preserva_id_e_ignora_status_monetario_do_body(self):
        headers, query, body = assinatura()
        sinal = verificar_notificacao(headers, query, body, SEGREDO)
        self.assertEqual(sinal.recurso_id, ORDER)
        self.assertEqual(sinal.evento_id, "evento-1")

    def test_vetor_fixo_conferido_contra_sdk_oficial(self):
        h = {"x-request-id": "fixture-request-1", "x-signature":
            "ts=1800000000,v1=a2fcfaf6cc7d638718d7328c5642ac6eb4534374ed03f4c6b1d6f159942bb9ea"}
        q = {"data.id": ORDER, "type": "order"}
        b = ('{"type":"order","data":{"id":"'+ORDER+'"}}').encode()
        self.assertEqual(verificar_notificacao(h, q, b, SEGREDO, agora=1800000000).recurso_id, ORDER)

    def test_assinatura_id_case_sensitive_timestamp_segundos_e_tolerancia(self):
        headers, query, body = assinatura()
        with self.assertRaisesMessage(ErroOrders, "ASSINATURA_INVALIDA"):
            verificar_notificacao(headers, {**query, "data.id": ORDER.lower().replace("ord", "ORD", 1)}, body, SEGREDO)
        headers, query, body = assinatura(ts=1_800_000_000)
        verificar_notificacao(headers, query, body, SEGREDO, agora=1_800_000_300)
        with self.assertRaisesMessage(ErroOrders, "EXPIRADA"):
            verificar_notificacao(headers, query, body, SEGREDO, agora=1_800_000_301)
        headers, query, body = assinatura(ts=1_800_000_000_000)
        with self.assertRaisesMessage(ErroOrders, "INVALIDA"):
            verificar_notificacao(headers, query, body, SEGREDO)

    def test_assinatura_invalida_duplicada_id_divergente_e_query_repetida(self):
        h, q, b = assinatura()
        for headers, query, body in (({}, q, b), ({**h, "x-request-id": "outro"}, q, b),
                ({**h, "x-signature": h["x-signature"]+",ts=1800000000"}, q, b),
                (h, q, b'{"type":"order","data":{"id":"OUTRO"}}'),
                (h, QueryDict(f"type=order&data.id={ORDER}&data.id={ORDER}"), b),
                (h, {**q, "type": "merchant_order"}, b)):
            with self.assertRaises(ErroOrders):
                verificar_notificacao(headers, query, body, SEGREDO)
