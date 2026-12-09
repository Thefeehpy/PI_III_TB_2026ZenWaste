from unittest.mock import patch
from django.test import TransactionTestCase, override_settings
from django.core.cache import cache
from cryptography.fernet import Fernet
from . import test_envio_interface_hml as f
from mtr.models import ConexaoSIGOR
from django.utils import timezone


@override_settings(MTR_SIGOR_CONEXAO_HML_HABILITADA=True,MTR_SIGOR_CONEXAO_TRANSPORTE=f.TransporteFalso,
    MTR_SIGOR_CONEXAO_CHAVE=Fernet.generate_key().decode())
class CatalogosConectadosTeste(TransactionTestCase):
    cliente=f.EnvioInterfaceHMLTeste.cliente
    setUp=f.EnvioInterfaceHMLTeste.setUp
    criar=f.EnvioInterfaceHMLTeste.criar
    entrada=f.EnvioInterfaceHMLTeste.entrada
    salvar=f.EnvioInterfaceHMLTeste.salvar
    aprovado=f.EnvioInterfaceHMLTeste.aprovado
    post=f.EnvioInterfaceHMLTeste.post
    conectar=f.EnvioInterfaceHMLTeste.conectar

    def consultar(self, op='unidades-medida', client=None, **params):
        return (client or self.api).get(f'/api/mtr/sigor/rascunhos/{self.r["id"]}/catalogos/{op}/',params)

    def test_consulta_normaliza_e_cache_nao_dispensa_conexao_ativa(self):
        cache.clear()
        with patch('mtr.sigor.catalogos_conectados.ClienteSIGORLeitura') as cls:
            cls.return_value.consultar_catalogo.return_value.para_consumo_local_sem_log.return_value=[{'uniCodigo':2,'uniDescricao':'Quilograma','campoExtra':'nao copiar'}]
            x=self.consultar();self.assertEqual(x.status_code,200,x.data)
            self.assertEqual(x.data['itens'],[{'codigo':2,'descricao':'Quilograma'}])
            self.assertEqual(self.consultar().status_code,200)
            self.assertEqual(cls.return_value.autenticar.call_count,1)
            ConexaoSIGOR.objects.filter(pk=self.c.pk).update(revogada_em=timezone.now())
            self.assertEqual(self.consultar().status_code,422)

    def test_parametros_operacoes_e_tenant_sao_restritos(self):
        self.assertEqual(self.consultar(client=self.cliente(self.outra)).status_code,404)
        for op,params in [('autenticar',{}),('classes-por-residuo',{}),('unidades-medida',{'url':'injetada'})]:
            self.assertEqual(self.consultar(op,**params).status_code,400)
