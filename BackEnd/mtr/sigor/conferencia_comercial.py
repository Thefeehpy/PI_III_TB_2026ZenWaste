"""Conferência API20 pós-emissão comercial. Não altera o despacho nem o PDF."""
from hashlib import sha256

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from mtr.servicos_mvp import ErroMTR, hash_dados, operador_transacional
from mtr.sigor import despacho
from mtr.sigor.ambiental import obter_vinculo
from mtr.sigor.configuracao import cliente_leitura, conta_da_empresa
from mtr.sigor.emissao_controlada import validar_wire
from mtr.sigor.habilitacao_api10 import _serializar_transporte
from mtr.sigor.leitura import ConsultaReferencia
from mtr.sigor.preparacao import exigir_ambiente_mtr05
from mtr.sigor.privacidade import ErroSeguro
from mtr.sigor.protocolo import interpretar_consulta, manifesto_consulta, numero

OPERACAO = 'conferir-manifesto-comercial'
EVENTO = 'API20_CONFERENCIA_COMERCIAL'
CONFERIDA = 'API20_CORRESPONDENCIA_ENCONTRADA'


def escopo(d):
    nacional = d.resultado.get('numero_nacional')
    try:
        valido = isinstance(nacional, str) and numero(nacional) == nacional
    except ValueError:
        valido = False
    if (not d.rascunho.frete_id or d.rascunho.excluido_em or d.rascunho.ambiente != 'HOMOLOGACAO'
            or d.simulado or d.estado != 'CONFIRMADA' or d.tentativas != 1
            or d.resultado.get('codigo') not in {'API10_CONFIRMADA', CONFERIDA}
            or not valido):
        return None
    return {'empresa_id': d.rascunho.empresa_id, 'operador_id': d.operador_id,
            'referencia': d.referencia, 'numero_nacional': nacional,
            'snapshot_sha256': d.revisao.resumo, 'payload_sha256': d.resumo}


def estado(d, alvo):
    registrado = (d.eventos.filter(acao=EVENTO, detalhes__escopo=alvo)
                   .order_by('-criado_em', '-id').first())
    return registrado.detalhes['estado'] if registrado else 'PENDENTE'


def _autorizar(empresa, id, op):
    indisponivel = ErroMTR('LEITURA_NAO_AUTORIZADA',
                         'A conferência comercial exige autorização específica no ambiente isolado.', 403)
    alvo = despacho.obter(empresa, id, True)
    vinculo_escopo = escopo(alvo)
    if vinculo_escopo is None:
        raise ErroMTR('CONSULTA_NAO_APLICAVEL', 'A conferência exige um MTR comercial HML confirmado.', 409)
    snapshot = alvo.revisao.snapshot
    gerador = snapshot['vinculos']['GERADOR']
    if (alvo.operador_id != op.pk or not op.usuario_id or not op.verificado_homologacao
            or snapshot.get('responsavel') != op.identidade()):
        raise indisponivel
    if (hash_dados(snapshot) != alvo.revisao.resumo
            or sha256(alvo.payload_wire.encode()).hexdigest() != alvo.resumo):
        raise ErroMTR('INTEGRIDADE_INVALIDA', 'A emissão registrada possui divergência de integridade.', 409)
    if not settings.DEBUG or OPERACAO not in getattr(settings, 'MTR_SIGOR_OPERACOES_LEITURA', ()):
        raise indisponivel
    exigir_ambiente_mtr05()
    vinculo = obter_vinculo(empresa, gerador['id'], 'GERADOR')
    if vinculo.simulado or vinculo.unidade != gerador['unidade'] or vinculo.cpf_cnpj != gerador['cpf_cnpj']:
        raise indisponivel
    try:
        conta = conta_da_empresa(empresa, vinculo, op)
    except ErroSeguro:
        raise indisponivel from None
    autorizacoes = getattr(settings, 'MTR_SIGOR_CONFERENCIAS_COMERCIAIS', {})
    grant = autorizacoes.get(str(alvo.pk)) if isinstance(autorizacoes, dict) else None
    if not isinstance(grant, dict):
        raise indisponivel
    try:
        limite = parse_datetime(grant.get('valido_ate', ''))
    except (TypeError, ValueError):
        raise indisponivel from None
    esperado = {**vinculo_escopo, 'usuario_id': op.usuario_id, 'unidade': conta.unidade,
                'gerador_cnpj': conta.gerador_cnpj, 'credencial_ref': conta.credencial_ref,
                'valido_ate': grant.get('valido_ate')}
    if (grant != esperado or any(type(grant[k]) is not type(v) for k, v in esperado.items())
            or limite is None or not timezone.is_aware(limite) or timezone.now() >= limite):
        raise indisponivel
    return alvo, vinculo, vinculo_escopo, limite


