from uuid import uuid4
from unittest.mock import patch
from django.test import TransactionTestCase
from django.utils import timezone
from mtr.models import DespachoSIGOR, RascunhoMTR, RevisaoAmbientalSIGOR, ConexaoSIGOR
from mtr.serializers import CriacaoRascunhoMTR
from . import test_operacional as fixtures


class CriacaoEnvioHMLTeste(TransactionTestCase):
    cliente = fixtures.ProdutoMTR05.cliente
    post = fixtures.ProdutoMTR05.post
    criar = fixtures.ProdutoMTR05.criar
    entrada = fixtures.ProdutoMTR05.entrada
    salvar = fixtures.ProdutoMTR05.salvar
    aprovado = fixtures.ProdutoMTR05.aprovado
    preparado = fixtures.ProdutoMTR05.preparado
    setUp = fixtures.ProdutoMTR05.setUp

    def criar_envio(self, key=None):
        return self.post('rascunhos/', {'tipo': 'HOMOLOGACAO_INDEPENDENTE', 'finalidade': 'ENVIO_SIGOR_HML'}, key=key)

    def test_novo_rascunho_hml_nao_inicia_como_simulacao_nem_transmite(self):
        with patch('urllib.request.build_opener', side_effect=AssertionError('SEM REDE')) as rede:
            x = self.criar_envio()
        self.assertEqual(x.status_code, 201, x.data)
        self.assertFalse(x.data['contexto']['dados_simulados'])
        self.assertEqual(x.data['estado'], 'RASCUNHO')
        self.assertIsNone(x.data['revisao'])
        self.assertIsNone(x.data['despacho'])
        self.assertFalse(x.data['emissao_real_habilitada'])
        self.assertNotIn('resCodigoIbama', x.data['dados'])
        self.assertFalse(DespachoSIGOR.objects.exists())
        rede.assert_not_called()

    def test_criacao_sem_finalidade_segue_para_envio_hml(self):
        x = self.post('rascunhos/', {'tipo': 'HOMOLOGACAO_INDEPENDENTE'})
        self.assertEqual(x.status_code, 201)
        self.assertFalse(x.data['contexto']['dados_simulados'])
        self.assertIsNone(x.data['despacho'])

    def test_descricoes_e_fonte_copiadas_normalizam_espacos_sem_alterar_evidencias(self):
        r = self.criar_envio().data
        entrada = self.entrada(r, real=True)
        entrada['contexto']['descricoes'] = {'uniCodigo': 'Tonelada\t', 'traCodigo': ' Aterro\r\nClasses IIA e IIB ',
            'tieCodigo': '\tSOLIDO', 'tiaCodigo': 'BIG\tBAG', 'claCodigo': 'CLASSE II A\n'}
        entrada['contexto']['fonte_catalogo'] = '\tManual de teste\r\nReferencia declarada '
        salvo = self.salvar(r, entrada)
        self.assertEqual(salvo['contexto']['descricoes'], {'uniCodigo': 'Tonelada', 'traCodigo': 'Aterro Classes IIA e IIB',
            'tieCodigo': 'SOLIDO', 'tiaCodigo': 'BIG BAG', 'claCodigo': 'CLASSE II A'})
        self.assertEqual(salvo['contexto']['fonte_catalogo'], 'Manual de teste Referencia declarada')
        self.assertEqual(salvo['contexto']['evidencia_participantes'], 'a'*64)
        self.assertFalse(salvo['contexto']['dados_simulados'])
        self.assertIsNone(salvo['revisao'])
        self.assertIsNone(salvo['despacho'])

    def test_descricao_invalida_indica_campo_e_preserva_versao(self):
        r = self.criar_envio().data
        for valor in ['x'*201, 'Tonelada\x00', 3]:
            entrada = self.entrada(r, real=True)
            entrada['contexto']['descricoes']['uniCodigo'] = valor
            resposta = self.api.patch(f'/api/mtr/rascunhos/{r["id"]}/', entrada, format='json',
                HTTP_IDEMPOTENCY_KEY=str(uuid4()))
            self.assertEqual(resposta.status_code, 400, resposta.data)
            self.assertIn('uniCodigo', resposta.data['pendencias'])
            self.assertEqual(RascunhoMTR.objects.get(pk=r['id']).versao, r['versao'])

    def test_contexto_nao_descarta_campos_desconhecidos_ou_fonte_invalida(self):
        r = self.criar_envio().data
        for alterar in ['campo', 'fonte']:
            entrada = self.entrada(r, real=True)
            if alterar == 'campo': entrada['contexto']['descricoes']['desconhecido'] = 'texto'
            else: entrada['contexto']['fonte_catalogo'] = 'x'*301
            resposta = self.api.patch(f'/api/mtr/rascunhos/{r["id"]}/', entrada, format='json', HTTP_IDEMPOTENCY_KEY=str(uuid4()))
            self.assertEqual(resposta.status_code, 400, resposta.data)
        self.assertFalse(DespachoSIGOR.objects.exists())

    def test_exemplo_pode_ser_salvo_sem_virar_simulacao_e_nao_autoriza_revisao_hml(self):
        with patch('urllib.request.build_opener', side_effect=AssertionError('SEM REDE')) as rede:
            r = self.criar_envio().data
            exemplo = self.entrada(r)
            exemplo['contexto']['dados_simulados'] = False
            exemplo['contexto']['fonte_catalogo'] = ''
            exemplo['contexto']['evidencia_participantes'] = ''
            exemplo['contexto']['evidencia_classificacao'] = ''
            salvo = self.salvar(r, exemplo)
            self.assertFalse(salvo['contexto']['dados_simulados'])
            validacao = self.api.get(f'/api/mtr/rascunhos/{r["id"]}/validacao/')
            self.assertEqual(validacao.status_code, 200, validacao.data)
            self.assertFalse(validacao.data['valido_para_preparacao'])
            for campo in ['resCodigoIbama', 'uniCodigo', 'traCodigo', 'tieCodigo', 'tiaCodigo', 'claCodigo', 'evidencia_participantes', 'evidencia_classificacao']:
                self.assertIn(campo, validacao.data['pendencias'])
            revisao = self.post(f'rascunhos/{r["id"]}/revisoes/', {'versao': salvo['versao'],
                'confirmacoes': dict.fromkeys(['participantes', 'quantidade', 'classificacao', 'tratamento_destinador', 'sem_condicionais', 'ciencia_homologacao'], True)})
            self.assertEqual(revisao.status_code, 422, revisao.data)
        self.assertFalse(DespachoSIGOR.objects.exists())
        self.assertFalse(RevisaoAmbientalSIGOR.objects.exists())
        self.assertEqual(RascunhoMTR.objects.get(pk=r['id']).estado, 'RASCUNHO')
        rede.assert_not_called()

    def test_simulacao_legada_exige_finalidade_explicita(self):
        self.assertTrue(self.criar()['contexto']['dados_simulados'])

    def test_repeticao_da_chave_nao_cria_dois_rascunhos(self):
        key = uuid4()
        a = self.criar_envio(key)
        b = self.criar_envio(key)
        self.assertEqual(a.data, b.data)
        self.assertEqual(RascunhoMTR.objects.count(), 1)

    def test_novo_envio_preserva_resultado_e_revisao_da_simulacao(self):
        antigo = self.preparado()
        d = antigo['despacho']
        x = self.post(f'sigor/despachos/{d["id"]}/executar-simulacao/', {'cenario': 'sucesso'})
        self.assertEqual(x.status_code, 202, x.data)
        original = DespachoSIGOR.objects.get(pk=d['id'])
        anterior = (original.estado, original.referencia, original.resumo, original.tentativas, original.payload_wire)
        novo = self.criar_envio()
        self.assertEqual(novo.status_code, 201, novo.data)
        self.assertNotEqual(novo.data['id'], antigo['id'])
        self.assertFalse(novo.data['contexto']['dados_simulados'])
        original.refresh_from_db()
        self.assertEqual((original.estado, original.referencia, original.resumo, original.tentativas, original.payload_wire), anterior)
        self.assertTrue(original.simulado)
        self.assertTrue(RevisaoAmbientalSIGOR.objects.filter(rascunho_id=antigo['id']).exists())

    def test_tentativa_indeterminada_nao_e_contornada_por_nova_criacao(self):
        antigo = self.preparado()
        self.post(f'sigor/despachos/{antigo["despacho"]["id"]}/executar-simulacao/', {'cenario': 'timeout'})
        x = self.criar_envio()
        self.assertEqual(x.status_code, 409, x.data)
        self.assertEqual(RascunhoMTR.objects.count(), 1)

    def test_outra_unidade_conectada_pode_preparar_sem_alterar_tentativa_anterior(self):
        antigo = self.preparado()
        self.post(f'sigor/despachos/{antigo["despacho"]["id"]}/executar-simulacao/', {'cenario': 'timeout'})
        pendente = DespachoSIGOR.objects.get()
        original = (pendente.estado, pendente.referencia, pendente.resumo, pendente.tentativas, pendente.payload_wire)
        for unidade in [99001, 99002]:
            ConexaoSIGOR.objects.create(empresa=self.empresa, unidade=unidade,
                segredo_cifrado='FICTICIO-SEM-REDE', verificada_em=timezone.now())
        novo = self.post('rascunhos/', {'tipo': 'HOMOLOGACAO_INDEPENDENTE',
            'finalidade': 'ENVIO_SIGOR_HML', 'unidade_geradora': 99002})
        self.assertEqual(novo.status_code, 201, novo.data)
        for prefixo in ['gerador', 'transportador', 'destinador']:
            self.assertEqual(novo.data['dados'][prefixo+'_unidade'], '99002')
        bloqueado = self.post('rascunhos/', {'tipo': 'HOMOLOGACAO_INDEPENDENTE', 'unidade_geradora': 99001})
        self.assertEqual(bloqueado.status_code, 409, bloqueado.data)
        self.assertEqual(bloqueado.data['rascunho_id'], antigo['id'])
        self.assertEqual(bloqueado.data['unidade_pendente'], '99001')
        pendente.refresh_from_db()
        self.assertEqual((pendente.estado, pendente.referencia, pendente.resumo, pendente.tentativas, pendente.payload_wire), original)

    def test_unidade_sem_conexao_propria_ou_revogada_nao_libera_criacao(self):
        from django.utils import timezone
        ConexaoSIGOR.objects.create(empresa=self.outra, unidade=99002,
            segredo_cifrado='FICTICIO', verificada_em=timezone.now())
        body = {'tipo': 'HOMOLOGACAO_INDEPENDENTE', 'unidade_geradora': 99002}
        self.assertEqual(self.post('rascunhos/', body).status_code, 422)
        ConexaoSIGOR.objects.create(empresa=self.empresa, unidade=99002,
            segredo_cifrado='FICTICIO', verificada_em=timezone.now(), revogada_em=timezone.now())
        self.assertEqual(self.post('rascunhos/', body).status_code, 422)
        self.assertFalse(RascunhoMTR.objects.exists())

    def test_tentativa_legada_sem_unidade_comprovada_mantem_bloqueio_conservador(self):
        from django.utils import timezone
        r = RascunhoMTR.objects.create(empresa=self.empresa, ambiente='HOMOLOGACAO')
        rev = RevisaoAmbientalSIGOR.objects.create(rascunho=r, operador=self.op, snapshot={}, resumo='a'*64)
        DespachoSIGOR.objects.create(rascunho=r, revisao=rev, operador=self.op, referencia='LEGADO-TESTE',
            payload_wire='[]', resumo='b'*64, estado='INDETERMINADA', tentativas=1,
            trabalhador=uuid4(), iniciada_em=timezone.now(), limite_trabalhador=timezone.now())
        ConexaoSIGOR.objects.create(empresa=self.empresa, unidade=99002, segredo_cifrado='FICTICIO', verificada_em=timezone.now())
        x = self.post('rascunhos/', {'tipo': 'HOMOLOGACAO_INDEPENDENTE', 'unidade_geradora': 99002})
        self.assertEqual(x.status_code, 409, x.data)
        self.assertEqual(x.data['unidade_pendente'], '')

    def test_finalidade_nao_se_aplica_a_frete_ou_cenario_assistido(self):
        for body in [
            {'frete_id': str(uuid4()), 'finalidade': 'ENVIO_SIGOR_HML'},
            {'tipo': 'HOMOLOGACAO_INDEPENDENTE', 'cenario': 'MTR05B_HOMOLOGACAO', 'finalidade': 'ENVIO_SIGOR_HML'},
            {'tipo': 'HOMOLOGACAO_INDEPENDENTE', 'finalidade': 'PRODUCAO'},
        ]:
            self.assertFalse(CriacaoRascunhoMTR(data=body).is_valid())

    def test_sem_sessao_empresarial_nao_cria(self):
        from rest_framework.test import APIClient
        x = self.criar_envio()
        self.assertEqual(x.status_code, 201)
        resposta = APIClient().post('/api/mtr/rascunhos/', {'tipo': 'HOMOLOGACAO_INDEPENDENTE', 'finalidade': 'ENVIO_SIGOR_HML'}, format='json')
        self.assertEqual(resposta.status_code, 401)
        self.assertEqual(RascunhoMTR.objects.count(), 1)
