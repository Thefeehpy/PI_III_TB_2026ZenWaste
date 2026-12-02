from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import timedelta
from decimal import Decimal
import json
from threading import Barrier
import uuid

from django.db import close_old_connections, connection, transaction, IntegrityError
from django.test import TransactionTestCase, override_settings
from django.utils import timezone
import psycopg2

from fretes.test_integracao import CenarioFretes
from pedidos.models import (DespachoPagamento, EventoWebhook, ObrigacaoPagamento, RecursoPagamento,
    RegistroFinanceiro, TentativaPagamento, EfeitoComercialPagamento)
from pedidos.pagamentos.conciliacao import conciliar_consulta
from pedidos.pagamentos.consultas import FonteFinanceiraPersistida
from pedidos.pagamentos.contratos import ErroFIN02, contexto
from pedidos.pagamentos.despacho import executar_despacho
from pedidos.pagamentos.efeitos import aplicar_material
from pedidos.pagamentos.inbox import processar_notificacao, receber_notificacao
from pedidos.pagamentos.persistencia import criar_intencao
from pedidos.pagamentos.recuperacao import recuperar_pendencias
from pedidos.pagamentos.orders.adapter import AdapterOrdersSimulado, ConfiguracaoOrders
from pedidos.pagamentos.orders.http import RespostaHTTP
from produtos.models import MovimentacaoEstoque
from .fake import HTTPOrdersFake, ORDER, TOKEN, SEGREDO, assinatura, fixture_order


