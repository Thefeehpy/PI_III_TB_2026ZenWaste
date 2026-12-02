from dataclasses import replace
from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

from django.db import connection
from django.test import TransactionTestCase
from rest_framework.test import APIClient

from autenticacao.servicos import gerar_token
from fretes.models import ConfirmacaoEntrega
from fretes.test_integracao import CenarioFretes
from mercado.intelligence.interno.adaptadores import ler_negociacoes
from mercado.intelligence.interno.apresentacao import SAL_SERIE, assinar, identidade
from mercado.intelligence.interno.servico import consultar
from pedidos.financeiro import SituacaoConciliacao
from .fixtures import REFERENCIA, FonteSintetica, evidencia, negociacao

URL = "/api/market/intelligence/"


class ApiORMTestes(CenarioFretes, TransactionTestCase):
    def setUp(self):
        super().setUp()
        self.pedido.pago_em = REFERENCIA - timedelta(days=20)
        self.pedido.categoria_material_negociado = "Metal sintetico"
        self.pedido.save(update_fields=["pago_em", "categoria_material_negociado"])
        self.frete = self.novo(pedido_id=str(self.pedido.pk), quantidade="10.000")
        with patch("django.utils.timezone.now", return_value=REFERENCIA - timedelta(days=12)):
            self.entrega = ConfirmacaoEntrega.objects.create(frete=self.frete, empresa_confirmadora=self.compradora,
                nome_recebedor="PESSOA FICTICIA", dados_assinatura="ASSINATURA-FICTICIA-NUNCA-EXPORTAR", tipo_recebimento="completo")
        self.n = ler_negociacoes(str(self.compradora.pk), "comprador")[0]
        self.fonte = FonteSintetica([evidencia(self.n)])

    def get(self, empresa=None, parametros=None, url=URL):
        cliente = APIClient()
        if empresa is not None:
            cliente.credentials(HTTP_AUTHORIZATION="Bearer " + gerar_token(empresa))
        return cliente.get(url, parametros or {})

    def fonte_disponivel(self):
        return patch("mercado.intelligence.interno.servico.FinanceiroPendenteFIN02", return_value=self.fonte)

    def test_sem_sessao_token_invalido_empresa_inativa_401(self):
        self.assertEqual(self.get().status_code, 401)
        cliente = APIClient()
        cliente.credentials(HTTP_AUTHORIZATION="Bearer token-ficticio-invalido")
        self.assertEqual(cliente.get(URL).status_code, 401)
        self.compradora.ativo = False
        self.compradora.save(update_fields=["ativo"])
        self.assertEqual(self.get(self.compradora).status_code, 401)

    def test_padrao_fin02_fechado_mesmo_pedido_pago_entrega_presente(self):
        r = self.get(self.compradora)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data["situacao"], "aguardando_evidencia_financeira")
        self.assertEqual(r.data["resultados"], [])
        self.assertIsNone(r.data["proximo_cursor"])

    def test_orm_isola_participantes_e_perspectivas(self):
        self.assertEqual(len(ler_negociacoes(str(self.compradora.pk), "comprador")), 1)
        self.assertEqual(len(ler_negociacoes(str(self.vendedora.pk), "vendedor")), 1)
        self.assertFalse(ler_negociacoes(str(self.terceira.pk), "comprador"))
        self.assertFalse(ler_negociacoes(str(self.compradora.pk), "vendedor"))
        with self.fonte_disponivel():
            compra = self.get(self.compradora)
            venda = self.get(self.vendedora, {"perspectiva": "vendedor"})
            terceira = self.get(self.terceira)
        self.assertEqual(len(compra.data["resultados"]), 1)
        self.assertEqual(len(venda.data["resultados"]), 1)
        self.assertEqual(terceira.data["resultados"], [])
        self.assertNotEqual(compra.data["resultados"][0]["serie_id"], venda.data["resultados"][0]["serie_id"])

    def test_orm_nao_extrai_assinaturas_nomes_ou_preco_atual_anuncio(self):
        self.anuncio.preco_final = Decimal(999)
        self.anuncio.save(update_fields=["preco_final"])
        consultas = []
        def observar(executar, sql, parametros, muitos, contexto):
            consultas.append(sql)
            return executar(sql, parametros, muitos, contexto)
        with connection.execute_wrapper(observar):
            ns = ler_negociacoes(str(self.compradora.pk), "comprador")
        self.assertEqual(ns[0].preco_unitario, Decimal(2))
        self.assertFalse(any('"imagem_assinatura"' in sql or '"nome_recebedor"' in sql for sql in consultas))
        self.assertIsNone(ns[0].regiao)

    def test_mudanca_de_titularidade_nao_transfere_vendas_anteriores(self):
        from produtos.models import Produto
        Produto.objects.filter(pk=self.produto.pk).update(empresa=self.terceira)
        self.assertFalse(ler_negociacoes(str(self.terceira.pk), "vendedor"))

    def test_pedido_com_frete_total_combinado_preserva_somente_material(self):
        from pedidos.models import TransportePedido
        from mercado.intelligence.interno.elegibilidade import avaliar
        TransportePedido.objects.create(pedido=self.pedido, frete=self.frete, valor_material=Decimal(20),
            valor_frete=Decimal(500), cotacoes_expiram_em=REFERENCIA + timedelta(days=1))
        self.pedido.modalidade_entrega = "quote"
        self.pedido.valor_total = Decimal(520)
        self.pedido.save(update_fields=["modalidade_entrega", "valor_total"])
        n = ler_negociacoes(str(self.compradora.pk), "comprador")[0]
        self.assertEqual(n.valor_material, Decimal(20))
        o, motivo = avaliar(n, [evidencia(n)], empresa_id=str(self.compradora.pk), perspectiva="comprador", referencia=REFERENCIA)
        self.assertEqual(motivo, "ELEGIVEL")
        self.assertEqual(o.preco_unitario, Decimal(2))

    def test_quote_sem_valor_material_discriminado_nao_inventa_separacao(self):
        self.pedido.modalidade_entrega = "quote"
        self.pedido.save(update_fields=["modalidade_entrega"])
        self.assertIsNone(ler_negociacoes(str(self.compradora.pk), "comprador")[0].valor_material)

    def test_proof_tipo_conta_papel_e_snapshot_nao_sao_recebidos_do_cliente(self):
        for parametros in ({"empresa_id": str(self.terceira.pk)}, {"producao_comprovada": "true"},
                           {"origem": "benchmark"}, {"perspectiva": "todos"}, {"limit": "51"}, {"limit": "0"}):
            self.assertEqual(self.get(self.compradora, parametros).status_code, 400)
        self.assertEqual(self.cliente(self.compradora).post(URL, {}, format="json").status_code, 405)

    def test_historico_empresa_alheia_e_perspectiva_diversa_404(self):
        with self.fonte_disponivel():
            sid = self.get(self.compradora).data["resultados"][0]["serie_id"]
            url = URL + "series/" + sid + "/history/"
            proprio = self.get(self.compradora, url=url)
            self.assertEqual(proprio.status_code, 200)
            self.assertEqual(len(proprio.data["historico"]), 90)
            self.assertEqual(self.get(self.terceira, url=url).status_code, 404)
            self.assertEqual(self.get(self.compradora, {"perspectiva": "vendedor"}, url=url).status_code, 404)
            self.assertEqual(self.get(self.compradora, url=url.replace(sid, "forjado")).status_code, 404)
        conteudo = str(proprio.data)
        for privado in ("ASSINATURA-FICTICIA", "PESSOA FICTICIA", "tentativa-", "CONTA-FICTICIA"):
            self.assertNotIn(privado, conteudo)

    def test_get_e_read_only_e_falha_nao_vira_lista_vazia(self):
        def escrita(empresa_id, perspectiva, referencia):
            self.pedido.situacao = "canceled"
            self.pedido.save(update_fields=["situacao"])
        with patch("mercado.views_intelligence.consultar", side_effect=escrita):
            r = self.get(self.compradora)
        self.assertEqual(r.status_code, 503)
        self.pedido.refresh_from_db()
        self.assertEqual(self.pedido.situacao, "paid")
        with patch("mercado.views_intelligence.consultar", side_effect=RuntimeError("SEGREDO-NAO-EXPORTAR")):
            r = self.get(self.compradora)
        self.assertEqual(r.status_code, 503)
        self.assertNotIn("SEGREDO", str(r.data))

    def test_fontes_financeiras_recebem_apenas_ids_do_escopo(self):
        with self.fonte_disponivel():
            self.get(self.compradora)
            self.get(self.terceira)
        self.assertEqual(self.fonte.chamadas[0]["pedidos_ids"], (str(self.pedido.pk),))
        self.assertEqual(self.fonte.chamadas[1]["pedidos_ids"], ())

    def test_ressalva_posterior_sem_regra_de_regularizacao_nao_entra(self):
        self.n = replace(self.n, remessas=(replace(self.n.remessas[0], tipo_recebimento="com_ressalva", ressalva=True),))
        with patch("mercado.intelligence.interno.servico.ler_negociacoes", return_value=[self.n]), self.fonte_disponivel():
            self.assertEqual(self.get(self.compradora).data["resultados"], [])

    def test_cursor_vinculado_a_empresa_perspectiva_e_snapshot(self):
        ns = [negociacao(f"serie-{i}") for i in range(2)]
        ns = [replace(n, compradora_id=str(self.compradora.pk), vendedora_id=str(self.vendedora.pk),
              material=f"Material sintetico {i}", remessas=(replace(n.remessas[0], compradora_id=str(self.compradora.pk),
              vendedora_id=str(self.vendedora.pk), confirmadora_id=str(self.compradora.pk)),)) for i, n in enumerate(ns)]
        self.fonte = FonteSintetica([evidencia(n) for n in ns])
        with patch("mercado.intelligence.interno.servico.ler_negociacoes", return_value=ns), self.fonte_disponivel():
            a = self.get(self.compradora, {"limit": 1})
            cursor = a.data["proximo_cursor"]
            self.assertTrue(cursor)
            b = self.get(self.compradora, {"limit": 1, "cursor": cursor})
            self.assertEqual(b.status_code, 200)
            self.assertNotEqual(a.data["resultados"][0]["serie_id"], b.data["resultados"][0]["serie_id"])
            self.assertEqual(self.get(self.terceira, {"cursor": cursor}).status_code, 400)
            self.assertEqual(self.get(self.compradora, {"cursor": cursor, "perspectiva": "vendedor"}).status_code, 400)
            self.fonte.evidencias = (replace(self.fonte.evidencias[0], conciliacao=SituacaoConciliacao.DIVERGENCIA), self.fonte.evidencias[1])
            self.assertEqual(self.get(self.compradora, {"cursor": cursor}).status_code, 409)
