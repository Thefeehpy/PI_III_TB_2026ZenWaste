"""Projeção fechada da API13 e recebimento simples API14 (manual CETESB v1.15)."""
from decimal import Decimal
import re
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from rest_framework import serializers
from mtr.serializers import ContratoMTR
from mtr.servicos_mvp import ErroMTR
from mtr.sigor.protocolo import manifesto_consulta, numero
from mtr.sigor_contrato import identificador, inteiro


def quantidade(v, *, zero=False):
    if isinstance(v, bool) or not re.fullmatch(r'[0-9]{1,12}(?:\.[0-9]{1,6})?', str(v)):
        raise ValueError()
    d = Decimal(str(v))
    if not d.is_finite() or d < 0 or (not zero and d == 0):
        raise ValueError()
    return format(d, 'f')


def projetar(resposta, esperado, vinculo):
    try:
        m = manifesto_consulta(resposta)
        if not m or numero(m.get('manNumero')) != esperado:
            raise ValueError()
        destino = m['parceiroDestinador']
        if (destino['parCnpj'], destino['parCodigo']) != (vinculo.cpf_cnpj, vinculo.unidade):
            raise ValueError()
        def texto(v, limite=150):
            if not isinstance(v, str) or len(v) > limite or any(ord(c) < 32 for c in v):
                raise ValueError()
            return v
        def parte(chave):
            p = m[chave]
            return {'documento': identificador(p['parCnpj']), 'unidade': inteiro(p['parCodigo']),
                    'nome': texto(p['parDescricao'])}
        itens = m['listaManifestoResiduo']
        if not isinstance(itens, list) or not 1 <= len(itens) <= 100:
            raise ValueError()
        residuos = []
        for i, row in enumerate(itens):
            codigo = row['residuo']['resCodigoIbama']
            if not isinstance(codigo, str) or not re.fullmatch(r'[0-9]{6}(?:\*|\(\*\))?', codigo):
                raise ValueError()
            item = {'indice': i, 'resCodigoIbama': codigo,
                    'descricao': texto(row['residuo'].get('resDescricao', ''), 1000),
                    'marQuantidade': quantidade(row['marQuantidade']),
                    'marQuantidadeRecebida': None if row.get('marQuantidadeRecebida') is None else quantidade(row['marQuantidadeRecebida'], zero=True)}
            for campo, nested, chave in [('uniCodigo', 'unidade', 'uniDescricao'), ('traCodigo', 'tratamento', 'traDescricao'), ('tieCodigo', 'tipoEstado', 'tieDescricao'), ('tiaCodigo', 'tipoAcondicionamento', 'tiaDescricao'), ('claCodigo', 'classe', 'claDescricao')]:
                item[campo] = inteiro(row[nested][campo])
                item[chave] = texto(row[nested].get(chave, ''), 300)
            residuos.append(item)
        # A API14 identifica o item por código + quantidade + tratamento. Ambiguidade falha fechada.
        identidades = [(r['resCodigoIbama'], Decimal(r['marQuantidade']), r['traCodigo']) for r in residuos]
        if len(set(identidades)) != len(identidades):
            raise ValueError()
        situacao = m['situacaoManifesto']
        return {'numero': esperado, 'geradora': parte('parceiroGerador'),
                'transportadora': parte('parceiroTransportador'), 'destinadora': parte('parceiroDestinador'),
                'situacao_codigo': inteiro(situacao['simCodigo']), 'situacao': texto(situacao['simDescricao']),
                'data_emissao': m.get('manData') if type(m.get('manData')) is int else None,
                'motorista': texto(m.get('manNomeMotorista') or ''),
                'placa': texto(m.get('manPlacaVeiculo') or '', 7), 'residuos': residuos,
                'responsavel_recebimento': texto(m.get('manResponsavelRecebimento') or ''),
                'data_recebimento': texto(m.get('manDataRecebimentoDestinador') or '', 40)}
    except Exception:
        raise ErroMTR('MANIFESTO_INDISPONIVEL', 'MTR não encontrado, incompatível ou indisponível para esta unidade destinadora.', 404) from None


