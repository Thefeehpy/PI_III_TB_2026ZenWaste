from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import timedelta
from decimal import Decimal
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from threading import Barrier
from unittest.mock import patch
import uuid

from django.db import IntegrityError, close_old_connections, connection, transaction
from django.test import TransactionTestCase, override_settings
from django.utils import timezone

from anuncios.models import Reserva
from fretes.test_integracao import CenarioFretes
from pedidos.financeiro import (FinalidadeFinanceira, NotificacaoFinanceira, RecursoFinanceiro,
    SituacaoFinanceira, TipoRecursoFinanceiro)
from pedidos.models import (Pedido, TentativaPagamento, EventoWebhook, ObrigacaoPagamento,
    RegistroFinanceiro, RecursoPagamento, DespachoPagamento, EfeitoComercialPagamento)
from pedidos.pagamentos.conciliacao import conciliar_consulta, carregar_estado
from pedidos.pagamentos.consultas import FonteFinanceiraPersistida
from pedidos.pagamentos.contratos import ConsultaAdapter, ErroFIN02, contexto, digest
from pedidos.pagamentos.despacho import executar_despacho, solicitar_cancelamento
from pedidos.pagamentos.efeitos import aplicar_material
from pedidos.pagamentos.inbox import receber_notificacao, processar_notificacao
from pedidos.pagamentos.persistencia import criar_intencao
from produtos.disponibilidade import quantidade_comprometida
from produtos.models import MovimentacaoEstoque
from .fake import PSPFakeDuravel


