import json
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest.mock import patch
from uuid import uuid4

from cryptography.fernet import Fernet
from django.db import connections, transaction, DatabaseError
from django.test import SimpleTestCase, TransactionTestCase, override_settings
from django.utils import timezone

from mtr.models import ConexaoSIGOR, DespachoSIGOR, RascunhoMTR, ReciboMTR
from mtr.sigor.conexao import cofre
from mtr.sigor.envio_interface import TransporteInterfaceHML
from mtr.sigor.emissao_controlada import SimuladorAPI10Produto
from mtr.sigor.privacidade import CredenciaisSIGOR
from . import test_operacional as fixtures
from .test_conexao_sigor import TransporteFalso


class ContratoTransporteInterfaceHMLTeste(SimpleTestCase):
    def test_http_fechado_e_confirmacao_antes_do_post(self):
        from unittest.mock import MagicMock
        from mtr.sigor.leitura import BASE_HOMOLOGACAO, RespostaPrivada
        wire = '[{"seuCodigo":"REFERENCIA-FICTICIA"}]'
        segredo = CredenciaisSIGOR('12345678901', 'SENHA-FICTICIA', '99001')
        recebido = MagicMock()
        recebido.geturl.return_value = BASE_HOMOLOGACAO + '/salvarManifestoLote'
        recebido.status = 200
        recebido.headers = {'Content-Type': 'application/json'}
        recebido.read.side_effect = [b'{}', b'']
        ordem = []
        with patch('mtr.sigor.envio_interface.TransporteHTTPSHomologacao') as auth, patch('urllib.request.build_opener') as opener:
            auth.return_value.enviar.return_value = RespostaPrivada(200, 'application/json', b'{"erro":false,"objetoResposta":"TOKEN-FICTICIO"}')
            opener.return_value.open.return_value.__enter__.return_value = recebido
            opener.return_value.open.side_effect = lambda *a, **k: (ordem.append('POST') or opener.return_value.open.return_value)
            resposta = TransporteInterfaceHML().enviar(wire, segredo, lambda: ordem.append('AUTORIZADO'))
            request = opener.return_value.open.call_args.args[0]
            self.assertEqual(request.full_url, BASE_HOMOLOGACAO + '/salvarManifestoLote')
            self.assertEqual(request.method, 'POST')
            self.assertEqual(request.data, wire.encode())
            self.assertEqual(request.get_header('Authorization'), 'Bearer TOKEN-FICTICIO')
        self.assertEqual(ordem, ['AUTORIZADO', 'POST'])
        self.assertEqual(resposta._json(), {})

    def test_guard_rejeitado_impede_post(self):
        from mtr.sigor.leitura import RespostaPrivada
        with patch('mtr.sigor.envio_interface.TransporteHTTPSHomologacao') as auth, patch('urllib.request.build_opener') as opener:
            auth.return_value.enviar.return_value = RespostaPrivada(200, 'application/json', b'{"erro":false,"objetoResposta":"TOKEN-FICTICIO"}')
            def negar():
                raise PermissionError()
            with self.assertRaises(PermissionError):
                TransporteInterfaceHML().enviar('[{"seuCodigo":"FICTICIO"}]',
                    CredenciaisSIGOR('12345678901', 'SENHA-FICTICIA', '99001'), negar)
            opener.return_value.open.assert_not_called()


class PortaFalsa(TransporteInterfaceHML):
    rede_real = False
    chamadas = 0
    falhar = False
    antes = None

    def enviar(self, wire, segredo, autorizar):
        assert not transaction.get_connection().in_atomic_block
        assert isinstance(segredo, CredenciaisSIGOR)
        if self.antes:
            self.antes()
        autorizar()
        type(self).chamadas += 1
        assert DespachoSIGOR.objects.get(payload_wire=wire).tentativas == 1
        assert ReciboMTR.objects.filter(operacao__startswith='sigor-interface:').exists()
        if self.falhar:
            raise TimeoutError('SEGREDO-NAO-PUBLICAR')
        return SimuladorAPI10Produto('sucesso').enviar(wire)


@override_settings(MTR_SIGOR_ENVIO_INTERFACE_HML_HABILITADO=True,
    MTR_SIGOR_CONEXAO_HML_HABILITADA=True, MTR_SIGOR_CONEXAO_TRANSPORTE=TransporteFalso,
    MTR_SIGOR_ENVIO_INTERFACE_TRANSPORTE=PortaFalsa,
    MTR_SIGOR_CONEXAO_CHAVE=Fernet.generate_key().decode())
