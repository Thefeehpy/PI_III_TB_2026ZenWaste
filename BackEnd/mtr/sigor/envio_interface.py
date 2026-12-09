"""Envio HML confirmado na interface, sem ativar o executor legado ou produção."""
from base64 import b32encode
from decimal import Decimal
from datetime import timedelta
from hashlib import sha256
import json
import logging
import ssl
import time
import urllib.error
import urllib.request
from uuid import uuid4

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django.views.decorators.debug import sensitive_variables
from rest_framework import serializers
from rest_framework.response import Response

from mtr import operacional, servicos_mvp as s
from mtr.models import ConexaoSIGOR, DespachoSIGOR, ReciboMTR, RevisaoAmbientalSIGOR
from mtr.serializers import ContratoMTR
from mtr.views import LimiteSessaoOperador, VisaoMTR
from mtr.sigor import despacho
from mtr.sigor.conexao import cofre, configurada, opcao
from mtr.sigor.leitura import (BASE_HOMOLOGACAO, LIMITE_RESPOSTA, ConsultaReferencia,
    Operacao, RequisicaoPrivada, RespostaPrivada, SemRedirecionamento,
    TransporteHTTPSHomologacao, ClienteSIGORLeitura, envelope, token_privado)
from mtr.sigor.privacidade import CredenciaisSIGOR, ErroSeguro
from mtr.sigor.protocolo import RequisicaoEmissaoSIGOR, interpretar_emissao, interpretar_consulta, incerto
from mtr.sigor_contrato import construir_payload, identificador, inteiro, json_wire

MARCADOR = 'INTERFACE_HML_PREPARADA'
logger = logging.getLogger(__name__)


def negar(codigo, mensagem):
    return s.ErroMTR(codigo, mensagem, 422)


@sensitive_variables()
def credencial(c):
    # Confere a vinculação dentro da cifra, sem retornar segredos ao navegador.
    try:
        v = json.loads(cofre().decrypt(c.segredo_cifrado.encode()))
        if (set(v) != {'empresa', 'operador', 'unidade', 'cpfCnpj', 'senha'}
                or v['empresa'] != c.empresa_id or v['operador'] is not None or v['unidade'] != c.unidade):
            raise ValueError()
        return CredenciaisSIGOR(v['cpfCnpj'], v['senha'], str(v['unidade']))
    except Exception:
        raise negar('CONEXAO_SIGOR_INVALIDA', 'Reconecte a conta SIGOR da geradora antes de enviar.') from None


def revisao_valida(r):
    if r.ambiente != 'HOMOLOGACAO':
        raise negar('SOMENTE_HOMOLOGACAO', 'Este envio está disponível somente na homologação.')
    if r.contexto.get('dados_simulados') or r.dados.get('origem_codigo') == 'fixture_fase1a':
        raise negar('DADOS_SIMULADOS', 'Este rascunho usa dados de simulação local. Prepare e revise um rascunho com dados e códigos de homologação antes de enviar.')
    v = operacional.validar(r)
    if not v['valido_para_preparacao']:
        raise negar('PENDENCIAS_AMBIENTAIS', 'Corrija as pendências dos dados ambientais antes do envio.')
    rev = RevisaoAmbientalSIGOR.objects.filter(rascunho=r).order_by('-criada_em').first()
    if r.estado not in {'APROVADO', 'PREPARADA'} or not rev:
        raise negar('REVISAO_NECESSARIA', 'Aprove a revisão das informações antes de preparar o envio.')
    snap = rev.snapshot
    if (rev.resumo != s.hash_dados(snap) or snap['versao_rascunho'] != r.versao
            or snap['dados'] != r.dados or snap.get('contexto_operacional') != r.contexto
            or any(v['simulado'] for v in snap['vinculos'].values())
            or any(v['simulado'] for v in snap['catalogos'].values())):
        raise negar('REVISAO_SUPERADA', 'A revisão mudou ou contém referências simuladas. Confira uma nova revisão de homologação.')
    if identificador(snap['vinculos']['GERADOR']['cpf_cnpj']) != identificador(r.empresa.cnpj):
        raise negar('GERADOR_DIVERGENTE', 'A empresa logada deve ser a geradora do manifesto.')
    return rev


