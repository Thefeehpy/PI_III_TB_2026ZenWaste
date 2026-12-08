from datetime import timedelta
from unittest.mock import Mock

from django.test import SimpleTestCase, TransactionTestCase, override_settings
from django.utils import timezone

from fretes.test_integracao import CenarioFretes
from pedidos.financeiro import (
    ContextoFinanceiro, FinalidadeFinanceira, NotificacaoFinanceira, ObrigacaoFinanceira, RecebedorAutorizado,
)
from pedidos.pagamentos.asaas_sandbox import AsaasPixSandbox, referencia_cobranca_confere, url_checkout_sandbox, wallet_id_conta
from pedidos.pagamentos.contratos import ErroFIN02, contexto
from pedidos.pagamentos.despacho import executar_despacho
from pedidos.pagamentos.inbox import processar_notificacao, receber_notificacao
from pedidos.pagamentos.persistencia import criar_intencao


class ContratoAsaasSandboxTest(SimpleTestCase):
    def test_cobranca_sem_referencia_exige_sessao_exata_no_recurso(self):
        self.assertTrue(referencia_cobranca_confere({"checkoutSession": "sessao"}, "sessao", "referencia"))
        self.assertFalse(referencia_cobranca_confere({}, "sessao", "referencia"))
        self.assertFalse(referencia_cobranca_confere({"checkoutSession": "outra"}, "sessao", "referencia"))
        self.assertFalse(referencia_cobranca_confere(
            {"checkoutSession": "sessao", "externalReference": "divergente"}, "sessao", "referencia",
        ))
        self.assertTrue(referencia_cobranca_confere({"externalReference": "referencia"}, "sessao", "referencia"))

    def test_carteira_usa_a_lista_documentada_pelo_provedor(self):
        carteira = {"object": "wallet", "id": "e0109ec6-0350-44ad-b5e4-9337a7e53500"}
        pagina = {"object": "list", "hasMore": False, "data": [carteira]}
        self.assertEqual(wallet_id_conta(pagina), carteira["id"])
        for invalida in (
            {"walletId": carteira["id"]},
            {**pagina, "data": []},
            {**pagina, "data": [carteira, {"object": "wallet", "id": "outra"}]},
            {**pagina, "hasMore": True},
        ):
            with self.subTest(invalida=invalida), self.assertRaisesRegex(ErroFIN02, "ASAAS_CARTEIRA_NAO_IDENTIFICADA"):
                wallet_id_conta(invalida)

    def test_url_hospedada_sandbox_exige_identificador_opaco(self):
        identificador = "131ca662-56c8-4479-b5b3-fd61a413fce7"
        self.assertEqual(url_checkout_sandbox(identificador), f"https://sandbox.asaas.com/checkoutSession/show/{identificador}")
        for invalido in (None, "", "../checkout", "id?outro=1", "id#fragmento"):
            with self.subTest(invalido=invalido), self.assertRaisesRegex(ErroFIN02, "ASAAS_ID_CHECKOUT_INVALIDO"):
                url_checkout_sandbox(invalido)

    def test_preserva_id_criado_e_constroi_url_sandbox_a_partir_dele(self):
        wallet = "e0109ec6-0350-44ad-b5e4-9337a7e53500"
        checkout = "131ca662-56c8-4479-b5b3-fd61a413fce7"
        transporte = Mock(side_effect=[
            {"object": "list", "hasMore": False, "data": [{"object": "wallet", "id": wallet}]},
            {"id": checkout, "link": "https://fora.example/checkout"},
        ])
        with self.settings(
            ASAAS_SANDBOX_API_KEY="chave-sintetica",
            ASAAS_SANDBOX_WALLET_ID=wallet,
            ASAAS_SANDBOX_CALLBACK_BASE_URL="https://zenwaste.example",
        ):
            adapter = AsaasPixSandbox(transporte=transporte)
        finalidade = FinalidadeFinanceira.MATERIAL
        contexto = ContextoFinanceiro(
            ObrigacaoFinanceira("pedido-teste", finalidade, "1", "3", 2000),
            RecebedorAutorizado("3", finalidade, adapter._proveniencia()),
            "tentativa-teste", "referencia-teste", "chave-teste", timezone.now() + timedelta(hours=1),
        )

        sessao = adapter.criar_sessao(contexto)

        self.assertEqual(sessao.recurso.identificador, checkout)
        self.assertEqual(sessao.checkout_url, f"https://sandbox.asaas.com/checkoutSession/show/{checkout}")
        self.assertEqual([chamada.args[1:] for chamada in transporte.call_args_list],
                         [("GET", "/wallets/"), ("POST", "/checkouts")])
        self.assertEqual(transporte.call_args.kwargs["payload"]["items"][0]["value"], 20.0)


