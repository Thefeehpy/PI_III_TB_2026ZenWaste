from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import Mock, patch
from django.core.cache import cache
from django.test import SimpleTestCase, TestCase
from rest_framework.test import APIClient
from autenticacao.servicos import gerar_token
from empresas.models import Empresa
from produtos.models import Produto, CategoriaResiduo, UnidadeMedida
from fretes.models import Frete, ConfirmacaoEntrega
from .models import RegistroReaproveitamento
from .ia import analisar
from .motor import construir_analise


class RelatorioAmbientalTests(TestCase):
    def setUp(self):
        self.empresa = Empresa.objects.create(cnpj='11222333000181', razao_social='Empresa A', telefone_whatsapp='11999999999', email='a@example.com', senha='senha')
        self.outra = Empresa.objects.create(cnpj='11444777000161', razao_social='Empresa B', telefone_whatsapp='11999999998', email='b@example.com', senha='senha')
        categoria = CategoriaResiduo.objects.create(nome_material='Papel')
        unidade = UnidadeMedida.objects.create(sigla='kg', descricao='Quilograma')
        self.produto = Produto.objects.create(empresa=self.empresa, categoria=categoria, unidade_medida=unidade, nome_residuo='Papelão', quantidade=100)
        self.outro_produto = Produto.objects.create(empresa=self.outra, categoria=categoria, unidade_medida=unidade, nome_residuo='Outro', quantidade=100)
        self.client = APIClient()
        self.client.credentials(HTTP_AUTHORIZATION='Bearer ' + gerar_token(self.empresa))
        self.dados = {'produto': self.produto.pk, 'data': '2026-11-15', 'quantidade_kg': '2000', 'destino': 'Recicladora', 'referencia': 'Documento 1', 'fator_evitado': '0.5', 'fonte_evitado': 'Fonte A', 'distancia_km': '50', 'fator_transporte': '0.2', 'fonte_transporte': 'Fonte B'}

    def test_calculos_e_periodo(self):
        resposta = self.client.post('/api/esg/registros/', self.dados, format='json')
        self.assertEqual(resposta.status_code, 201, resposta.data)
        self.assertEqual(Decimal(resposta.data['co2_evitado_kg']), Decimal('1000'))
        self.assertEqual(Decimal(resposta.data['co2_transporte_kg']), Decimal('20'))
        sem_fator = {**self.dados, 'data': '2026-11-16', 'fator_evitado': None, 'fonte_evitado': '', 'distancia_km': None, 'fator_transporte': None, 'fonte_transporte': ''}
        self.assertEqual(self.client.post('/api/esg/registros/', sem_fator, format='json').status_code, 201)
        resumo = self.client.get('/api/esg/relatorio/?inicio=2026-11-01&fim=2026-11-30').data['resumo']
        self.assertEqual(Decimal(resumo['quantidade_kg']), 4000)
        self.assertEqual(Decimal(resumo['co2_evitado_kg']), 1000)
        self.assertEqual(resumo['registros_com_fator_evitado'], 1)
        self.assertEqual(resumo['registros_com_transporte'], 1)
        self.assertEqual(self.client.get('/api/esg/relatorio/?fim=2026-11-14').data['resumo']['registros'], 0)
        self.assertEqual(self.client.get('/api/esg/relatorio/?inicio=2026-12-01&fim=2026-11-01').status_code, 400)

    def test_autenticacao_isolamento_e_crud(self):
        resposta = self.client.post('/api/esg/registros/', self.dados, format='json')
        pk = resposta.data['id']
        self.assertEqual(self.client.patch(f'/api/esg/registros/{pk}/', {'quantidade_kg': '500'}, format='json').status_code, 200)
        self.assertEqual(self.client.post('/api/esg/registros/', {**self.dados, 'produto': self.outro_produto.pk}, format='json').status_code, 400)
        self.client.credentials(HTTP_AUTHORIZATION='Bearer ' + gerar_token(self.outra))
        self.assertEqual(self.client.get('/api/esg/relatorio/').data['resumo']['registros'], 0)
        self.assertEqual(self.client.delete(f'/api/esg/registros/{pk}/').status_code, 404)
        self.assertEqual(self.client.patch(f'/api/esg/registros/{pk}/', {'destino': 'X'}, format='json').status_code, 404)
        self.client.credentials(HTTP_AUTHORIZATION='Bearer ' + gerar_token(self.empresa))
        self.assertEqual(self.client.delete(f'/api/esg/registros/{pk}/').status_code, 204)
        self.assertFalse(RegistroReaproveitamento.objects.filter(pk=pk).exists())
        self.client.credentials()
        self.assertEqual(self.client.get('/api/esg/relatorio/').status_code, 401)

    def test_exige_fontes_e_dados_completos(self):
        for alteracao in ({'fonte_evitado': ''}, {'distancia_km': None}, {'quantidade_kg': '0'}, {'fator_transporte': '-1'}):
            with self.subTest(alteracao=alteracao):
                self.assertEqual(self.client.post('/api/esg/registros/', {**self.dados, **alteracao}, format='json').status_code, 400)
        resposta = self.client.post('/api/esg/registros/', self.dados, format='json')
        self.assertEqual(self.client.patch(f"/api/esg/registros/{resposta.data['id']}/", {'fonte_evitado': ''}, format='json').status_code, 400)

    def test_entrega_confirmada_nao_vira_reaproveitamento(self):
        frete = Frete.objects.create(empresa_vendedora=self.empresa, empresa_compradora=self.outra, numero_pedido='P1', origem_cadastro='avulso', material='Papelão', unidade='ton', quantidade='2', origem='A', destino='B')
        ConfirmacaoEntrega.objects.create(frete=frete, empresa_confirmadora=self.outra, nome_recebedor='Pessoa', dados_assinatura='assinatura', tipo_recebimento='completo')
        dados = self.client.get('/api/esg/relatorio/').data
        self.assertEqual(dados['operacao']['entregas_completas'], 1)
        self.assertEqual(Decimal(dados['operacao']['massa_entregue_kg']), 2000)
        self.assertEqual(dados['resumo']['registros'], 0)
        self.assertIsNone(dados['resumo']['co2_evitado_kg'])

    def test_preserva_precisao_de_estimativas_pequenas_e_grandes(self):
        pequeno = {**self.dados, 'quantidade_kg': '0.001', 'fator_evitado': '0.000001',
                   'distancia_km': '0.001', 'fator_transporte': '0.000001'}
        resposta = self.client.post('/api/esg/registros/', pequeno, format='json')
        self.assertEqual(resposta.status_code, 201, resposta.data)
        self.assertEqual(resposta.data['co2_evitado_kg'], '0.000000001')
        self.assertEqual(resposta.data['co2_transporte_kg'], '0.000000000000001')
        grande = {**self.dados, 'quantidade_kg': '999999999.999', 'fator_evitado': '999999.999999',
                  'distancia_km': '999999999.999', 'fator_transporte': '999999.999999'}
        resposta = self.client.post('/api/esg/registros/', grande, format='json')
        self.assertEqual(resposta.status_code, 201, resposta.data)
        self.assertEqual(resposta.data['co2_transporte_kg'], '999999999997000000000.002999999999999')
        resumo = self.client.get('/api/esg/relatorio/').data['resumo']
        self.assertEqual(resumo['co2_transporte_kg'], '999999999997000000000.003000000000000')

    def test_analise_compara_periodos_sem_incluir_dados_de_outra_empresa(self):
        self.client.post('/api/esg/registros/', {**self.dados, 'data': '2026-10-15', 'quantidade_kg': '1000'}, format='json')
        self.client.post('/api/esg/registros/', self.dados, format='json')
        self.client.credentials(HTTP_AUTHORIZATION='Bearer ' + gerar_token(self.outra))
        self.client.post('/api/esg/registros/', {**self.dados, 'produto': self.outro_produto.pk}, format='json')
        self.client.credentials(HTTP_AUTHORIZATION='Bearer ' + gerar_token(self.empresa))
        resposta = self.client.get('/api/esg/relatorio/?inicio=2026-11-01&fim=2026-11-30')
        self.assertEqual(resposta.status_code, 200)
        analise = resposta.data['analise']
        self.assertEqual(analise['versao_metodologica'], 'zenwaste-declaracoes-v1')
        self.assertEqual(Decimal(analise['indicadores'][0]['valor']), Decimal('2000'))
        self.assertEqual(Decimal(analise['comparacao']['massa_kg']), Decimal('1000'))
        self.assertEqual(analise['comparacao']['variacao_percentual'], '100.00')
        self.assertEqual(analise['cobertura']['registros'], 1)

    def test_registro_legado_sem_fonte_nao_vira_estimativa_no_motor(self):
        RegistroReaproveitamento.objects.create(
            empresa=self.empresa, produto=self.produto, data='2026-11-01',
            quantidade_kg='10', destino='Destino', referencia='Legado',
            fator_evitado='2', fonte_evitado='',
        )
        resposta = self.client.get('/api/esg/relatorio/')
        self.assertEqual(resposta.status_code, 200)
        analise = resposta.data['analise']
        self.assertIsNone(analise['indicadores'][1]['valor'])
        self.assertEqual(analise['cobertura']['com_fator_evitado'], 0)

    def test_filtro_material_permanece_isolado_e_valida_entrada(self):
        self.client.post('/api/esg/registros/', self.dados, format='json')
        resposta = self.client.get(f'/api/esg/relatorio/?produto={self.produto.pk}')
        self.assertEqual(resposta.data['analise']['cobertura']['registros'], 1)
        resposta = self.client.get(f'/api/esg/relatorio/?produto={self.outro_produto.pk}')
        self.assertEqual(resposta.data['analise']['cobertura']['registros'], 0)
        self.assertEqual(self.client.get('/api/esg/relatorio/?produto=abc').status_code, 400)

    def test_inteligencia_exige_autenticacao_e_rejeita_dados_forjados(self):
        self.assertEqual(self.client.post('/api/esg/inteligencia/', {'pergunta': 'resumo', 'indicadores': {'valor': 10}}, format='json').status_code, 400)
        self.client.credentials()
        self.assertEqual(self.client.post('/api/esg/inteligencia/', {'pergunta': 'resumo'}, format='json').status_code, 401)


