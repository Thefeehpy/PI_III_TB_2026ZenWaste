from uuid import uuid4
from django.test import TestCase, TransactionTestCase, override_settings
from fretes.test_integracao import CenarioFretes
from fretes.models import Frete
from pedidos import test_coleta as coleta_fixture
from pedidos.models import Pedido
from mtr.models import RascunhoMTR, FichaResiduoMTR
from mtr import operacional
from mtr.sigor.ambiental import conferir_transportador_frete
from mtr.servicos_mvp import ErroMTR
from . import test_operacional as produto_fixture
from . import test_envio_interface_hml as envio_fixture
from unittest.mock import patch
from cryptography.fernet import Fernet
from django.contrib.auth import get_user_model
from mtr.models import OperadorMTR, DespachoSIGOR, DocumentoHomologacaoMTR
from mtr.servicos_mvp import sessao_operador


@override_settings(DEBUG=True, INTEGRACAO_PAGAMENTO='sandbox')
class RetiradaMTRTeste(CenarioFretes, TestCase):
    nova_compra = coleta_fixture.TestesAgendamentoColeta.nova_compra
    novo = coleta_fixture.TestesAgendamentoColeta.novo
    decidir = coleta_fixture.TestesAgendamentoColeta.decidir

    def pago(self):
        p = self.novo()
        self.assertEqual(self.decidir(p).status_code, 200)
        Pedido.objects.filter(pk=p['id']).update(situacao='paid')
        return p

    def preparar(self, p, empresa=None, key=None):
        return self.cliente(empresa or self.vendedora).post(f'/api/mtr/pedidos/{p["id"]}/preparar-retirada/',
            {}, format='json', HTTP_IDEMPOTENCY_KEY=str(key or uuid4()))

    def test_pedido_pago_aparece_prepara_uma_remessa_sem_contratar_frete(self):
        p = self.pago()
        self.assertFalse(Frete.objects.exists())
        fila = self.cliente(self.vendedora).get('/api/mtr/painel/', {'secao':'cargas'}).data
        self.assertEqual(fila['contagens']['aguardando_emissao'], 1)
        self.assertEqual(fila['resultados'][0]['pedido_id'], p['id'])
        self.assertTrue(fila['resultados'][0]['retirada_propria'])
        chave = uuid4()
        a = self.preparar(p, key=chave)
        self.assertEqual(a.status_code, 201, a.data)
        self.assertEqual(self.preparar(p, key=chave).data, a.data)
        self.assertEqual(self.preparar(p).data['id'], a.data['id'])
        self.assertEqual(Frete.objects.count(), 1)
        self.assertEqual(RascunhoMTR.objects.count(), 1)
        self.assertFalse(a.data['contexto']['dados_simulados'])
        f = Frete.objects.get()
        self.assertEqual(f.modalidade, 'retirada_cliente')
        self.assertIsNone(f.transportadora_id)
        self.assertIsNone(getattr(f, 'contratacao_pedido', None))
        dados = a.data['dados']
        self.assertEqual(dados['transportador_cnpj'], self.compradora.cnpj)
        self.assertEqual(dados['marQuantidade'], '2.000')
        self.assertEqual(fila['resultados'][0]['quantidade'], '2.000')
        conferir_transportador_frete(f, dados, self.compradora.cnpj)
        with self.assertRaises(ErroMTR): conferir_transportador_frete(f, dados, self.vendedora.cnpj)
        r = RascunhoMTR.objects.get()
        operacional.conferir_contexto(r, dados, self.compradora.cnpj)
        Pedido.objects.filter(pk=p['id']).update(situacao='canceled')
        r = RascunhoMTR.objects.get(pk=r.pk)
        with self.assertRaises(ErroMTR): operacional.conferir_contexto(r, dados, self.compradora.cnpj)

    def test_sem_pagamento_coleta_ou_empresa_correta_nao_prepara(self):
        p = self.novo()
        self.assertEqual(self.preparar(p).status_code, 422)
        self.assertEqual(self.preparar(p, self.compradora).status_code, 404)
        self.assertFalse(Frete.objects.exists())


class FichasMTRTeste(TransactionTestCase):
    setUp = produto_fixture.ProdutoMTR05.setUp
    cliente = produto_fixture.ProdutoMTR05.cliente
    post = produto_fixture.ProdutoMTR05.post
    criar = produto_fixture.ProdutoMTR05.criar
    salvar = produto_fixture.ProdutoMTR05.salvar
    entrada = produto_fixture.ProdutoMTR05.entrada

    def test_ficha_reutiliza_so_classificacao_e_nao_participantes_ou_quantidade(self):
        r = self.criar()
        r = self.salvar(r, self.entrada(r, real=True))
        entrada = {'rascunho_id':r['id'], 'versao':r['versao'], 'nome':'Residuo confirmado'}
        x = self.post('fichas-residuos/', entrada)
        self.assertEqual(x.status_code, 200, x.data)
        self.assertEqual(set(x.data['dados']), {'resCodigoIbama','origem_codigo','uniCodigo','traCodigo','tieCodigo','tiaCodigo','claCodigo'})
        self.assertNotIn('evidencia_participantes', x.data)
        self.assertEqual(self.api.get('/api/mtr/fichas-residuos/').data['resultados'][0]['id'], x.data['id'])
        self.assertEqual(self.cliente(self.outra).get('/api/mtr/fichas-residuos/').data['resultados'], [])
        self.assertEqual(self.post('fichas-residuos/', entrada).status_code, 200)
        self.assertEqual(FichaResiduoMTR.objects.count(), 1)
        self.assertEqual(RascunhoMTR.objects.get(pk=r['id']).versao, r['versao'])

    def test_ficha_incompleta_simulada_alheia_e_versao_antiga_sao_bloqueadas(self):
        r = self.criar()
        e = {'rascunho_id':r['id'], 'versao':r['versao'], 'nome':'Ficha'}
        self.assertEqual(self.post('fichas-residuos/', e).status_code, 422)
        self.assertEqual(self.post('fichas-residuos/', e, client=self.cliente(self.outra)).status_code, 404)
        self.assertEqual(self.post('fichas-residuos/', e | {'versao':99}).status_code, 412)
        self.assertFalse(FichaResiduoMTR.objects.exists())