class EnvioInterfaceHMLTeste(TransactionTestCase):
    cliente = fixtures.ProdutoMTR05.cliente
    post = fixtures.ProdutoMTR05.post
    criar = fixtures.ProdutoMTR05.criar
    entrada = fixtures.ProdutoMTR05.entrada
    salvar = fixtures.ProdutoMTR05.salvar
    aprovado = fixtures.ProdutoMTR05.aprovado

    def setUp(self):
        from django.core.cache import cache
        cache.clear()
        fixtures.ProdutoMTR05.setUp(self)
        PortaFalsa.chamadas = 0
        PortaFalsa.falhar = False
        PortaFalsa.antes = None
        self.c = self.conectar(self.empresa, 99001)
        self.r = self.aprovado(real=True)

    def conectar(self, empresa, unidade):
        cifra = cofre().encrypt(json.dumps({'empresa': empresa.pk, 'operador': None,
            'unidade': unidade, 'cpfCnpj': '12345678901', 'senha': 'SENHA-SIGOR-FICTICIA'}).encode()).decode()
        return ConexaoSIGOR.objects.create(empresa=empresa, unidade=unidade,
            verificada_em=timezone.now(), segredo_cifrado=cifra)

    def status(self, r=None, client=None):
        return (client or self.api).get(f'/api/mtr/sigor/rascunhos/{(r or self.r)["id"]}/envio-hml/')

    def preparar(self):
        chamadas_antes = PortaFalsa.chamadas
        estado = self.status().data
        self.assertTrue(estado['habilitado'], estado)
        x = self.post(f'sigor/rascunhos/{self.r["id"]}/envio-hml/preparar/', {
            'versao': self.r['versao'], 'revisao_sha256': estado['revisao_sha256'], 'confirmar_preparacao': True})
        self.assertEqual(x.status_code, 201, x.data)
        self.r = x.data
        self.assertEqual(PortaFalsa.chamadas, chamadas_antes)
        return self.status().data

    def aprovar_na_unidade(self, unidade):
        x = self.post('rascunhos/', {'tipo': 'HOMOLOGACAO_INDEPENDENTE', 'unidade_geradora': unidade})
        self.assertEqual(x.status_code, 201, x.data)
        entrada = self.entrada(x.data, real=True)
        entrada['dados'].update({p+'_unidade': str(unidade) for p in ['gerador', 'transportador', 'destinador']})
        r = self.salvar(x.data, entrada)
        x = self.post(f'rascunhos/{r["id"]}/revisoes/', {'versao': r['versao'], 'confirmacoes': dict.fromkeys(
            ['participantes', 'quantidade', 'classificacao', 'tratamento_destinador', 'sem_condicionais', 'ciencia_homologacao'], True)})
        self.assertEqual(x.status_code, 201, x.data)
        return x.data

    def test_inconclusiva_em_outra_unidade_nao_bloqueia_envio_e_nao_e_reenviada(self):
        entrada = self.entrada_envio()
        antigo_id = self.r['id']
        PortaFalsa.falhar = True
        self.assertEqual(self.enviar(entrada).status_code, 202)
        anterior = DespachoSIGOR.objects.get(rascunho_id=antigo_id)
        antes = (anterior.estado, anterior.referencia, anterior.tentativas, anterior.payload_wire)
        self.conectar(self.empresa, 99002)
        self.r = self.aprovar_na_unidade(99002)
        PortaFalsa.falhar = False
        self.assertEqual(self.enviar(self.entrada_envio()).status_code, 202)
        self.assertEqual(DespachoSIGOR.objects.get(rascunho_id=self.r['id']).estado, 'CONFIRMADA')
        anterior.refresh_from_db()
        self.assertEqual((anterior.estado, anterior.referencia, anterior.tentativas, anterior.payload_wire), antes)
        self.assertEqual(PortaFalsa.chamadas, 2)

    def test_duas_preparacoes_mesma_unidade_nao_contornam_inconclusiva(self):
        primeira = self.r
        entrada_primeira = self.entrada_envio()
        segunda = self.aprovar_na_unidade(99001)
        self.r = segunda
        entrada_segunda = self.entrada_envio()
        self.r = primeira
        PortaFalsa.falhar = True
        self.assertEqual(self.enviar(entrada_primeira).status_code, 202)
        self.r = segunda
        self.assertFalse(self.status().data['habilitado'])
        resposta = self.enviar(entrada_segunda)
        self.assertEqual(resposta.status_code, 409, resposta.data)
        self.assertEqual(PortaFalsa.chamadas, 1)

    def entrada_envio(self):
        estado = self.preparar()
        return {k: estado[k] for k in ['versao', 'despacho_id', 'payload_sha256', 'revisao_sha256',
            'conexao_id', 'conexao_verificada_em']} | {'confirmar_envio': True}

    def enviar(self, entrada, key=None, client=None, actor=True):
        return (client or self.api).post(f'/api/mtr/sigor/rascunhos/{self.r["id"]}/envio-hml/enviar/',
            entrada, format='json', secure=True, HTTP_IDEMPOTENCY_KEY=str(key or uuid4()),
            **({'HTTP_X_MTR_ACTOR_TOKEN': self.actor} if actor else {}))

    def test_envio_usa_claim_duravel_e_mesma_chave_nao_reenvia(self):
        entrada = self.entrada_envio()
        key = uuid4()
        with patch('urllib.request.build_opener', side_effect=AssertionError('SEM REDE REAL')):
            a = self.enviar(entrada, key)
            b = self.enviar(entrada, key)
        self.assertEqual(a.status_code, 202, a.data)
        self.assertEqual(a.data, b.data)
        d = DespachoSIGOR.objects.get()
        self.assertEqual(d.estado, 'CONFIRMADA')
        self.assertEqual(d.tentativas, 1)
        self.assertEqual(PortaFalsa.chamadas, 1)
        self.assertTrue(d.resultado['numero_nacional'])
        self.assertFalse(d.simulado)
        self.assertEqual(self.enviar(entrada).status_code, 422)

    def test_sem_identificacao_e_outra_empresa_nao_enviam(self):
        entrada = self.entrada_envio()
        self.assertEqual(self.enviar(entrada, actor=False).status_code, 403)
        self.assertEqual(self.status(client=self.cliente(self.outra)).status_code, 404)
        self.assertIn(self.enviar(entrada, client=self.cliente(self.outra)).status_code, [403, 404])
        self.assertEqual(PortaFalsa.chamadas, 0)

    def test_responsavel_declarado_na_empresa_pode_confirmar_sem_novo_login(self):
        from mtr.servicos_mvp import declarar_responsavel
        self.actor = declarar_responsavel(self.empresa, 'Pessoa ficticia declarada', 'TESTE-01')['token_operador']
        self.r = self.aprovado(real=True)
        self.assertEqual(self.r['revisao']['tipo_identificacao'], 'DECLARACAO_EMPRESA')
        x = self.enviar(self.entrada_envio())
        self.assertEqual(x.status_code, 202, x.data)
        self.assertEqual(PortaFalsa.chamadas, 1)

    @override_settings(MTR_SIGOR_ENVIO_INTERFACE_HML_HABILITADO=False)
    def test_flag_desligada_bloqueia(self):
        self.assertFalse(self.status().data['habilitado'])
        self.assertEqual(PortaFalsa.chamadas, 0)

    def test_conexao_outro_tenant_nao_pode_ser_selecionada(self):
        entrada = self.entrada_envio()
        outra = self.conectar(self.outra, 99001)
        entrada['conexao_id'] = str(outra.pk)
        self.assertEqual(self.enviar(entrada).status_code, 422)
        self.assertEqual(PortaFalsa.chamadas, 0)

    def test_cifra_de_outra_empresa_nao_pode_ser_reaproveitada(self):
        entrada = self.entrada_envio()
        outra = self.conectar(self.outra, 99001)
        self.c.segredo_cifrado = outra.segredo_cifrado
        self.c.save()
        self.assertEqual(self.enviar(entrada).status_code, 422)
        self.assertEqual(PortaFalsa.chamadas, 0)

    def test_banco_preserva_congelamento_apos_preparo_pela_interface(self):
        self.entrada_envio()
        with self.assertRaises(DatabaseError), transaction.atomic():
            RascunhoMTR.objects.filter(pk=self.r['id']).update(dados=self.r['dados'] | {'marQuantidade': '3.000'})
        self.assertEqual(RascunhoMTR.objects.get(pk=self.r['id']).dados, self.r['dados'])
        self.assertEqual(PortaFalsa.chamadas, 0)

    def test_revogacao_antes_da_confirmacao_nao_consumE_tentativa(self):
        entrada = self.entrada_envio()
        self.c.revogada_em = timezone.now()
        self.c.save()
        self.assertEqual(self.enviar(entrada).status_code, 422)
        self.assertEqual(DespachoSIGOR.objects.get().tentativas, 0)

    def test_reconexao_exige_nova_conferencia(self):
        entrada = self.entrada_envio()
        self.c.verificada_em = timezone.now()
        self.c.save()
        self.assertEqual(self.enviar(entrada).status_code, 422)
        self.assertEqual(PortaFalsa.chamadas, 0)

    def test_consentimento_hash_ou_versao_divergente_bloqueiam(self):
        entrada = self.entrada_envio()
        for adulteracao in [{'confirmar_envio': False}, {'payload_sha256': '0' * 64},
                            {'versao': entrada['versao'] + 1}, {'revisao_sha256': '0' * 64}]:
            self.assertIn(self.enviar(entrada | adulteracao).status_code, [412, 422])
        self.assertEqual(PortaFalsa.chamadas, 0)

    def test_timeout_nao_reenvia_nem_cria_outra_referencia(self):
        entrada = self.entrada_envio()
        PortaFalsa.falhar = True
        resposta = self.enviar(entrada)
        self.assertEqual(resposta.status_code, 202)
        d = DespachoSIGOR.objects.get()
        self.assertEqual(d.estado, 'INDETERMINADA')
        self.assertNotIn('SEGREDO', str(d.resultado))
        self.assertEqual(self.enviar(entrada).status_code, 422)
        self.assertEqual(PortaFalsa.chamadas, 1)
        self.assertTrue(self.status().data['consulta_disponivel'])

    def test_revogacao_apos_claim_bloqueia_post_governamental(self):
        entrada = self.entrada_envio()
        def revogar():
            ConexaoSIGOR.objects.filter(pk=self.c.pk).update(revogada_em=timezone.now())
        PortaFalsa.antes = staticmethod(revogar)
        self.enviar(entrada)
        self.assertEqual(PortaFalsa.chamadas, 0)
        self.assertEqual(DespachoSIGOR.objects.get().estado, 'INDETERMINADA')

    def test_simulacao_existente_nao_e_convertida(self):
        # Novo cenário local, sem reutilizar a revisão HML como prova de simulação.
        local = self.aprovado(real=False)
        estado = self.status(local).data
        self.assertFalse(estado['habilitado'])
        self.assertIn('simulação', estado['pendencias'][0])

    def test_corpo_nao_aceita_url_ou_credenciais(self):
        entrada = self.entrada_envio()
        for campo in ['url', 'senha', 'cpf', 'empresa_id']:
            self.assertEqual(self.enviar(entrada | {campo: 'valor-injetado'}).status_code, 400)
        self.assertEqual(PortaFalsa.chamadas, 0)

    def test_envios_concorrentes_consumem_uma_tentativa(self):
        entrada = self.entrada_envio()
        barreira = Barrier(2)
        def executar(_):
            connections.close_all()
            try:
                c = self.cliente(self.empresa)
                barreira.wait(timeout=10)
                return self.enviar(entrada, client=c).status_code
            finally:
                connections.close_all()
        with ThreadPoolExecutor(max_workers=2) as executor:
            estados = list(executor.map(executar, range(2)))
        self.assertEqual(sorted(estados), [202, 422])
        self.assertEqual(DespachoSIGOR.objects.get().tentativas, 1)
        self.assertEqual(PortaFalsa.chamadas, 1)

    def test_consulta_apos_timeout_reconcilia_sem_reenviar(self):
        from mtr.sigor.simulacao import TransporteDespachoSimulado
        entrada = self.entrada_envio()
        PortaFalsa.falhar = True
        self.enviar(entrada)
        d = DespachoSIGOR.objects.get()
        resposta = TransporteDespachoSimulado().consultar(d.payload_wire, None, d.revisao.snapshot['vinculos']['GERADOR'])
        with patch('mtr.sigor.envio_interface.TransporteHTTPSHomologacao'), patch('mtr.sigor.envio_interface.ClienteSIGORLeitura') as cls:
            cls.return_value.consultar_referencia.return_value = resposta
            x = self.post(f'sigor/rascunhos/{self.r["id"]}/envio-hml/consultar/', {})
        self.assertEqual(x.status_code, 200, x.data)
        self.assertEqual(x.data['despacho']['estado'], 'CONFIRMADA')
        self.assertEqual(PortaFalsa.chamadas, 1)

    @override_settings(DEBUG=False)
    def test_http_e_bloqueado_antes_da_rede(self):
        entrada = self.entrada_envio()
        x = self.post(f'sigor/rascunhos/{self.r["id"]}/envio-hml/enviar/', entrada)
        self.assertEqual(x.status_code, 400)
        self.assertEqual(x.data['codigo'], 'HTTPS_NECESSARIO')
        self.assertEqual(PortaFalsa.chamadas, 0)
