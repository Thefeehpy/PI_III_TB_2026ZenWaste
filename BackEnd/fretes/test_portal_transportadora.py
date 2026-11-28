"""Contrato, isolamento e concorrência do portal em PostgreSQL descartável."""

from decimal import Decimal
import uuid

from django.db import IntegrityError, transaction
from django.db.migrations.executor import MigrationExecutor
from django.test import TestCase, TransactionTestCase
from django.db import connection

from app.excecoes import ErroConflito
from empresas.models import EmpresaPapel
from fretes.models import ConviteCotacaoFrete, CotacaoFrete, Frete, HistoricoFrete
from fretes import test_integracao as base
from fretes.test_integracao import CenarioFretes
from pedidos.models import Pedido
from produtos.models import MovimentacaoEstoque


class CenarioPortal(CenarioFretes):
    def oportunidade(self, *transportadoras, **campos):
        frete = self.comando(self.novo(**campos), "classificar", {"modalidade": "cotar"})
        return self.comando(frete, "convidar-transportadoras", {"transportadoras_ids": [empresa.pk for empresa in (transportadoras or (self.transportadora,))]})

    def enviar(self, frete, *, empresa=None, chave=None, **campos):
        return self.comando(frete, "enviar-cotacao", {"valor": "1250.00", "prazo_dias": 2, "observacao": "Agendar coleta", **campos}, empresa=empresa or self.transportadora, chave=chave)

    def post(self, empresa, frete, acao, dados, chave=None):
        return self.cliente(empresa).post(f"/api/fretes/{frete.pk}/{acao}/", dados, format="json", HTTP_IDEMPOTENCY_KEY=chave or uuid.uuid4().hex)

    def portal(self, empresa=None, **consulta):
        return self.cliente(empresa or self.transportadora).get("/api/fretes/portal-transportadora/", consulta)