def conexao_da_geradora(r, bloquear=False):
    q = ConexaoSIGOR.objects.select_for_update() if bloquear else ConexaoSIGOR.objects
    c = q.filter(empresa=r.empresa, operador__isnull=True, unidade=inteiro(r.dados['gerador_unidade']),
                 revogada_em__isnull=True).first()
    if not c:
        raise negar('CONEXAO_SIGOR_NECESSARIA', 'Conecte o SIGOR da geradora na mesma unidade informada no manifesto.')
    credencial(c)
    return c


def conferir_preparo(r):
    if not opcao('MTR_SIGOR_ENVIO_INTERFACE_HML_HABILITADO') or not configurada():
        raise negar('ENVIO_HML_DESABILITADO', 'O envio pela interface ainda não foi habilitado no servidor de homologação.')
    rev = revisao_valida(r)
    if r.frete_id:
        from mtr.preenchimento import exigir_quantidade_regularizada
        exigir_quantidade_regularizada(r)
    c = conexao_da_geradora(r)
    d = DespachoSIGOR.objects.filter(rascunho=r).first()
    if d:
        if d.simulado or not d.eventos.filter(acao=MARCADOR).exists():
            raise negar('INTENCAO_EXISTENTE', 'Este manifesto já possui uma intenção de outro fluxo. Ela não pode ser convertida ou reenviada por esta opção.')
        if d.estado != 'PREPARADA' or d.tentativas:
            raise negar('TENTATIVA_EXISTENTE', 'Já existe uma tentativa. Consulte o resultado no SIGOR; não repita o envio.')
        despacho.conferir(d, r.empresa)
    operacional.exigir_ausencia_resultado_pendente(r.empresa, r.dados.get('gerador_unidade'), excluir=d.pk if d else None)
    return rev, c, d


@transaction.atomic
def estado(empresa, id):
    despacho.empresa_lock(empresa)
    r = s.rascunho_da_empresa(empresa, id)
    d = DespachoSIGOR.objects.filter(rascunho=r).first()
    proprio = bool(d and d.eventos.filter(acao=MARCADOR).exists())
    resultado = {'ambiente': 'HOMOLOGACAO', 'habilitado': False, 'pendencias': [],
        'versao': r.versao, 'conexao_id': None, 'conexao_verificada_em': None,
        'despacho_id': str(d.pk) if proprio else None, 'payload_sha256': d.resumo if proprio else None,
        'consulta_disponivel': bool(proprio and d.estado in {'EM_DESPACHO', 'INDETERMINADA'}),
        'revisao_sha256': None, 'referencia': d.referencia if proprio else None}
    try:
        rev, c, d = conferir_preparo(r)
        resultado.update(habilitado=True, revisao_sha256=rev.resumo, conexao_id=str(c.pk),
                         conexao_verificada_em=c.verificada_em.isoformat())
    except s.ErroMTR as e:
        resultado['pendencias'] = [str(e.detail['message'])]
    return resultado


def preparar(empresa, id, entrada, op):
    r = s.rascunho_da_empresa(empresa, id, True)
    s.versao(r, entrada['versao'])
    s.operador_transacional(op, empresa, 'pode_autorizar')
    rev, c, existente = conferir_preparo(r)
    if entrada['revisao_sha256'] != rev.resumo or entrada['confirmar_preparacao'] is not True:
        raise negar('CONFIRMACAO_NECESSARIA', 'Confira a revisão atual antes de preparar o envio.')
    if existente:
        return operacional.detalhe(r), 200
    operacional.exigir_ausencia_resultado_pendente(empresa, r.dados.get('gerador_unidade'))
    id_d = uuid4()
    ref = 'ZWHM' + b32encode(id_d.bytes).decode().rstrip('=')
    wire = json_wire(construir_payload(rev.snapshot['dados'], rev.snapshot['responsavel']['nome'],
                         ref, empresa.cnpj, catalogo=rev.snapshot['catalogo_validacao']))
    d = DespachoSIGOR(id=id_d, rascunho=r, revisao=rev, operador=op, referencia=ref,
                     payload_wire=wire, resumo=sha256(wire.encode()).hexdigest(), simulado=False)
    despacho.conferir(d, empresa)
    d.save()
    despacho.evento(d, MARCADOR, simulado=False, revisao_sha256=rev.resumo, conexao_id=str(c.pk))
    r.estado = 'PREPARADA'
    r.save(update_fields=['estado', 'atualizado_em'])
    return operacional.detalhe(r), 201