@override_settings(DEBUG=True, INTEGRACAO_PAGAMENTO='sandbox', MTR_SIGOR_ENVIO_INTERFACE_HML_HABILITADO=True,
    MTR_SIGOR_CONEXAO_HML_HABILITADA=True, MTR_SIGOR_CONEXAO_TRANSPORTE=envio_fixture.TransporteFalso,
    MTR_SIGOR_ENVIO_INTERFACE_TRANSPORTE=envio_fixture.PortaFalsa, MTR_SIGOR_CONEXAO_CHAVE=Fernet.generate_key().decode())
class RetiradaEnvioCompletoTeste(CenarioFretes, TransactionTestCase):
    nova_compra = RetiradaMTRTeste.nova_compra
    novo = RetiradaMTRTeste.novo
    decidir = RetiradaMTRTeste.decidir
    pago = RetiradaMTRTeste.pago
    post = produto_fixture.ProdutoMTR05.post
    entrada = produto_fixture.ProdutoMTR05.entrada
    salvar = produto_fixture.ProdutoMTR05.salvar
    conectar = envio_fixture.EnvioInterfaceHMLTeste.conectar
    preparar = envio_fixture.EnvioInterfaceHMLTeste.preparar
    status = envio_fixture.EnvioInterfaceHMLTeste.status
    entrada_envio = envio_fixture.EnvioInterfaceHMLTeste.entrada_envio
    enviar = envio_fixture.EnvioInterfaceHMLTeste.enviar

    def setUp(self):
        super().setUp()
        self.empresa = self.vendedora
        self.api = self.cliente(self.empresa)
        u = get_user_model().objects.create_user(username='retirada-pessoa', password='FICTICIA', first_name='Pessoa', last_name='Teste')
        self.op = OperadorMTR.objects.create(empresa=self.empresa, usuario=u, pode_revisar=True, pode_autorizar=True)
        self.actor = sessao_operador(self.empresa, 'retirada-pessoa', 'FICTICIA')['token_operador']
        self.c = self.conectar(self.empresa, 99001)
        envio_fixture.PortaFalsa.chamadas = 0
        envio_fixture.PortaFalsa.falhar = False
        envio_fixture.PortaFalsa.antes = None

    def test_retirada_paga_revisa_envia_confirma_recupera_e_baixa_pdf_sem_duplicar(self):
        p = self.pago()
        x = self.post(f'pedidos/{p["id"]}/preparar-retirada/', {})
        self.assertEqual(x.status_code, 201, x.data)
        detalhe = self.api.get(f'/api/fretes/{x.data["frete_id"]}/')
        self.assertEqual(detalhe.status_code, 200, detalhe.data)
        e = self.entrada(x.data, real=True)
        e['dados']['destinador_cnpj'] = self.compradora.cnpj
        e['dados']['marQuantidade'] = '0.002'  # 2 kg em toneladas; equivalencia comercial explicita
        r = self.salvar(x.data, e)
        x = self.post(f'rascunhos/{r["id"]}/revisoes/', {'versao':r['versao'], 'confirmacoes':dict.fromkeys(operacional.CONFIRMACOES, True)})
        self.assertEqual(x.status_code, 201, x.data)
        self.r = x.data
        x = self.enviar(self.entrada_envio())
        self.assertEqual(x.status_code, 202, x.data)
        d = DespachoSIGOR.objects.get(rascunho_id=r['id'])
        self.assertEqual(d.estado, 'CONFIRMADA')
        self.assertEqual(envio_fixture.PortaFalsa.chamadas, 1)
        url = f'/api/mtr/fretes/{self.r["frete_id"]}/documento/'
        raw = b'%PDF-1.4\nDocumento FICTICIO para teste\n%%EOF'
        with patch('mtr.sigor.pdf_conectado.TransportePDFConectado.baixar', return_value=b'<html>Erro SIGOR</html>'):
            x = self.api.post(url, {}, format='json', HTTP_X_MTR_ACTOR_TOKEN=self.actor)
            self.assertEqual(x.status_code, 503, x.data)
            self.assertFalse(DocumentoHomologacaoMTR.objects.exists())
        with patch('mtr.sigor.pdf_conectado.TransportePDFConectado.baixar', return_value=raw) as rede:
            x = self.api.post(url, {}, format='json', HTTP_X_MTR_ACTOR_TOKEN=self.actor)
            self.assertEqual(x.status_code, 200, x.data)
            rede.assert_called_once()
        pdf = self.api.get(url)
        self.assertEqual(pdf.status_code, 200)
        self.assertEqual(pdf.content, raw)
        self.assertEqual(pdf['Content-Type'], 'application/pdf')
        self.assertEqual(self.cliente(self.compradora).get(url).status_code, 200)
        self.assertEqual(self.cliente(self.terceira).get(url).status_code, 404)
        self.assertEqual(DocumentoHomologacaoMTR.objects.count(), 1)
        self.assertEqual(envio_fixture.PortaFalsa.chamadas, 1)
