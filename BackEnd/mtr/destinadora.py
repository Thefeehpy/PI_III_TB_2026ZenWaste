"""Consulta, revisão e tentativa única do recebimento ambiental; sem efeitos comerciais."""
from decimal import Decimal
import json
import os
from uuid import UUID
from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from mtr import servicos_mvp as s
from mtr.models import (VinculoAmbientalSIGOR, ConexaoSIGOR, RecebimentoDestinadora,
    EventoRecebimentoMTR, DespachoSIGOR, ReciboMTR)
from mtr.sigor.ambiental import obter_vinculo
from mtr.sigor.conexao import opcao
from mtr.sigor.envio_interface import credencial
from mtr.sigor.despacho import fora_atomic, empresa_lock
from mtr.sigor.destinadora import TransporteDestinadora
from mtr.sigor.privacidade import ErroSeguro
from mtr.destinadora_contrato import projetar, payload_recebimento


def vinculos_permitidos(empresa, papel=None):
    # Um vínculo de terceiro declarado pela geradora não autoriza a conta desse terceiro.
    q = VinculoAmbientalSIGOR.objects.filter(empresa=empresa, cpf_cnpj=empresa.cnpj,
        simulado=False, revogacao__isnull=True, operador__ativo=True,
        operador__empresa=empresa).filter(Q(valido_ate__isnull=True) | Q(valido_ate__gt=timezone.now()))
    # A preparação da geradora já admite aprovação de piloto por rascunho,
    # sem poder global. Exibir o vínculo não concede revisão nem emissão.
    q = q.filter(Q(papel='GERADOR') | Q(operador__pode_revisar=True))
    if papel:
        q = q.filter(papel=papel)
    return q


def perfis(empresa):
    q = vinculos_permitidos(empresa).filter(papel__in=['GERADOR', 'DESTINADOR'])
    # Para recebimento, a representação precisa ter sido verificada no servidor.
    q = q.filter(Q(papel='GERADOR') | Q(operador__verificado_homologacao=True))
    return {'ambiente': 'HOMOLOGACAO', 'unidades': [{'vinculo_id': str(v.pk), 'unidade': v.unidade,
        'papel': v.papel} for v in q.order_by('papel', 'unidade', '-criado_em')],
        # A sessão empresarial já pode preparar um manifesto. Os vínculos são
        # conferidos na revisão; exigi-los aqui impediria o primeiro MTR.
        'preparacao_geradora_disponivel': True,
        'origem': 'VINCULO_AMBIENTAL_COM_EVIDENCIA', 'autoriza_envio': False}


def autorizar_unidade(empresa, id, bloquear=False):
    v = obter_vinculo(empresa, id, 'DESTINADOR', bloquear=bloquear)
    if not vinculos_permitidos(empresa, 'DESTINADOR').filter(pk=v.pk, operador__verificado_homologacao=True).exists():
        raise s.ErroMTR('DESTINADORA_NAO_AUTORIZADA', 'A empresa e a unidade precisam de vínculo destinador com representação verificada.', 403)
    return v


def conexao(empresa, v, bloquear=False):
    q = ConexaoSIGOR.objects.select_for_update() if bloquear else ConexaoSIGOR.objects
    c = q.filter(empresa=empresa, unidade=v.unidade, operador__isnull=True, revogada_em__isnull=True).first()
    if not c:
        raise s.ErroMTR('CONEXAO_DESTINADORA_NECESSARIA', 'Conecte a conta SIGOR da destinadora na unidade selecionada.', 422)
    return c


def porta():
    factory = getattr(settings, 'MTR_SIGOR_DESTINADORA_TRANSPORTE', None)
    if factory:
        p = factory()
        if not isinstance(p, TransporteDestinadora) or p.rede_real is not False:
            raise s.ErroMTR('TRANSPORTE_INVALIDO', 'Transporte de testes inválido.', 503)
        return p
    if not opcao('MTR_SIGOR_DESTINADORA_CONSULTA_HML_HABILITADA'):
        raise s.ErroMTR('CONSULTA_NAO_HABILITADA', 'Consulta SIGOR da destinadora ainda não habilitada neste ambiente.', 503)
    return TransporteDestinadora()