def _conferir_resposta(resposta, alvo):
    payload = validar_wire(alvo.payload_wire)
    resultado = interpretar_consulta(resposta, payload, alvo.revisao.snapshot['vinculos']['GERADOR'],
                                     lista_unitaria=True, equivalencia_massa=True)
    if resultado.estado != 'CONFIRMADA':
        return resultado.codigo
    if (resultado.numero_nacional != alvo.resultado['numero_nacional']
            or (alvo.resultado.get('numero_estadual') and resultado.numero_estadual != alvo.resultado['numero_estadual'])):
        return 'CONSULTA_NUMERO_DIVERGENTE'
    manifesto = manifesto_consulta(resposta, lista_unitaria=True)
    referencias = [manifesto[k] for k in ('seuCodigo', 'manSeuCodigo') if manifesto.get(k) is not None]
    if not referencias or any(ref != alvo.referencia for ref in referencias) or payload[0]['seuCodigo'] != alvo.referencia:
        return 'CONSULTA_REFERENCIA_DIVERGENTE'
    return CONFERIDA


def executar(empresa, id, op):
    despacho.fora_atomic()
    despacho.obter(empresa, id)
    with _serializar_transporte(id):
        with transaction.atomic(durable=True):
            despacho.empresa_lock(empresa)
            op = operador_transacional(op, empresa, 'pode_autorizar')
            alvo, vinculo, vinculo_escopo, limite = _autorizar(empresa, id, op)
            if estado(alvo, vinculo_escopo) == 'CONFERIDA':
                return {'estado': 'CONFERIDA', 'codigo': CONFERIDA, 'reutilizado': True}
        try:
            cliente, _ = cliente_leitura(empresa, vinculo, OPERACAO, op)
        except ErroSeguro:
            raise ErroMTR('LEITURA_NAO_AUTORIZADA', 'A conta ou transporte de leitura HML não está liberado.', 403) from None
        try:
            if timezone.now() >= limite:
                raise ErroMTR('LEITURA_NAO_AUTORIZADA', 'A autorização de leitura expirou.', 403)
            cliente.autenticar()
            if timezone.now() >= limite:
                raise ErroMTR('LEITURA_NAO_AUTORIZADA', 'A autorização de leitura expirou.', 403)
            resposta = cliente.consultar_referencia(ConsultaReferencia(vinculo.unidade, alvo.referencia))
            codigo = _conferir_resposta(resposta, alvo)
        except ErroSeguro:
            codigo = 'CONSULTA_INCONCLUSIVA'
        finally:
            cliente.fechar()
        resultado = 'CONFERIDA' if codigo == CONFERIDA else 'INCONCLUSIVA'
        with transaction.atomic(durable=True):
            despacho.empresa_lock(empresa)
            atual = despacho.obter(empresa, id, True)
            if escopo(atual) != vinculo_escopo:
                raise ErroMTR('INTEGRIDADE_INVALIDA', 'A identidade da emissão mudou durante a conferência.', 409)
            despacho.evento(atual, EVENTO, escopo=vinculo_escopo, usuario_id=op.usuario_id,
                            estado=resultado, codigo=codigo)
        return {'estado': resultado, 'codigo': codigo, 'reutilizado': False}
