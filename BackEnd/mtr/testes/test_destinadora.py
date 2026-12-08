"""Fluxo API13/14 com PostgreSQL descartável e transporte sempre falso."""
from copy import deepcopy
from datetime import timedelta
import json
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4
from unittest.mock import patch, MagicMock
from cryptography.fernet import Fernet
from django.db import transaction, DatabaseError, connections
from django.test import TransactionTestCase, SimpleTestCase, override_settings
from django.utils import timezone
from mtr.models import (VinculoAmbientalSIGOR, RevogacaoVinculoSIGOR,
    ConexaoSIGOR, RecebimentoDestinadora, EventoRecebimentoMTR, ReciboMTR)
from mtr.sigor.conexao import cofre
from mtr.sigor.destinadora import TransporteDestinadora, interpretar_recebimento
from mtr.sigor.leitura import RespostaPrivada, BASE_HOMOLOGACAO
from mtr.sigor.privacidade import CredenciaisSIGOR
from mtr import destinadora
from . import test_operacional as fixtures


def manifesto(numero='123456789'):
    def parte(nome):
        return {'parCnpj': '00000000000001', 'parCodigo': 99001, 'parDescricao': nome}
    return {'manNumero': numero, 'manData': int((timezone.now()-timedelta(days=2)).timestamp()*1000),
        'manNomeMotorista': 'Motorista Ficticio', 'manPlacaVeiculo': 'ABC1D23',
        'parceiroGerador': parte('Geradora Ficticia'), 'parceiroTransportador': parte('Transportadora Ficticia'),
        'parceiroDestinador': parte('Destinadora Ficticia'),
        'situacaoManifesto': {'simCodigo': 1, 'simDescricao': 'Ativo'},
        'listaManifestoResiduo': [
            {'residuo': {'resCodigoIbama': codigo, 'resDescricao': 'Material ficticio'},
             'unidade': {'uniCodigo': 3, 'uniDescricao': 'Tonelada'},
             'tratamento': {'traCodigo': 4, 'traDescricao': 'Tratamento original'},
             'tipoEstado': {'tieCodigo': 1, 'tieDescricao': 'Solido'},
             'tipoAcondicionamento': {'tiaCodigo': 21, 'tiaDescricao': 'Caixa'},
             'classe': {'claCodigo': 1, 'claDescricao': 'Classe ficticia'},
             'marQuantidade': '5.125', 'marQuantidadeRecebida': None}
            for codigo in ['010101', '010102']]}


class PortaFalsa(TransporteDestinadora):
    rede_real = False
    original = None
    chamadas = 0
    timeout = False
    antes = None
    consultar_chamadas = 0

    def consultar(self, numero, segredo):
        type(self).consultar_chamadas += 1
        assert isinstance(segredo, CredenciaisSIGOR)
        return RespostaPrivada(200, 'application/json', json.dumps({'erro': False,
            'objetoResposta': deepcopy(self.original) if numero == self.original['manNumero'] else None}).encode())

    def tratamentos(self, segredo):
        return [{'traCodigo': 4, 'traDescricao': 'Original'}, {'traCodigo': 17, 'traDescricao': 'Alternativo oficial ficticio'}]

    def receber(self, numero, payload, segredo, autorizar):
        assert not transaction.get_connection().in_atomic_block
        if self.antes:
            self.antes()
        autorizar()
        type(self).chamadas += 1
        assert RecebimentoDestinadora.objects.get().tentativas == 1
        assert ReciboMTR.objects.filter(operacao__startswith='destinadora-enviar:').exists()
        if self.timeout:
            raise TimeoutError('NAO_EXIBIR_SEGREDO')
        return True


@override_settings(MTR_SIGOR_DESTINADORA_TRANSPORTE=PortaFalsa,
    MTR_SIGOR_CONEXAO_CHAVE=Fernet.generate_key().decode(),
    MTR_SIGOR_DESTINADORA_RECEBIMENTO_HML_HABILITADO=True)
