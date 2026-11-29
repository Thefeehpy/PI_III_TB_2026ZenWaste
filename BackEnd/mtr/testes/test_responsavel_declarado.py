from unittest.mock import patch
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.db import connection, transaction, IntegrityError
from django.test import TransactionTestCase
from rest_framework.test import APIClient

from autenticacao.servicos import gerar_token
from empresas.models import Empresa
from mtr.models import OperadorMTR, RevisaoAmbientalSIGOR, RascunhoMTR, DespachoSIGOR
from mtr.servicos_mvp import exigir_operador, ErroMTR
from mtr.testes.test_operacional import ProdutoMTR05 as _Cenario


class ResponsavelDeclaradoMTR(TransactionTestCase):
    cliente = _Cenario.cliente
    post = _Cenario.post
    criar = _Cenario.criar
    entrada = _Cenario.entrada
    salvar = _Cenario.salvar
    aprovado = _Cenario.aprovado
    preparado = _Cenario.preparado

    def setUp(self):
        self.assertEqual(connection.vendor, 'postgresql')
        self.empresa = Empresa.objects.create(razao_social='Geradora de teste', cnpj='00000000000001', email='decl@example.test', telefone_whatsapp='11000000001', senha='')
        self.outra = Empresa.objects.create(razao_social='Outra de teste', cnpj='00000000000002', email='outradecl@example.test', telefone_whatsapp='11000000002', senha='')
        self.api = self.cliente(self.empresa)
        declaracao = self.declarar()
        self.assertEqual(declaracao.status_code, 201, declaracao.data)
        self.actor = declaracao.data['token_operador']
        self.op = OperadorMTR.objects.get(pk=declaracao.data['operador']['operador_id'])

    def declarar(self, client=None, **campos):
        return (client or self.api).post('/api/mtr/responsaveis/', {'nome':'Gerente de Teste','matricula':'00111445', **campos}, format='json')

    def test_declaracao_usa_sessao_empresa_sem_criar_usuario_nem_habilitacao(self):
        self.assertEqual(get_user_model().objects.count(), 0)
        self.assertIsNone(self.op.usuario_id)
        self.assertFalse(self.op.verificado_homologacao)
        self.assertEqual(self.op.matricula, '00111445')
        repetida = self.declarar(nome='  Gerente   de Teste  ')
        self.assertEqual(repetida.data['operador']['operador_id'], self.op.pk)
        self.assertEqual(OperadorMTR.objects.count(), 1)
        self.assertFalse(repetida.data['emissao_real_habilitada'])
        self.assertEqual(exigir_operador(self.empresa, repetida.data['token_operador'], 'pode_revisar').pk, self.op.pk)

    def test_campos_obrigatorios_e_empresa_resolvida_pela_sessao(self):
        self.assertEqual(self.declarar(client=APIClient()).status_code, 401)
        for campos in ({'nome':''}, {'matricula':''}, {'matricula':' '}, {'matricula':'RE com espaço'}, {'nome':'a'}, {'senha':'NAO-ACEITAR'}, {'empresa_id':self.outra.pk}, {'verificado_homologacao':True}):
            resposta = self.declarar(**campos)
            self.assertEqual(resposta.status_code, 400, resposta.data)
        self.assertEqual(OperadorMTR.objects.count(), 1)

    def test_revisao_e_simulacao_guardam_nome_matricula_e_empresa(self):
        r = self.preparado()
        rev = RevisaoAmbientalSIGOR.objects.get()
        responsavel = rev.snapshot['responsavel']
        self.assertEqual(responsavel, self.op.identidade())
        self.assertEqual(responsavel['tipo_identificacao'], 'DECLARACAO_EMPRESA')
        self.assertIsNone(responsavel['usuario_id'])
        self.assertEqual(r['revisao']['responsavel_matricula'], '00111445')
        evento = RascunhoMTR.objects.get().eventos.get(acao='revisao_responsavel_aprovada')
        self.assertEqual(evento.detalhes['responsavel'], responsavel)
        self.assertEqual(evento.rascunho.empresa_id, self.empresa.pk)
        with patch('urllib.request.build_opener', side_effect=AssertionError('SEM REDE')):
            self.assertEqual(self.post(f'sigor/despachos/{r["despacho"]["id"]}/executar-simulacao/', {'cenario':'sucesso'}).status_code, 202)
        d = DespachoSIGOR.objects.get()
        self.assertEqual(d.estado, 'CONFIRMADA')
        self.assertTrue(d.simulado)
        self.assertEqual(d.tentativas, 1)
        from mtr.operacional import detalhe
        resultado = detalhe(RascunhoMTR.objects.get())
        self.assertFalse(resultado['despacho']['emissao_oficial'])
        self.assertIsNone(resultado['despacho']['numero_oficial'])

    def test_token_nao_transfere_responsavel_entre_empresas(self):
        outra = self.cliente(self.outra)
        r = self.salvar(self.criar())
        payload = {'versao':r['versao'], 'confirmacoes':dict.fromkeys(['participantes','quantidade','classificacao','tratamento_destinador','sem_condicionais','ciencia_homologacao'], True)}
        self.assertEqual(self.post(f'rascunhos/{r["id"]}/revisoes/', payload, client=outra).status_code, 403)
        nova = self.declarar(client=outra)
        self.assertNotEqual(nova.data['operador']['operador_id'], self.op.pk)
        resposta = outra.post(f'/api/mtr/rascunhos/{r["id"]}/revisoes/', payload, format='json', HTTP_X_MTR_ACTOR_TOKEN=nova.data['token_operador'], HTTP_IDEMPOTENCY_KEY=str(uuid4()))
        self.assertEqual(resposta.status_code, 404)

    def test_declaracao_repetida_nao_muda_snapshot_ou_autoria_do_comando(self):
        r = self.salvar(self.criar())
        payload = {'versao':r['versao'], 'confirmacoes':dict.fromkeys(['participantes','quantidade','classificacao','tratamento_destinador','sem_condicionais','ciencia_homologacao'], True)}
        key = uuid4()
        primeira = self.post(f'rascunhos/{r["id"]}/revisoes/', payload, key=key)
        self.actor = self.declarar().data['token_operador']
        repetida = self.post(f'rascunhos/{r["id"]}/revisoes/', payload, key=key)
        self.assertEqual(primeira.data, repetida.data)
        self.assertEqual(RevisaoAmbientalSIGOR.objects.count(), 1)
        self.actor = self.declarar(nome='Outra pessoa declarada').data['token_operador']
        self.assertEqual(self.post(f'rascunhos/{r["id"]}/revisoes/', payload, key=key).status_code, 409)
        self.assertEqual(RevisaoAmbientalSIGOR.objects.get().snapshot['responsavel']['nome'], 'Gerente de Teste')

    def test_revogacao_e_expiracao_nao_criam_permissao_nova(self):
        self.op.ativo = False
        self.op.save()
        self.assertEqual(self.declarar().status_code, 403)
        with self.assertRaises(ErroMTR):
            exigir_operador(self.empresa, self.actor, 'pode_revisar')
        self.op.ativo = True
        self.op.save()
        from django.core import signing
        from mtr.servicos_mvp import SALT_DECLARACAO
        from time import time
        with patch('django.core.signing.time.time', return_value=time()-901):
            expirado = signing.dumps({'op':self.op.pk,'empresa':self.empresa.pk,'identidade':self.op.identidade()}, salt=SALT_DECLARACAO)
        with self.assertRaises(ErroMTR):
            exigir_operador(self.empresa, expirado, 'pode_revisar')

    def test_declaracao_nao_autoriza_emissao_governamental(self):
        r = self.aprovado(real=True)
        resposta = self.post(f'rascunhos/{r["id"]}/intencoes/', {'versao':r['versao'],'modo':'HOMOLOGACAO','confirmar_preparacao':True})
        self.assertEqual(resposta.status_code, 422)
        self.assertFalse(DespachoSIGOR.objects.exists())

    def test_constraint_impede_responsavel_vazio(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            OperadorMTR.objects.create(empresa=self.empresa)
