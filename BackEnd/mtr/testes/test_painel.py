from datetime import timedelta
from uuid import uuid4
from django.test import TestCase, override_settings
from django.utils import timezone
from fretes.test_integracao import CenarioFretes
from pedidos import test_fluxo_frete as compra
from pedidos.models import Pedido
from mtr.models import RascunhoMTR, EventoMTR, OperadorMTR, RevisaoMTR, RevisaoAmbientalSIGOR, DespachoSIGOR


@override_settings(DEBUG=True, INTEGRACAO_PAGAMENTO="sandbox")
class PainelEExclusaoMTR(CenarioFretes, TestCase):
    comprar = compra.TestesCompraComFrete.comprar
    carga = compra.TestesCompraComFrete.carga
    cotado = compra.TestesCompraComFrete.cotado
    selecionar = compra.TestesCompraComFrete.selecionar
    selecionado = compra.TestesCompraComFrete.selecionado
    pix = compra.TestesCompraComFrete.pix
    pagar = compra.TestesCompraComFrete.pagar

    def painel(self, secao="cargas", empresa=None, **filtros):
        r = self.cliente(empresa or self.vendedora).get("/api/mtr/painel/", {"secao": secao, **filtros})
        self.assertEqual(r.status_code, 200, r.data)
        return r.data

    def independente(self):
        r = self.cliente(self.vendedora).post("/api/mtr/rascunhos/", {"tipo": "HOMOLOGACAO_INDEPENDENTE"}, format="json", HTTP_IDEMPOTENCY_KEY=str(uuid4()))
        self.assertEqual(r.status_code, 201, r.data)
        return RascunhoMTR.objects.get(pk=r.data["id"])

    def test_simulacao_anterior_fica_no_historico_e_nao_na_fila_a_enviar(self):
        atual = self.independente()
        anterior = self.cliente(self.vendedora).post('/api/mtr/rascunhos/',
            {'tipo': 'HOMOLOGACAO_INDEPENDENTE', 'finalidade': 'SIMULACAO_LOCAL'}, format='json',
            HTTP_IDEMPOTENCY_KEY=str(uuid4()))
        self.assertEqual(anterior.status_code, 201, anterior.data)
        fila = self.painel('rascunhos')
        self.assertEqual([x['id'] for x in fila['resultados']], [str(atual.pk)])
        historia = self.painel('historico')
        self.assertEqual([x['id'] for x in historia['resultados']], [anterior.data['id']])
        self.assertTrue(historia['resultados'][0]['simulado'])

    def excluir(self, r, empresa=None, versao=None, chave=None):
        return self.cliente(empresa or self.vendedora).post(f"/api/mtr/rascunhos/{r.pk}/excluir/", {"versao": versao if versao is not None else r.versao},
            format="json", HTTP_IDEMPOTENCY_KEY=chave or str(uuid4()))

    def operador(self):
        return OperadorMTR.objects.get_or_create(empresa=self.vendedora, usuario=None, nome_declarado="Responsável teste", matricula="123")[0]

    def despacho(self, r, estado="PREPARADA", simulado=True):
        op = self.operador()
        rev = RevisaoAmbientalSIGOR.objects.create(rascunho=r, operador=op, snapshot={}, resumo="a" * 64)
        tentou = estado != "PREPARADA"
        return DespachoSIGOR.objects.create(rascunho=r, revisao=rev, operador=op, referencia="TESTE-" + uuid4().hex[:20],
            payload_wire="{}", resumo="b" * 64, simulado=simulado, estado=estado, tentativas=int(tentou),
            trabalhador=uuid4() if tentou else None, iniciada_em=timezone.now() if tentou else None,
            limite_trabalhador=timezone.now() if tentou else None, resultado={"numero_nacional": "123456"} if estado == "CONFIRMADA" else {})

    def test_frete_acordado_aguarda_pagamento_depois_aguarda_emissao_sem_duplicar_rascunho(self):
        p, f, c = self.selecionado()
        item = self.painel()["resultados"][0]
        self.assertEqual(item["situacao"], "aguardando_pagamento")
        self.assertEqual(item["transportadora"], self.transportadora.razao_social)
        self.assertIsNone(item["rascunho_id"])
        self.assertEqual(self.pagar(p).status_code, 200)
        item = self.painel()["resultados"][0]
        self.assertEqual(item["situacao"], "aguardando_emissao")
        self.assertIsNotNone(item["rascunho_id"])
        self.assertFalse(item["pode_excluir"])
        self.assertEqual(self.painel()["contagens"]["aguardando_emissao"], 1)
        self.assertEqual(RascunhoMTR.objects.filter(frete=f).count(), 1)
        self.assertEqual(self.painel("rascunhos")["paginacao"]["total"], 0)
        self.assertEqual(self.painel("historico")["paginacao"]["total"], 0)

    def test_pedido_sem_proposta_escolhida_nao_entra_na_fila(self):
        self.comprar()
        self.assertEqual(self.painel()["paginacao"]["total"], 0)

    def test_expiracao_e_cancelamento_removem_pagamento_pendente(self):
        p, _, _ = self.selecionado()
        Pedido.objects.filter(pk=p["id"]).update(reserva_expira_em=timezone.now() - timedelta(seconds=1))
        self.assertEqual(self.painel()["paginacao"]["total"], 0)
        Pedido.objects.filter(pk=p["id"]).update(reserva_expira_em=timezone.now() + timedelta(days=1), cancelamento_solicitado=True)
        self.assertEqual(self.painel()["paginacao"]["total"], 0)

    def test_fila_e_rascunhos_isolados_por_empresa(self):
        p, _, _ = self.selecionado(); self.pagar(p); self.independente()
        for empresa in (self.compradora, self.transportadora, self.terceira):
            for secao in ("cargas", "rascunhos", "historico"):
                self.assertEqual(self.painel(secao, empresa)["paginacao"]["total"], 0)

    def test_paginacao_alcanca_mais_de_cinquenta_rascunhos(self):
        RascunhoMTR.objects.bulk_create([RascunhoMTR(empresa=self.vendedora, ambiente="HOMOLOGACAO") for _ in range(55)])
        ids = []
        for pagina in range(1, 7):
            r = self.painel("rascunhos", pagina=pagina, tamanho_pagina=10)
            self.assertEqual(r["paginacao"]["total"], 55)
            ids.extend(v["id"] for v in r["resultados"])
        self.assertEqual(len(set(ids)), 55)

    def test_filtros_servidor_respeitam_periodo_situacao_operacao_e_empresa(self):
        hoje = timezone.localdate()
        oficial = self.independente()
        self.despacho(oficial, "CONFIRMADA", simulado=False)
        simulacao = self.independente()
        self.despacho(simulacao, "CONFIRMADA", simulado=True)
        dados = {"operacao": "independente", "situacao": "confirmada", "de": hoje.isoformat(),
                 "ate": hoje.isoformat(), "tamanho_pagina": 1}
        lista = self.painel("historico", **dados)
        self.assertEqual(lista["paginacao"]["total"], 1)
        self.assertEqual(lista["resultados"][0]["id"], str(oficial.pk))
        self.assertEqual(self.painel("historico", self.terceira, **dados)["paginacao"]["total"], 0)
        self.assertEqual(self.painel("historico", **{**dados, "operacao": "frete"})["paginacao"]["total"], 0)
        anterior = (hoje - timedelta(days=1)).isoformat()
        self.assertEqual(self.painel("historico", **{**dados, "de": anterior, "ate": anterior})["paginacao"]["total"], 0)
        resp = self.cliente(self.vendedora).get("/api/mtr/painel/", {"de": hoje.isoformat(), "ate": anterior})
        self.assertEqual(resp.status_code, 400)

    def test_exclusao_e_idempotente_preserva_registro_e_historico_e_oculta_acessos(self):
        r = self.independente(); chave = str(uuid4())
        antes = EventoMTR.objects.filter(rascunho=r).count()
        for _ in range(2): self.assertEqual(self.excluir(r, chave=chave).status_code, 200)
        r.refresh_from_db(); self.assertIsNotNone(r.excluido_em)
        self.assertEqual(EventoMTR.objects.filter(rascunho=r).count(), antes + 1)
        self.assertEqual(self.painel("rascunhos")["paginacao"]["total"], 0)
        self.assertEqual(self.cliente(self.vendedora).get("/api/mtr/rascunhos/").data["resultados"], [])
        for sufixo in ("", "validacao/"):
            self.assertEqual(self.cliente(self.vendedora).get(f"/api/mtr/rascunhos/{r.pk}/{sufixo}").status_code, 404)
        self.assertEqual(self.excluir(r).status_code, 404)

    def test_exclusao_rejeita_empresa_alheia_versao_antiga_e_chave_reutilizada(self):
        r = self.independente()
        self.assertEqual(self.excluir(r, self.terceira).status_code, 404)
        self.assertEqual(self.excluir(r, versao=999).status_code, 412)
        chave = str(uuid4()); self.assertEqual(self.excluir(r, chave=chave).status_code, 200)
        self.assertEqual(self.excluir(r, versao=2, chave=chave).status_code, 409)

    def test_rascunho_do_pedido_pago_nao_pode_ser_excluido(self):
        p, f, _ = self.selecionado(); self.pagar(p)
        r = RascunhoMTR.objects.get(frete=f)
        self.assertEqual(self.excluir(r).status_code, 409)
        r.refresh_from_db(); self.assertIsNone(r.excluido_em)

    def test_revisoes_e_intencoes_protegem_rascunho_mesmo_com_estado_inicial(self):
        r = self.independente()
        RevisaoMTR.objects.create(rascunho=r, operador=self.operador(), versao=1, snapshot={}, resumo="a" * 64)
        self.assertEqual(self.excluir(r).status_code, 409)
        candidatos = [(estado, self.independente()) for estado in ("PREPARADA", "INDETERMINADA", "CONFIRMADA")]
        for estado, r in candidatos:
            with self.subTest(estado=estado):
                self.despacho(r, estado)
                self.assertEqual(self.excluir(r).status_code, 409)
        self.assertEqual(self.painel("rascunhos")["paginacao"]["total"], 0)
        self.assertEqual(self.painel("historico")["paginacao"]["total"], 4)

    def test_simulacao_nao_tira_carga_paga_da_pendencia_de_emissao_oficial(self):
        p, f, _ = self.selecionado(); self.pagar(p)
        r = RascunhoMTR.objects.get(frete=f); self.despacho(r, "CONFIRMADA")
        item = self.painel()["resultados"][0]
        self.assertEqual(item["situacao"], "aguardando_emissao")
        self.assertTrue(item["simulado"])
        self.assertFalse(item["emissao_oficial"])
        self.assertEqual(self.painel("historico")["paginacao"]["total"], 0)

    def test_emissao_confirmada_vai_para_historico_sem_nova_obrigacao(self):
        p, f, _ = self.selecionado(); self.pagar(p)
        self.despacho(RascunhoMTR.objects.get(frete=f), "CONFIRMADA", simulado=False)
        self.assertEqual(self.painel()["paginacao"]["total"], 0)
        item = self.painel("historico")["resultados"][0]
        self.assertTrue(item["emissao_oficial"])
        self.assertFalse(item["pode_excluir"])

    def test_contrato_autenticacao_busca_e_consulta_sem_escrita(self):
        p, _, _ = self.selecionado()
        antes = list(Pedido.objects.values())
        self.assertEqual(self.painel(busca="inexistente")["paginacao"]["total"], 0)
        self.assertEqual(self.painel(busca=p["number"])["paginacao"]["total"], 1)
        self.assertEqual(list(Pedido.objects.values()), antes)
        self.assertEqual(self.cliente().get("/api/mtr/painel/").status_code, 401)
        for parametros in ({"secao": "invalida"}, {"pagina": 0}, {"tamanho_pagina": 51}):
            self.assertEqual(self.cliente(self.vendedora).get("/api/mtr/painel/", parametros).status_code, 400)