class DestinadoraTeste(TransactionTestCase):
    cliente = fixtures.ProdutoMTR05.cliente

    def setUp(self):
        from django.core.cache import cache
        cache.clear()
        fixtures.ProdutoMTR05.setUp(self)
        self.op.verificado_homologacao = True
        self.op.save()
        self.v = VinculoAmbientalSIGOR.objects.create(empresa=self.empresa, operador=self.op,
            papel='DESTINADOR', cpf_cnpj=self.empresa.cnpj, unidade=99001,
            simulado=False, evidencia_sha256='a'*64)
        segredo = {'empresa': self.empresa.pk, 'operador': None, 'unidade': 99001,
            'cpfCnpj': '12345678901', 'senha': 'SENHA-FICTICIA'}
        self.c = ConexaoSIGOR.objects.create(empresa=self.empresa, unidade=99001,
            verificada_em=timezone.now(), segredo_cifrado=cofre().encrypt(json.dumps(segredo).encode()).decode())
        PortaFalsa.original = manifesto()
        PortaFalsa.chamadas, PortaFalsa.consultar_chamadas = 0, 0
        PortaFalsa.timeout, PortaFalsa.antes = False, None
        self.base = '/api/mtr/sigor/destinadora/'

    def post(self, path, body, key=None, actor=True, client=None):
        return (client or self.api).post(self.base + path, body, format='json', secure=True,
            HTTP_IDEMPOTENCY_KEY=str(key or uuid4()), **({'HTTP_X_MTR_ACTOR_TOKEN': self.actor} if actor else {}))

    def consultar(self):
        x = self.post('consultar/', {'vinculo_id': str(self.v.pk), 'numero': '123456789'})
        self.assertIn(x.status_code, [200, 201], x.data)
        return x.data

    def salvar(self, r, **alteracoes):
        dados = {'data': (timezone.now()-timedelta(hours=1)).isoformat(), 'motorista': 'Motorista Ficticio',
            'placa': 'ABC1D23', 'observacoes': 'Teste ficticio',
            'itens': [{'indice': i, 'quantidade': '5.125', 'tratamento': 4, 'justificativa': ''} for i in range(len(r['original']['residuos']))]}
        dados.update(alteracoes)
        x = self.api.patch(self.base+f'recebimentos/{r["id"]}/', {'versao': r['versao'], 'dados': dados}, format='json',
            HTTP_IDEMPOTENCY_KEY=str(uuid4()), HTTP_X_MTR_ACTOR_TOKEN=self.actor)
        self.assertEqual(x.status_code, 200, x.data)
        return x.data

    def preparar(self, **dados):
        r = self.salvar(self.consultar(), **dados)
        x = self.post(f'recebimentos/{r["id"]}/revisar/', {'versao': r['versao'], 'confirmar': True})
        self.assertEqual(x.status_code, 200, x.data)
        r = x.data
        x = self.post(f'recebimentos/{r["id"]}/preparar/', self.entrada(r))
        self.assertEqual(x.status_code, 200, x.data)
        return x.data

    def entrada(self, r):
        return {'versao': r['versao'], 'confirmar': True, 'revisao_sha256': r['revisao_sha256']}

    def enviar(self, r, key=None):
        with override_settings(MTR_SIGOR_RECEBIMENTOS_AUTORIZADOS={r['id']: r['revisao_sha256']}):
            return self.post(f'recebimentos/{r["id"]}/enviar/', self.entrada(r), key)

    def test_perfis_somente_por_vinculos_validos_da_propria_empresa(self):
        url = '/api/mtr/sigor/perfis-ambientais/'
        self.assertEqual(self.api.get(url).data['unidades'][0]['papel'], 'DESTINADOR')
        self.assertEqual(self.cliente(self.outra).get(url).data['unidades'], [])
        self.op.verificado_homologacao = False; self.op.save()
        self.assertEqual(self.api.get(url).data['unidades'], [])

    def test_geradora_e_destinadora_independentes_da_compra(self):
        VinculoAmbientalSIGOR.objects.create(empresa=self.empresa, operador=self.op, papel='GERADOR',
            cpf_cnpj=self.empresa.cnpj, unidade=99001, simulado=False, evidencia_sha256='b'*64)
        self.assertEqual({x['papel'] for x in self.api.get('/api/mtr/sigor/perfis-ambientais/').data['unidades']}, {'GERADOR', 'DESTINADOR'})

    def test_primeiro_mtr_pode_ser_preparado_sem_outorgar_vinculo_ou_envio(self):
        from mtr.models import OperadorMTR, RascunhoMTR
        cliente = self.cliente(self.outra)
        vinculos = VinculoAmbientalSIGOR.objects.count()
        operadores = OperadorMTR.objects.count()
        r = cliente.get('/api/mtr/sigor/perfis-ambientais/')
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.data['preparacao_geradora_disponivel'])
        self.assertEqual(r.data['unidades'], [])
        self.assertFalse(r.data['autoriza_envio'])
        # A preparação já era permitida pela sessão empresarial. Ela deve
        # continuar acessível antes de autenticar e revisar os participantes.
        criado = cliente.post('/api/mtr/rascunhos/', {'tipo': 'HOMOLOGACAO_INDEPENDENTE'},
            format='json', HTTP_IDEMPOTENCY_KEY=str(uuid4()))
        self.assertEqual(criado.status_code, 201, criado.data)
        rascunho = RascunhoMTR.objects.get(pk=criado.data['id'])
        self.assertFalse(rascunho.contexto['dados_simulados'])
        self.assertEqual(VinculoAmbientalSIGOR.objects.count(), vinculos)
        self.assertEqual(OperadorMTR.objects.count(), operadores)
        self.assertFalse(ConexaoSIGOR.objects.filter(empresa=self.outra).exists())
        self.assertEqual(PortaFalsa.chamadas, 0)
        self.assertEqual(PortaFalsa.consultar_chamadas, 0)

    def test_preparacao_exige_sessao_da_empresa(self):
        from rest_framework.test import APIClient
        self.assertEqual(APIClient().get('/api/mtr/sigor/perfis-ambientais/').status_code, 401)

    def test_geradora_preserva_preparacao_por_aprovacao_de_piloto_sem_poder_global(self):
        VinculoAmbientalSIGOR.objects.create(empresa=self.empresa, operador=self.op, papel='GERADOR',
            cpf_cnpj=self.empresa.cnpj, unidade=99001, simulado=False, evidencia_sha256='b'*64)
        self.op.pode_revisar = False; self.op.save()
        self.assertEqual([x['papel'] for x in self.api.get('/api/mtr/sigor/perfis-ambientais/').data['unidades']], ['GERADOR'])
        # O vínculo da geradora não converte o operador em destinador autorizado.
        self.assertEqual(self.post('consultar/', {'vinculo_id': str(self.v.pk), 'numero': '123456789'}).status_code, 403)

    def test_consulta_pre_preenche_originais_multiplos_sem_enviar(self):
        r = self.consultar()
        self.assertEqual(len(r['original']['residuos']), 2)
        self.assertEqual(r['original']['residuos'][0]['resCodigoIbama'], '010101')
        self.assertEqual(r['original']['residuos'][0]['marQuantidade'], '5.125')
        self.assertEqual(r['dados'], {})
        self.assertEqual(PortaFalsa.chamadas, 0)
        self.assertEqual(RecebimentoDestinadora.objects.count(), 1)
        self.consultar()
        self.assertEqual(RecebimentoDestinadora.objects.count(), 1)

    def test_manifesto_inexistente(self):
        x = self.post('consultar/', {'vinculo_id': str(self.v.pk), 'numero': '999'})
        self.assertEqual(x.status_code, 404)
        self.assertFalse(RecebimentoDestinadora.objects.exists())

    def test_bloqueia_outra_empresa_antes_da_rede(self):
        x = self.post('consultar/', {'vinculo_id': str(self.v.pk), 'numero': '123456789'}, client=self.cliente(self.outra))
        self.assertEqual(x.status_code, 404)
        self.assertEqual(PortaFalsa.consultar_chamadas, 0)

    def test_unidade_destinataria_divergente_nao_persiste_nem_expoe(self):
        PortaFalsa.original['parceiroDestinador']['parCodigo'] = 99002
        x = self.post('consultar/', {'vinculo_id': str(self.v.pk), 'numero': '123456789'})
        self.assertEqual(x.status_code, 404)
        self.assertNotIn('Geradora Ficticia', str(x.data))
        self.assertFalse(RecebimentoDestinadora.objects.exists())

    def test_vinculo_expirado_revogado_simulado_ou_terceiro_nao_autoriza(self):
        for campos in [{'simulado': True}, {'cpf_cnpj': self.outra.cnpj}, {'valido_ate': timezone.now()-timedelta(days=1)}]:
            with transaction.atomic():
                VinculoAmbientalSIGOR._base_manager.filter(pk=self.v.pk).update(**campos)
                x = self.post('consultar/', {'vinculo_id': str(self.v.pk), 'numero': '123456789'})
                self.assertIn(x.status_code, [403, 409])
                transaction.set_rollback(True)
        RevogacaoVinculoSIGOR.objects.create(vinculo=self.v, operador=self.op)
        self.assertEqual(self.post('consultar/', {'vinculo_id': str(self.v.pk), 'numero': '123456789'}).status_code, 409)

    def test_bloqueia_parametros_protegidos_e_data_sem_fuso(self):
        r = self.consultar()
        for dados in [{'empresa_id': self.outra.pk}, {'original': {}}, {'dados': {'data': '2026-12-01T10:00'}}]:
            x = self.api.patch(self.base+f'recebimentos/{r["id"]}/', {'versao': 1, **dados}, format='json', HTTP_X_MTR_ACTOR_TOKEN=self.actor)
            self.assertEqual(x.status_code, 400)

    def test_divergencia_exige_justificativa_por_residuo(self):
        r = self.salvar(self.consultar(), itens=[{'indice': i, 'quantidade': '4', 'tratamento': 4, 'justificativa': ''} for i in range(2)])
        x = self.post(f'recebimentos/{r["id"]}/revisar/', {'versao': r['versao'], 'confirmar': True})
        self.assertEqual(x.status_code, 422)

    def test_tratamento_novo_e_quantidade_com_justificativa(self):
        r = self.preparar(itens=[{'indice': i, 'quantidade': '4', 'tratamento': 17, 'justificativa': 'Divergencia pesada em teste'} for i in range(2)])
        itens = r['revisao']['payload'][0]['listaManifestoResiduo']
        self.assertEqual(itens[0]['traCodigo'], 4)
        self.assertEqual(itens[0]['traCodigoNovo'], 17)
        self.assertEqual(itens[0]['marQuantidade'], '5.125')

    def test_codigo_invalido_nao_passa_na_revisao(self):
        r = self.salvar(self.consultar(), itens=[{'indice': i, 'quantidade': '5.125', 'tratamento': 999, 'justificativa': ''} for i in range(2)])
        self.assertEqual(self.post(f'recebimentos/{r["id"]}/revisar/', {'versao': r['versao'], 'confirmar': True}).status_code, 422)

    def test_itens_duplicados_ou_ausentes_nao_passam(self):
        r = self.salvar(self.consultar(), itens=[{'indice': 0, 'quantidade': '5.125', 'tratamento': 4, 'justificativa': ''}])
        self.assertEqual(self.post(f'recebimentos/{r["id"]}/revisar/', {'versao': r['versao'], 'confirmar': True}).status_code, 422)

    def test_responsavel_deve_ter_representacao_verificada(self):
        r = self.salvar(self.consultar())
        self.op.verificado_homologacao = False; self.op.save()
        self.assertEqual(self.post(f'recebimentos/{r["id"]}/revisar/', {'versao': r['versao'], 'confirmar': True}).status_code, 403)

    def test_outro_operador_verificado_sem_vinculo_na_unidade_nao_revisa(self):
        from django.contrib.auth import get_user_model
        from mtr.models import OperadorMTR
        from mtr.servicos_mvp import sessao_operador
        r = self.salvar(self.consultar())
        u = get_user_model().objects.create_user(username='outro-ficticio', password='FICTICIA', first_name='Outro', last_name='Ficticio')
        OperadorMTR.objects.create(empresa=self.empresa, usuario=u, ativo=True, pode_revisar=True, pode_autorizar=True, verificado_homologacao=True)
        self.actor = sessao_operador(self.empresa, 'outro-ficticio', 'FICTICIA')['token_operador']
        x = self.post(f'recebimentos/{r["id"]}/revisar/', {'versao': r['versao'], 'confirmar': True})
        self.assertEqual(x.status_code, 403)

    def test_manifesto_ja_recebido_e_somente_leitura(self):
        PortaFalsa.original['situacaoManifesto'] = {'simCodigo': 3, 'simDescricao': 'Recebido'}
        r = self.consultar()
        self.assertFalse(r['editavel'])
        from notificacoes.pendencias import contar_pendencias
        self.assertEqual(contar_pendencias(self.empresa)['mtr'], 0)

    def test_data_invalida_e_anonimo_rejeitados(self):
        from mtr.destinadora_contrato import DadosRecebimento
        self.assertFalse(DadosRecebimento(data={'data': '2026-99-99T00:00:00Z'}).is_valid())
        from rest_framework.test import APIClient
        self.assertEqual(APIClient().get('/api/mtr/sigor/perfis-ambientais/').status_code, 401)

    def test_alteracao_oficial_apos_consulta_bloqueia_revisao(self):
        r = self.salvar(self.consultar())
        PortaFalsa.original['listaManifestoResiduo'][0]['marQuantidade'] = '9'
        self.assertEqual(self.post(f'recebimentos/{r["id"]}/revisar/', {'versao': r['versao'], 'confirmar': True}).status_code, 409)

    def test_revisao_repetida_mesma_chave_recupera_sem_novo_evento(self):
        r = self.salvar(self.consultar()); k = uuid4()
        a = self.post(f'recebimentos/{r["id"]}/revisar/', {'versao': r['versao'], 'confirmar': True}, k)
        b = self.post(f'recebimentos/{r["id"]}/revisar/', {'versao': r['versao'], 'confirmar': True}, k)
        self.assertEqual(a.data, b.data)
        self.assertEqual(EventoRecebimentoMTR.objects.filter(acao='REVISAO_REGISTRADA').count(), 1)

    def test_api14_exige_autorizacao_especifica_no_servidor(self):
        r = self.preparar()
        self.assertEqual(self.post(f'recebimentos/{r["id"]}/enviar/', self.entrada(r)).status_code, 403)
        self.assertEqual(PortaFalsa.chamadas, 0)
        self.assertEqual(RecebimentoDestinadora.objects.get().tentativas, 0)

    def test_fluxo_multiplos_residuos_mock_idempotente_e_historico(self):
        r = self.preparar(); k = uuid4()
        x = self.enviar(r, k)
        self.assertEqual(x.status_code, 202, x.data)
        self.assertEqual(x.data['estado'], 'SIMULADO')
        self.assertFalse(x.data['resultado']['confirmado_sigor'])
        self.assertEqual(x.data['resultado']['origem'], 'MOCK')
        self.assertEqual(self.enviar(r, k).status_code, 200)
        self.assertEqual(self.enviar(r).status_code, 409)
        self.assertEqual(PortaFalsa.chamadas, 1)
        self.assertGreater(len(x.data['historico']), 4)

    def test_residuo_unico(self):
        PortaFalsa.original['listaManifestoResiduo'] = PortaFalsa.original['listaManifestoResiduo'][:1]
        r = self.preparar()
        self.assertEqual(self.enviar(r).data['estado'], 'SIMULADO')

    def test_timeout_mantem_indeterminado_sem_reenvio(self):
        r = self.preparar(); PortaFalsa.timeout = True
        x = self.enviar(r)
        self.assertEqual(x.data['estado'], 'INDETERMINADO')
        self.assertNotIn('NAO_EXIBIR_SEGREDO', str(x.data))
        self.assertEqual(self.enviar(r).status_code, 409)
        self.assertEqual(self.post(f'recebimentos/{r["id"]}/conciliar/', {}).data['estado'], 'INDETERMINADO')
        self.assertEqual(PortaFalsa.chamadas, 1)

    def test_conciliacao_correlacionada_sem_novo_recebimento(self):
        r = self.preparar(); PortaFalsa.timeout = True; self.enviar(r)
        PortaFalsa.original['situacaoManifesto'] = {'simCodigo': 3, 'simDescricao': 'Recebido'}
        PortaFalsa.original['manResponsavelRecebimento'] = self.op.nome_responsavel
        from zoneinfo import ZoneInfo
        from django.utils.dateparse import parse_datetime
        PortaFalsa.original['manDataRecebimentoDestinador'] = parse_datetime(r['dados']['data']).astimezone(ZoneInfo('America/Sao_Paulo')).strftime('%d/%m/%Y')
        for i in PortaFalsa.original['listaManifestoResiduo']: i['marQuantidadeRecebida'] = i['marQuantidade']
        x = self.post(f'recebimentos/{r["id"]}/conciliar/', {})
        self.assertEqual(x.data['estado'], 'SIMULADO', x.data)
        self.assertEqual(PortaFalsa.chamadas, 1)

    def test_revogacao_antes_do_post_conserva_tentativa_mas_nao_transmite(self):
        r = self.preparar()
        PortaFalsa.antes = lambda: ConexaoSIGOR.objects.filter(pk=self.c.pk).update(revogada_em=timezone.now())
        x = self.enviar(r)
        self.assertEqual(x.data['estado'], 'INDETERMINADO')
        self.assertEqual(PortaFalsa.chamadas, 0)
        self.assertEqual(x.data['tentativas'], 1)

    def test_contador_e_notificacoes_da_sidebar(self):
        from notificacoes.pendencias import contar_pendencias
        self.assertEqual(contar_pendencias(self.empresa)['mtr'], 0)
        r = self.preparar()
        self.assertEqual(contar_pendencias(self.empresa)['mtr'], 1)
        self.enviar(r)
        self.assertEqual(contar_pendencias(self.empresa)['mtr'], 0)
        from notificacoes.models import Notificacao
        self.assertTrue(Notificacao.objects.filter(empresa=self.empresa, destino__contains='recebimento=').exists())

    def test_banco_impede_modificacao_da_origem_e_de_tentativa(self):
        r = self.preparar()
        with self.assertRaises(DatabaseError), transaction.atomic():
            RecebimentoDestinadora.objects.filter(pk=r['id']).update(original={})
        self.enviar(r)
        with self.assertRaises(DatabaseError), transaction.atomic():
            RecebimentoDestinadora.objects.filter(pk=r['id']).update(tentativas=0)
        with self.assertRaises(DatabaseError), transaction.atomic():
            EventoRecebimentoMTR._base_manager.filter(recebimento_id=r['id']).update(acao='MANIPULADO')

    def test_duas_tentativas_concorrentes_enviam_uma_vez(self):
        r = self.preparar()
        from mtr.servicos_mvp import ErroMTR
        def executar():
            try:
                return destinadora.enviar(self.empresa, r['id'], self.entrada(r), self.op, uuid4())[1]
            except ErroMTR as e:
                return e.status_code
            finally:
                connections.close_all()
        with override_settings(MTR_SIGOR_RECEBIMENTOS_AUTORIZADOS={r['id']: r['revisao_sha256']}):
            with ThreadPoolExecutor(max_workers=2) as pool:
                resultados = list(pool.map(lambda _: executar(), range(2)))
        self.assertEqual(sorted(resultados), [202, 409])
        self.assertEqual(PortaFalsa.chamadas, 1)