class TransporteInterfaceHML:
    rede_real = True

    @sensitive_variables()
    def enviar(self, wire, segredo, autorizar):
        # Endereço/método fechados. Nenhuma rota ou credencial vem do corpo do comando.
        port = TransporteHTTPSHomologacao(autorizacao_explicita=True)
        resposta = port.enviar(RequisicaoPrivada(Operacao.AUTENTICAR, credenciais=segredo))
        token = token_privado(envelope(resposta, autenticacao=True))
        url, metodo, headers, body = RequisicaoEmissaoSIGOR(wire, token)._para_http()
        if url != BASE_HOMOLOGACAO + '/salvarManifestoLote' or metodo != 'POST':
            raise ErroSeguro('OPERACAO_BLOQUEADA')
        ctx = ssl.create_default_context()
        ctx.minimum_version = ssl.TLSVersion.TLSv1_2
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), SemRedirecionamento(),
            urllib.request.HTTPSHandler(context=ctx, debuglevel=0))
        autorizar()  # Claim/consentimento duráveis e revalidados antes do único POST.
        with opener.open(urllib.request.Request(url, data=body, headers=headers, method=metodo), timeout=15) as r:
            if r.geturl() != url or r.status != 200:
                raise ErroSeguro('HTTP_INESPERADO', status_http=r.status)
            inicio = time.monotonic()
            partes = []
            total = 0
            while True:
                chunk = r.read(min(65536, LIMITE_RESPOSTA + 1 - total))
                if not chunk:
                    break
                partes.append(chunk)
                total += len(chunk)
                if total > LIMITE_RESPOSTA or time.monotonic() - inicio > 30:
                    raise ErroSeguro('LIMITE_DE_RESPOSTA')
            return RespostaPrivada(r.status, r.headers.get('Content-Type', ''), b''.join(partes))


def transporte():
    factory = getattr(settings, 'MTR_SIGOR_ENVIO_INTERFACE_TRANSPORTE', None)
    if factory:
        p = factory()
        if not isinstance(p, TransporteInterfaceHML) or p.rede_real is not False:
            raise negar('TRANSPORTE_INVALIDO', 'Transporte de teste inválido; nenhuma chamada será realizada.')
        return p
    return TransporteInterfaceHML()