class TestesPortalTransportadora(CenarioPortal, TestCase):
    def test_convite_idempotente_nao_duplica_e_lista_apenas_convidadas(self):
        frete = self.oportunidade()
        self.comando(frete, "convidar-transportadoras", {"transportadoras_ids": [self.transportadora.pk]})
        self.assertEqual(ConviteCotacaoFrete.objects.count(), 1)
        resposta = self.portal()
        self.assertEqual(resposta.status_code, 200, resposta.data)
        self.assertEqual(resposta.data["paginacao"]["total"], 1)
        item = resposta.data["resultados"][0]
        self.assertTrue(item["pode_enviar_cotacao"])
        self.assertIsNone(item["cotacao_propria"])
        self.assertFalse(item["permissoes"]["gerenciar"])
        self.assertEqual(self.portal(self.concorrente).data["paginacao"]["total"], 0)
        self.assertEqual(self.cliente(self.concorrente).get(f"/api/fretes/{frete.pk}/").status_code, 404)

    def test_convites_exigem_vendedora_estado_e_transportadoras_elegiveis(self):
        frete = self.oportunidade()
        for empresa in (self.transportadora, self.compradora):
            self.assertEqual(self.post(empresa, frete, "convidar-transportadoras", {"transportadoras_ids": [self.concorrente.pk]}).status_code, 403)
        for ids in ([], [self.concorrente.pk, self.concorrente.pk], [self.terceira.pk], [999999], [self.concorrente.pk, self.terceira.pk]):
            with self.subTest(ids=ids):
                self.assertEqual(self.post(self.vendedora, frete, "convidar-transportadoras", {"transportadoras_ids": ids}).status_code, 400)
        self.assertEqual(ConviteCotacaoFrete.objects.count(), 1)
        self.assertEqual(self.post(self.vendedora, self.contratado(), "convidar-transportadoras", {"transportadoras_ids": [self.concorrente.pk]}).status_code, 409)
        self.concorrente.ativo = False
        self.concorrente.save(update_fields=["ativo"])
        self.assertEqual(self.post(self.vendedora, frete, "convidar-transportadoras", {"transportadoras_ids": [self.concorrente.pk]}).status_code, 400)

    def test_portal_exige_login_e_papel_ativo(self):
        self.assertEqual(self.cliente().get("/api/fretes/portal-transportadora/").status_code, 401)
        for empresa in (self.vendedora, self.compradora, self.terceira):
            self.assertEqual(self.portal(empresa).status_code, 403)
        self.transportadora.ativo = False
        self.transportadora.save(update_fields=["ativo"])
        self.assertIn(self.portal().status_code, (401, 403))

    def test_cotacao_da_sessao_persistida_sem_contratar_e_com_replay(self):
        frete = self.oportunidade()
        antes = HistoricoFrete.objects.count()
        primeiro = self.enviar(frete, chave="cotacao-unica")
        self.enviar(frete, chave="cotacao-unica")
        cotacao = CotacaoFrete.objects.get()
        self.assertEqual(cotacao.transportadora, self.transportadora)
        self.assertEqual(cotacao.convite.transportadora, self.transportadora)
        self.assertEqual(cotacao.valor, Decimal("1250.00"))
        self.assertFalse(cotacao.aprovada)
        self.assertIsNone(primeiro.transportadora_id)
        self.assertEqual(primeiro.situacao, "em_cotacao")
        self.assertEqual(HistoricoFrete.objects.count(), antes + 1)
        self.assertEqual(self.portal().data["paginacao"]["total"], 0)
        dados = self.portal(secao="cotacoes").data
        self.assertEqual(dados["indicadores"]["propostas_em_analise"], 1)
        self.assertEqual(dados["resultados"][0]["cotacao_propria"]["valor"], "1250.00")
        self.assertEqual(dados["resultados"][0]["situacao_cotacao"], "em_analise")
        with self.assertRaises(ErroConflito):
            self.enviar(frete)
        with self.assertRaises(ErroConflito):
            self.enviar(frete, chave="cotacao-unica", valor="1400.00")
        self.assertEqual(CotacaoFrete.objects.count(), 1)

    def test_envio_nao_aceita_identidade_ou_resultado_injetado(self):
        frete = self.oportunidade()
        for campo, valor in (("transportadora_id", self.concorrente.pk), ("aprovada", True), ("convite_id", str(uuid.uuid4()))):
            resposta = self.post(self.transportadora, frete, "enviar-cotacao", {"valor": "10.00", "prazo_dias": 1, campo: valor})
            self.assertEqual(resposta.status_code, 400, resposta.data)
        self.assertFalse(CotacaoFrete.objects.exists())

    def test_envio_sem_convite_sem_papel_ou_estado_compativel_e_bloqueado(self):
        frete = self.oportunidade()
        entrada = {"valor": "10.00", "prazo_dias": 1}
        self.assertEqual(self.post(self.concorrente, frete, "enviar-cotacao", entrada).status_code, 404)
        self.assertEqual(self.post(self.vendedora, frete, "enviar-cotacao", entrada).status_code, 403)
        EmpresaPapel.objects.filter(empresa=self.transportadora).delete()
        self.assertEqual(self.post(self.transportadora, frete, "enviar-cotacao", entrada).status_code, 403)

    def test_validacao_de_valor_prazo_e_observacao(self):
        frete = self.oportunidade()
        for campos in ({"valor": "0"}, {"valor": "-1"}, {"valor": "1.001"}, {"prazo_dias": 0}, {"prazo_dias": 366}, {"prazo_dias": 1.5}, {"observacao": "x" * 501}):
            with self.subTest(campos=campos):
                resposta = self.post(self.transportadora, frete, "enviar-cotacao", {"valor": "1.00", "prazo_dias": 1, **campos})
                self.assertEqual(resposta.status_code, 400, resposta.data)
        self.assertFalse(CotacaoFrete.objects.exists())

    def test_concorrentes_nao_veem_convites_propostas_historico_ou_valores_alheios(self):
        frete = self.oportunidade(self.transportadora, self.concorrente)
        self.enviar(frete)
        self.enviar(frete, empresa=self.concorrente, valor="900.00")
        for empresa in (self.transportadora, self.concorrente):
            dados = self.cliente(empresa).get(f"/api/fretes/{frete.pk}/").data
            self.assertEqual([c["transportadora"]["id"] for c in dados["cotacoes"]], [empresa.pk])
            self.assertEqual([c["transportadora"]["id"] for c in dados["convites"]], [empresa.pk])
            self.assertFalse(any(e["tipo"] == "convidar-transportadoras" for e in dados["historico"]))
            eventos = [e for e in dados["historico"] if e["tipo"] == "enviar-cotacao"]
            self.assertEqual(len(eventos), 1)
            self.assertEqual(eventos[0]["detalhes"]["transportadora_id"], empresa.pk)
            self.assertIsNone(dados["valor_referencia"])
        vendedora = self.cliente(self.vendedora).get(f"/api/fretes/{frete.pk}/").data
        self.assertEqual(len(vendedora["cotacoes"]), 2)
        self.assertEqual(len(vendedora["convites"]), 2)

    def test_aprovacao_vendedora_move_vencedora_e_perdedora_para_secoes_corretas(self):
        frete = self.oportunidade(self.transportadora, self.concorrente)
        self.enviar(frete, chave="proposta-original")
        self.enviar(frete, empresa=self.concorrente)
        cotacao = CotacaoFrete.objects.get(transportadora=self.transportadora)
        for empresa in (self.transportadora, self.compradora):
            self.assertEqual(self.post(empresa, frete, "aprovar-cotacao", {"cotacao_id": str(cotacao.pk)}).status_code, 403)
        frete = self.comando(frete, "aprovar-cotacao", {"cotacao_id": str(cotacao.pk)})
        self.assertEqual(self.portal(secao="contratados").data["paginacao"]["total"], 1)
        self.assertEqual(self.portal(secao="cotacoes").data["paginacao"]["total"], 0)
        perdedora = self.portal(self.concorrente, secao="historico").data["resultados"][0]
        self.assertEqual(perdedora["situacao_cotacao"], "nao_selecionada")
        self.assertIsNone(perdedora["valor_referencia"])
        # Um replay confirma a gravação original mesmo depois da aprovação.
        self.enviar(frete, chave="proposta-original")
        with self.assertRaises(ErroConflito):
            self.enviar(frete, empresa=self.concorrente)

    def test_recebimento_e_auditoria_permanecem_independentes_sem_efeito_comercial(self):
        frete = self.divergente()
        frete = self.comando(frete, "retirada", {"nome_foto": "teste.png"})
        dados = self.portal(secao="contratados").data
        self.assertEqual(dados["indicadores"]["recebimentos_pendentes"], 1)
        self.assertTrue(dados["resultados"][0]["retirada_registrada"])
        self.assertEqual(self.post(self.transportadora, frete, "confirmar-entrega", self.recebimento()).status_code, 403)
        self.comando(frete, "confirmar-entrega", self.recebimento(), empresa=self.compradora)
        dados = self.portal(secao="historico").data
        self.assertEqual(dados["paginacao"]["total"], 1)
        self.assertEqual(dados["resultados"][0]["situacao"], "com_divergencia")
        self.assertTrue(dados["resultados"][0]["recebimento_confirmado"])
        self.assertEqual(dados["indicadores"]["recebimentos_pendentes"], 0)
        self.assertFalse(MovimentacaoEstoque.objects.exists())
        self.produto.refresh_from_db(); self.pedido.refresh_from_db(); self.reserva.refresh_from_db()
        self.assertEqual(self.produto.quantidade, Decimal("100.000"))
        self.assertEqual(self.pedido.situacao, Pedido.Situacao.PAGO)
        self.assertEqual(self.reserva.situacao, "finalizada")

    def test_filtros_paginacao_e_indicadores_globais_sem_duplicacao(self):
        self.oportunidade(self.transportadora, self.concorrente, material="PEAD", destino="Campinas", previsao_entrega="2026-11-25")
        self.oportunidade(material="PET", destino="Santos", previsao_entrega="2026-11-27")
        resposta = self.portal(busca="Campinas", entrega_ate="2026-11-25", material="PEAD", tamanho_pagina=1).data
        self.assertEqual(resposta["paginacao"]["total"], 1)
        self.assertEqual(resposta["indicadores"]["aguardando_cotacao"], 2)
        self.assertEqual(resposta["materiais"], ["PEAD", "PET"])
        self.assertEqual(self.portal(pagina=2, tamanho_pagina=1).data["paginacao"]["total"], 2)
        for consulta in ({"pagina": 0}, {"pagina": 999}, {"tamanho_pagina": 101}, {"secao": "outra"}, {"entrega_ate": "invalida"}):
            self.assertEqual(self.portal(**consulta).status_code, 400)

    def test_cancelamento_retira_oportunidade_e_bloqueia_proposta(self):
        frete = self.oportunidade()
        self.comando(frete, "cancelar", {"justificativa": "Cancelamento solicitado"})
        self.assertEqual(self.portal().data["paginacao"]["total"], 0)
        self.assertEqual(self.post(self.transportadora, frete, "enviar-cotacao", {"valor": "50.00", "prazo_dias": 1}).status_code, 409)

    def test_registro_antigo_da_vendedora_continua_disponivel_sem_convite(self):
        frete = self.comando(self.novo(), "classificar", {"modalidade": "cotar"})
        self.comando(frete, "cotacoes", {"transportadora_id": self.transportadora.pk, "valor": "100.00", "prazo_dias": 2})
        self.assertFalse(ConviteCotacaoFrete.objects.exists())
        self.assertIsNone(CotacaoFrete.objects.get().convite_id)
        self.assertEqual(self.portal(secao="cotacoes").data["paginacao"]["total"], 1)

    def test_banco_impede_duas_respostas_para_o_mesmo_convite(self):
        frete = self.oportunidade()
        self.enviar(frete)
        cotacao = CotacaoFrete.objects.get()
        with self.assertRaises(IntegrityError), transaction.atomic():
            CotacaoFrete.objects.create(frete=frete, transportadora=self.transportadora, convite=cotacao.convite, valor=1, prazo_dias=1)

    def test_proposta_legada_aprovada_prevalece_sobre_mais_recente(self):
        frete = self.comando(self.novo(), "classificar", {"modalidade": "cotar"})
        for valor in ("500.00", "600.00"):
            self.comando(frete, "cotacoes", {"transportadora_id": self.transportadora.pk, "valor": valor, "prazo_dias": 2})
        cotacao = CotacaoFrete.objects.filter(valor="500.00").get()
        self.comando(frete, "aprovar-cotacao", {"cotacao_id": str(cotacao.pk)})
        dados = self.portal(secao="contratados").data["resultados"][0]
        self.assertEqual(dados["cotacao_propria"]["valor"], "500.00")
        self.assertEqual(dados["situacao_cotacao"], "aprovada")