def ler_externo(empresa, v, numero):
    c = conexao(empresa, v)
    try:
        return projetar(porta().consultar(numero, credencial(c)), numero, v)
    except ErroSeguro:
        raise s.ErroMTR('CONSULTA_SIGOR_INDISPONIVEL', 'Não foi possível consultar o SIGOR. Nenhum recebimento foi enviado.', 502) from None


def consultar(empresa, entrada):
    # Sem transação durante a rede; revalida o vínculo e a cifra antes da persistência.
    fora_atomic()
    v = autorizar_unidade(empresa, entrada['vinculo_id'])
    original = ler_externo(empresa, v, entrada['numero'])
    with transaction.atomic():
        empresa_lock(empresa)
        autorizar_unidade(empresa, v.pk, True)
        r, criado = RecebimentoDestinadora.objects.get_or_create(empresa=empresa, unidade=v.unidade,
            numero=entrada['numero'], defaults={'vinculo': v, 'original': original, 'original_sha256': s.hash_dados(original)})
        if criado:
            evento(r, 'CONSULTADO', original_sha256=r.original_sha256)
        return detalhe(r), 201 if criado else 200


def obter(empresa, id, bloquear=False):
    q = RecebimentoDestinadora.objects.select_for_update() if bloquear else RecebimentoDestinadora.objects
    r = q.filter(pk=id, empresa=empresa).first()
    if not r:
        raise s.ErroMTR('NAO_ENCONTRADO', 'Recebimento não encontrado neste contexto.', 404)
    autorizar_unidade(empresa, r.vinculo_id, bloquear)
    if r.original_sha256 != s.hash_dados(r.original):
        raise s.ErroMTR('INTEGRIDADE_INVALIDA', 'A origem do manifesto não passou pela verificação de integridade.', 409)
    return r


def evento(r, acao, op=None, **dados):
    EventoRecebimentoMTR.objects.create(recebimento=r, operador=op, acao=acao,
        detalhes=s.primitivo({'versao': r.versao, 'estado': r.estado,
            'responsavel': op.identidade() if op else None, **dados}))


def escopo(r):
    return {'id': str(r.pk), 'empresa': r.empresa_id, 'unidade': r.unidade, 'numero': r.numero,
        'original_sha256': r.original_sha256, 'versao': r.versao, 'dados': r.dados,
        'operador': r.operador.identidade() if r.operador_id else None}


def autorizacao_projeto(r):
    # Só configuração privada do servidor; nenhum endpoint concede esta autorização.
    try:
        valores = getattr(settings, 'MTR_SIGOR_RECEBIMENTOS_AUTORIZADOS', None)
        if valores is None:
            valores = json.loads(os.environ.get('MTR_SIGOR_RECEBIMENTOS_AUTORIZADOS', '{}'))
        return (opcao('MTR_SIGOR_DESTINADORA_RECEBIMENTO_HML_HABILITADO')
            and isinstance(valores, dict) and valores.get(str(r.pk)) == r.revisao_sha256
            and bool(r.revisao_sha256))
    except Exception:
        return False


def detalhe(r):
    return {'id': str(r.pk), 'numero': r.numero, 'unidade': r.unidade, 'ambiente': 'HOMOLOGACAO',
        'versao': r.versao, 'estado': r.estado, 'original': r.original, 'dados': r.dados,
        'original_sha256': r.original_sha256, 'revisao_sha256': r.revisao_sha256,
        'revisao': r.revisao, 'tentativas': r.tentativas, 'resultado': r.resultado,
        'autorizado_projeto': autorizacao_projeto(r),
        'editavel': r.tentativas == 0 and r.estado != 'CONFIRMADO'
            and r.original['situacao'].strip().casefold() == 'ativo'
            and all(x['marQuantidadeRecebida'] is None for x in r.original['residuos']),
        'historico': [{'id': str(e.pk), 'acao': e.acao, 'criado_em': e.criado_em.isoformat(),
            'detalhes': e.detalhes} for e in r.eventos.order_by('criado_em', 'id')]}