@override_settings(DEBUG=True, INTEGRACAO_PAGAMENTO="sandbox")
class TestesFIN02(CenarioFretes, TransactionTestCase):
    def setUp(self):
        super().setUp()
        self.tmp = tempfile.TemporaryDirectory(prefix="fin02-fake-")
        self.addCleanup(self.tmp.cleanup)
        self.fake = PSPFakeDuravel(Path(self.tmp.name) / "psp.sqlite3")
        self.pedido.situacao = "awaiting_payment"
        self.pedido.save(update_fields=["situacao"])
        self.reserva.situacao = "pronta"
        self.reserva.save(update_fields=["situacao"])

    def intencao(self, chave="chave-fin02"):
        return criar_intencao(self.pedido.pk, self.compradora, chave)

    def sessao(self):
        t = self.intencao()
        executar_despacho(t.pk, self.fake, agora=timezone.now()+timedelta(seconds=1))
        return TentativaPagamento.objects.get(pk=t.pk)

    def confirmado(self, *, aplicar=False, **kwargs):
        t = self.sessao()
        self.fake.definir(contexto(t), "confirmado", **kwargs)
        t = conciliar_consulta(t.pk, self.fake.consultar(contexto(t)), agora=timezone.now()+timedelta(seconds=1))
        if aplicar:
            aplicar_material(t.pk)
        return t

    def leitura(self, **kw):
        return FonteFinanceiraPersistida().ler(empresa_id=str(self.compradora.pk), perspectiva="comprador",
            pedidos_ids=(str(self.pedido.pk),), **kw)

    def paralelo(self, funcao, n=2):
        barreira = Barrier(n)
        def worker(i):
            close_old_connections()
            try:
                barreira.wait(timeout=10)
                return funcao(i)
            finally:
                close_old_connections()
        with ThreadPoolExecutor(max_workers=n) as executor:
            return list(executor.map(worker, range(n)))

    def test_intencao_commitada_sem_chamada_ao_adapter_e_replay(self):
        t = self.intencao()
        self.assertEqual(self.fake.quantidade_sessoes(), 0)
        self.assertEqual(self.intencao().pk, t.pk)
        self.assertEqual(ObrigacaoPagamento.objects.count(), 1)
        self.assertEqual(DespachoPagamento.objects.get().estado, "novo")
        self.assertEqual(t.valor_centavos, 2000)
        self.assertEqual(t.contexto_sha256, contexto(t).digest)

    def test_intencao_concorrente_mesma_chave(self):
        ids = self.paralelo(lambda _: self.intencao().pk)
        self.assertEqual(ids[0], ids[1])
        self.assertEqual(TentativaPagamento.objects.count(), 1)

    def test_concorrencia_chaves_diferentes_nao_abre_duas_tentativas(self):
        def criar(i):
            try:
                return str(self.intencao(f"chave-{i}").pk)
            except ErroFIN02 as e:
                return e.codigo
        r = self.paralelo(criar)
        self.assertIn("OBRIGACAO_JA_RESERVADA", r)
        self.assertEqual(TentativaPagamento.objects.filter(ocupa_obrigacao=True).count(), 1)

    def test_sem_bypass_de_modo_ou_transacao_externa(self):
        for modo in ("MERCADO_PAGO_PROD", "MERCADO_PAGO_HOMOLOG", "sandbox"):
            with self.assertRaisesMessage(ErroFIN02, "SOMENTE_MOCK"):
                criar_intencao(self.pedido.pk, self.compradora, "k", modo=modo)
        with transaction.atomic(), self.assertRaisesMessage(ErroFIN02, "FRONTEIRA"):
            self.intencao()
        with self.assertRaises(ErroFIN02):
            criar_intencao(self.pedido.pk, self.compradora, "k", finalidade="frete")

    def test_resultado_perdido_recupera_mesma_referencia_chave_recurso(self):
        t = self.intencao()
        self.fake.perder_resposta = True
        with self.assertRaisesMessage(ErroFIN02, "RESULTADO_INDETERMINADO"):
            executar_despacho(t.pk, self.fake)
        t.refresh_from_db()
        self.assertEqual(t.financeiro_situacao, "indeterminado")
        c = contexto(t)
        executar_despacho(t.pk, self.fake, agora=timezone.now()+timedelta(seconds=5))
        t.refresh_from_db()
        self.assertEqual(contexto(t), c)
        self.assertEqual(t.financeiro_situacao, "pendente")
        self.assertEqual(self.fake.quantidade_sessoes(), 1)
        self.assertNotIn("privado", str(list(RegistroFinanceiro.objects.values_list("dados", flat=True))))

    def test_interrupcao_real_do_processo_depois_do_commit_externo(self):
        t = self.intencao()
        c = contexto(t)
        resultado = subprocess.run([sys.executable, "-B", "-m", "pedidos.testes_fin02.interromper", str(t.pk), self.fake.caminho],
            cwd=str(Path(__file__).resolve().parents[2]), env=os.environ.copy(), capture_output=True, timeout=40)
        self.assertEqual(resultado.returncode, 77, resultado.stderr.decode(errors="replace"))
        self.assertEqual(self.fake.quantidade_sessoes(), 1)
        self.assertEqual(DespachoPagamento.objects.get().estado, "enviando")
        executar_despacho(t.pk, PSPFakeDuravel(self.fake.caminho), agora=timezone.now()+timedelta(seconds=65))
        t.refresh_from_db()
        self.assertEqual(contexto(t), c)
        self.assertEqual(self.fake.quantidade_sessoes(), 1)
        self.assertEqual(DespachoPagamento.objects.get().estado, "concluido")

    def test_lease_concorrente_nao_chama_adapter_duas_vezes(self):
        t = self.intencao()
        def enviar(_):
            try:
                executar_despacho(t.pk, self.fake, agora=timezone.now()+timedelta(seconds=1))
                return "ok"
            except ErroFIN02 as e:
                return e.codigo
        self.paralelo(enviar)
        self.assertEqual(self.fake.quantidade_sessoes(), 1)
        self.assertEqual(DespachoPagamento.objects.get().tentativas, 1)

    def test_retries_limitados_preservam_intencao_e_reserva(self):
        t = self.intencao()
        with patch.object(self.fake, "criar_sessao", side_effect=TimeoutError), patch.object(self.fake, "recuperar_sessao", side_effect=TimeoutError):
            for i in range(3):
                with self.assertRaises(ErroFIN02):
                    executar_despacho(t.pk, self.fake, agora=timezone.now()+timedelta(seconds=100*i))
            with self.assertRaisesMessage(ErroFIN02, "REVISAO_MANUAL"):
                executar_despacho(t.pk, self.fake, agora=timezone.now()+timedelta(seconds=500))
        self.pedido.refresh_from_db()
        self.assertTrue(self.pedido.reserva_financeira_protegida)
        self.assertEqual(quantidade_comprometida(self.produto.pk, agora=timezone.now()+timedelta(days=5)), 10)

    def test_confirmacao_commitada_antes_da_baixa_e_baixa_unica(self):
        t = self.confirmado()
        self.assertIsNotNone(t.confirmacao_id)
        self.assertEqual(MovimentacaoEstoque.objects.count(), 0)
        self.paralelo(lambda _: aplicar_material(t.pk).pk)
        self.assertEqual(MovimentacaoEstoque.objects.count(), 1)
        self.produto.refresh_from_db(); self.pedido.refresh_from_db(); self.anuncio.refresh_from_db()
        self.assertEqual(self.produto.quantidade, 90)
        self.assertEqual(self.anuncio.nr_qtd, 90)
        self.assertEqual(self.pedido.situacao, "paid")
        self.assertEqual(quantidade_comprometida(self.produto.pk), 0)

    def test_falha_na_baixa_rollback_integral_e_reprocessamento(self):
        t = self.confirmado()
        from produtos.servicos import registrar_movimentacao_estoque as original
        def falhar(*a, **kw):
            original(*a, **kw)
            raise RuntimeError("segredo que nao deve sair")
        with patch("pedidos.pagamentos.efeitos.registrar_movimentacao_estoque", side_effect=falhar):
            with self.assertRaisesMessage(ErroFIN02, "FALHA_NA_BAIXA_COMERCIAL"):
                aplicar_material(t.pk)
        t.refresh_from_db(); self.produto.refresh_from_db(); self.pedido.refresh_from_db()
        self.assertIsNotNone(t.confirmacao_id)
        self.assertEqual(self.produto.quantidade, 100)
        self.assertFalse(self.pedido.material_cumprido)
        self.assertEqual(MovimentacaoEstoque.objects.count(), 0)
        self.assertEqual(EfeitoComercialPagamento.objects.get().estado, "falha")
        aplicar_material(t.pk)
        self.assertEqual(EfeitoComercialPagamento.objects.get().estado, "aplicado")
        self.assertEqual(MovimentacaoEstoque.objects.count(), 1)

    def test_confirmacao_tardia_preserva_fato_sem_renovar_reserva(self):
        t = self.sessao()
        c = contexto(t)
        self.fake.definir(c, "confirmado", instante=c.expira_em+timedelta(seconds=1))
        t = conciliar_consulta(t.pk, self.fake.consultar(c), agora=c.expira_em+timedelta(seconds=2))
        self.assertIsNotNone(t.confirmacao_id)
        self.assertNotEqual(t.conciliacao, "regular")
        with self.assertRaises(ErroFIN02):
            aplicar_material(t.pk, agora=c.expira_em+timedelta(seconds=2))
        self.assertEqual(MovimentacaoEstoque.objects.count(), 0)
        self.pedido.refresh_from_db(); self.assertEqual(self.pedido.reserva_expira_em, c.expira_em)

    def test_cancelamento_concorrente_com_confirmacao_preserva_fato(self):
        t = self.sessao()
        c = contexto(t)
        self.fake.definir(c, "confirmado")
        # O PSP já confirmou; a intenção comercial de cancelar chega antes da consulta.
        solicitar_cancelamento(t.pk, self.compradora, self.fake, agora=timezone.now()+timedelta(seconds=1))
        t.refresh_from_db(); self.pedido.refresh_from_db()
        self.assertIsNotNone(t.confirmacao_id)
        self.assertEqual(t.conciliacao, "cancelamento_comercial")
        self.assertTrue(self.pedido.cancelamento_solicitado)
        self.assertEqual(MovimentacaoEstoque.objects.count(), 0)

    def test_rejeicao_definitiva_libera_nova_tentativa_sem_renovar_prazo(self):
        t = self.sessao(); c = contexto(t)
        self.fake.definir(c, "rejeitado")
        t = conciliar_consulta(t.pk, self.fake.consultar(c), agora=timezone.now()+timedelta(seconds=1))
        self.assertFalse(t.ocupa_obrigacao)
        outra = self.intencao("nova-chave")
        self.assertNotEqual(outra.pk, t.pk)
        self.assertEqual(outra.obrigacao_id, t.obrigacao_id)
        self.assertEqual(outra.expira_em, c.expira_em)
        # Confirmação tardia da tentativa antiga não causa segunda baixa.
        self.fake.definir(c, "confirmado")
        t = conciliar_consulta(t.pk, self.fake.consultar(c), agora=timezone.now()+timedelta(seconds=1))
        self.assertIsNotNone(t.confirmacao_id)
        self.assertEqual(t.conciliacao, "conflito_de_fatos")
        self.assertEqual(TentativaPagamento.objects.filter(ocupa_obrigacao=True).count(), 1)

    def test_divergencias_nao_produzem_baixa_nem_confirmacao_aceita(self):
        t = self.sessao(); c = contexto(t)
        self.fake.definir(c, "confirmado")
        q = self.fake.consultar(c)
        p = c.recebedor.proveniencia
        variantes = [replace(q.observacao, valor_centavos=2001), replace(q.observacao, moeda="USD")]
        for correlacao in (replace(c.correlacao, finalidade=FinalidadeFinanceira.FRETE),
            replace(c.correlacao, empresa_recebedora_id=str(self.terceira.pk)),
            replace(c.correlacao, pedido_id=str(uuid.uuid4())), replace(c.correlacao, referencia_externa="outra"),
            replace(c.correlacao, tentativa_id=str(uuid.uuid4()))):
            variantes.append(replace(q.observacao, correlacao=correlacao))
        for prov in (replace(p, conta_recebedora_ref="outra"), replace(p, aplicacao_ref="outra")):
            variantes.append(replace(q.observacao, recurso=replace(q.observacao.recurso, proveniencia=prov)))
        variantes.append(replace(q.observacao, recurso=RecursoFinanceiro(TipoRecursoFinanceiro.ORDER, "order-fake", p)))
        for obs in variantes:
            with self.subTest(obs=obs):
                t = conciliar_consulta(t.pk, replace(q, observacao=obs), agora=timezone.now()+timedelta(seconds=1))
                self.assertEqual(t.conciliacao, "divergencia")
                self.assertIsNone(t.confirmacao_id)
        self.assertEqual(MovimentacaoEstoque.objects.count(), 0)

    def test_inbox_commitada_antes_do_ack_duplica_sem_reaplicar(self):
        t = self.sessao(); c = contexto(t)
        self.fake.definir(c, "confirmado")
        n = self.fake.notificacao(c)
        e = receber_notificacao(n)
        self.assertFalse(e.processado)
        self.assertIsNone(TentativaPagamento.objects.get(pk=t.pk).confirmacao_id)
        ids = self.paralelo(lambda _: receber_notificacao(n).pk)
        self.assertEqual(ids, [e.pk, e.pk])
        e = processar_notificacao(e.pk, self.fake, agora=timezone.now()+timedelta(seconds=1))
        self.assertTrue(e.processado)
        processar_notificacao(e.pk, self.fake)
        self.assertEqual(MovimentacaoEstoque.objects.count(), 1)

    def test_inbox_conflitante_durante_consulta_permanece_fechada(self):
        t = self.sessao(); c = contexto(t); n = self.fake.notificacao(c)
        e = receber_notificacao(n)
        outro = replace(n, recurso=replace(n.recurso, identificador="outro-id"))
        self.fake.antes_consulta = lambda: receber_notificacao(outro)
        e = processar_notificacao(e.pk, self.fake, agora=timezone.now()+timedelta(seconds=1))
        self.assertEqual(e.estado, "divergente")
        self.assertFalse(e.processado)

    def test_evento_orfao_duravel_e_reprocessavel(self):
        t = self.sessao(); c = contexto(t)
        q = self.fake.consultar(c)
        desconhecida = replace(q.observacao.correlacao, tentativa_id=str(uuid.uuid4()))
        n = replace(self.fake.notificacao(c), recurso=replace(q.observacao.recurso, identificador="recurso-ainda-nao-vinculado"))
        e = receber_notificacao(n)
        with patch.object(self.fake, "consultar_evento", return_value=replace(q, observacao=replace(q.observacao, correlacao=desconhecida), recurso_origem=n.recurso)):
            e = processar_notificacao(e.pk, self.fake)
        self.assertEqual(e.estado, "orfao")
        self.assertIsNone(e.pagamento_id)
        self.assertTrue(e.registros_financeiros.exists())
        with patch.object(self.fake, "consultar_evento", return_value=replace(q, recurso_origem=n.recurso)):
            e = processar_notificacao(e.pk, self.fake)
        self.assertTrue(e.processado)

    def test_eventos_fora_de_ordem_nao_apagam_confirmacao_ou_posteriores(self):
        t = self.sessao(); c = contexto(t); antiga = self.fake.consultar(c)
        self.fake.definir(c, "confirmado", posteriores=[{"tipo":"refund", "id":"refund-1", "valor":100}])
        t = conciliar_consulta(t.pk, self.fake.consultar(c), agora=timezone.now()+timedelta(seconds=1))
        confirmado = t.confirmacao_id
        t = conciliar_consulta(t.pk, antiga, agora=timezone.now()+timedelta(seconds=1))
        self.assertEqual(t.confirmacao_id, confirmado)
        self.assertEqual(t.financeiro_situacao, "confirmado")
        self.assertEqual(t.registros_financeiros.filter(tipo="posterior").count(), 1)
        self.assertEqual(t.checkpoint.dados["revisao_fonte"], 2)

    def test_estornos_e_contestacoes_sao_fatos_sem_movimentacao_automatica(self):
        t = self.confirmado(aplicar=True); c = contexto(t)
        posts = [{"tipo":"refund", "id":"refund-1", "valor":100}, {"tipo":"refund", "id":"refund-2", "valor":100},
            {"tipo":"chargeback", "id":"chargeback-1", "valor":500}]
        self.fake.definir(c, "confirmado", instante=datetime_confirmado(t), posteriores=posts)
        q = self.fake.consultar(c)
        for _ in range(2):
            t = conciliar_consulta(t.pk, q, agora=timezone.now()+timedelta(seconds=1))
        self.assertEqual(t.registros_financeiros.filter(tipo="posterior").count(), 3)
        self.assertEqual(MovimentacaoEstoque.objects.count(), 1)
        self.produto.refresh_from_db(); self.assertEqual(self.produto.quantidade, 90)

    def test_fonte_le_snapshot_completo_e_nunca_comprova_mock_como_producao(self):
        t = self.confirmado(aplicar=True)
        e, = self.leitura()
        self.assertEqual(e.fato.moeda, "BRL")
        self.assertEqual(e.fato.valor_centavos, 2000)
        self.assertEqual(e.fato.correlacao.finalidade, FinalidadeFinanceira.MATERIAL)
        self.assertEqual(e.snapshot_comercial_sha256, digest(t.obrigacao.snapshot))
        self.assertTrue(e.eventos_completos)
        self.assertFalse(e.producao_comprovada)
        self.assertEqual(e.conciliacao.value, "regular")
        self.assertEqual(FonteFinanceiraPersistida().ler(empresa_id=str(self.terceira.pk), perspectiva="comprador", pedidos_ids=(str(self.pedido.pk),)), ())
        receber_notificacao(self.fake.notificacao(contexto(t), evento="pendente"))
        self.assertFalse(self.leitura()[0].eventos_completos)

    def test_sem_checkpoint_completo_ou_baixa_nao_ha_elegibilidade(self):
        t = self.confirmado()
        self.assertEqual(self.leitura()[0].conciliacao.value, "cumprimento_inelegivel")
        q = self.fake.consultar(contexto(t))
        conciliar_consulta(t.pk, replace(q, completo=False), agora=timezone.now()+timedelta(seconds=1))
        self.assertFalse(self.leitura()[0].eventos_completos)

    def test_sql_protege_identidades_contexto_e_historico(self):
        t = self.confirmado()
        for modelo, pk, alteracao in ((TentativaPagamento, t.pk, {"chave_idempotencia":"trocada"}),
            (ObrigacaoPagamento, t.obrigacao_id, {"valor_centavos":999}),
            (RegistroFinanceiro, t.confirmacao_id, {"dados":{}}),
            (Pedido, self.pedido.pk, {"quantidade":Decimal("9")})):
            with self.subTest(modelo=modelo), self.assertRaises(IntegrityError), transaction.atomic():
                modelo.objects.filter(pk=pk).update(**alteracao)

    def test_legado_nao_e_convertido_ou_exposto_como_producao(self):
        TentativaPagamento.objects.create(pedido=self.pedido, provedor="sandbox", metodo="pix", situacao="pending",
            chave_idempotencia="legada", resumo_dados_requisicao="x"*64, valor_centavos=2000, referencia_provedor="referencia-legada")
        with self.assertRaisesMessage(ErroFIN02, "LEGADO"):
            self.intencao()
        self.assertEqual(self.leitura(), ())
        t = TentativaPagamento.objects.get(); self.assertEqual(t.modo, "desconhecido")
        self.assertEqual(t.referencia_provedor, "referencia-legada")

    def test_fluxo_legado_nao_expira_reserva_nova_nem_aciona_gateway(self):
        t = self.intencao()
        from pedidos.servicos import atualizar_situacao_pedido, iniciar_pagamento, cancelar_pedido
        atualizar_situacao_pedido(self.pedido)
        self.pedido.refresh_from_db(); self.assertTrue(self.pedido.reserva_financeira_protegida)
        from app.excecoes import ErroConflito
        with self.assertRaises(ErroConflito):
            iniciar_pagamento(self.pedido.pk, self.compradora, "pix", {}, "outra-chave")
        with self.assertRaises(ErroConflito):
            cancelar_pedido(self.pedido.pk, self.compradora)
        self.assertEqual(TentativaPagamento.objects.count(), 1)

    def test_material_com_cotacao_exclui_frete_e_nao_contrata_transporte(self):
        from pedidos.fluxo_frete import criar_transporte
        from fretes.models import CotacaoFrete
        from mtr.models import RascunhoMTR
        self.pedido.modalidade_entrega = "quote"
        self.pedido.save(update_fields=["modalidade_entrega"])
        criar_transporte(self.pedido, "Destino sintético")
        transporte = self.pedido.transporte
        cotacao = CotacaoFrete.objects.create(frete=transporte.frete, transportadora=self.transportadora, valor=125.50, prazo_dias=2)
        transporte.cotacao = cotacao; transporte.valor_frete = Decimal("125.50"); transporte.situacao = "aguardando_pagamento"
        transporte.save()
        self.pedido.valor_total = Decimal("145.50"); self.pedido.save(update_fields=["valor_total"])
        t = self.confirmado(aplicar=True)
        self.assertEqual(t.valor_centavos, 2000)
        self.pedido.refresh_from_db(); transporte.refresh_from_db(); cotacao.refresh_from_db()
        self.assertEqual(self.pedido.situacao, "pending")
        self.assertIsNone(self.pedido.pago_em)
        self.assertTrue(self.pedido.material_cumprido)
        self.assertEqual(transporte.situacao, "aguardando_pagamento")
        self.assertFalse(cotacao.aprovada)
        self.assertFalse(RascunhoMTR.objects.exists())
        self.assertEqual(quantidade_comprometida(self.produto.pk), 0)

    def test_expiracao_antes_do_primeiro_envio_nao_cria_sessao(self):
        t = self.intencao()
        executar_despacho(t.pk, self.fake, agora=t.expira_em+timedelta(seconds=1))
        t.refresh_from_db(); self.pedido.refresh_from_db()
        self.assertEqual(t.financeiro_situacao, "expirado")
        self.assertFalse(self.pedido.reserva_financeira_protegida)
        self.assertFalse(t.ocupa_obrigacao)
        self.assertEqual(self.fake.quantidade_sessoes(), 0)

    def test_cancelamento_antes_do_envio_nao_chama_psp(self):
        t = self.intencao()
        solicitar_cancelamento(t.pk, self.compradora, self.fake)
        t.refresh_from_db(); self.pedido.refresh_from_db()
        self.assertEqual(t.financeiro_situacao, "cancelado")
        self.assertEqual(self.pedido.situacao, "canceled")
        self.assertFalse(t.ocupa_obrigacao)
        self.assertEqual(self.fake.quantidade_sessoes(), 0)

    def test_concorrencia_cancelar_e_conciliar_nao_apaga_fato(self):
        t = self.sessao(); c = contexto(t)
        self.fake.definir(c, "confirmado")
        q = self.fake.consultar(c)
        def correr(i):
            try:
                return (solicitar_cancelamento(t.pk, self.compradora, self.fake, agora=timezone.now()+timedelta(seconds=1))
                    if i else conciliar_consulta(t.pk, q, agora=timezone.now()+timedelta(seconds=1)))
            except ErroFIN02:
                return None
        self.paralelo(correr)
        t.refresh_from_db()
        self.assertIsNotNone(t.confirmacao_id)
        self.assertEqual(t.financeiro_situacao, "confirmado")
        self.assertLessEqual(MovimentacaoEstoque.objects.count(), 1)

    def test_revalidacao_comercial_impede_baixa_de_compradora_desativada(self):
        t = self.confirmado()
        self.compradora.ativo = False; self.compradora.save(update_fields=["ativo"])
        with self.assertRaisesMessage(ErroFIN02, "OFERTA_INDISPONIVEL"):
            aplicar_material(t.pk)
        self.assertEqual(MovimentacaoEstoque.objects.count(), 0)
        self.assertTrue(TentativaPagamento.objects.get(pk=t.pk).confirmacao_id)

    def test_falha_de_conciliacao_depois_do_envio_e_recuperavel(self):
        t = self.intencao()
        with patch("pedidos.pagamentos.despacho.conciliar_consulta", side_effect=RuntimeError):
            with self.assertRaises(ErroFIN02):
                executar_despacho(t.pk, self.fake)
        self.assertEqual(self.fake.quantidade_sessoes(), 1)
        executar_despacho(t.pk, self.fake, agora=timezone.now()+timedelta(seconds=5))
        self.assertEqual(DespachoPagamento.objects.get().estado, "concluido")
        self.assertEqual(self.fake.quantidade_sessoes(), 1)

    def test_falha_depois_do_commit_financeiro_nao_regride_confirmacao(self):
        t = self.intencao()
        from pedidos.pagamentos.conciliacao import conciliar_consulta as original
        def confirmar_depois_falhar(tid, q, **kw):
            self.fake.definir(contexto(TentativaPagamento.objects.get(pk=tid)), "confirmado")
            q = self.fake.consultar(contexto(TentativaPagamento.objects.get(pk=tid)))
            original(tid, q, **kw)
            raise RuntimeError("falha depois do commit")
        with patch("pedidos.pagamentos.despacho.conciliar_consulta", side_effect=confirmar_depois_falhar):
            with self.assertRaises(ErroFIN02):
                executar_despacho(t.pk, self.fake, agora=timezone.now()+timedelta(seconds=1))
        t.refresh_from_db()
        self.assertIsNotNone(t.confirmacao_id)
        self.assertEqual(t.financeiro_situacao, "confirmado")
        self.assertEqual(t.conciliacao, "regular")
        executar_despacho(t.pk, self.fake, agora=timezone.now()+timedelta(seconds=5))
        self.assertEqual(MovimentacaoEstoque.objects.count(), 1)
        self.assertEqual(self.fake.quantidade_sessoes(), 1)

    def test_resposta_de_lease_antiga_nao_reabre_despacho(self):
        t = self.intencao()
        def recuperar_com_outro_worker():
            self.fake.antes_consulta = None
            executar_despacho(t.pk, self.fake, agora=timezone.now()+timedelta(seconds=65))
        self.fake.antes_consulta = recuperar_com_outro_worker
        executar_despacho(t.pk, self.fake, agora=timezone.now()+timedelta(seconds=1))
        d = DespachoPagamento.objects.get()
        self.assertEqual(d.estado, "concluido")
        self.assertEqual(d.tentativas, 2)
        self.assertIsNone(d.lease_token)
        self.assertEqual(self.fake.quantidade_sessoes(), 1)

    def test_lote_de_recuperacao_retomada_sem_nova_intencao(self):
        from pedidos.pagamentos.recuperacao import recuperar_pendencias
        self.intencao()
        r = recuperar_pendencias(self.fake, limite=1, agora=timezone.now()+timedelta(seconds=1))
        self.assertEqual(len(r), 1)
        self.assertEqual(self.fake.quantidade_sessoes(), 1)
        self.assertEqual(recuperar_pendencias(self.fake), ())

    def test_evento_antigo_consulta_estado_atual_e_nao_confia_no_webhook(self):
        t = self.sessao(); c = contexto(t)
        e = receber_notificacao(self.fake.notificacao(c))
        self.fake.definir(c, "confirmado")
        e = processar_notificacao(e.pk, self.fake, agora=timezone.now()+timedelta(seconds=1))
        self.assertTrue(e.processado)
        self.assertTrue(TentativaPagamento.objects.get(pk=t.pk).confirmacao_id)

    def test_notificacao_com_referencia_divergente_nao_libera_cumprimento(self):
        t = self.sessao(); c = contexto(t)
        self.fake.definir(c, "confirmado")
        e = receber_notificacao(self.fake.notificacao(c), referencia_externa="referencia-incorreta")
        e = processar_notificacao(e.pk, self.fake)
        self.assertFalse(e.processado)
        self.assertEqual(e.codigo_erro, "REFERENCIA_DA_NOTIFICACAO_DIVERGENTE")
        self.assertFalse(TentativaPagamento.objects.get(pk=t.pk).confirmacao_id)

    def test_checkpoint_incompleto_apos_posterior_nao_esconde_fato(self):
        t = self.confirmado(aplicar=True); c = contexto(t)
        self.fake.definir(c, "confirmado", instante=datetime_confirmado(t), posteriores=[{"tipo":"refund", "id":"r1", "valor":100}])
        q = self.fake.consultar(c)
        t = conciliar_consulta(t.pk, q, agora=timezone.now()+timedelta(seconds=1))
        t = conciliar_consulta(t.pk, replace(q, revisao=q.revisao+1, posteriores=()), agora=timezone.now()+timedelta(seconds=1))
        e, = self.leitura()
        self.assertFalse(e.eventos_completos)
        self.assertEqual(len(e.fatos_posteriores), 1)

    def test_mesma_revisao_com_conteudo_distinto_fica_em_conflito(self):
        t = self.sessao(); q = self.fake.consultar(contexto(t))
        obs = replace(q.observacao, situacao=SituacaoFinanceira.CONFIRMADO)
        t = conciliar_consulta(t.pk, replace(q, observacao=obs), agora=timezone.now()+timedelta(seconds=1))
        self.assertIsNotNone(t.confirmacao_id)
        self.assertEqual(t.conciliacao, "conflito_de_fatos")

    def test_revisao_da_leitura_muda_quando_nova_inbox_fecha_completude(self):
        t = self.confirmado(aplicar=True)
        antes, = self.leitura()
        receber_notificacao(self.fake.notificacao(contexto(t), evento="notificacao-nova"))
        depois, = self.leitura()
        self.assertNotEqual(antes.revisao, depois.revisao)
        self.assertFalse(depois.eventos_completos)

    def test_fonte_le_multiplas_tabelas_no_mesmo_snapshot(self):
        t = self.confirmado(aplicar=True); c = contexto(t)
        antes, = self.leitura()
        from pedidos.pagamentos.persistencia import snapshot_pedido as original
        def chegada_concorrente(p, v):
            def alterar():
                close_old_connections()
                try:
                    self.fake.definir(c, "confirmado", instante=datetime_confirmado(t), posteriores=[{"tipo":"chargeback", "id":"cb1", "valor":100}])
                    conciliar_consulta(t.pk, self.fake.consultar(c), agora=timezone.now()+timedelta(seconds=1))
                finally:
                    close_old_connections()
            with ThreadPoolExecutor(max_workers=1) as pool:
                pool.submit(alterar).result(timeout=15)
            return original(p, v)
        with patch("pedidos.pagamentos.consultas.snapshot_pedido", side_effect=chegada_concorrente):
            durante, = self.leitura()
        depois, = self.leitura()
        self.assertEqual(durante.revisao, antes.revisao)
        self.assertEqual(durante.fatos_posteriores, ())
        self.assertNotEqual(depois.revisao, antes.revisao)
        self.assertEqual(len(depois.fatos_posteriores), 1)

    def test_recurso_tipado_unico_por_namespace_e_nao_por_identificador_simples(self):
        t = self.sessao()
        campos = dict(tentativa=t, provedor=t.provedor, ambiente=t.ambiente, conta_recebedora_ref=t.conta_recebedora_ref,
            aplicacao_ref=t.aplicacao_ref, identificador="mesmo-id")
        RecursoPagamento.objects.create(tipo="payment", **campos)
        RecursoPagamento.objects.create(tipo="refund", **campos)
        with self.assertRaises(IntegrityError), transaction.atomic():
            RecursoPagamento.objects.create(tipo="payment", **campos)
        n = self.fake.notificacao(contexto(t), evento="mesmo-evento")
        e1 = receber_notificacao(n)
        outro_p = replace(n.recurso.proveniencia, aplicacao_ref="outra-aplicacao-mock")
        e2 = receber_notificacao(replace(n, recurso=replace(n.recurso, proveniencia=outro_p)))
        self.assertNotEqual(e1.pk, e2.pk)

    def test_leitura_vendedor_e_separacao_dos_participantes(self):
        self.confirmado(aplicar=True)
        fonte = FonteFinanceiraPersistida()
        self.assertEqual(len(fonte.ler(empresa_id=str(self.vendedora.pk), perspectiva="vendedor", pedidos_ids=(str(self.pedido.pk),))), 1)
        self.assertEqual(fonte.ler(empresa_id=str(self.compradora.pk), perspectiva="vendedor", pedidos_ids=(str(self.pedido.pk),)), ())

    def test_fato_posterior_invalido_preserva_confirmacao_sem_baixa(self):
        t = self.sessao(); c = contexto(t)
        self.fake.definir(c, "confirmado")
        q = self.fake.consultar(c)
        t = conciliar_consulta(t.pk, replace(q, posteriores=(object(),)), agora=timezone.now()+timedelta(seconds=1))
        self.assertIsNotNone(t.confirmacao_id)
        self.assertEqual(t.conciliacao, "divergencia")
        self.assertFalse(t.checkpoint.dados["completo"])
        with self.assertRaises(ErroFIN02):
            aplicar_material(t.pk)

    def test_pagadora_observada_divergente_ou_ausente_fecha_elegibilidade(self):
        t = self.sessao(); c = contexto(t)
        self.fake.definir(c, "confirmado")
        q = self.fake.consultar(c)
        for pagadora in ("", str(self.terceira.pk)):
            t = conciliar_consulta(t.pk, replace(q, pagadora_id=pagadora), agora=timezone.now()+timedelta(seconds=1))
            self.assertEqual(t.conciliacao, "divergencia")
            self.assertIsNone(t.confirmacao_id)

    def test_outros_ambientes_nao_conciliam_com_mock(self):
        from pedidos.financeiro import AmbienteFinanceiro, ModoFinanceiro, ProvedorFinanceiro, ProvenienciaFinanceira
        t = self.sessao(); c = contexto(t)
        self.fake.definir(c, "confirmado")
        q = self.fake.consultar(c)
        for modo, ambiente in ((ModoFinanceiro.MERCADO_PAGO_HOMOLOG, AmbienteFinanceiro.HOMOLOGACAO),
                               (ModoFinanceiro.MERCADO_PAGO_PROD, AmbienteFinanceiro.PRODUCAO)):
            p = ProvenienciaFinanceira(modo, ProvedorFinanceiro.MERCADO_PAGO, ambiente, c.recebedor.proveniencia.conta_recebedora_ref,
                c.recebedor.proveniencia.aplicacao_ref)
            obs = replace(q.observacao, recurso=replace(q.observacao.recurso, proveniencia=p), correlacao=replace(q.observacao.correlacao, proveniencia=p))
            t = conciliar_consulta(t.pk, replace(q, observacao=obs), agora=timezone.now()+timedelta(seconds=1))
            self.assertEqual(t.conciliacao, "divergencia")
            self.assertIsNone(t.confirmacao_id)


def datetime_confirmado(t):
    from datetime import datetime
    return datetime.fromisoformat(t.confirmacao.dados["confirmado_em"])
