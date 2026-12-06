"""Integração real de pedidos/fretes/MTR em PostgreSQL descartável, sem governo."""
from datetime import timedelta
from decimal import Decimal
from uuid import uuid4
from unittest.mock import patch
from django.test import TestCase, override_settings
from django.utils import timezone
from fretes.test_integracao import CenarioFretes
from fretes.models import CotacaoFrete, Frete
from pedidos.models import Pedido, TentativaPagamento
from mtr.models import RascunhoMTR


@override_settings(DEBUG=True, INTEGRACAO_PAGAMENTO="sandbox")
class TestesCompraComFrete(CenarioFretes, TestCase):
    def comprar(self, codigo=201, **alteracoes):
        dados = {"listingId":self.anuncio.pk, "quantity":"2.000", "fulfillment":"quote",
            "destination":"Rua Destino, 100, São Paulo/SP, 01000-000",
            "buyer":{"name":self.compradora.razao_social, "email":self.compradora.email,
                "document":self.compradora.cnpj, "phone":self.compradora.telefone_whatsapp}, **alteracoes}
        r = self.cliente(self.compradora).post("/api/orders/", dados, format="json", HTTP_IDEMPOTENCY_KEY=str(uuid4()))
        self.assertEqual(r.status_code,codigo,r.data)
        return r.data

    def carga(self, pedido):
        f = Frete.objects.get(pk=pedido["shipping"]["freightId"])
        self.comando(f,"preparar-carga",{"origem":"Rua Origem 200, São Paulo/SP", "peso_toneladas":"0.002",
            "cubagem_m3":"1.000", "quantidade_volumes":1,"condicoes_carga":"Carga paletizada; coleta das 8h às 17h."})
        return f

    def cotado(self):
        p = self.comprar(); f = self.carga(p)
        self.comando(f,"convidar-transportadoras",{"transportadoras_ids":[self.transportadora.pk]}, empresa=self.compradora)
        f = self.comando(f,"enviar-cotacao",{"valor":"125.50", "prazo_dias":2,"observacao":"Seguro incluso"},empresa=self.transportadora)
        return p, f, f.cotacoes.get()

    def selecionar(self,p,c,empresa=None,chave=None):
        return self.cliente(empresa or self.compradora).post(f'/api/orders/{p["id"]}/shipping/select/',
            {"cotacao_id":str(c.pk),"versao_cotacao":c.versao_negociacao,"confirmar_total":True,"total_centavos":int(c.valor*100)+400},format="json",HTTP_IDEMPOTENCY_KEY=chave or str(uuid4()))

    def selecionado(self):
        p,f,c=self.cotado();r=self.selecionar(p,c);self.assertEqual(r.status_code,200,r.data)
        return r.data,f,c

    def pix(self,p):
        return self.cliente(self.compradora).post(f'/api/orders/{p["id"]}/pix/',{},format="json",HTTP_IDEMPOTENCY_KEY=str(uuid4()))

    def pagar(self,p):
        self.assertEqual(self.pix(p).status_code,200)
        return self.cliente(self.compradora).post(f'/api/orders/{p["id"]}/sandbox-result/',{"result":"paid"},format="json")

    def test_fluxo_completo_contrata_somente_no_pagamento_e_cria_rascunho(self):
        p,f,c=self.selecionado()
        self.assertEqual(p["totalCents"],12950)
        self.assertEqual(p["shipping"]["materialCents"],400)
        f.refresh_from_db();c.refresh_from_db()
        self.assertIsNone(f.transportadora_id);self.assertFalse(c.aprovada)
        self.assertFalse(RascunhoMTR.objects.filter(frete=f).exists())
        r=self.pix(p);self.assertEqual(r.status_code,200,r.data)
        self.assertEqual(r.data["status"],"pending")
        f.refresh_from_db();self.assertIsNone(f.transportadora_id)
        r=self.cliente(self.compradora).post(f'/api/orders/{p["id"]}/sandbox-result/',{"result":"paid"},format="json")
        self.assertEqual(r.status_code,200,r.data)
        self.assertEqual(r.data["shipping"]["status"],"contratado")
        self.assertEqual(r.data["shipping"]["payoutStatus"],"em_aberto_homologacao")
        f.refresh_from_db();c.refresh_from_db()
        self.assertEqual(f.transportadora_id,self.transportadora.pk);self.assertTrue(c.aprovada)
        m=RascunhoMTR.objects.get(frete=f)
        self.assertEqual(m.ambiente,"HOMOLOGACAO");self.assertEqual(m.estado,"RASCUNHO")
        self.assertNotIn("resCodigoIbama",m.dados)
        self.assertFalse(r.data["shipping"]["mtr"]["documentAvailable"])
        self.produto.refresh_from_db();self.assertEqual(self.produto.quantidade,Decimal("98"))

    def test_pagamento_bloqueado_sem_proposta_e_carga(self):
        p=self.comprar()
        self.assertEqual(self.pix(p).status_code,409)
        self.assertEqual(TentativaPagamento.objects.count(),0)

    def test_vendedora_nao_convida_ou_aprova_no_novo_fluxo(self):
        p,f,c=self.cotado()
        for acao,dados,codigo in [("convidar-transportadoras",{"transportadoras_ids":[self.concorrente.pk]},403),("aprovar-cotacao",{"cotacao_id":str(c.pk)},409)]:
            r=self.cliente(self.vendedora).post(f"/api/fretes/{f.pk}/{acao}/",dados,format="json",HTTP_IDEMPOTENCY_KEY=str(uuid4()))
            self.assertEqual(r.status_code,codigo,r.data)
        self.assertEqual(self.selecionar(p,c,self.terceira).status_code,404)

    def test_somente_vendedora_confirma_carga(self):
        p=self.comprar();f=Frete.objects.get(pk=p["shipping"]["freightId"])
        r=self.cliente(self.compradora).post(f"/api/fretes/{f.pk}/preparar-carga/", {"origem":"x","peso_toneladas":"1","cubagem_m3":"1","quantidade_volumes":1,"condicoes_carga":"x"},format="json",HTTP_IDEMPOTENCY_KEY=str(uuid4()))
        self.assertEqual(r.status_code,403,r.data)

    def test_selecao_idempotente_e_valor_calculado_pelo_servidor(self):
        p,f,c=self.cotado();chave=str(uuid4())
        r=self.selecionar(p,c,chave=chave);self.assertEqual(r.status_code,200,r.data)
        self.assertEqual(self.selecionar(p,c,chave=chave).status_code,200)
        self.assertEqual(f.historico.filter(acao="selecionar-cotacao").count(),1)
        self.assertEqual(self.pix(r.data).data["totalCents"],12950)

    def test_rejeita_confirmacao_de_total_desatualizado(self):
        p,f,c=self.cotado()
        r=self.cliente(self.compradora).post(f'/api/orders/{p["id"]}/shipping/select/',
            {"cotacao_id":str(c.pk),"confirmar_total":True,"total_centavos":100},format="json",HTTP_IDEMPOTENCY_KEY=str(uuid4()))
        self.assertEqual(r.status_code,409,r.data)
        self.assertIsNone(Pedido.objects.get(pk=p["id"]).transporte.cotacao_id)

    def test_nao_recebe_mais_cotacoes_apos_selecao(self):
        p,f,c=self.cotado()
        self.comando(f,"convidar-transportadoras",{"transportadoras_ids":[self.concorrente.pk]},empresa=self.compradora)
        self.assertEqual(self.selecionar(p,c).status_code,200)
        r=self.cliente(self.concorrente).post(f"/api/fretes/{f.pk}/enviar-cotacao/",{"valor":"10","prazo_dias":1},format="json",HTTP_IDEMPOTENCY_KEY=str(uuid4()))
        self.assertEqual(r.status_code,409,r.data)
        portal=self.cliente(self.transportadora).get("/api/fretes/portal-transportadora/?secao=cotacoes")
        self.assertEqual(portal.data["resultados"][0]["situacao_cotacao"],"aguardando_pagamento")
        self.assertEqual(self.cliente(self.transportadora).get("/api/fretes/portal-transportadora/?secao=contratados").data["paginacao"]["total"],0)

    def test_cancelamento_encerra_convites_sem_mexer_no_estoque(self):
        p,f,c=self.cotado()
        r=self.cliente(self.compradora).post(f'/api/orders/{p["id"]}/cancel/',{},format="json")
        self.assertEqual(r.status_code,200,r.data)
        self.assertEqual(r.data["shipping"]["status"],"cancelado")
        f.refresh_from_db();self.assertEqual(f.situacao,"cancelado")
        self.produto.refresh_from_db();self.assertEqual(self.produto.quantidade,100)

    def test_expiracao_impede_selecao_pagamento_e_fecha_oportunidades(self):
        p,f,c=self.cotado()
        Pedido.objects.filter(pk=p["id"]).update(reserva_expira_em=timezone.now()-timedelta(seconds=1))
        r=self.cliente(self.compradora).get(f'/api/orders/{p["id"]}/')
        self.assertEqual(r.data["status"],"expired")
        self.assertEqual(self.selecionar(p,c).status_code,409)
        self.assertEqual(self.pix(p).status_code,409)

    def test_rollback_do_pagamento_se_falhar_abertura_ambiental(self):
        p,f,c=self.selecionado();self.assertEqual(self.pix(p).status_code,200)
        with patch("mtr.pedido.criar_rascunho_pago",side_effect=RuntimeError("falha sintética")):
            with self.assertRaises(RuntimeError):
                self.cliente(self.compradora).post(f'/api/orders/{p["id"]}/sandbox-result/',{"result":"paid"},format="json")
        f.refresh_from_db();c.refresh_from_db();self.produto.refresh_from_db()
        self.assertIsNone(f.transportadora_id);self.assertFalse(c.aprovada);self.assertEqual(self.produto.quantidade,100)
        self.assertEqual(Pedido.objects.get(pk=p["id"]).situacao,"pending")

    def test_retirada_e_pdf_bloqueados_sem_emissao_governamental(self):
        p,f,c=self.selecionado();self.assertEqual(self.pagar(p).status_code,200)
        r=self.cliente(self.vendedora).post(f"/api/fretes/{f.pk}/retirada/",{"nome_foto":"foto.jpg"},format="json",HTTP_IDEMPOTENCY_KEY=str(uuid4()))
        self.assertEqual(r.status_code,409,r.data)
        for empresa in (self.vendedora,self.compradora,self.transportadora):
            self.assertEqual(self.cliente(empresa).get(f"/api/mtr/fretes/{f.pk}/documento/").status_code,409)
        self.assertEqual(self.cliente(self.terceira).get(f"/api/mtr/fretes/{f.pk}/documento/").status_code,404)

    def ambiental(self):
        from django.contrib.auth import get_user_model
        from mtr.models import OperadorMTR
        from mtr.servicos_mvp import sessao_operador
        p,f,c=self.selecionado();self.assertEqual(self.pagar(p).status_code,200)
        user=get_user_model().objects.create_user(username="responsavel-teste",password="Senha-individual-sintetica-123",first_name="Responsável",last_name="Sintético")
        op=OperadorMTR.objects.create(usuario=user,empresa=self.vendedora,pode_revisar=True,pode_autorizar=True,verificado_homologacao=True)
        token=sessao_operador(self.vendedora,user.username,"Senha-individual-sintetica-123")["token_operador"]
        api=self.cliente(self.vendedora)
        r=RascunhoMTR.objects.get(frete=f)
        dados={"gerador_cnpj":self.vendedora.cnpj,"gerador_unidade":"99001",
            "transportador_cnpj":self.transportadora.cnpj,"transportador_unidade":"99002",
            "destinador_cnpj":self.compradora.cnpj,"destinador_unidade":"99003",
            "resCodigoIbama":"000001","origem_codigo":"fixture_fase1a","marQuantidade":"2.000",
            "uniCodigo":"9001","traCodigo":"9002","tieCodigo":"9003","tiaCodigo":"9004","claCodigo":"9005"}
        contexto={"dados_simulados":True,"descricoes":dict.fromkeys(["uniCodigo","traCodigo","tieCodigo","tiaCodigo","claCodigo"],"Descrição FICTÍCIA"),
            "fonte_catalogo":"Fixture de teste, sem validade ambiental","evidencia_participantes":"a"*64,"evidencia_classificacao":"b"*64,"licencas_ficticias_homologacao":True}
        resp=api.patch(f"/api/mtr/rascunhos/{r.pk}/",{"versao":1,"dados":dados,"contexto":contexto},format="json",HTTP_IDEMPOTENCY_KEY=str(uuid4()))
        self.assertEqual(resp.status_code,200,resp.data)
        rev=api.post(f"/api/mtr/rascunhos/{r.pk}/revisoes/",{"versao":resp.data["versao"],"confirmacoes":dict.fromkeys(["participantes","quantidade","classificacao","tratamento_destinador","sem_condicionais","ciencia_homologacao"],True)},format="json",HTTP_IDEMPOTENCY_KEY=str(uuid4()),HTTP_X_MTR_ACTOR_TOKEN=token)
        self.assertEqual(rev.status_code,201,rev.data)
        return p,f,c,r,api,token,rev.data

    def test_revisao_ambiental_permite_tres_empresas_sem_inferir_destinador(self):
        p,f,c,r,api,token,rev=self.ambiental()
        self.assertEqual(rev["tipo"],"HOMOLOGACAO_PEDIDO")
        self.assertEqual(rev["dados"]["destinador_cnpj"],self.compradora.cnpj)
        preparo=api.post(f"/api/mtr/rascunhos/{r.pk}/intencoes/",{"versao":rev["versao"],"modo":"SIMULACAO","confirmar_preparacao":True},format="json",HTTP_IDEMPOTENCY_KEY=str(uuid4()),HTTP_X_MTR_ACTOR_TOKEN=token)
        self.assertEqual(preparo.status_code,201,preparo.data)
        self.assertTrue(preparo.data["despacho"]["simulado"])
        self.assertFalse(preparo.data["emissao_real_habilitada"])
        with patch("urllib.request.build_opener",side_effect=AssertionError("Rede governamental proibida no teste")):
            envio=api.post(f'/api/mtr/sigor/despachos/{preparo.data["despacho"]["id"]}/emitir/',{},format="json",HTTP_IDEMPOTENCY_KEY=str(uuid4()),HTTP_X_MTR_ACTOR_TOKEN=token)
        self.assertEqual(envio.status_code,403,envio.data)

    def test_compradora_nao_revisa_rascunho_da_geradora(self):
        p,f,c=self.selecionado();self.assertEqual(self.pagar(p).status_code,200)
        r=RascunhoMTR.objects.get(frete=f)
        self.assertEqual(self.cliente(self.compradora).get(f"/api/mtr/rascunhos/{r.pk}/").status_code,404)

    def test_pdf_privado_compartilhado_so_com_participantes_contratados(self):
        from hashlib import sha256
        from mtr.models import DocumentoHomologacaoMTR, DespachoSIGOR
        p,f,c,r,api,token,rev=self.ambiental()
        preparo=api.post(f"/api/mtr/rascunhos/{r.pk}/intencoes/",{"versao":rev["versao"],"modo":"SIMULACAO","confirmar_preparacao":True},format="json",HTTP_IDEMPOTENCY_KEY=str(uuid4()),HTTP_X_MTR_ACTOR_TOKEN=token)
        self.assertEqual(preparo.status_code,201,preparo.data)
        # Fixture persistida para testar autorização do download, sem chamar API10.
        d=DespachoSIGOR.objects.get(pk=preparo.data["despacho"]["id"])
        d.simulado=False;d.estado="CONFIRMADA";d.tentativas=1;d.trabalhador=uuid4()
        d.iniciada_em=timezone.now();d.limite_trabalhador=timezone.now()+timedelta(seconds=60)
        d.resultado={"numero_nacional":"999999999999"};d.save()
        pdf=b"%PDF-1.7\nFIXTURE SEM VALIDADE OFICIAL\n%%EOF"
        DocumentoHomologacaoMTR.objects.create(rascunho=r,pdf=pdf,pdf_sha256=sha256(pdf).hexdigest())
        for empresa in (self.vendedora,self.compradora,self.transportadora):
            resposta=self.cliente(empresa).get(f"/api/mtr/fretes/{f.pk}/documento/")
            self.assertEqual(resposta.status_code,200)
            self.assertEqual(resposta.content,pdf)
            self.assertEqual(resposta["Cache-Control"],"private, no-store")
        self.assertEqual(self.cliente(self.concorrente).get(f"/api/mtr/fretes/{f.pk}/documento/").status_code,404)
        DocumentoHomologacaoMTR.objects.filter(rascunho=r).update(pdf=b"adulterado")
        self.assertEqual(self.cliente(self.vendedora).get(f"/api/mtr/fretes/{f.pk}/documento/").status_code,409)
        pedido=self.cliente(self.compradora).get(f'/api/orders/{p["id"]}/')
        self.assertFalse(pedido.data["shipping"]["mtr"]["documentAvailable"])
        retirada=self.cliente(self.vendedora).post(f"/api/fretes/{f.pk}/retirada/",{"nome_foto":"foto.jpg"},format="json",HTTP_IDEMPOTENCY_KEY=str(uuid4()))
        self.assertEqual(retirada.status_code,409,retirada.data)

    def test_entrega_da_transportadora_nao_confirma_recebimento_ou_baixa(self):
        p,f,c=self.selecionado();self.assertEqual(self.pagar(p).status_code,200)
        # Estado físico preparado exclusivamente na fixture do teste, sem emissão falsa.
        Frete.objects.filter(pk=f.pk).update(retirado_em=timezone.now(),nome_foto_retirada="fixture.jpg")
        r=self.cliente(self.transportadora).post(f"/api/fretes/{f.pk}/informar-entrega/",{},format="json",HTTP_IDEMPOTENCY_KEY=str(uuid4()))
        self.assertEqual(r.status_code,200,r.data)
        self.assertTrue(r.data["contratacao_compra"]["entrega_informada"])
        self.assertFalse(r.data["recebimento_confirmado"])
        self.assertFalse(r.data["contratacao_compra"]["mtr"]["documentAvailable"])
        r=self.cliente(self.compradora).post(f"/api/fretes/{f.pk}/confirmar-entrega/",self.recebimento(),format="json",HTTP_IDEMPOTENCY_KEY=str(uuid4()))
        self.assertEqual(r.status_code,200,r.data)
        self.assertTrue(r.data["recebimento_confirmado"])
        self.assertEqual(r.data["contratacao_compra"]["mtr"]["receiptStatus"],"pendente")

    def recebimento_ambiental_preparado(self, confirmar_recebimento=True):
        """Somente fixtures: nenhuma emissão ou credencial governamental real."""
        from django.contrib.auth import get_user_model
        from mtr.models import DespachoSIGOR, OperadorMTR
        from mtr.servicos_mvp import sessao_operador
        p,f,c,r,api,token,rev=self.ambiental()
        preparo=api.post(f"/api/mtr/rascunhos/{r.pk}/intencoes/",{"versao":rev["versao"],"modo":"SIMULACAO","confirmar_preparacao":True},format="json",HTTP_IDEMPOTENCY_KEY=str(uuid4()),HTTP_X_MTR_ACTOR_TOKEN=token)
        self.assertEqual(preparo.status_code,201,preparo.data)
        d=DespachoSIGOR.objects.get(pk=preparo.data["despacho"]["id"])
        d.simulado=False;d.estado="CONFIRMADA";d.tentativas=1;d.trabalhador=uuid4()
        d.iniciada_em=timezone.now();d.limite_trabalhador=timezone.now()+timedelta(seconds=60)
        d.resultado={"numero_nacional":"999999999999"};d.save()
        Frete.objects.filter(pk=f.pk).update(retirado_em=timezone.now()-timedelta(hours=2),nome_foto_retirada="fixture.jpg")
        f=self.comando(f,"informar-entrega",{},empresa=self.transportadora)
        if confirmar_recebimento:
            f=self.comando(f,"confirmar-entrega",self.recebimento(),empresa=self.compradora)
        user=get_user_model().objects.create_user(username="destinador-teste",password="Senha-individual-sintetica-456",first_name="Destinador",last_name="Sintético")
        op=OperadorMTR.objects.create(usuario=user,empresa=self.compradora,pode_autorizar=True,verificado_homologacao=True)
        token_destino=sessao_operador(self.compradora,user.username,"Senha-individual-sintetica-456")["token_operador"]
        dados={"dataRecebimento":(timezone.now()-timedelta(hours=1)).isoformat(),"nomeMotorista":"Motorista Sintético","placaVeiculo":"ABC1D23","quantidadeRecebida":"2.000","confirmar":True}
        conta={str(self.compradora.pk):{"unidade":99003,"credencial_ref":"FIXTURE_SEM_SEGREDO","operador_id":op.pk}}
        return f,r,dados,conta,token_destino,api,token

    def enviar_baixa_ambiental(self,f,dados,token,chave=None,api=None):
        return (api or self.cliente(self.compradora)).post(f"/api/mtr/fretes/{f.pk}/recebimento/",dados,format="json",HTTP_X_MTR_ACTOR_TOKEN=token,HTTP_IDEMPOTENCY_KEY=chave or str(uuid4()))

    def test_baixa_ambiental_reenvio_idempotente_nao_repete_api14(self):
        f,r,dados,conta,token,_,_=self.recebimento_ambiental_preparado()
        chave=str(uuid4())
        with self.settings(MTR_SIGOR_DOCUMENTOS_REDE_AUTORIZADA=True,MTR_SIGOR_CONTAS_RECEBIMENTO=conta), patch("mtr.documentos_pedido.ClienteDocumentosHomologacao.receber",return_value="recebido") as governo:
            resposta=self.enviar_baixa_ambiental(f,dados,token,chave)
            self.assertEqual(resposta.status_code,200,resposta.data)
            self.assertEqual(resposta.data["estado"],"recebido")
            repetida=self.enviar_baixa_ambiental(f,dados,token,chave)
            self.assertEqual(repetida.status_code,200,repetida.data)
            self.assertEqual(repetida.data["estado"],"recebido")
            self.assertEqual(self.enviar_baixa_ambiental(f,dados,token).status_code,409)
            self.assertEqual(self.enviar_baixa_ambiental(f,{**dados,"quantidadeRecebida":"1.000","justificativa":"Diferença conferida"},token,chave).status_code,409)
            governo.assert_called_once()
        from mtr.models import DocumentoHomologacaoMTR
        self.assertEqual(DocumentoHomologacaoMTR.objects.get(rascunho=r).recebimento_estado,"recebido")

    def test_baixa_ambiental_indeterminada_bloqueia_nova_tentativa(self):
        f,r,dados,conta,token,_,_=self.recebimento_ambiental_preparado()
        chave=str(uuid4())
        with self.settings(MTR_SIGOR_DOCUMENTOS_REDE_AUTORIZADA=True,MTR_SIGOR_CONTAS_RECEBIMENTO=conta), patch("mtr.documentos_pedido.ClienteDocumentosHomologacao.receber",return_value="indeterminado") as governo:
            resposta=self.enviar_baixa_ambiental(f,dados,token,chave)
            self.assertEqual(resposta.status_code,200,resposta.data)
            self.assertEqual(resposta.data["estado"],"indeterminado")
            self.assertEqual(self.enviar_baixa_ambiental(f,dados,token,chave).data["estado"],"indeterminado")
            self.assertEqual(self.enviar_baixa_ambiental(f,dados,token).status_code,409)
            governo.assert_called_once()

    def test_baixa_ambiental_exige_destinador_configuracao_e_revisao(self):
        f,r,dados,conta,token,api_gerador,token_gerador=self.recebimento_ambiental_preparado()
        with self.settings(MTR_SIGOR_DOCUMENTOS_REDE_AUTORIZADA=False,MTR_SIGOR_CONTAS_RECEBIMENTO=conta), patch("mtr.documentos_pedido.ClienteDocumentosHomologacao.receber") as governo:
            self.assertEqual(self.enviar_baixa_ambiental(f,dados,token_gerador,api=api_gerador).status_code,403)
            self.assertEqual(self.enviar_baixa_ambiental(f,dados,token).status_code,503)
            self.assertEqual(self.enviar_baixa_ambiental(f,{**dados,"quantidadeRecebida":"1.000"},token).status_code,422)
            governo.assert_not_called()
        from mtr.models import DocumentoHomologacaoMTR
        self.assertFalse(DocumentoHomologacaoMTR.objects.filter(rascunho=r,recebimento_chave__isnull=False).exists())

    def test_baixa_ambiental_aguarda_recebimento_comercial(self):
        f,r,dados,conta,token,_,_=self.recebimento_ambiental_preparado(confirmar_recebimento=False)
        with self.settings(MTR_SIGOR_DOCUMENTOS_REDE_AUTORIZADA=True,MTR_SIGOR_CONTAS_RECEBIMENTO=conta), patch("mtr.documentos_pedido.ClienteDocumentosHomologacao.receber") as governo:
            resposta=self.enviar_baixa_ambiental(f,dados,token)
            self.assertEqual(resposta.status_code,422,resposta.data)
            governo.assert_not_called()

    def test_jornada_comercial_e_ambiental_isolada_com_transporte_falso(self):
        from hashlib import sha256
        import json

        from mtr.models import DocumentoHomologacaoMTR
        from mtr.sigor.documentos import ClienteDocumentosHomologacao

        frete, rascunho, dados, conta, token, _, _ = self.recebimento_ambiental_preparado()
        frete.refresh_from_db()
        self.assertTrue(frete.recebimento_confirmado)
        self.assertEqual(frete.pedido.situacao, "paid")
        self.assertEqual(frete.transportadora_id, self.transportadora.pk)
        self.assertIsNotNone(rascunho.frete_id)
        self.assertEqual(rascunho.frete_id, frete.pk)

        pdf = b"%PDF-1.7\nDOCUMENTO SINTETICO TESTE\n%%EOF"
        doc = DocumentoHomologacaoMTR.objects.create(rascunho=rascunho, pdf=pdf, pdf_sha256=sha256(pdf).hexdigest())
        rota = f"/api/mtr/fretes/{frete.pk}/documento/"
        for parte in (self.vendedora, self.compradora, self.transportadora):
            self.assertEqual(self.cliente(parte).get(rota).content, pdf)
        self.assertEqual(self.cliente(self.terceira).get(rota).status_code, 404)

        def devolver(_, operacao, numero, payload):
            self.assertEqual(operacao, "receber")
            self.assertEqual(numero, payload[0]["manNumero"])
            manifesto = {**payload[0], "restResponseValido": True, "erroNacional": False}
            manifesto["listaManifestoResiduo"] = [
                {**payload[0]["listaManifestoResiduo"][0], "restResponseValido": True},
            ]
            return json.dumps({"erro": False, "objetoResposta": [manifesto]}).encode()

        chave = uuid4()
        with self.settings(MTR_SIGOR_DOCUMENTOS_REDE_AUTORIZADA=True, MTR_SIGOR_CONTAS_RECEBIMENTO=conta), patch.object(
            ClienteDocumentosHomologacao, "_enviar", autospec=True, side_effect=devolver
        ) as governo:
            self.assertEqual(self.enviar_baixa_ambiental(frete, dados, token, str(chave)).data["estado"], "recebido")
            self.assertEqual(self.enviar_baixa_ambiental(frete, dados, token, str(chave)).data["estado"], "recebido")
            governo.assert_called_once()

        doc.refresh_from_db()
        self.assertEqual(doc.recebimento_estado, "recebido")
        self.assertEqual(bytes(doc.pdf), pdf)
        frete.refresh_from_db()
        self.assertTrue(frete.recebimento_confirmado)
        self.assertEqual(frete.pedido.situacao, "paid")
        self.produto.refresh_from_db()
        self.assertEqual(self.produto.quantidade, Decimal("98"))

    @override_settings(DEBUG=False, SANDBOX_PAGAMENTO_HOMOLOGACAO=False)
    def test_novo_fluxo_bloqueado_fora_da_homologacao(self):
        self.comprar(codigo=409)

    @override_settings(DEBUG=False, INTEGRACAO_PAGAMENTO="disabled", SANDBOX_PAGAMENTO_HOMOLOGACAO=True)
    def test_homologacao_exige_gateway_sandbox(self):
        self.comprar(codigo=409)

    @override_settings(DEBUG=False, SANDBOX_PAGAMENTO_HOMOLOGACAO=True)
    def test_homologacao_hospedada_contrata_com_pix_simulado(self):
        pedido, frete, _ = self.selecionado()
        resposta = self.pagar(pedido)
        self.assertEqual(resposta.status_code, 200, resposta.data)
        self.assertEqual(resposta.data["shipping"]["status"], "contratado")
        self.assertEqual(resposta.data["shipping"]["payoutStatus"], "em_aberto_homologacao")
        frete.refresh_from_db()
        self.assertEqual(frete.transportadora_id, self.transportadora.pk)
        self.assertTrue(RascunhoMTR.objects.filter(frete=frete, ambiente="HOMOLOGACAO").exists())

    @override_settings(DEBUG=False, SANDBOX_PAGAMENTO_HOMOLOGACAO=True)
    def test_homologacao_hospedada_nao_simula_pix_de_outro_provedor(self):
        pedido, _, _ = self.selecionado()
        self.assertEqual(self.pix(pedido).status_code, 200)
        tentativa = TentativaPagamento.objects.get(pedido_id=pedido["id"])
        tentativa.provedor = "provedor_nao_simulado"
        tentativa.save(update_fields=["provedor"])
        resposta = self.cliente(self.compradora).post(
            f'/api/orders/{pedido["id"]}/sandbox-result/', {"result": "paid"}, format="json",
        )
        self.assertEqual(resposta.status_code, 409, resposta.data)
        tentativa.refresh_from_db()
        self.assertEqual(tentativa.situacao, TentativaPagamento.Situacao.PENDENTE)