def listar(empresa, vinculo_id, busca=''):
    v = autorizar_unidade(empresa, vinculo_id)
    q = RecebimentoDestinadora.objects.filter(empresa=empresa, unidade=v.unidade)
    if busca:
        q = q.filter(numero__icontains=busca)
    conhecidos = []
    # Sem inventar listagem no SIGOR: somente emissões confirmadas conhecidas pelo ZenWaste.
    ds = DespachoSIGOR.objects.filter(simulado=False, estado='CONFIRMADA',
        revisao__snapshot__vinculos__DESTINADOR__cpf_cnpj=empresa.cnpj,
        revisao__snapshot__vinculos__DESTINADOR__unidade=v.unidade).select_related('rascunho')
    for d in ds.order_by('-criada_em')[:100]:
        n = d.resultado.get('numero_nacional')
        if n and (not busca or busca in str(n)) and not q.filter(numero=str(n)).exists():
            conhecidos.append({'numero': str(n), 'geradora': d.rascunho.empresa.razao_social,
                'unidade': v.unidade, 'situacao': 'Emitido · consultar para conferir'})
    return {'resultados': [detalhe(r) for r in q.order_by('-atualizado_em')[:100]], 'conhecidos': conhecidos}


def exigir_editavel(r, versao):
    s.versao(r, versao)
    if r.tentativas or r.estado == 'CONFIRMADO':
        raise s.ErroMTR('RECEBIMENTO_CONGELADO', 'Há uma tentativa registrada. Consulte o histórico e faça conciliação sem reenviar.', 409)
    if r.original['situacao'].strip().casefold() != 'ativo' or any(x['marQuantidadeRecebida'] is not None for x in r.original['residuos']):
        raise s.ErroMTR('SITUACAO_INCOMPATIVEL', 'O SIGOR não apresenta este manifesto como ativo e sem recebimento.', 422)


def salvar(empresa, id, entrada, op):
    r = obter(empresa, id, True)
    s.operador_transacional(op, empresa, 'pode_revisar')
    exigir_editavel(r, entrada['versao'])
    r.dados = entrada['dados']
    r.versao += 1
    r.revisao, r.revisao_sha256, r.operador = {}, '', None
    r.estado = 'EM_CONFERENCIA'
    r.save()
    evento(r, 'CONFERENCIA_SALVA', op, dados=r.dados)
    return detalhe(r), 200


def conferir_atual(r):
    atual = ler_externo(r.empresa, r.vinculo, r.numero)
    if atual != r.original:
        raise s.ErroMTR('MANIFESTO_ALTERADO', 'O manifesto mudou no SIGOR. Confira a situação antes de qualquer recebimento.', 409)


def revisar(empresa, id, entrada, op, chave):
    fora_atomic()
    r = obter(empresa, id)
    exigir_editavel(r, entrada['versao'])
    if not r.dados or entrada['confirmar'] is not True:
        raise s.ErroMTR('CONFERENCIA_NECESSARIA', 'Salve os dados e confirme a conferência antes de revisar.', 422)
    conferir_atual(r)
    p = porta()
    from mtr.sigor.catalogos import normalizar_catalogo
    try:
        tratamentos = p.tratamentos(credencial(conexao(empresa, r.vinculo)))
        codigos = {x['codigo'] for x in normalizar_catalogo('tratamentos', tratamentos)}
    except ErroSeguro:
        raise s.ErroMTR('CATALOGO_INDISPONIVEL', 'Confira o catálogo de tratamentos antes de revisar.', 502) from None
    def gravar():
        r = obter(empresa, id, True)
        exigir_editavel(r, entrada['versao'])
        atual_op = s.operador_transacional(op, empresa, 'pode_revisar')
        if not atual_op.verificado_homologacao or atual_op.pk != r.vinculo.operador_id:
            raise s.ErroMTR('RESPONSAVEL_NAO_VERIFICADO', 'Use o responsável com representação SIGOR verificada para a destinadora.', 403)
        payload = payload_recebimento(r, r.dados, atual_op, codigos)
        r.operador = atual_op
        r.revisao = s.primitivo({'escopo': escopo(r), 'payload': payload, 'tratamentos': sorted(codigos)})
        r.revisao_sha256 = s.hash_dados(r.revisao)
        r.estado = 'VALIDADO'
        r.save()
        evento(r, 'REVISAO_REGISTRADA', op, revisao_sha256=r.revisao_sha256, revisao=r.revisao)
        return detalhe(r), 200

    return s.executar_comando(empresa, f'dest-revisar:{id}:{op.pk}', chave, entrada, gravar,
        conferir=lambda: obter(empresa, id, True))