@sensitive_variables()
def enviar(empresa, id, entrada, op, chave):
    despacho.fora_atomic()
    chave = despacho.uuid_valido(chave)
    operacao = f'sigor-interface:{id}:{op.pk}'
    resumo = s.hash_dados(entrada)
    with transaction.atomic(durable=True):
        despacho.empresa_lock(empresa)
        s.operador_transacional(op, empresa, 'pode_autorizar')
        r = s.rascunho_da_empresa(empresa, id, True)
        anterior = ReciboMTR.objects.filter(empresa=empresa, chave=chave).first()
        if anterior:
            if anterior.operacao != operacao or anterior.resumo != resumo:
                raise negar('CHAVE_REUTILIZADA', 'A chave já foi utilizada por outra operação.')
            return anterior.resposta, anterior.status_http
        s.versao(r, entrada['versao'])
        rev, c, d = conferir_preparo(r)
        if (not d or entrada['despacho_id'] != str(d.pk) or entrada['payload_sha256'] != d.resumo
                or entrada['revisao_sha256'] != rev.resumo or entrada['conexao_id'] != str(c.pk)
                or entrada['conexao_verificada_em'] != c.verificada_em.isoformat()
                or entrada['confirmar_envio'] is not True):
            raise negar('CONFIRMACAO_DIVERGENTE', 'Atualize e confira o manifesto e a conexão antes de confirmar o envio.')
        operacional.exigir_ausencia_resultado_pendente(empresa, r.dados.get('gerador_unidade'), excluir=d.pk)
        worker = uuid4()
        digest_conexao = sha256(c.segredo_cifrado.encode()).hexdigest()
        d.trabalhador = worker
        d.tentativas = 1
        d.estado = 'EM_DESPACHO'
        d.iniciada_em = timezone.now()
        d.limite_trabalhador = d.iniciada_em + timedelta(seconds=60)
        d.save()
        despacho.evento(d, 'TENTATIVA_PERSISTIDA', simulado=False, origem='INTERFACE_HML',
                        confirmacao_explicita=True, conexao_id=str(c.pk))
        ack = {'id': str(d.pk), 'aceito': True, 'emissao_real_habilitada': False}
        ReciboMTR.objects.create(empresa=empresa, chave=chave, operacao=operacao,
                                resumo=resumo, resposta=ack, status_http=202)

    def autorizar():
        with transaction.atomic(durable=True):
            despacho.empresa_lock(empresa)
            s.operador_transacional(op, empresa, 'pode_autorizar')
            atual_r = s.rascunho_da_empresa(empresa, id, True)
            atual_c = conexao_da_geradora(atual_r, True)
            atual = despacho.obter(empresa, d.pk, True)
            if (not opcao('MTR_SIGOR_ENVIO_INTERFACE_HML_HABILITADO') or not configurada()
                    or atual.estado != 'EM_DESPACHO' or atual.trabalhador != worker
                    or atual.limite_trabalhador <= timezone.now()
                    or atual_c.pk != c.pk or sha256(atual_c.segredo_cifrado.encode()).hexdigest() != digest_conexao
                    or atual.eventos.filter(acao='INTERFACE_HML_POST_INICIADO').exists()):
                raise negar('ENVIO_NAO_AUTORIZADO', 'A autorização ou conexão mudou; envio bloqueado.')
            despacho.conferir(atual, empresa)
            despacho.evento(atual, 'INTERFACE_HML_POST_INICIADO', simulado=False)

    diagnostico = None
    try:
        resposta = transporte().enviar(d.payload_wire, credencial(c), autorizar)
        resultado = interpretar_emissao(resposta, json.loads(d.payload_wire, parse_float=Decimal),
                                       rev.snapshot['vinculos']['GERADOR'])
    except ErroSeguro as erro:
        diagnostico = erro.resumo_publico()
        resultado = incerto('ENVIO_INTERFACE_HML_INCONCLUSIVO')
    except urllib.error.HTTPError as erro:
        diagnostico = ErroSeguro('HTTP_INESPERADO', status_http=erro.code).resumo_publico()
        erro.close()
        resultado = incerto('ENVIO_INTERFACE_HML_INCONCLUSIVO')
    except Exception:
        # Pode haver gravação externa seguida de perda da resposta. Nunca reenviar.
        diagnostico = {'categoria': 'FALHA_DE_TRANSPORTE'}
        resultado = incerto('ENVIO_INTERFACE_HML_INCONCLUSIVO')
    if diagnostico:
        logger.warning('SIGOR envio HML: categoria=%s status_http=%s',
                       diagnostico['categoria'], diagnostico.get('status_http'))
        with transaction.atomic():
            despacho.evento(d, 'INTERFACE_HML_DIAGNOSTICO', **diagnostico)
    despacho._finalizar(empresa, d.pk, worker, resultado)
    return ack, 202