@override_settings(DEBUG=True, INTEGRACAO_PAGAMENTO="sandbox")
class FluxosOrders(CenarioFretes, TransactionTestCase):
    def setUp(self):
        super().setUp()
        self.pedido.situacao = "awaiting_payment"
        self.pedido.save(update_fields=["situacao"])
        self.reserva.situacao = "pronta"
        self.reserva.save(update_fields=["situacao"])
        self.http = HTTPOrdersFake()
        self.config = ConfiguracaoOrders(str(self.vendedora.pk), "11111111", "22222222", TOKEN, SEGREDO)
        self.adapter = AdapterOrdersSimulado(self.config, self.http)
        self.chave = str(uuid.uuid4())

    def intencao(self, chave=None):
        return criar_intencao(self.pedido.pk, self.compradora, chave or self.chave,
            modo="MERCADO_PAGO_HOMOLOG", adapter=self.adapter)

    def enviar(self):
        t = self.intencao()
        executar_despacho(t.pk, self.adapter)
        t.refresh_from_db()
        return t

    def order(self, t):
        return RecursoPagamento.objects.get(tentativa=t, tipo="order").identificador

    def test_intencao_homolog_congela_namespace_sem_http_e_preserva_mock(self):
        t = self.intencao()
        self.assertEqual(self.intencao().pk, t.pk)
        self.assertEqual((t.provedor, t.ambiente, t.modo), ("mercado_pago", "homologacao", "MERCADO_PAGO_HOMOLOG"))
        self.assertEqual(t.valor_centavos, 2000)
        self.assertEqual(t.contexto_sha256, contexto(t).digest)
        self.assertEqual(self.http.chamadas, [])
        self.assertEqual(DespachoPagamento.objects.get().estado, "novo")

    def test_recebedora_errada_rollback_e_modos_sem_capacidade_continuam_fechados(self):
        for modo in ("MERCADO_PAGO_HOMOLOG", "MERCADO_PAGO_PROD", "producao"):
            with self.assertRaises(ErroFIN02):
                criar_intencao(self.pedido.pk, self.compradora, self.chave, modo=modo)
        self.adapter = AdapterOrdersSimulado(replace(self.config, empresa_recebedora_id=str(self.terceira.pk)), self.http)
        with self.assertRaisesMessage(ErroFIN02, "RECEBEDORA_NAO_AUTORIZADA"):
            self.intencao()
        self.assertFalse(ObrigacaoPagamento.objects.exists())
        self.assertFalse(TentativaPagamento.objects.exists())

    def test_chave_invalida_recusada_antes_de_gravar_obrigacao(self):
        with self.assertRaisesMessage(ErroFIN02, "CHAVE_UUID_INVALIDA"):
            self.intencao("chave-invalida")
        self.assertFalse(ObrigacaoPagamento.objects.exists())
        self.assertFalse(TentativaPagamento.objects.exists())

    def test_concorrencia_preserva_uma_intencao_e_chave(self):
        barreira = Barrier(2)
        def worker(_):
            close_old_connections()
            try:
                barreira.wait(timeout=10)
                return self.intencao().pk
            finally:
                close_old_connections()
        with ThreadPoolExecutor(max_workers=2) as executor:
            ids = list(executor.map(worker, range(2)))
        self.assertEqual(ids[0], ids[1])
        self.assertEqual(TentativaPagamento.objects.count(), 1)

    def test_http_observa_intencao_e_lease_commitadas_em_outra_conexao(self):
        t = self.intencao()
        def verificar(metodo, url, corpo):
            self.assertFalse(connection.in_atomic_block)
            if metodo == "POST":
                with psycopg2.connect(dbname=connection.settings_dict["NAME"], user="fin03_owner", host="127.0.0.1", port=55477) as conn:
                    with conn.cursor() as cursor:
                        cursor.execute("SELECT estado FROM pedidos_despachopagamento WHERE tentativa_id=%s", (str(t.pk),))
                        self.assertEqual(cursor.fetchone(), ("enviando",))
        self.http.antes_http = verificar
        executar_despacho(t.pk, self.adapter)
        self.assertEqual(DespachoPagamento.objects.get().estado, "concluido")
        self.assertEqual(RecursoPagamento.objects.get().tipo, "order")

    def test_dois_workers_despacham_no_maximo_um_post(self):
        t = self.intencao()
        barreira = Barrier(2)
        def worker(_):
            close_old_connections()
            try:
                barreira.wait(timeout=10)
                try:
                    executar_despacho(t.pk, self.adapter)
                    return "OK"
                except ErroFIN02 as erro:
                    return erro.codigo
            finally:
                close_old_connections()
        with ThreadPoolExecutor(max_workers=2) as executor:
            resultados = list(executor.map(worker, range(2)))
        self.assertIn("OK", resultados)
        self.assertEqual(len(self.http.orders), 1)
        self.assertEqual(len([r for r in self.http.chamadas if r[0] == "POST"]), 1)

    def test_resposta_perdida_novo_adapter_recupera_mesma_order_por_referencia(self):
        t = self.intencao()
        c = contexto(t)
        self.http.perder_resposta = True
        with self.assertRaisesMessage(ErroFIN02, "INDETERMINADO"):
            executar_despacho(t.pk, self.adapter)
        self.assertEqual(len(self.http.orders), 1)
        self.assertFalse(RecursoPagamento.objects.exists())
        outro = AdapterOrdersSimulado(self.config, self.http)
        executar_despacho(t.pk, outro, agora=timezone.now()+timedelta(seconds=5))
        t.refresh_from_db()
        self.assertEqual(contexto(t), c)
        self.assertEqual(len([r for r in self.http.chamadas if r[0] == "POST"]), 1)
        self.assertEqual(self.order(t), next(iter(self.http.orders)))

    def test_ausencia_em_busca_nao_autoriza_novo_post_ou_tentativa(self):
        t = self.intencao()
        self.http.respostas = [TimeoutError("segredo privado")]
        with self.assertRaises(ErroFIN02):
            executar_despacho(t.pk, self.adapter)
        for segundos in (5, 15):
            with self.assertRaisesMessage(ErroFIN02, "RECUPERACAO_PENDENTE"):
                executar_despacho(t.pk, self.adapter, agora=timezone.now()+timedelta(seconds=segundos))
        with self.assertRaisesMessage(ErroFIN02, "REVISAO_MANUAL"):
            executar_despacho(t.pk, self.adapter, agora=timezone.now()+timedelta(seconds=50))
        self.assertEqual(len([r for r in self.http.chamadas if r[0] == "POST"]), 1)
        self.assertEqual(TentativaPagamento.objects.count(), 1)
        self.pedido.refresh_from_db()
        self.assertTrue(self.pedido.reserva_financeira_protegida)

    def test_429_respeita_retry_after_persistido_sem_sleep_ou_retry_em_loop(self):
        t = self.intencao()
        agora = timezone.now()
        self.http.respostas = [RespostaHTTP(429, b"segredo privado", {"Retry-After": "120"})]
        with self.assertRaisesMessage(ErroFIN02, "LIMITE_REQUISICOES"):
            executar_despacho(t.pk, self.adapter, agora=agora)
        d = DespachoPagamento.objects.get()
        self.assertGreaterEqual(d.proxima_tentativa_em, agora+timedelta(seconds=120))
        with self.assertRaisesMessage(ErroFIN02, "AGUARDAR_RETRY"):
            executar_despacho(t.pk, self.adapter, agora=agora+timedelta(seconds=10))
        self.assertEqual(len(self.http.chamadas), 1)

    def test_assinatura_invalida_recusada_antes_de_persistir_inbox(self):
        h, q, b = assinatura()
        h["x-request-id"] = "adulterado"
        with self.assertRaises(ErroFIN02):
            self.adapter.receber_webhook(h, q, b)
        self.assertFalse(EventoWebhook.objects.exists())
        self.assertEqual(self.http.chamadas, [])

    def test_inbox_commitada_antes_ack_duplica_e_http_fora_da_transacao(self):
        t = self.enviar()
        h, q, b = assinatura(self.order(t))
        e = self.adapter.receber_webhook(h, q, b)
        self.assertFalse(connection.in_atomic_block)
        self.assertTrue(EventoWebhook.objects.filter(pk=e.pk).exists())
        self.assertEqual(self.adapter.receber_webhook(h, q, b).pk, e.pk)
        self.assertEqual(EventoWebhook.objects.count(), 1)
        self.http.antes_http = lambda *a: self.assertTrue(EventoWebhook.objects.filter(pk=e.pk, estado="processando").exists())
        processar_notificacao(e.pk, self.adapter)
        e.refresh_from_db()
        self.assertEqual(e.estado, "pendente")
        self.assertFalse(t.registros_financeiros.filter(tipo="confirmacao").exists())

    def test_processed_realmente_consultado_mantem_provas_pendentes_sem_baixa(self):
        t = self.enviar()
        order = self.order(t)
        self.http.pagar(order)
        h, q, b = assinatura(order)
        e = self.adapter.receber_webhook(h, q, b)
        processar_notificacao(e.pk, self.adapter)
        t.refresh_from_db()
        self.assertIsNone(t.confirmacao_id)
        registro = t.registros_financeiros.filter(dados__codigo="PROVA_PROVEDOR_INCOMPLETA", dados__situacao_observada="confirmado").get()
        self.assertEqual(registro.dados["valor_centavos"], 2000)
        self.assertEqual(set(RecursoPagamento.objects.filter(tentativa=t).values_list("tipo", flat=True)), {"order", "payment"})
        self.assertFalse(EfeitoComercialPagamento.objects.exists())
        self.assertFalse(MovimentacaoEstoque.objects.exists())
        self.assertEqual(FonteFinanceiraPersistida().ler(empresa_id=str(self.compradora.pk), perspectiva="comprador", pedidos_ids=(str(self.pedido.pk),)), ())
        self.assertNotIn("privado", str(list(RegistroFinanceiro.objects.values_list("dados", flat=True))))

    def test_body_forjado_e_evento_fora_de_ordem_nao_substituem_get_atual(self):
        t = self.enviar()
        order = self.order(t)
        h, q, b = assinatura(order, status="order.processed")  # body diz pago; GET ainda created.
        e = self.adapter.receber_webhook(h, q, b)
        processar_notificacao(e.pk, self.adapter)
        self.assertFalse(t.registros_financeiros.filter(dados__situacao_observada="confirmado").exists())
        self.http.pagar(order)
        h, q, b = assinatura(order, evento="evento-antigo", status="order.created")
        processar_notificacao(self.adapter.receber_webhook(h, q, b).pk, self.adapter)
        self.assertTrue(t.registros_financeiros.filter(dados__situacao_observada="confirmado").exists())
        t.refresh_from_db()
        self.assertIsNone(t.confirmacao_id)

    def test_orfao_duravel_reprocessa_quando_referencia_local_aparece(self):
        self.http.orders[ORDER] = fixture_order("ainda-sem-vinculo")
        h, q, b = assinatura()
        e = self.adapter.receber_webhook(h, q, b)
        processar_notificacao(e.pk, self.adapter)
        e.refresh_from_db()
        self.assertEqual(e.estado, "orfao")
        t = self.intencao()
        self.http.orders[ORDER]["external_reference"] = t.referencia_externa
        processar_notificacao(e.pk, self.adapter)
        e.refresh_from_db()
        self.assertEqual(e.estado, "pendente")
        self.assertEqual(e.pagamento_id, t.pk)

    def test_mesmo_evento_com_outro_recurso_assinado_fica_divergente(self):
        h, q, b = assinatura()
        e = self.adapter.receber_webhook(h, q, b)
        h, q, b = assinatura("ORDTST000000000000000000000999")
        self.adapter.receber_webhook(h, q, b)
        e.refresh_from_db()
        self.assertEqual(e.estado, "divergente")
        with self.assertRaises(ErroFIN02):
            processar_notificacao(e.pk, self.adapter)

    def test_adapter_de_outra_conta_nao_toca_despacho_ou_inbox(self):
        t = self.intencao()
        outro = AdapterOrdersSimulado(replace(self.config, conta_recebedora_ref="33333333"), self.http)
        with self.assertRaises(ErroFIN02):
            executar_despacho(t.pk, outro)
        self.assertEqual(DespachoPagamento.objects.get().tentativas, 0)
        h, q, b = assinatura()
        e = self.adapter.receber_webhook(h, q, b)
        with self.assertRaises(ErroFIN02):
            processar_notificacao(e.pk, outro)
        e.refresh_from_db()
        self.assertEqual(e.tentativas, 0)
        self.assertEqual(self.http.chamadas, [])

    def test_transacao_externa_impede_http_e_modo_sem_prova_nao_libera_cumprimento(self):
        t = self.intencao()
        with transaction.atomic(), self.assertRaises(ErroFIN02):
            self.adapter.criar_sessao(contexto(t))
        with self.assertRaisesMessage(ErroFIN02, "CUMPRIMENTO_NAO_HABILITADO"):
            aplicar_material(t.pk)
        self.assertEqual(self.http.chamadas, [])

    def test_material_com_cotacao_nao_inclui_frete_ou_cria_mtr(self):
        from pedidos.fluxo_frete import criar_transporte
        from fretes.models import CotacaoFrete
        from mtr.models import RascunhoMTR
        self.pedido.modalidade_entrega = "quote"
        self.pedido.save(update_fields=["modalidade_entrega"])
        criar_transporte(self.pedido, "Destino sintético")
        transporte = self.pedido.transporte
        cotacao = CotacaoFrete.objects.create(frete=transporte.frete, transportadora=self.transportadora, valor=125.50, prazo_dias=2)
        transporte.cotacao = cotacao
        transporte.valor_frete = Decimal("125.50")
        transporte.situacao = "aguardando_pagamento"
        transporte.save()
        self.pedido.valor_total = Decimal("145.50")
        self.pedido.save(update_fields=["valor_total"])
        t = self.enviar()
        self.assertEqual(t.valor_centavos, 2000)
        self.assertEqual(json.loads(self.http.chamadas[0][3])["total_amount"], "20.00")
        self.assertFalse(RascunhoMTR.objects.exists())
        self.assertFalse(MovimentacaoEstoque.objects.exists())

    def test_recuperador_nao_mistura_namespace_mock_e_orders(self):
        t = self.intencao()
        r = recuperar_pendencias(self.adapter)
        self.assertEqual(len(r), 1)
        self.assertEqual(r[0]["resultado"], "EXECUTADO")
        self.assertEqual(self.order(t), next(iter(self.http.orders)))

    def test_constraints_rejeitam_producao_e_namespace_inconsistente(self):
        t = self.intencao()
        h, q, b = assinatura()
        e = self.adapter.receber_webhook(h, q, b)
        # INSERTs exercitam checks sem depender dos triggers de imutabilidade UPDATE.
        campos = {f.name: getattr(t, f.name) for f in t._meta.fields if not f.primary_key and not f.is_relation}
        campos.update(pedido=t.pedido, obrigacao=t.obrigacao, chave_idempotencia=str(uuid.uuid4()),
            referencia_externa="fin03-outra-ref", ocupa_obrigacao=False, modo="MERCADO_PAGO_PROD", ambiente="producao")
        with transaction.atomic(), self.assertRaises(IntegrityError):
            TentativaPagamento.objects.create(**campos)
        with transaction.atomic(), self.assertRaises(IntegrityError):
            EventoWebhook.objects.create(financeiro_versao=2, modo="MERCADO_PAGO_HOMOLOG", provedor="mercado_pago",
                ambiente="mock", conta_recebedora_ref="11111111", aplicacao_ref="22222222", topico="order", recurso_tipo="order",
                identificador_externo="invalido", recurso_identificador=ORDER, conteudo_sha256="a"*64)