def conferir_revisao(r, entrada, op):
    s.versao(r, entrada['versao'])
    s.operador_transacional(op, r.empresa, 'pode_autorizar')
    if (not op.verificado_homologacao or op.pk != r.vinculo.operador_id
        or entrada['confirmar'] is not True or not r.revisao_sha256
        or entrada['revisao_sha256'] != r.revisao_sha256 or s.hash_dados(r.revisao) != r.revisao_sha256
        or r.revisao.get('escopo') != escopo(r) or r.operador_id != op.pk):
        raise s.ErroMTR('REVISAO_DIVERGENTE', 'A revisão ou o responsável mudou. Confira novamente os dados.', 409)


def preparar(empresa, id, entrada, op):
    r = obter(empresa, id, True)
    exigir_editavel(r, entrada['versao'])
    conferir_revisao(r, entrada, op)
    if r.estado not in {'VALIDADO', 'AGUARDANDO_AUTORIZACAO'}:
        raise s.ErroMTR('REVISAO_NECESSARIA', 'Registre a revisão antes de preparar a intenção.', 422)
    if r.estado == 'VALIDADO':
        r.estado = 'AGUARDANDO_AUTORIZACAO'
        r.save(update_fields=['estado', 'atualizado_em'])
        evento(r, 'INTENCAO_REGISTRADA', op, revisao_sha256=r.revisao_sha256)
    return detalhe(r), 200


def enviar(empresa, id, entrada, op, chave):
    fora_atomic()
    try:
        chave = UUID(str(chave))
    except Exception:
        raise s.ErroMTR('CHAVE_OBRIGATORIA', 'Informe uma chave de idempotência UUID.', 400) from None
    r = obter(empresa, id)
    resumo = s.hash_dados(entrada)
    operacao = f'destinadora-enviar:{id}:{op.pk}'
    with transaction.atomic(durable=True):
        empresa_lock(empresa)
        r = obter(empresa, id, True)
        conferir_revisao(r, entrada, op)
        anterior = ReciboMTR.objects.filter(empresa=empresa, chave=chave).first()
        if anterior:
            if anterior.operacao != operacao or anterior.resumo != resumo:
                raise s.ErroMTR('CHAVE_REUTILIZADA', 'A chave pertence a outro comando.', 409)
            return detalhe(r), 200
        if r.tentativas or r.estado != 'AGUARDANDO_AUTORIZACAO':
            raise s.ErroMTR('TENTATIVA_EXISTENTE', 'Consulte a intenção existente. Novo envio bloqueado.', 409)
        if not autorizacao_projeto(r):
            raise s.ErroMTR('AUTORIZACAO_PROJETO_NECESSARIA', 'O responsável pelo projeto precisa autorizar este manifesto e esta revisão no servidor.', 403)
    conferir_atual(r)
    p = porta()
    with transaction.atomic(durable=True):
        empresa_lock(empresa)
        r = obter(empresa, id, True)
        conferir_revisao(r, entrada, op)
        if r.tentativas or not autorizacao_projeto(r) or r.estado != 'AGUARDANDO_AUTORIZACAO':
            raise s.ErroMTR('TENTATIVA_EXISTENTE', 'Envio indisponível. Atualize o recebimento.', 409)
        c = conexao(empresa, r.vinculo, True)
        segredo = credencial(c)
        identidade_conexao = (c.pk, c.verificada_em, c.segredo_cifrado)
        r.estado, r.tentativas = 'ENVIANDO', 1
        r.save(update_fields=['estado', 'tentativas', 'atualizado_em'])
        evento(r, 'TENTATIVA_REGISTRADA', op, revisao_sha256=r.revisao_sha256)
        ReciboMTR.objects.create(empresa=empresa, chave=chave, operacao=operacao, resumo=resumo,
            resposta={'id': str(r.pk), 'aceito': True}, status_http=202)
    def autorizar_post():
        with transaction.atomic(durable=True):
            empresa_lock(empresa)
            atual = obter(empresa, id, True)
            conferir_revisao(atual, entrada, op)
            c2 = conexao(empresa, atual.vinculo, True)
            if (not autorizacao_projeto(atual) or atual.estado != 'ENVIANDO'
                or (c2.pk, c2.verificada_em, c2.segredo_cifrado) != identidade_conexao):
                raise s.ErroMTR('AUTORIZACAO_ALTERADA', 'Conexão ou autorização alterada antes do envio.', 409)
    confirmado = False
    try:
        confirmado = p.receber(r.numero, r.revisao['payload'], segredo, autorizar_post) is True
    except Exception:
        pass  # Não expor resposta, segredos ou exceção governamental. Nunca repetir API14.
    with transaction.atomic(durable=True):
        empresa_lock(empresa)
        r = obter(empresa, id, True)
        if r.estado in {'CONFIRMADO', 'SIMULADO'}:
            return detalhe(r), 200
        r.estado = ('SIMULADO' if p.rede_real is False else 'CONFIRMADO') if confirmado else 'INDETERMINADO'
        r.resultado = {'confirmado_sigor': confirmado and p.rede_real is True, 'origem': 'MOCK' if p.rede_real is False else 'SIGOR_HML',
            'resposta_sha256': getattr(p, 'resposta_sha256', None),
            'verificado_em': timezone.now().isoformat(), 'codigo': 'API14_CORRELACIONADA' if confirmado else 'CONSULTAR_ANTES_DE_REENVIAR'}
        r.save(update_fields=['estado', 'resultado', 'atualizado_em'])
        evento(r, 'RESULTADO_REGISTRADO', op, **r.resultado)
    return detalhe(r), 202