@override_settings(DEBUG=True, INTEGRACAO_PAGAMENTO="sandbox")
class DespachoAsaasSandboxTest(CenarioFretes, TransactionTestCase):
    def setUp(self):
        super().setUp()
        self.pedido.situacao = "awaiting_payment"
        self.pedido.save(update_fields=["situacao"])
        self.reserva.situacao = "pronta"
        self.reserva.save(update_fields=["situacao"])
        self.wallet = "e0109ec6-0350-44ad-b5e4-9337a7e53500"
        self.carteira = {"object": "list", "hasMore": False, "data": [{"object": "wallet", "id": self.wallet}]}

    def criar_tentativa(self, transporte):
        with self.settings(
            ASAAS_SANDBOX_API_KEY="chave-sintetica",
            ASAAS_SANDBOX_WALLET_ID=self.wallet,
            ASAAS_SANDBOX_CALLBACK_BASE_URL="https://zenwaste.example",
        ):
            adapter = AsaasPixSandbox(transporte=transporte)
        tentativa = criar_intencao(
            self.pedido.pk, self.compradora, "chave-asaas",
            modo=adapter.modo, provedor=adapter.provedor, ambiente=adapter.ambiente,
            conta_recebedora_ref=self.wallet, aplicacao_ref=adapter.application_ref,
            vendedora_permitida_id=str(self.pedido.anuncio.produto.empresa_id),
        )
        return tentativa, adapter

    def test_recusa_de_objeto_permite_retomada_e_timeout_subsequente_impede_novo_envio(self):
        transporte = Mock(side_effect=[
            self.carteira, ErroFIN02("ASAAS_OBJETO_CHECKOUT_RECUSADO"), self.carteira, TimeoutError,
        ])
        tentativa, adapter = self.criar_tentativa(transporte)
        original = contexto(tentativa)
        agora = timezone.now()
        for segundo, codigo in ((0, "ASAAS_OBJETO_CHECKOUT_RECUSADO"), (5, "RESULTADO_INDETERMINADO"),
                                (15, "ASAAS_SESSAO_SEM_ID_PERSISTIDO")):
            with self.subTest(codigo=codigo), self.assertRaisesRegex(ErroFIN02, codigo):
                executar_despacho(tentativa.pk, adapter, agora=agora + timedelta(seconds=segundo))
        tentativa.refresh_from_db()
        self.assertEqual(contexto(tentativa), original)
        posts = [chamada.kwargs["payload"] for chamada in transporte.call_args_list if chamada.args[1] == "POST"]
        self.assertEqual(len(posts), 2)
        for payload in posts:
            self.assertEqual(payload["externalReference"], original.referencia_externa)

    def test_webhook_created_reusa_a_observacao_da_sessao_sem_cobranca(self):
        checkout = "d4995890-2417-4d25-971f-1088db7bcde6"
        vazia = {"data": [], "hasMore": False}
        transporte = Mock(side_effect=[self.carteira, {"id": checkout}, self.carteira, vazia, self.carteira, vazia])
        tentativa, adapter = self.criar_tentativa(transporte)

        tentativa = executar_despacho(tentativa.pk, adapter)
        sessao = adapter.recuperar_sessao(contexto(tentativa))
        evento = receber_notificacao(NotificacaoFinanceira("evento-teste", sessao.recurso, tipo_evento="CHECKOUT_CREATED"))
        resultado = processar_notificacao(evento.pk, adapter)

        tentativa.refresh_from_db()
        self.assertTrue(resultado.processado)
        self.assertEqual(tentativa.conciliacao, "regular")
        self.assertEqual(tentativa.registros_financeiros.filter(tipo="observacao").count(), 1)
