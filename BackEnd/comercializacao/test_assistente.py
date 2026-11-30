from decimal import Decimal
from unittest.mock import patch

from django.test import SimpleTestCase
from rest_framework.test import APIRequestFactory

from comercializacao.assistente import interpretar_pedido, recomendar
from comercializacao.views import VisaoAssistenteCompra


class TestesAssistente(SimpleTestCase):
    def setUp(self):
        self.intencao = {'materials': ['plástico'], 'quantity': Decimal('500'), 'unit': 'kg',
                         'budget': Decimal('2000'), 'requirements': ['fabricar vasos']}
        self.item = {'id': '1', 'name': 'Aparas de plástico', 'type': 'Plástico', 'quantity': 1,
                     'unit': 't', 'price': 2800}

    def test_converte_unidades_e_calcula_apenas_custo_do_material(self):
        resposta = recomendar(self.intencao, [self.item])
        resultado = resposta['recommendations'][0]
        self.assertEqual(resultado['requestedQuantity'], '0.5')
        self.assertEqual(resultado['materialCost'], '1400.00')
        self.assertNotIn('remainingBudget', resultado)
        self.assertEqual(resultado['pending'], ['Confirmar com o vendedor: fabricar vasos'])
        self.assertEqual(resposta['questions'], [])

    def test_exclui_saldo_insuficiente_orcamento_excedido_e_unidade_incompativel(self):
        itens = [{**self.item, 'quantity': 0.1}, {**self.item, 'price': 5000}, {**self.item, 'unit': 'un'}]
        self.assertEqual(recomendar(self.intencao, itens)['recommendations'], [])

    def test_nao_infere_material_a_partir_da_finalidade(self):
        self.intencao['materials'] = []
        resultado = recomendar(self.intencao, [self.item])
        self.assertEqual(resultado['recommendations'], [])
        self.assertIn('Qual material', resultado['questions'][0])

    def test_ordena_por_custo_e_limita_tres(self):
        itens = [{**self.item, 'id': str(i), 'price': i * 100} for i in [4, 2, 3, 1]]
        self.assertEqual([r['item']['id'] for r in recomendar(self.intencao, itens)['recommendations']], ['1', '2', '3'])

    @patch('comercializacao.assistente._gerar_conteudo', return_value='{"materials": [], "quantity": -5}')
    def test_rejeita_resposta_ia_fora_do_contrato(self, gerar):
        with self.assertRaises(RuntimeError):
            interpretar_pedido('preciso de material')

    @patch('comercializacao.assistente._gerar_conteudo', return_value=None)
    def test_indisponibilidade_ia(self, gerar):
        with self.assertRaises(RuntimeError):
            interpretar_pedido('preciso de material')

    @patch('comercializacao.assistente._gerar_conteudo', side_effect=RuntimeError('Gemini temporariamente sobrecarregado.'))
    def test_preserva_diagnostico_do_provedor(self, gerar):
        with self.assertRaisesRegex(RuntimeError, 'sobrecarregado'):
            interpretar_pedido('preciso de material')
        self.assertTrue(gerar.call_args.kwargs['exigir_resposta'])

    @patch('comercializacao.assistente.interpretar_pedido', side_effect=RuntimeError('IA indisponível'))
    def test_endpoint_indisponivel_sem_consultar_banco(self, interpretar):
        resposta = VisaoAssistenteCompra.as_view()(APIRequestFactory().post('/api/marketplace/assistant/', {'message': 'preciso de 500 kg de plástico'}, format='json'))
        self.assertEqual(resposta.status_code, 503)
        self.assertEqual(resposta.data['message'], 'IA indisponível')

    @patch('comercializacao.assistente.interpretar_pedido')
    def test_valida_entrada_antes_de_chamar_ia(self, interpretar):
        resposta = VisaoAssistenteCompra.as_view()(APIRequestFactory().post('/api/marketplace/assistant/', {'message': 'oi'}, format='json'))
        self.assertEqual(resposta.status_code, 400)
        interpretar.assert_not_called()

    @patch('produtos.consultas.carregar_saldos', return_value=[])
    @patch('comercializacao.views.listar_anuncios_ativos')
    @patch('comercializacao.assistente.interpretar_pedido')
    def test_visitante_pode_buscar_sem_token(self, interpretar, listar, saldos):
        interpretar.return_value = self.intencao
        resposta = VisaoAssistenteCompra.as_view()(APIRequestFactory().post(
            '/api/marketplace/assistant/', {'message': 'preciso de 500 kg de plástico'}, format='json',
        ))
        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta.data['intent'], self.intencao)
        listar.return_value.filter.return_value.exclude.assert_not_called()

    @patch('produtos.consultas.carregar_saldos', return_value=[])
    @patch('comercializacao.views.listar_anuncios_ativos')
    @patch('comercializacao.assistente.interpretar_pedido')
    def test_token_invalido_nao_bloqueia_busca_publica(self, interpretar, listar, saldos):
        interpretar.return_value = self.intencao
        resposta = VisaoAssistenteCompra.as_view()(APIRequestFactory().post(
            '/api/marketplace/assistant/', {'message': 'preciso de 500 kg de plástico'},
            format='json', HTTP_AUTHORIZATION='Bearer token-invalido',
        ))
        self.assertEqual(resposta.status_code, 200)

    @patch('comercializacao.views.obter_empresa_da_requisicao')
    @patch('produtos.consultas.carregar_saldos', return_value=[])
    @patch('comercializacao.views.listar_anuncios_ativos')
    @patch('comercializacao.assistente.interpretar_pedido')
    def test_empresa_logada_continua_sem_recomendar_proprios_anuncios(self, interpretar, listar, saldos, obter_empresa):
        interpretar.return_value = self.intencao
        resposta = VisaoAssistenteCompra.as_view()(APIRequestFactory().post(
            '/api/marketplace/assistant/', {'message': 'preciso de 500 kg de plástico'}, format='json',
        ))
        self.assertEqual(resposta.status_code, 200)
        listar.return_value.filter.return_value.exclude.assert_called_once_with(produto__empresa=obter_empresa.return_value)

    def test_compra_continua_exigindo_autenticacao(self):
        from pedidos.views import VisaoAPIPedidos

        resposta = VisaoAPIPedidos.as_view()(APIRequestFactory().post('/api/orders/', {}, format='json'))
        self.assertEqual(resposta.status_code, 401)
