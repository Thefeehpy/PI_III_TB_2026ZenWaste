"""Verificação opcional em navegador com o banco PostgreSQL descartável.

Execute pelo módulo fretes.executar_testes_postgresql; a aplicação frontend
deve estar ativa em 127.0.0.1:8080 e Chrome disponível no sistema.
"""
import os
from pathlib import Path
import subprocess

from django.test import LiveServerTestCase
from autenticacao.servicos import gerar_token
from empresas.models import Empresa
from produtos.models import CategoriaResiduo, Produto, UnidadeMedida


class FluxoAmbientalNavegador(LiveServerTestCase):
    def test_jornada_com_banco_descartavel(self):
        empresa = Empresa.objects.create(cnpj='11222333000181', razao_social='Empresa teste ESG', telefone_whatsapp='11999999999', email='e2e-esg@example.com', senha='teste')
        categoria = CategoriaResiduo.objects.create(nome_material='Papel')
        unidade = UnidadeMedida.objects.create(sigla='kg', descricao='Quilograma')
        Produto.objects.create(empresa=empresa, categoria=categoria, unidade_medida=unidade, nome_residuo='Papelão E2E', quantidade=2000)
        ambiente = os.environ.copy()
        ambiente.update({'ZEN_ESG_TOKEN_TESTE': gerar_token(empresa), 'ZEN_ESG_API_TESTE': self.live_server_url})
        raiz = Path(__file__).resolve().parents[2]
        resultado = subprocess.run(['node', str(raiz / 'tests' / 'esg' / 'fluxo.cjs')], cwd=raiz, env=ambiente, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=180)
        self.assertEqual(resultado.returncode, 0, resultado.stdout + '\n' + resultado.stderr)
        print(resultado.stdout)