@sensitive_variables()
def consultar(empresa, id, op):
    despacho.fora_atomic()
    r = s.rascunho_da_empresa(empresa, id)
    d = DespachoSIGOR.objects.filter(rascunho=r, eventos__acao=MARCADOR).first()
    if not d:
        raise negar('ENVIO_INEXISTENTE', 'Não existe envio por esta interface para consultar.')
    despacho.recuperar_interrompido(empresa, d.pk)
    d.refresh_from_db()
    if d.estado in {'CONFIRMADA', 'REJEITADA', 'EM_DESPACHO'}:
        return operacional.detalhe(r)
    if d.estado != 'INDETERMINADA' or not opcao('MTR_SIGOR_ENVIO_INTERFACE_HML_HABILITADO') or not configurada():
        raise negar('CONSULTA_INDISPONIVEL', 'A consulta exige uma tentativa inconclusiva e conexão habilitada.')
    with transaction.atomic():
        despacho.empresa_lock(empresa)
        s.operador_transacional(op, empresa, 'pode_autorizar')
        c = conexao_da_geradora(r)
        despacho.conferir(d, empresa)
    cliente = ClienteSIGORLeitura(credencial(c), TransporteHTTPSHomologacao(autorizacao_explicita=True))
    try:
        cliente.autenticar()
        resposta = cliente.consultar_referencia(ConsultaReferencia(c.unidade, d.referencia))
        resultado = interpretar_consulta(resposta, json.loads(d.payload_wire, parse_float=Decimal),
                                        d.revisao.snapshot['vinculos']['GERADOR'], lista_unitaria=True)
    except Exception:
        resultado = incerto('CONSULTA_INTERFACE_HML_INCONCLUSIVA')
    finally:
        cliente.fechar()
    with transaction.atomic(durable=True):
        despacho.empresa_lock(empresa)
        atual = despacho.obter(empresa, d.pk, True)
        if atual.estado == 'INDETERMINADA':
            if resultado.estado == 'CONFIRMADA':
                from dataclasses import asdict
                atual.estado = 'CONFIRMADA'
                atual.resultado = {**asdict(resultado), 'simulado': False}
                atual.save(update_fields=['estado', 'resultado', 'atualizada_em'])
            despacho.evento(atual, 'RECONCILIACAO_CONSULTIVA', codigo=resultado.codigo,
                            estado=atual.estado, novo_envio_permitido=False, simulado=False)
    return operacional.detalhe(r)


class PrepararInterface(ContratoMTR):
    versao = serializers.IntegerField(min_value=1)
    revisao_sha256 = serializers.RegexField(r'^[0-9a-f]{64}$')
    confirmar_preparacao = serializers.BooleanField()


class EnviarInterface(ContratoMTR):
    versao = serializers.IntegerField(min_value=1)
    despacho_id = serializers.CharField(max_length=36)
    payload_sha256 = serializers.RegexField(r'^[0-9a-f]{64}$')
    revisao_sha256 = serializers.RegexField(r'^[0-9a-f]{64}$')
    conexao_id = serializers.CharField(max_length=36)
    conexao_verificada_em = serializers.CharField(max_length=40)
    confirmar_envio = serializers.BooleanField()


class EstadoEnvioInterface(VisaoMTR):
    def get(self, request, id):
        return Response(estado(self.empresa, id), headers={'Cache-Control': 'no-store'})


class PreparacaoEnvioInterface(VisaoMTR):
    def post(self, request, id):
        op = self.operador('pode_autorizar')
        dados = self.entrada(PrepararInterface)
        return self.comando(f'interface-hml-preparar:{id}', dados, lambda: preparar(self.empresa, id, dados, op), op)


class EnvioInterface(VisaoMTR):
    throttle_classes = [LimiteSessaoOperador]

    def post(self, request, id):
        if not request.is_secure() and not settings.DEBUG:
            raise s.ErroMTR('HTTPS_NECESSARIO', 'Utilize HTTPS para enviar ao SIGOR.', 400)
        op = self.operador('pode_autorizar')
        dados = self.entrada(EnviarInterface)
        body, status = enviar(self.empresa, id, dados, op, request.headers.get('Idempotency-Key'))
        return Response(body, status=status, headers={'Cache-Control': 'no-store'})


class ConsultaEnvioInterface(VisaoMTR):
    throttle_classes = [LimiteSessaoOperador]

    def post(self, request, id):
        from mtr.serializers import ComandoVazioMTR
        op = self.operador('pode_autorizar')
        self.entrada(ComandoVazioMTR)
        return Response(consultar(self.empresa, id, op), headers={'Cache-Control': 'no-store'})
