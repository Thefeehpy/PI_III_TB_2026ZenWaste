"""Seleção opcional de observações verificadas; não envia textos ou dados pessoais."""

import hashlib
import json
import os
import unicodedata
from decimal import Decimal
from importlib import import_module

from django.core.cache import cache


def _topico(pergunta):
    texto = unicodedata.normalize('NFKD', pergunta.lower()).encode('ascii', 'ignore').decode('ascii')
    if any(palavra in texto for palavra in ('material', 'categoria', 'composicao', 'participacao')):
        return 'categorias'
    if any(palavra in texto for palavra in ('document', 'mtr', 'destinacao')):
        return 'documentacao'
    if any(palavra in texto for palavra in ('evolu', 'compar', 'periodo', 'trimestre', 'mes', 'variou')):
        return 'evolucao'
    if any(palavra in texto for palavra in ('emiss', 'carbono', 'co2', 'fator', 'transporte', 'cobertura')):
        return 'cobertura'
    if any(palavra in texto for palavra in ('melhor', 'oportun', 'penden', 'qualidade', 'duplic', 'dados', 'resumo')):
        return 'qualidade'
    return None


def _observacoes(analise, topico):
    cobertura = analise['cobertura']
    opcoes = {}
    if not cobertura['registros']:
        opcoes['sem_registros'] = 'Não há declarações no período selecionado. Cadastre dados antes de interpretar tendências.'
    else:
        if topico in ('cobertura', 'qualidade'):
            opcoes['cobertura'] = (
                f"Há fator de emissões evitadas com fonte em {cobertura['com_fator_evitado']} "
                f"de {cobertura['registros']} registro(s). A cobertura não comprova a qualidade da fonte."
            )
            if cobertura['possiveis_duplicatas']:
                opcoes['revisar_duplicatas'] = (
                    f"Há {cobertura['possiveis_duplicatas']} possível(is) duplicidade(s) para revisão; "
                    'a coincidência não comprova duplicação.'
                )
            opcoes['revisar_fontes'] = 'Confira a origem e a aplicabilidade dos fatores declarados antes de usar as estimativas.'
        if topico == 'evolucao':
            comparacao = analise['comparacao']
            if comparacao is None:
                opcoes['periodo_necessario'] = 'Informe as datas inicial e final para comparar períodos de mesma duração.'
            else:
                opcoes['comparacao'] = (
                    f"A diferença da massa declarada em relação ao período anterior é de {comparacao['variacao_kg']} kg. "
                    + (f"A variação é {comparacao['variacao_percentual']}%." if comparacao['variacao_percentual'] is not None
                       else 'A variação percentual está indisponível porque a base anterior é zero.')
                )
        if topico == 'categorias' and analise['categorias']:
            categoria = max(analise['categorias'], key=lambda item: Decimal(item['quantidade_kg']))
            opcoes['categoria_principal'] = (
                f"Uma das categorias com maior massa declarada é {categoria['nome']}, "
                f"com {categoria['quantidade_kg']} kg. Isso não comprova destinação final."
            )
        if topico == 'documentacao':
            opcoes['documentos_indisponiveis'] = (
                'As pendências e a cobertura documental ainda não podem ser comprovadas com os dados disponíveis.'
            )
    return opcoes


def analisar(empresa_id, analise, inicio, fim, pergunta):
    """Responde com frases verificadas; o provedor só escolhe identificadores permitidos."""
    if not isinstance(pergunta, str) or not pergunta.strip() or len(pergunta) > 300:
        return {'status': 'invalido', 'mensagem': 'Informe uma pergunta de até 300 caracteres.'}
    topico = _topico(pergunta)
    if topico is None:
        return {'status': 'nao_coberto', 'mensagem': 'Pergunte sobre evolução, cobertura, dados ou oportunidades.'}
    if os.getenv('ZENWASTE_ESG_GEMINI_AUTORIZADO', '').strip().lower() != 'true':
        return {'status': 'indisponivel', 'mensagem': 'A análise Gemini não está habilitada para este ambiente.'}
    opcoes = _observacoes(analise, topico)
    if not opcoes:
        return {'status': 'indisponivel', 'mensagem': 'Não há dados suficientes para essa pergunta.'}
    # A chave inclui empresa, recorte, metodologia e todo o conteúdo que pode afetar a resposta.
    identidade = json.dumps([str(empresa_id), inicio, fim, analise['versao_metodologica'], topico, analise], sort_keys=True, ensure_ascii=False)
    chave = hashlib.sha256(identidade.encode('utf-8')).hexdigest()
    chave_cache = 'esg_ia:' + chave
    resposta = cache.get(chave_cache)
    if resposta is not None:
        return resposta
    trava = 'esg_ia_limite:' + hashlib.sha256(str(empresa_id).encode('utf-8')).hexdigest()
    if not cache.add(trava, True, timeout=60):
        return {'status': 'limite', 'mensagem': 'Aguarde antes de solicitar outra análise.'}
    # Nenhuma pergunta livre, texto empresarial, fator, identificador ou número sai do servidor.
    instrucao = ('Retorne somente JSON com a chave "codigos" contendo de 1 a 3 itens distintos '
                 'da lista permitida, ordenados pela relevância para o tópico. '
                 'Não inclua explicações ou outras chaves. ' +
                 json.dumps({'topico': topico, 'permitidos': list(opcoes)}, ensure_ascii=True))
    try:
        cliente = import_module('gemini_api.cliente')
        texto = cliente._gerar_conteudo(instrucao, exigir_resposta=True)
        resultado = json.loads(texto)
        codigos = resultado.get('codigos') if isinstance(resultado, dict) and set(resultado) == {'codigos'} else None
        if (not isinstance(codigos, list) or not 1 <= len(codigos) <= 3 or
                any(not isinstance(codigo, str) or codigo not in opcoes for codigo in codigos) or
                len(set(codigos)) != len(codigos)):
            raise ValueError('Resposta fora do contrato')
        resposta = {'status': 'ok', 'observacoes': [opcoes[codigo] for codigo in codigos],
                    'metodologia': analise['versao_metodologica'],
                    'aviso': 'Estimativas e declarações não são certificações ou prova de destinação.'}
    except Exception:
        return {'status': 'indisponivel', 'mensagem': 'Não foi possível gerar uma análise validada agora.'}
    cache.set(chave_cache, resposta, timeout=900)
    return resposta
