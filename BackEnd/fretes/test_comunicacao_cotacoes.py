"""Entrada e saída HTTP entre empresas distintas, sem substituir os serviços."""

import uuid
from unittest.mock import patch

from django.test import TestCase

from app.excecoes import ErroRegraNegocio
from fretes.models import CotacaoFrete, HistoricoFrete
from fretes.test_integracao import CenarioFretes


class TestesComunicacaoCotacoes(CenarioFretes, TestCase):
    def setUp(self):
        super().setUp()
        self.vendedor = self.cliente(self.vendedora)
        self.carrier = self.cliente(self.transportadora)
        self.rival = self.cliente(self.concorrente)
        resposta = self.vendedor.post("/api/fretes/", self.entrada(), format="json", HTTP_IDEMPOTENCY_KEY=uuid.uuid4().hex)
        self.assertEqual(resposta.status_code, 201, resposta.data)
        self.frete_id = resposta.data["id"]
        self.rota = f"/api/fretes/{self.frete_id}/"
        self.post(self.vendedor, "classificar", {"modalidade": "cotar"})

    def post(self, cliente, acao, entrada, *, chave=None, status=200):
        resposta = cliente.post(self.rota + acao + "/", entrada, format="json", HTTP_IDEMPOTENCY_KEY=chave or uuid.uuid4().hex)
        self.assertEqual(resposta.status_code, status, resposta.data)
        return resposta.data

    def convidar(self):
        return self.post(self.vendedor, "convidar-transportadoras", {"transportadoras_ids": [self.transportadora.pk, self.concorrente.pk]})

    def portal(self, cliente, secao):
        resposta = cliente.get("/api/fretes/portal-transportadora/", {"secao": secao})
        self.assertEqual(resposta.status_code, 200, resposta.data)
        return resposta.data

    def test_http_convite_resposta_aprovacao_e_retorno_para_as_duas_empresas(self):
        self.assertEqual(self.portal(self.carrier, "oportunidades")["paginacao"]["total"], 0)
        self.convidar()
        oportunidade = self.portal(self.carrier, "oportunidades")["resultados"][0]
        self.assertEqual(oportunidade["id"], self.frete_id)
        self.assertTrue(oportunidade["pode_enviar_cotacao"])
        entrada = {"valor": "1250.50", "prazo_dias": 2, "observacao": "Coleta agendada com a vendedora."}
        resposta = self.post(self.carrier, "enviar-cotacao", entrada)
        self.assertEqual(resposta["situacao"], "em_cotacao")
        self.assertIsNone(resposta["transportadora"])
        self.assertEqual(resposta["cotacoes"][0]["valor"], entrada["valor"])
        self.post(self.rival, "enviar-cotacao", {"valor": "900.00", "prazo_dias": 3})
        vendedor = self.vendedor.get(self.rota).data
        self.assertEqual(len(vendedor["cotacoes"]), 2)
        propria = next(item for item in vendedor["cotacoes"] if item["transportadora"]["id"] == self.transportadora.pk)
        for campo in entrada:
            self.assertEqual(propria[campo], entrada[campo])
        rival = self.rival.get(self.rota).data
        self.assertEqual(len(rival["cotacoes"]), 1)
        self.assertEqual(rival["cotacoes"][0]["valor"], "900.00")
        self.post(self.carrier, "aprovar-cotacao", {"cotacao_id": propria["id"]}, status=403)
        self.post(self.cliente(self.compradora), "aprovar-cotacao", {"cotacao_id": propria["id"]}, status=403)
        aprovada = self.post(self.vendedor, "aprovar-cotacao", {"cotacao_id": propria["id"]})
        self.assertEqual(aprovada["valor_referencia"], entrada["valor"])
        self.assertEqual(aprovada["transportadora"]["id"], self.transportadora.pk)
        self.assertEqual(self.portal(self.carrier, "cotacoes")["paginacao"]["total"], 0)
        contratado = self.portal(self.carrier, "contratados")["resultados"][0]
        self.assertEqual(contratado["cotacao_propria"]["valor"], entrada["valor"])
        self.assertEqual(contratado["situacao_cotacao"], "aprovada")
        perdedora = self.portal(self.rival, "historico")["resultados"][0]
        self.assertEqual(perdedora["situacao_cotacao"], "nao_selecionada")
        self.assertIsNone(perdedora["valor_referencia"])

    def test_http_entradas_invalidas_e_reenvios_nao_deixam_propostas_duplicadas(self):
        self.convidar()
        for dados in ({"valor": "0"}, {"prazo_dias": 0}, {"prazo_dias": 366}, {"transportadora_id": self.concorrente.pk}, {"aprovada": True}):
            with self.subTest(dados=dados):
                self.post(self.carrier, "enviar-cotacao", {"valor": "1250.00", "prazo_dias": 2, **dados}, status=400)
        self.assertFalse(CotacaoFrete.objects.exists())
        entrada = {"valor": "1250.00", "prazo_dias": 2}
        primeira = self.post(self.carrier, "enviar-cotacao", entrada, chave="resposta-http")
        repetida = self.post(self.carrier, "enviar-cotacao", entrada, chave="resposta-http")
        self.assertEqual(primeira["cotacoes"][0]["id"], repetida["cotacoes"][0]["id"])
        self.post(self.carrier, "enviar-cotacao", {**entrada, "valor": "1300.00"}, chave="resposta-http", status=409)
        self.post(self.carrier, "enviar-cotacao", entrada, status=409)
        self.assertEqual(CotacaoFrete.objects.count(), 1)
        self.assertEqual(HistoricoFrete.objects.filter(acao="enviar-cotacao").count(), 1)

    def test_http_falha_transacional_nao_envia_proposta_parcial_e_permite_tentar_novamente(self):
        self.convidar()
        entrada = {"valor": "1250.00", "prazo_dias": 2}
        with patch("fretes.servicos._historico", side_effect=ErroRegraNegocio("Falha controlada no teste.")):
            self.post(self.carrier, "enviar-cotacao", entrada, chave="resposta-apos-falha", status=400)
        self.assertFalse(CotacaoFrete.objects.exists())
        self.assertEqual(self.vendedor.get(self.rota).data["cotacoes"], [])
        self.assertEqual(self.portal(self.carrier, "oportunidades")["paginacao"]["total"], 1)
        self.post(self.carrier, "enviar-cotacao", entrada, chave="resposta-apos-falha")
        self.assertEqual(len(self.vendedor.get(self.rota).data["cotacoes"]), 1)

    def test_http_sem_sessao_ou_sem_convite_nao_alcanca_o_frete(self):
        entrada = {"valor": "1250.00", "prazo_dias": 2}
        resposta = self.cliente().post(self.rota + "enviar-cotacao/", entrada, format="json", HTTP_IDEMPOTENCY_KEY="anonimo")
        self.assertEqual(resposta.status_code, 401)
        self.post(self.carrier, "enviar-cotacao", entrada, status=404)
        self.assertEqual(self.carrier.get(self.rota).status_code, 404)
        self.assertFalse(CotacaoFrete.objects.exists())