class TestesConcorrenciaPortal(CenarioPortal, TransactionTestCase):
    simultaneos = base.TestesConcorrenciaFretes.simultaneos

    def test_mesma_chave_concorrente_grava_uma_unica_resposta(self):
        frete = self.oportunidade()
        resultados = self.simultaneos(lambda i: self.enviar(frete, chave="cotacao-simultanea"))
        self.assertEqual(len(set(resultados)), 1)
        self.assertEqual(CotacaoFrete.objects.count(), 1)
        self.assertEqual(HistoricoFrete.objects.filter(acao="enviar-cotacao").count(), 1)

    def test_chaves_distintas_concorrentes_nao_duplicam_proposta(self):
        frete = self.oportunidade()
        resultados = self.simultaneos(lambda i: self.enviar(frete, chave=f"cotacao-{i}"))
        self.assertEqual(resultados.count("conflito"), 1)
        self.assertEqual(CotacaoFrete.objects.count(), 1)

    def test_convites_concorrentes_nao_duplicam_destinatario(self):
        frete = self.comando(self.novo(), "classificar", {"modalidade": "cotar"})
        self.simultaneos(lambda i: self.comando(frete, "convidar-transportadoras", {"transportadoras_ids": [self.transportadora.pk]}, chave=f"convite-{i}"))
        self.assertEqual(ConviteCotacaoFrete.objects.count(), 1)

    def test_aprovacoes_concorrentes_de_transportadoras_distintas_preservam_vencedora_unica(self):
        frete = self.oportunidade(self.transportadora, self.concorrente)
        self.enviar(frete); self.enviar(frete, empresa=self.concorrente)
        ids = list(CotacaoFrete.objects.values_list("pk", flat=True))
        resultados = self.simultaneos(lambda i: self.comando(frete, "aprovar-cotacao", {"cotacao_id": str(ids[i])}, chave=f"aprovar-nova-{i}"))
        self.assertEqual(resultados.count("conflito"), 1)
        self.assertEqual(CotacaoFrete.objects.filter(aprovada=True).count(), 1)


