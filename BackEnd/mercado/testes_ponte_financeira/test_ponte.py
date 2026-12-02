from concurrent.futures import ThreadPoolExecutor
from dataclasses import fields, replace
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
import tempfile
from unittest.mock import patch
import uuid

from django.db import DatabaseError, close_old_connections, connection, transaction
from django.test import TransactionTestCase, override_settings
from django.utils import timezone

from fretes.models import ConfirmacaoEntrega
from fretes.test_integracao import CenarioFretes
from mercado.intelligence.interno.adaptadores import ler_negociacoes
from mercado.intelligence.interno.contratos import ConsultaIndisponivel, EvidenciaFinanceira
from mercado.intelligence.interno.elegibilidade import avaliar, snapshot_comercial
from mercado.intelligence.interno.financeiro import FonteFinanceiraFIN02, mapear_evidencia
from pedidos.models import Pedido, TentativaPagamento
from pedidos.pagamentos.conciliacao import conciliar_consulta
from pedidos.pagamentos.consultas import FonteFinanceiraPersistida
from pedidos.pagamentos.contratos import ErroFIN02, contexto, digest
from pedidos.pagamentos.despacho import executar_despacho
from pedidos.pagamentos.efeitos import aplicar_material
from pedidos.pagamentos.inbox import receber_notificacao
from pedidos.pagamentos.snapshot import novo_snapshot_leitura
from pedidos.testes_fin02.fake import PSPFakeDuravel

URL = "/api/market/intelligence/"


