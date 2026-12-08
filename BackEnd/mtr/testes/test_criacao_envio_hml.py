from uuid import uuid4
from unittest.mock import patch
from django.test import TransactionTestCase
from mtr.models import DespachoSIGOR, RascunhoMTR, RevisaoAmbientalSIGOR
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