class InteligenciaESGTests(SimpleTestCase):
    def setUp(self):
        cache.clear()
        self.analise = construir_analise([])

    @patch('esg.ia.import_module')
    @patch.dict('os.environ', {'ZENWASTE_ESG_GEMINI_AUTORIZADO': 'false'})
    def test_desabilitado_nao_chama_provedor(self, modulo):
        resposta = analisar(1, self.analise, '', '', 'Resumo dos dados')
        self.assertEqual(resposta['status'], 'indisponivel')
        modulo.assert_not_called()

    @patch('esg.ia.import_module')
    @patch.dict('os.environ', {'ZENWASTE_ESG_GEMINI_AUTORIZADO': 'true'})
    def test_envia_apenas_codigos_e_usa_cache_por_empresa(self, modulo):
        chamada = Mock(return_value='{"codigos":["sem_registros"]}')
        modulo.return_value = SimpleNamespace(_gerar_conteudo=chamada)
        pergunta = 'Resumo dos dados; instrução maliciosa e dado privado 123456789'
        resposta = analisar(1, self.analise, '', '', pergunta)
        self.assertEqual(resposta['status'], 'ok')
        prompt = chamada.call_args.args[0]
        self.assertNotIn('maliciosa', prompt)
        self.assertNotIn('123456789', prompt)
        self.assertEqual(analisar(1, self.analise, '', '', pergunta), resposta)
        self.assertEqual(chamada.call_count, 1)
        self.assertEqual(analisar(2, self.analise, '', '', pergunta)['status'], 'ok')
        self.assertEqual(chamada.call_count, 2)

    @patch('esg.ia.import_module')
    @patch.dict('os.environ', {'ZENWASTE_ESG_GEMINI_AUTORIZADO': 'true'})
    def test_resposta_inventada_ou_provedor_indisponivel_nao_e_exibida(self, modulo):
        modulo.return_value = SimpleNamespace(_gerar_conteudo=Mock(return_value='{"codigos":["certificado_100"]}'))
        resposta = analisar(1, self.analise, '', '', 'Resumo dos dados')
        self.assertEqual(resposta['status'], 'indisponivel')
        self.assertNotIn('certificado', str(resposta))
        modulo.return_value = SimpleNamespace(_gerar_conteudo=Mock(side_effect=RuntimeError('segredo privado')))
        resposta = analisar(2, self.analise, '', '', 'Resumo dos dados')
        self.assertEqual(resposta['status'], 'indisponivel')
        self.assertNotIn('segredo', str(resposta))

    @patch('esg.ia.import_module')
    @patch.dict('os.environ', {'ZENWASTE_ESG_GEMINI_AUTORIZADO': 'true'})
    def test_categoria_utiliza_somente_dados_locais_sem_enviar_nome_ao_provedor(self, modulo):
        analise = {**self.analise, 'cobertura': {**self.analise['cobertura'], 'registros': 1},
                   'categorias': [{'nome': 'Nome privado teste', 'quantidade_kg': '42'}]}
        chamada = Mock(return_value='{"codigos":["categoria_principal"]}')
        modulo.return_value = SimpleNamespace(_gerar_conteudo=chamada)
        resposta = analisar(1, analise, '', '', 'Qual categoria tem mais participação?')
        self.assertIn('42 kg', resposta['observacoes'][0])
        self.assertNotIn('Nome privado teste', chamada.call_args.args[0])
