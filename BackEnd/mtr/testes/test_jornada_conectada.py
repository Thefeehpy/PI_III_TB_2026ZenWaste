"""PostgreSQL descartavel e dados ficticios; nenhuma evidencia governamental real."""
from datetime import timedelta
from uuid import uuid4
from django.contrib.auth import get_user_model
from django.db import connection
from django.test import TestCase, override_settings
from django.utils import timezone
from fretes.test_integracao import CenarioFretes
from pedidos import test_fluxo_frete as fluxo
from empresas.models import Empresa
from mtr.models import (RascunhoMTR, OperadorMTR, VinculoAmbientalSIGOR,
                        RevogacaoVinculoSIGOR, CapturaCatalogoSIGOR, RevisaoAmbientalSIGOR)
from mtr.sigor import ambiental as a
from mtr.servicos_mvp import sessao_operador


@override_settings(DEBUG=True, INTEGRACAO_PAGAMENTO='sandbox')
class JornadaConectada(CenarioFretes, TestCase):
    comprar = fluxo.TestesCompraComFrete.comprar
    carga = fluxo.TestesCompraComFrete.carga
    cotado = fluxo.TestesCompraComFrete.cotado
    selecionar = fluxo.TestesCompraComFrete.selecionar
    selecionado = fluxo.TestesCompraComFrete.selecionado
    pix = fluxo.TestesCompraComFrete.pix
    pagar = fluxo.TestesCompraComFrete.pagar

    def setUp(self):
        super().setUp()
        p, self.frete, _ = self.selecionado()
        self.assertEqual(self.pagar(p).status_code, 200)
        self.r = RascunhoMTR.objects.get(frete=self.frete)
        pessoa = get_user_model().objects.create_user(
            username='pessoa-jornada-ficticia', password='SOMENTE-TESTE',
            first_name='Pessoa', last_name='Ficticia')
        self.op = OperadorMTR.objects.create(usuario=pessoa, empresa=self.vendedora,
            pode_revisar=True, pode_autorizar=True, verificado_homologacao=True)
        self.token = sessao_operador(self.vendedora, pessoa.username, 'SOMENTE-TESTE')['token_operador']
        self.api = self.cliente(self.vendedora)
        self.path = f'/api/mtr/rascunhos/{self.r.pk}/'

    def obter(self):
        resposta = self.api.get(self.path)
        self.assertEqual(resposta.status_code, 200, resposta.data)
        return resposta.data

    def vinculos(self):
        return {papel: VinculoAmbientalSIGOR.objects.create(empresa=self.vendedora, operador=self.op,
            papel=papel, cpf_cnpj=empresa.cnpj, unidade=99001+i, simulado=False,
            evidencia_sha256='a'*64) for i, (papel, empresa) in enumerate([
                ('GERADOR', self.vendedora), ('TRANSPORTADOR', self.transportadora), ('DESTINADOR', self.compradora)])}

    def catalogos(self):
        # Marca de procedencia do fixture do transporte falso; NAO e consulta real.
        valores = {'residuos': ('010101', 'Residuo de teste'), 'unidades-medida': (3, 'Unidade de teste'),
            'classes': (42, 'Classe de teste'), 'tratamentos': (4, 'Tratamento de teste'),
            'estados-fisicos': (4, 'Estado de teste'), 'acondicionamentos': (26, 'Embalagem de teste'),
            'classes-por-residuo': (42, 'Classe de teste'), 'acondicionamentos-por-estado': (26, 'Embalagem de teste')}
        caps = {}
        for op, (codigo, descricao) in valores.items():
            cod, desc = a.CAMPOS[op]
            c = a.capturar(self.vendedora, op, [{cod:codigo, desc:descricao}], simulado=False,
                origem='RESPOSTA_API', metodo='GET', parametro='010101' if op=='classes-por-residuo' else '4' if op=='acondicionamentos-por-estado' else '')
            caps[op] = str(c.pk)
        return caps

    def salvar(self, dados=None, contexto=None):
        atual = self.obter()
        return self.api.patch(self.path, {'versao':atual['versao'],
            'dados':dados if dados is not None else atual['preenchimento']['dados_sugeridos'],
            'contexto':contexto if contexto is not None else atual['contexto']},
            format='json', HTTP_IDEMPOTENCY_KEY=str(uuid4()))

    def entrada_completa(self):
        self.vinculos()
        caps = self.catalogos()
        atual = self.obter()
        dados = {**atual['preenchimento']['dados_sugeridos'], 'resCodigoIbama':'010101',
            'origem_codigo':'captura_sigor', 'uniCodigo':'3', 'traCodigo':'4', 'tieCodigo':'4', 'tiaCodigo':'26', 'claCodigo':'42'}
        contexto = {**atual['contexto'], 'dados_simulados':False,
            'capturas_catalogos':caps, 'evidencia_classificacao':'b'*64}
        salvo = self.salvar(dados, contexto)
        self.assertEqual(salvo.status_code, 200, salvo.data)
        return salvo.data

    def test_compra_paga_prefill_quantidade_partes_material_rota_sem_inferir_destinador(self):
        atual = self.obter()
        self.assertEqual(atual['dados']['marQuantidade'], '2.000')
        self.assertEqual(atual['dados']['destinador_cnpj'], '')
        campos = {i['campo']:i for i in atual['preenchimento']['campos_comerciais']}
        self.assertEqual(campos['cnpj_compradora']['valor'], self.compradora.cnpj)
        self.assertEqual(campos['cnpj_compradora']['fonte'], 'Empresa.cnpj')
        self.assertEqual(campos['material_comercial']['valor'], self.frete.material)
        self.assertEqual(campos['destino_comercial']['valor'], self.frete.destino)
        self.assertFalse(atual['preenchimento']['habilitacao_ambiental_inferida'])
        self.assertFalse(atual['preenchimento']['quantidade_expedida_confirmada'])

    def test_reaproveita_vinculos_sem_escrever_em_get_nem_duplicar(self):
        vs = self.vinculos()
        def somente_select(executar, sql, params, many, contexto):
            self.assertTrue(sql.lstrip().upper().startswith('SELECT'), sql)
            return executar(sql, params, many, contexto)
        with connection.execute_wrapper(somente_select):
            atual = self.obter()
        self.assertEqual(atual['preenchimento']['dados_sugeridos']['destinador_cnpj'], self.compradora.cnpj)
        self.r.refresh_from_db()
        self.assertEqual(self.r.dados['destinador_cnpj'], '')
        salvo = self.salvar()
        self.assertEqual(salvo.status_code, 200, salvo.data)
        self.assertEqual(salvo.data['contexto']['vinculos_reutilizados'], {p:str(v.pk) for p,v in vs.items()})
        self.assertEqual(VinculoAmbientalSIGOR.objects.count(), 3)

    def test_multiplas_unidades_exigem_escolha_explicita(self):
        vs = self.vinculos()
        v = vs['GERADOR']
        VinculoAmbientalSIGOR.objects.create(empresa=self.vendedora, operador=self.op,
            papel=v.papel, cpf_cnpj=v.cpf_cnpj, unidade=99999, simulado=False, evidencia_sha256='c'*64)
        self.assertNotIn('GERADOR', self.obter()['preenchimento']['vinculos_selecionados'])

    def test_empresa_nao_gestora_nao_consulta_dados_ou_catalogos(self):
        for empresa in (self.compradora, self.transportadora, self.terceira):
            api = self.cliente(empresa)
            self.assertEqual(api.get(self.path).status_code, 404)
            self.assertEqual(api.get(self.path+'catalogos/?operacao=residuos').status_code, 404)

    def test_cnpjs_comerciais_adulterados_sao_rejeitados_sem_persistencia(self):
        for campo in ('gerador_cnpj', 'transportador_cnpj'):
            for valor in (self.terceira.cnpj, 'documento-invalido'):
                with self.subTest(campo=campo, valor=valor):
                    resposta = self.salvar({**self.r.dados, campo:valor})
                    self.assertEqual(resposta.status_code, 422, resposta.data)
                    self.r.refresh_from_db()
                    self.assertEqual(self.r.versao, 1)

    def test_vinculo_de_outra_empresa_revogado_ou_expirado_nao_e_reutilizado(self):
        vs = self.vinculos()
        estrangeiro = VinculoAmbientalSIGOR.objects.create(empresa=self.terceira, operador=self.op,
            papel='GERADOR', cpf_cnpj=self.vendedora.cnpj, unidade=99111, simulado=False, evidencia_sha256='c'*64)
        for v, status in ((estrangeiro, 404), (vs['GERADOR'], 409)):
            if v==vs['GERADOR']:
                RevogacaoVinculoSIGOR.objects.create(vinculo=v, operador=self.op)
            resposta = self.salvar(contexto={**self.r.contexto, 'vinculos_reutilizados':{'GERADOR':str(v.pk)}})
            self.assertEqual(resposta.status_code, status, resposta.data)
        expirado = VinculoAmbientalSIGOR.objects.create(empresa=self.vendedora, operador=self.op,
            papel='GERADOR', cpf_cnpj=self.vendedora.cnpj, unidade=99112, simulado=False,
            evidencia_sha256='c'*64, valido_ate=timezone.now()-timedelta(seconds=1))
        self.assertNotIn(str(expirado.pk), [v['id'] for v in self.obter()['preenchimento']['vinculos_disponiveis']])

    def test_catalogos_apenas_capturas_verificadas_empresa_e_relacao(self):
        self.catalogos()
        x = self.api.get(self.path+'catalogos/?operacao=classes&residuo=010101')
        self.assertEqual(x.status_code, 200, x.data)
        self.assertEqual(x.data['itens'][0]['codigo'], 42)
        self.assertIn('classes-por-residuo', x.data['capturas'])
        self.assertFalse(x.data['classificacao_aprovada'])
        self.assertEqual(self.api.get(self.path+'catalogos/?operacao=classes&residuo=999999').data['itens'], [])
        self.assertEqual(self.api.get(self.path+'catalogos/?operacao=classes&pagina=0').status_code, 400)

    def test_catalogo_simulado_ou_declarado_manualmente_nao_promovido(self):
        for simulado, origem in ((True, 'SIMULACAO'), (False, 'OPERADOR_REFERENCIA')):
            a.capturar(self.vendedora, 'classes', [{'claCodigo':42,'claDescricao':'Declaracao ficticia'}],
                       simulado=simulado, origem=origem, metodo=None)
        self.assertEqual(self.api.get(self.path+'catalogos/?operacao=classes&residuo=010101').data['itens'], [])

    def test_hash_de_procedencia_nao_promove_itens_arbitrarios_a_referencia_895(self):
        from mtr.catalogos_mvp import referencia_operador
        _, meta = referencia_operador()
        a.capturar(self.vendedora, 'residuos', [{'resCodigoIbama':'999999','resDescricao':'Referencia adulterada de teste'}],
                   simulado=False, origem='OPERADOR_REFERENCIA', metodo=None, fonte_sha256=meta['sha256'])
        self.assertEqual(self.api.get(self.path+'catalogos/?operacao=residuos').data['itens'], [])
        a.incorporar_referencia(self.vendedora, self.op)
        x=self.api.get(self.path+'catalogos/?operacao=residuos&busca=010101')
        self.assertEqual(x.status_code,200,x.data)
        self.assertEqual(x.data['itens'][0]['codigo'],'010101')

    def test_descricao_resolvida_pelo_servidor_e_codigo_falso_rejeitado(self):
        salvo = self.entrada_completa()
        self.assertEqual(salvo['contexto']['descricoes']['claCodigo'], 'Classe de teste')
        for alteracao in ({'claCodigo':'99999'}, {'resCodigoIbama':'999999'}):
            x = self.salvar({**salvo['dados'], **alteracao}, salvo['contexto'])
            self.assertEqual(x.status_code, 422, x.data)
        caps = self.catalogos()
        cod, desc = a.CAMPOS['classes']
        estrangeira = a.capturar(self.terceira, 'classes', [{cod:42,desc:'Outra empresa'}],
                                  simulado=False, origem='RESPOSTA_API', metodo='GET')
        x = self.salvar(salvo['dados'], {**salvo['contexto'], 'capturas_catalogos':{**caps,'classes':str(estrangeira.pk)}})
        self.assertEqual(x.status_code, 404, x.data)

    def test_revisao_preserva_snapshot_procedencia_e_reutiliza_registros(self):
        salvo = self.entrada_completa()
        x = self.api.post(self.path+'revisoes/', {'versao':salvo['versao'], 'confirmacoes':dict.fromkeys(a.CONFIRMACOES,True)},
            format='json', HTTP_IDEMPOTENCY_KEY=str(uuid4()), HTTP_X_MTR_ACTOR_TOKEN=self.token)
        self.assertEqual(x.status_code, 201, x.data)
        rev = RevisaoAmbientalSIGOR.objects.get(rascunho=self.r)
        self.assertEqual(VinculoAmbientalSIGOR.objects.count(), 3)
        self.assertEqual(CapturaCatalogoSIGOR.objects.count(), 8)
        self.assertEqual(rev.snapshot['dados']['marQuantidade'], '2.000')
        anterior = next(i['valor'] for i in rev.snapshot['procedencia']['campos'] if i['campo']=='cnpj_compradora')
        Empresa.objects.filter(pk=self.compradora.pk).update(cnpj='00000000009999')
        detalhe=self.obter()
        historico = detalhe['preenchimento']
        self.assertEqual(next(i['valor'] for i in historico['campos_comerciais'] if i['campo']=='cnpj_compradora'), anterior)
        self.assertEqual(next(i['valor'] for i in detalhe['procedencia']['campos'] if i['campo']=='cnpj_compradora'), anterior)

    def test_quantidade_divergente_exige_justificativa_e_confirmacao_adicional(self):
        salvo = self.entrada_completa()
        dados = {**salvo['dados'], 'marQuantidade':'1.500'}
        x = self.salvar(dados, salvo['contexto'])
        self.assertEqual(x.status_code, 200, x.data)
        v = self.api.get(self.path+'validacao/')
        self.assertIn('justificativa_quantidade', v.data['pendencias'])
        contexto = {**salvo['contexto'], 'justificativa_quantidade':'Pesagem especifica da carga; diferenca registrada para este teste ficticio.'}
        x = self.salvar(dados, contexto)
        self.assertEqual(x.status_code, 200, x.data)
        self.assertTrue(x.data['preenchimento']['divergencia_quantidade'])
        conf = dict.fromkeys(a.CONFIRMACOES, True)
        def revisar(confirmacoes):
            return self.api.post(self.path+'revisoes/', {'versao':x.data['versao'],'confirmacoes':confirmacoes},
                format='json', HTTP_IDEMPOTENCY_KEY=str(uuid4()), HTTP_X_MTR_ACTOR_TOKEN=self.token)
        self.assertEqual(revisar(conf).status_code, 422)
        self.assertFalse(RevisaoAmbientalSIGOR.objects.filter(rascunho=self.r).exists())
        resposta = revisar({**conf, 'divergencia_quantidade':True})
        self.assertEqual(resposta.status_code, 201, resposta.data)
        rev = RevisaoAmbientalSIGOR.objects.get(rascunho=self.r)
        self.assertTrue(rev.snapshot['confirmacoes']['divergencia_quantidade'])
        self.assertEqual(rev.snapshot['contexto_operacional']['justificativa_quantidade'], contexto['justificativa_quantidade'])
        self.frete.refresh_from_db()
        self.assertEqual(str(self.frete.quantidade), '2.000')
        type(self.frete).objects.filter(pk=self.frete.pk).update(quantidade='1.500')
        self.assertTrue(self.obter()['preenchimento']['divergencia_quantidade'])