class ConsultaDestinadora(ContratoMTR):
    vinculo_id = serializers.UUIDField()
    numero = serializers.RegexField(r'^[1-9][0-9]{0,31}$')


class ItemRecebido(ContratoMTR):
    indice = serializers.IntegerField(min_value=0, max_value=99)
    quantidade = serializers.DecimalField(max_digits=18, decimal_places=6, min_value=Decimal('0'))
    tratamento = serializers.IntegerField(min_value=1, max_value=2147483647)
    justificativa = serializers.CharField(max_length=1000, allow_blank=True)


class DadosRecebimento(ContratoMTR):
    data = serializers.CharField(max_length=40)
    motorista = serializers.CharField(max_length=120)
    placa = serializers.RegexField(r'^[A-Z]{3}[0-9][A-Z0-9][0-9]{2}$')
    observacoes = serializers.CharField(max_length=1000, allow_blank=True)
    itens = ItemRecebido(many=True, min_length=1, max_length=100)

    def validate_data(self, value):
        try:
            dt = parse_datetime(value)
        except ValueError:
            dt = None
        if not dt or timezone.is_naive(dt) or dt > timezone.now():
            raise serializers.ValidationError('Informe data e hora não futuras com fuso horário.')
        return dt.isoformat()


class SalvarRecebimento(ContratoMTR):
    versao = serializers.IntegerField(min_value=1)
    dados = DadosRecebimento()


class RevisarRecebimento(ContratoMTR):
    versao = serializers.IntegerField(min_value=1)
    confirmar = serializers.BooleanField()


class ConfirmarRecebimento(RevisarRecebimento):
    revisao_sha256 = serializers.RegexField(r'^[a-f0-9]{64}$')


def payload_recebimento(r, dados, op, tratamentos):
    dt = parse_datetime(dados['data'])
    emissao = r.original.get('data_emissao')
    if not dt or timezone.is_naive(dt) or dt > timezone.now() or (emissao and int(dt.timestamp()*1000) < emissao):
        raise ErroMTR('DATA_INVALIDA', 'Confira a data efetiva do recebimento e a data da emissão.', 422)
    itens = dados['itens']
    originais = r.original['residuos']
    if len(itens) != len(originais) or sorted(i['indice'] for i in itens) != list(range(len(originais))):
        raise ErroMTR('RESIDUOS_DIVERGENTES', 'Confira todos os resíduos, sem duplicar ou substituir itens.', 422)
    rows = []
    for item in sorted(itens, key=lambda i: i['indice']):
        orig = originais[item['indice']]
        recebida = quantidade(item['quantidade'], zero=True)
        if Decimal(recebida) != Decimal(orig['marQuantidade']) and not item['justificativa'].strip():
            raise ErroMTR('JUSTIFICATIVA_NECESSARIA', 'Justifique a divergência de quantidade de cada resíduo.', 422)
        if item['tratamento'] != orig['traCodigo'] and item['tratamento'] not in tratamentos:
            raise ErroMTR('TRATAMENTO_INVALIDO', 'Selecione um tratamento do catálogo SIGOR consultado para a unidade.', 422)
        row = {k: orig[k] for k in ['resCodigoIbama', 'marQuantidade', 'uniCodigo', 'traCodigo', 'tieCodigo', 'tiaCodigo', 'claCodigo']}
        row.update(marQuantidade=Decimal(orig['marQuantidade']), marQuantidadeRecebida=Decimal(recebida), marJustificativa=item['justificativa'])
        if item['tratamento'] != orig['traCodigo']:
            row['traCodigoNovo'] = item['tratamento']
        rows.append(row)
    return [{'manNumero': r.numero, 'dataRecebimento': int(dt.timestamp()*1000),
             'nomeMotorista': dados['motorista'], 'placaVeiculo': dados['placa'],
             'nomeResponsavelRecebimento': op.nome_responsavel, 'observacoes': dados['observacoes'],
             'listaManifestoResiduo': rows}]