@override_settings(DEBUG=True, INTEGRACAO_PAGAMENTO="sandbox")
class PonteTestes(CenarioFretes, TransactionTestCase):
    def setUp(self):
        super().setUp()
        self.tmp = tempfile.TemporaryDirectory(prefix="zenwaste-ponte-fake-")
        self.addCleanup(self.tmp.cleanup)
        self.fake = PSPFakeDuravel(Path(self.tmp.name)/"psp.sqlite3")
        self.pedido.situacao = "awaiting_payment"
        self.pedido.categoria_material_negociado = "Metal sintético"
        self.pedido.save(update_fields=["situacao", "categoria_material_negociado"])
        self.reserva.situacao = "pronta"
        self.reserva.save(update_fields=["situacao"])

    def sessao(self, chave="ponte-1"):
        from pedidos.pagamentos.persistencia import criar_intencao
        t = criar_intencao(self.pedido.pk, self.compradora, chave)
        executar_despacho(t.pk, self.fake, agora=timezone.now()+timedelta(seconds=1))
        return TentativaPagamento.objects.get(pk=t.pk)

    def confirmar(self, t=None):
        t = t or self.sessao()
        self.fake.definir(contexto(t), "confirmado")
        t = conciliar_consulta(t.pk, self.fake.consultar(contexto(t)), agora=timezone.now()+timedelta(seconds=1))
        aplicar_material(t.pk)
        self.pedido.refresh_from_db()
        return t

    def receber(self):
        f = self.novo(pedido_id=str(self.pedido.pk), quantidade=str(self.pedido.quantidade))
        return ConfirmacaoEntrega.objects.create(frete=f, empresa_confirmadora=self.compradora,
            nome_recebedor="PESSOA SINTÉTICA", dados_assinatura="ASSINATURA-FICTICIA-NAO-EXPORTAR", tipo_recebimento="completo")

    def financeiro(self, **campos):
        with novo_snapshot_leitura():
            return FonteFinanceiraFIN02().ler(empresa_id=campos.get("empresa_id", str(self.compradora.pk)),
                perspectiva=campos.get("perspectiva", "comprador"),
                pedidos_ids=campos.get("pedidos_ids", (str(self.pedido.pk),)))

    def avaliar(self, evidencias):
        n, = ler_negociacoes(str(self.compradora.pk), "comprador")
        return avaliar(n, evidencias, empresa_id=n.compradora_id, perspectiva="comprador", referencia=timezone.now())

    def posterior(self, t, tipo="refund", identificador="r1"):
        instante = datetime.fromisoformat(t.confirmacao.dados["confirmado_em"])
        self.fake.definir(contexto(t), "confirmado", instante=instante,
            posteriores=[{"tipo": tipo, "id": identificador, "valor":100}])
        return conciliar_consulta(t.pk, self.fake.consultar(contexto(t)), agora=timezone.now()+timedelta(seconds=1))

    def test_mapeamento_explicito_preserva_todos_os_campos(self):
        self.confirmar()
        leitura, = FonteFinanceiraPersistida().ler(empresa_id=str(self.compradora.pk), perspectiva="comprador", pedidos_ids=(str(self.pedido.pk),))
        e = mapear_evidencia(leitura)
        for campo in fields(EvidenciaFinanceira):
            self.assertEqual(getattr(e, campo.name), getattr(leitura, campo.name))
        self.assertFalse(e.producao_comprovada)
        self.assertIn("mock", e.comprovacao_ref)
        self.assertEqual(e, self.financeiro()[0])

    def test_versao_de_snapshot_desconhecida_nao_e_adaptada(self):
        self.confirmar()
        r, = FonteFinanceiraPersistida().ler(empresa_id=str(self.compradora.pk), perspectiva="comprador", pedidos_ids=(str(self.pedido.pk),))
        with self.assertRaises(ConsultaIndisponivel):
            mapear_evidencia(replace(r, snapshot_versao="desconhecida"))

    def test_digest_da_negociacao_igual_ao_financeiro_sem_inferir_campos(self):
        self.confirmar()
        n, = ler_negociacoes(str(self.compradora.pk), "comprador")
        e, = self.financeiro()
        self.assertEqual(snapshot_comercial(n), e.snapshot_comercial_sha256)
        self.assertEqual(snapshot_comercial(replace(n, quantidade=Decimal("10.0"), preco_unitario=Decimal("2.000"),
            valor_material=Decimal("20.000"), compradora_id=self.compradora.pk)), e.snapshot_comercial_sha256)
        self.assertIsNone(n.regiao)
        self.assertIsNone(n.qualidade)
        for alteracao in ({"qualidade":"suposta"}, {"regiao":"suposta"}, {"valor_material":Decimal("21")}, {"id":str(uuid.uuid4())}):
            self.assertNotEqual(snapshot_comercial(replace(n, **alteracao)), e.snapshot_comercial_sha256)

    def test_digest_divergente_e_rejeitado_mesmo_em_mock(self):
        self.confirmar()
        self.receber()
        e, = self.financeiro()
        self.assertEqual(self.avaliar([replace(e, snapshot_comercial_sha256="0"*64)])[1], "SNAPSHOT_COMERCIAL_DIVERGENTE")

    def test_empresa_perspectiva_e_pedidos_sao_restricoes_conjuntas(self):
        self.confirmar()
        self.assertEqual(self.financeiro(empresa_id=str(self.terceira.pk)), ())
        self.assertEqual(self.financeiro(perspectiva="vendedor"), ())
        self.assertEqual(self.financeiro(pedidos_ids=(str(uuid.uuid4()),)), ())
        self.assertEqual(len(self.financeiro(empresa_id=str(self.vendedora.pk), perspectiva="vendedor")), 1)

    def test_interna_rejeita_fora_de_transacao_e_isolamento_incorreto(self):
        opcoes = dict(empresa_id=str(self.compradora.pk), perspectiva="comprador", pedidos_ids=(str(self.pedido.pk),))
        with self.assertRaises(ErroFIN02):
            FonteFinanceiraFIN02().ler(**opcoes)
        with transaction.atomic(), self.assertRaisesMessage(ErroFIN02, "INCOMPATIVEL"):
            FonteFinanceiraFIN02().ler(**opcoes)
        with transaction.atomic():
            with connection.cursor() as q:
                q.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ WRITE")
            with self.assertRaisesMessage(ErroFIN02, "INCOMPATIVEL"):
                FonteFinanceiraFIN02().ler(**opcoes)

    def test_publica_preserva_fronteira_propria_e_read_only(self):
        self.confirmar()
        with novo_snapshot_leitura():
            with self.assertRaisesMessage(ErroFIN02, "FRONTEIRA_DE_COMMIT"):
                FonteFinanceiraPersistida().ler(empresa_id=str(self.compradora.pk), perspectiva="comprador", pedidos_ids=())
            with self.assertRaises(DatabaseError), transaction.atomic():
                Pedido.objects.filter(pk=self.pedido.pk).update(cancelamento_solicitado=True)
        self.pedido.refresh_from_db()
        self.assertFalse(self.pedido.cancelamento_solicitado)

    def test_mock_pago_e_recebido_continua_bloqueado_no_endpoint(self):
        self.confirmar()
        self.receber()
        e, = self.financeiro()
        self.assertEqual(self.avaliar([e])[1], "PROVENIENCIA_REAL_NAO_COMPROVADA")
        r = self.cliente(self.compradora).get(URL)
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data["situacao"], "aguardando_evidencia_financeira")
        self.assertEqual(r.data["resultados"], [])
        self.assertIsNone(r.data["proximo_cursor"])
        self.assertNotIn("ASSINATURA-FICTICIA", str(r.data))
        for n in ("comprovacao_ref", "referencia_externa", "pagadora_id"):
            self.assertNotIn(n, str(r.data))

    def test_legacy_paid_recebido_nao_produz_evidencia(self):
        self.pedido.situacao="paid"; self.pedido.save(update_fields=["situacao"])
        self.receber()
        self.assertEqual(self.financeiro(), ())
        r = self.cliente(self.compradora).get(URL)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data["resultados"], [])

    def test_estorno_e_contestacao_preservados_no_mapeamento(self):
        t = self.confirmar()
        self.posterior(t)
        e, = self.financeiro()
        self.assertEqual(e.fatos_posteriores[0].recurso.tipo.value, "refund")
        anterior = e.revisao
        self.posterior(t, "chargeback", "cb1")
        e, = self.financeiro()
        self.assertEqual({p.recurso.tipo.value for p in e.fatos_posteriores}, {"refund", "chargeback"})
        self.assertNotEqual(e.revisao, anterior)
        self.assertFalse(self.cliente(self.compradora).get(URL).data["resultados"])

    def test_inbox_pendente_fecha_completude_e_muda_revisao(self):
        t = self.confirmar()
        antes, = self.financeiro()
        self.assertTrue(antes.eventos_completos)
        receber_notificacao(self.fake.notificacao(contexto(t)))
        depois, = self.financeiro()
        self.assertFalse(depois.eventos_completos)
        self.assertNotEqual(antes.revisao, depois.revisao)
        self.assertFalse(self.cliente(self.compradora).get(URL).data["resultados"])

    def test_confirmacoes_de_duas_tentativas_nao_escolhem_vencedora(self):
        primeira = self.sessao()
        self.fake.definir(contexto(primeira), "rejeitado")
        conciliar_consulta(primeira.pk, self.fake.consultar(contexto(primeira)), agora=timezone.now()+timedelta(seconds=1))
        segunda = self.sessao("segunda")
        self.confirmar(segunda)
        self.fake.definir(contexto(primeira), "confirmado")
        conciliar_consulta(primeira.pk, self.fake.consultar(contexto(primeira)), agora=timezone.now()+timedelta(seconds=1))
        self.receber()
        evidencias = self.financeiro()
        self.assertEqual(len(evidencias), 2)
        self.assertEqual(self.avaliar(evidencias)[1], "EVIDENCIAS_FINANCEIRAS_CONFLITANTES")
        self.assertFalse(self.cliente(self.compradora).get(URL).data["resultados"])

    def test_get_compartilha_snapshot_autenticacao_comercial_e_financeiro(self):
        t = self.confirmar()
        self.receber()
        capturadas, pids, sqls = [], [], []
        financeiro_original = FonteFinanceiraPersistida._ler_no_snapshot
        def ler_financeiro(fonte, **kw):
            pids.append(connection.connection.get_backend_pid())
            self.assertEqual(kw["pedidos_ids"], (str(self.pedido.pk),))
            resultado = financeiro_original(fonte, **kw)
            capturadas.append(resultado)
            return resultado
        def ler_e_alterar(*a, **kw):
            resultado = ler_negociacoes(*a, **kw)
            pids.append(connection.connection.get_backend_pid())
            def escrever():
                close_old_connections()
                try:
                    self.posterior(t)
                finally:
                    close_old_connections()
            with ThreadPoolExecutor(max_workers=1) as pool:
                pool.submit(escrever).result(timeout=20)
            return resultado
        def observar(executar, sql, params, muitos, ctx):
            sqls.append(sql)
            return executar(sql, params, muitos, ctx)
        with connection.execute_wrapper(observar), patch("mercado.intelligence.interno.servico.ler_negociacoes", side_effect=ler_e_alterar), \
                patch.object(FonteFinanceiraPersistida, "_ler_no_snapshot", new=ler_financeiro):
            r = self.cliente(self.compradora).get(URL)
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(len(set(pids)), 1)
        self.assertEqual(capturadas[0][0].fatos_posteriores, ())
        self.assertEqual(len(self.financeiro()[0].fatos_posteriores), 1)
        self.assertNotEqual(capturadas[0][0].revisao, self.financeiro()[0].revisao)
        primeiro_select = next(i for i, s in enumerate(sqls) if s.lstrip().startswith("SELECT"))
        primeiro_set = next(i for i, s in enumerate(sqls) if s.startswith("SET TRANSACTION"))
        self.assertLess(primeiro_set, primeiro_select)
        self.assertEqual(sum(s.startswith("SET TRANSACTION") for s in sqls), 1)

    def test_identidades_e_provas_nao_sao_aceitas_no_cliente(self):
        self.confirmar()
        for parametro in ({"empresa_id":str(self.terceira.pk)}, {"pedidos_ids":str(self.pedido.pk)}, {"producao_comprovada":"true"}):
            self.assertEqual(self.cliente(self.compradora).get(URL, parametro).status_code, 400)
        self.assertEqual(self.cliente().get(URL).status_code, 401)

    def test_falha_da_leitura_e_503_sem_fallback(self):
        self.confirmar()
        with patch.object(FonteFinanceiraPersistida, "_ler_no_snapshot", side_effect=RuntimeError("PRIVADO")):
            r = self.cliente(self.compradora).get(URL)
        self.assertEqual(r.status_code, 503)
        self.assertEqual(r.data, {"codigo":"CONSULTA_INDISPONIVEL"})

    def test_material_com_frete_tem_mesmo_digest_sem_somar_frete(self):
        from pedidos.fluxo_frete import criar_transporte
        from fretes.models import CotacaoFrete
        self.pedido.modalidade_entrega="quote"; self.pedido.save(update_fields=["modalidade_entrega"])
        criar_transporte(self.pedido, "Destino sintético")
        transporte = self.pedido.transporte
        transporte.cotacao = CotacaoFrete.objects.create(frete=transporte.frete, transportadora=self.transportadora, valor=500, prazo_dias=2)
        transporte.valor_frete=Decimal(500); transporte.situacao="aguardando_pagamento"; transporte.save()
        self.pedido.valor_total=Decimal(520); self.pedido.save(update_fields=["valor_total"])
        self.confirmar()
        n, = ler_negociacoes(str(self.compradora.pk), "comprador")
        e, = self.financeiro()
        self.assertEqual(n.valor_material, Decimal(20))
        self.assertEqual(e.fato.valor_centavos, 2000)
        self.assertEqual(snapshot_comercial(n), e.snapshot_comercial_sha256)
        self.assertEqual(self.pedido.situacao, "pending")
        self.assertFalse(self.cliente(self.compradora).get(URL).data["resultados"])

    def test_historico_mock_nao_expoe_serie_mesmo_com_identidade_assinada(self):
        from mercado.intelligence.interno.apresentacao import SAL_SERIE, assinar
        self.confirmar()
        self.receber()
        sid = assinar({"empresa":str(self.compradora.pk), "perspectiva":"comprador"}, SAL_SERIE)
        r = self.cliente(self.compradora).get(URL+"series/"+sid+"/history/")
        self.assertEqual(r.status_code, 404)
        self.assertEqual(r.data, {"codigo":"RECURSO_NAO_ENCONTRADO"})

    def test_checkpoint_incompleto_permanece_incompleto_na_ponte(self):
        t = self.confirmar()
        self.receber()
        q = self.fake.consultar(contexto(t))
        conciliar_consulta(t.pk, replace(q, completo=False), agora=timezone.now()+timedelta(seconds=1))
        e, = self.financeiro()
        self.assertFalse(e.eventos_completos)
        self.assertEqual(self.cliente(self.compradora).get(URL).data["resultados"], [])

    def test_divergencia_comercial_fecha_leitura_sem_reescrever_fato(self):
        from produtos.models import Produto
        t = self.confirmar()
        self.receber()
        Produto.objects.filter(pk=self.produto.pk).update(empresa=self.terceira)
        e, = self.financeiro()
        self.assertEqual(e.conciliacao.value, "divergencia")
        self.assertFalse(e.eventos_completos)
        self.assertEqual(e.fato.correlacao.empresa_recebedora_id, str(self.vendedora.pk))
        self.assertEqual(self.cliente(self.compradora).get(URL).data["resultados"], [])
