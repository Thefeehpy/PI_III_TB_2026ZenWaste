from datetime import timedelta

from django.test import TestCase, override_settings
from django.utils import timezone

from fretes.models import Frete, HistoricoFrete
from pedidos.models import Pedido
from pedidos import test_cotacao_aberta as cenario_cotacao
from fretes.test_integracao import CenarioFretes


@override_settings(DEBUG=True, INTEGRACAO_PAGAMENTO="sandbox")
class TestesSecoesAuditoria(CenarioFretes, TestCase):
    comprar = cenario_cotacao.TestesCotacaoAberta.comprar
    criar = cenario_cotacao.TestesCotacaoAberta.criar
    post = cenario_cotacao.TestesCotacaoAberta.post
    portal = cenario_cotacao.TestesCotacaoAberta.portal

    def setUp(self):
        super().setUp()
        self.anuncio.localizacao = "Rua Coleta, 100"
        self.anuncio.save(update_fields=["localizacao"])

    def listar(self, secao=None, empresa=None, **filtros):
        parametros = {**({"secao": secao} if secao else {}), **filtros}
        resposta = self.cliente(empresa or self.vendedora).get("/api/fretes/", parametros)
        self.assertEqual(resposta.status_code, 200, resposta.data)
        return resposta.data

    def ids(self, secao=None, empresa=None):
        return {r["id"] for r in self.listar(secao, empresa)["resultados"]}

    def test_aprovacao_separa_pendentes_de_avulsos_e_preserva_consulta_antiga(self):
        _, pendente = self.criar()
        avulso = self.novo()
        self.assertEqual(self.ids("aguardando_aprovacao"), {str(pendente.pk)})
        self.assertEqual(self.ids("acompanhamento"), {str(avulso.pk)})
        self.assertEqual(self.ids(), {str(pendente.pk), str(avulso.pk)})

    def test_filtro_ocorre_antes_da_paginacao_sem_perder_registros(self):
        esperados = {str(self.criar()[1].pk) for _ in range(4)}
        self.novo()
        _, confirmado = self.criar()
        self.assertEqual(self.post(confirmado, "confirmar-carga").status_code, 200)
        encontrados = []
        for pagina in range(1, 5):
            dados = self.listar("aguardando_aprovacao", pagina=pagina, tamanho_pagina=1)
            self.assertEqual(dados["paginacao"]["total"], 4)
            self.assertEqual(dados["paginacao"]["total_paginas"], 4)
            encontrados.extend(r["id"] for r in dados["resultados"])
        self.assertEqual(len(encontrados), 4)
        self.assertEqual(set(encontrados), esperados)

    def test_aprovacao_e_exclusiva_da_vendedora_e_compradora_acompanha_pendente(self):
        _, pendente = self.criar()
        for empresa in (self.compradora, self.transportadora, self.terceira):
            self.assertEqual(self.ids("aguardando_aprovacao", empresa), set())
        self.assertEqual(self.ids("acompanhamento", self.compradora), {str(pendente.pk)})
        self.assertEqual(self.ids("acompanhamento", self.terceira), set())

    def test_confirmacao_move_para_acompanhamento_e_libera_oportunidade(self):
        _, frete = self.criar()
        self.assertEqual(self.portal(self.transportadora).data["paginacao"]["total"], 0)
        self.assertEqual(self.post(frete, "confirmar-carga").status_code, 200)
        self.assertEqual(self.ids("aguardando_aprovacao"), set())
        self.assertEqual(self.ids("acompanhamento"), {str(frete.pk)})
        self.assertEqual(self.portal(self.transportadora).data["paginacao"]["total"], 1)

    def test_recusa_permanece_no_acompanhamento_sem_publicar_oportunidade(self):
        _, frete = self.criar()
        self.assertEqual(self.post(frete, "recusar-carga", {"motivo": "Indisponível"}).status_code, 200)
        self.assertEqual(self.ids("aguardando_aprovacao"), set())
        self.assertEqual(self.ids("acompanhamento"), {str(frete.pk)})
        self.assertEqual(self.portal(self.transportadora).data["paginacao"]["total"], 0)

    def test_expirados_e_cancelamento_solicitado_nao_exigem_aprovacao_e_leitura_nao_muta(self):
        p1, f1 = self.criar()
        p2, f2 = self.criar()
        Pedido.objects.filter(pk=p1["id"]).update(reserva_expira_em=timezone.now() - timedelta(seconds=1))
        Pedido.objects.filter(pk=p2["id"]).update(cancelamento_solicitado=True)
        antes = list(Frete.objects.values())
        historico = HistoricoFrete.objects.count()
        self.assertEqual(self.ids("aguardando_aprovacao"), set())
        self.assertEqual(self.ids("acompanhamento"), {str(f1.pk), str(f2.pk)})
        self.assertEqual(list(Frete.objects.values()), antes)
        self.assertEqual(HistoricoFrete.objects.count(), historico)

    def test_secao_invalida_e_acesso_sem_autenticacao(self):
        self.assertEqual(self.cliente(self.vendedora).get("/api/fretes/", {"secao": "invalida"}).status_code, 400)
        self.assertEqual(self.cliente().get("/api/fretes/", {"secao": "aguardando_aprovacao"}).status_code, 401)