def conciliar(empresa, id, op):
    fora_atomic()
    with transaction.atomic(durable=True):
        empresa_lock(empresa)
        r = obter(empresa, id, True)
        s.operador_transacional(op, empresa, 'pode_autorizar')
        if r.estado not in {'INDETERMINADO', 'ENVIANDO', 'EM_CONCILIACAO'} or not r.tentativas:
            raise s.ErroMTR('CONCILIACAO_INDISPONIVEL', 'Não há recebimento incerto para conciliar.', 409)
        r.estado = 'EM_CONCILIACAO'
        r.save(update_fields=['estado', 'atualizado_em'])
        evento(r, 'CONCILIACAO_INICIADA', op)
    confirmado = False
    p = porta()
    try:
        from zoneinfo import ZoneInfo
        from django.utils.dateparse import parse_datetime
        data_esperada = parse_datetime(r.dados['data']).astimezone(ZoneInfo('America/Sao_Paulo')).strftime('%d/%m/%Y')
        atual = ler_externo(empresa, r.vinculo, r.numero)
        rows = r.revisao['payload'][0]['listaManifestoResiduo']
        # A API13 não comprova quem enviou; exige correspondência dos dados e responsável.
        confirmado = (atual['situacao_codigo'] == 3 and atual['situacao'].casefold() == 'recebido'
            and atual['responsavel_recebimento'] == r.revisao['payload'][0]['nomeResponsavelRecebimento']
            and atual['data_recebimento'] == data_esperada
            and atual['motorista'] == r.dados['motorista'] and atual['placa'] == r.dados['placa']
            and all(atual[k] == r.original[k] for k in ['geradora', 'transportadora', 'destinadora'])
            and len(atual['residuos']) == len(rows)
            and all(a['resCodigoIbama'] == b['resCodigoIbama']
                and Decimal(a['marQuantidade']) == Decimal(str(b['marQuantidade']))
                and a['marQuantidadeRecebida'] is not None
                and Decimal(a['marQuantidadeRecebida']) == Decimal(str(b['marQuantidadeRecebida']))
                and a['uniCodigo'] == b['uniCodigo'] and a['traCodigo'] == b.get('traCodigoNovo', b['traCodigo'])
                for a, b in zip(atual['residuos'], rows)))
    except Exception:
        pass
    with transaction.atomic(durable=True):
        empresa_lock(empresa)
        r = obter(empresa, id, True)
        if r.estado in {'CONFIRMADO', 'SIMULADO'}:
            return detalhe(r), 200
        r.estado = ('SIMULADO' if p.rede_real is False else 'CONFIRMADO') if confirmado else 'INDETERMINADO'
        r.resultado = {'confirmado_sigor': confirmado and p.rede_real is True, 'origem': 'MOCK' if p.rede_real is False else 'SIGOR_HML',
            'verificado_em': timezone.now().isoformat(), 'codigo': 'API13_CORRELACIONADA' if confirmado else 'CONSULTA_INCONCLUSIVA'}
        r.save(update_fields=['estado', 'resultado', 'atualizado_em'])
        evento(r, 'CONCILIACAO_RESULTADO', op, **r.resultado)
    return detalhe(r), 200