class ContratoDestinadoraTeste(SimpleTestCase):
    def test_api13_get_sem_corpo_e_api14_post_numeros_sem_float(self):
        segredo = CredenciaisSIGOR('12345678901', 'FICTICIA', '99001')
        for operacao in ['consultar', 'receber']:
            raw = MagicMock(); raw.status = 200; raw.geturl.return_value = BASE_HOMOLOGACAO + ('/retornaManifesto/123' if operacao == 'consultar' else '/receberManifestoLote')
            raw.headers = {'Content-Type': 'application/json'}; raw.read.side_effect = [b'{}', b'']
            with patch('mtr.sigor.destinadora.TransporteHTTPSHomologacao') as auth, patch('urllib.request.build_opener') as opener:
                auth.return_value.enviar.return_value = RespostaPrivada(200, 'application/json', b'{"erro":false,"objetoResposta":"TOKEN-FICTICIO"}')
                opener.return_value.open.return_value.__enter__.return_value = raw
                guard = MagicMock()
                TransporteDestinadora()._enviar(operacao, '123', segredo, [{'listaManifestoResiduo': [{'marQuantidade': '0.123456', 'marQuantidadeRecebida': '0.123456'}]}], guard)
                req = opener.return_value.open.call_args.args[0]
                self.assertEqual(req.method, 'GET' if operacao == 'consultar' else 'POST')
                if operacao == 'consultar': self.assertIsNone(req.data); guard.assert_not_called()
                else: self.assertIn(b'"marQuantidade":0.123456', req.data); guard.assert_called_once()

    def test_parser_api14_rejeita_http_200_sem_confirmacao_correlacionada(self):
        payload = [{'manNumero': '123', 'nomeMotorista': 'Ficticio', 'placaVeiculo': 'ABC1D23', 'dataRecebimento': 1234,
            'nomeResponsavelRecebimento': 'Ficticio', 'listaManifestoResiduo': [{'resCodigoIbama': '010101', 'marQuantidade': '2', 'marQuantidadeRecebida': '1', 'traCodigo': 4, 'traCodigoNovo': 17, 'uniCodigo': 3, 'marJustificativa': 'Diferenca'}]}]
        row = deepcopy(payload[0]); row.update(restResponseValido=True, erroNacional=False)
        row['listaManifestoResiduo'][0]['restResponseValido'] = True
        resposta = lambda x: RespostaPrivada(200, 'application/json', json.dumps({'erro': False, 'objetoResposta': [x]}).encode())
        self.assertTrue(interpretar_recebimento(resposta(row), '123', payload))
        for campo, valor in [('restResponseValido', False), ('manNumero', '999'), ('nomeMotorista', 'Outro')]:
            self.assertFalse(interpretar_recebimento(resposta({**row, campo: valor}), '123', payload))
        row['listaManifestoResiduo'][0]['traCodigoNovo'] = 99
        self.assertFalse(interpretar_recebimento(resposta(row), '123', payload))