class TestesMigracaoPortal(CenarioFretes, TransactionTestCase):
    def test_migration_aditiva_preserva_cotacoes_anteriores_e_reverte(self):
        destinos = MigrationExecutor(connection).loader.graph.leaf_nodes()
        try:
            executor = MigrationExecutor(connection)
            executor.migrate([("fretes", "0003_padronizar_colunas_preservando_pks")])
            antigos = executor.loader.project_state([("fretes", "0003_padronizar_colunas_preservando_pks")]).apps
            frete = antigos.get_model("fretes", "Frete").objects.create(empresa_vendedora_id=self.vendedora.pk, empresa_compradora_id=self.compradora.pk, origem_cadastro="avulso", numero_pedido="LEGADO", material="PET", unidade="KG", quantidade=1, origem="A", destino="B")
            cotacao = antigos.get_model("fretes", "CotacaoFrete").objects.create(frete_id=frete.pk, transportadora_id=self.transportadora.pk, valor="75.00", prazo_dias=2)
            MigrationExecutor(connection).migrate(destinos)
            atual = CotacaoFrete.objects.get(pk=cotacao.pk)
            self.assertEqual(atual.valor, Decimal("75.00"))
            self.assertIsNone(atual.convite_id)
            self.assertFalse(ConviteCotacaoFrete.objects.exists())
            MigrationExecutor(connection).migrate([("fretes", "0003_padronizar_colunas_preservando_pks")])
            self.assertTrue(antigos.get_model("fretes", "CotacaoFrete").objects.filter(pk=cotacao.pk).exists())
        finally:
            MigrationExecutor(connection).migrate(destinos)
