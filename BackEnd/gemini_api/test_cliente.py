from types import SimpleNamespace
from unittest.mock import Mock, patch

from django.test import SimpleTestCase
from httpx import ConnectError, ReadTimeout

from gemini_api import cliente as ia


class FalhaProvedor(Exception):
    def __init__(self, codigo):
        super().__init__('Detalhes internos com credencial ficticia-privada')
        self.code = codigo


class TestesClienteGemini(SimpleTestCase):
    def setUp(self):
        self.cliente = Mock()
        self.patch_cliente = patch.object(ia, 'cliente', self.cliente)
        self.patch_erro = patch.object(ia, 'ultimo_erro', '')
        self.patch_cliente.start()
        self.patch_erro.start()
        self.addCleanup(self.patch_cliente.stop)
        self.addCleanup(self.patch_erro.stop)

    def test_assistente_recebe_motivo_seguro_da_falha(self):
        for codigo, motivo in [(503, 'sobrecarregado'), (429, 'Limite de uso'), (404, 'Modelo Gemini'), (403, 'permissao'), (401, 'permissao')]:
            with self.subTest(codigo=codigo):
                self.cliente.models.generate_content.side_effect = FalhaProvedor(codigo)
                with self.assertRaisesRegex(RuntimeError, motivo) as falha:
                    ia._gerar_conteudo('pedido', exigir_resposta=True)
                self.assertNotIn('ficticia-privada', str(falha.exception))

    def test_sugestoes_existentes_continuam_recebendo_none_para_usar_alternativa(self):
        self.cliente.models.generate_content.side_effect = FalhaProvedor(503)
        self.assertIsNone(ia.gerar_descricao_produto_ia('plastico'))
        self.assertIn('sobrecarregado', ia.obter_situacao_ia()['message'])

    def test_identifica_erros_de_rede_sem_depender_do_texto(self):
        self.assertIn('conectar', ia._mensagem_erro_segura(ConnectError('connection refused')))
        self.assertIn('tempo de resposta', ia._mensagem_erro_segura(ReadTimeout('')))

    def test_sucesso_limpa_erro_anterior(self):
        ia.ultimo_erro = 'erro anterior'
        self.cliente.models.generate_content.return_value = SimpleNamespace(text=' OK ')
        self.assertEqual(ia._gerar_conteudo('pedido', exigir_resposta=True), 'OK')
        self.assertEqual(ia.ultimo_erro, '')

    def test_sem_texto_retorna_motivo(self):
        self.cliente.models.generate_content.return_value = SimpleNamespace(text=None)
        with self.assertRaisesRegex(RuntimeError, 'sem texto'):
            ia._gerar_conteudo('pedido', exigir_resposta=True)

    def test_sem_chave_informa_configuracao_pendente(self):
        with patch.object(ia, 'cliente', None), patch.object(ia, 'chave_api', ''), patch.object(ia, 'genai', object()):
            with self.assertRaisesRegex(RuntimeError, 'Chave do Gemini nao configurada'):
                ia._gerar_conteudo('pedido', exigir_resposta=True)
