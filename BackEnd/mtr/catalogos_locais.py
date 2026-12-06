"""Seletores locais: capturas integras e empresariais, nunca consultas de rede."""
from mtr import servicos_mvp as s
from mtr.models import CapturaCatalogoSIGOR
from mtr.sigor import ambiental as a

MAPA = {'residuos': 'resCodigoIbama', 'unidades-medida': 'uniCodigo',
        'classes': 'claCodigo', 'tratamentos': 'traCodigo',
        'estados-fisicos': 'tieCodigo', 'acondicionamentos': 'tiaCodigo'}


def obter(empresa, id, operacao):
    c = CapturaCatalogoSIGOR.objects.filter(pk=a.uuid_valido(id), empresa=empresa, operacao=operacao).first()
    if not c:
        raise s.ErroMTR('NAO_ENCONTRADO', 'Catalogo nao encontrado neste contexto.', 404)
    a.conferir_captura(c)
    # Declaracoes manuais antigas nao sao catalogos verificados.
    origem_valida = c.origem == 'RESPOSTA_API' and c.metodo_http == 'GET'
    if c.operacao == 'residuos' and c.origem == 'OPERADOR_REFERENCIA':
        from mtr.catalogos_mvp import referencia_operador
        itens, meta = referencia_operador()
        esperado=[{'codigo':i['codigo'],'descricao':i['descricao']} for i in itens]
        origem_valida = c.fonte_sha256 == meta['sha256'] and c.itens == esperado and c.parametro == ''
    if c.simulado or not origem_valida:
        raise s.ErroMTR('CATALOGO_NAO_VERIFICADO', 'Use captura com procedencia verificavel; fixtures nao sao promovidas.', 422)
    return c


def recente(empresa, operacao, parametro=''):
    q = CapturaCatalogoSIGOR.objects.filter(empresa=empresa, operacao=operacao, parametro=parametro, simulado=False)
    for c in q.order_by('-criada_em', '-id'):
        try:
            return obter(empresa, c.pk, operacao)
        except s.ErroMTR as erro:
            if erro.detail.get('codigo') != 'CATALOGO_NAO_VERIFICADO':
                raise
    return None


def consultar(r, operacao, *, busca='', pagina=1, residuo='', estado=''):
    if operacao not in MAPA or len(busca) > 100 or len(residuo)>80 or len(estado)>12 or not 1 <= pagina <= 100000:
        raise s.ErroMTR('CONSULTA_INVALIDA', 'Confira o catalogo, a busca e a pagina.', 400)
    c = recente(r.empresa, operacao)
    capturas = {operacao: str(c.pk)} if c else {}
    itens = c.itens if c else []
    relacao = 'classes-por-residuo' if operacao == 'classes' else 'acondicionamentos-por-estado' if operacao == 'acondicionamentos' else None
    if relacao:
        parametro = residuo if operacao == 'classes' else estado
        rel = recente(r.empresa, relacao, parametro) if parametro else None
        if rel:
            permitidos = {i['codigo'] for i in rel.itens}
            itens = [i for i in itens if i['codigo'] in permitidos]
            capturas[relacao] = str(rel.pk)
        else:
            itens = []
    disponivel=bool(itens)
    itens = [i for i in itens if busca.casefold() in (str(i['codigo']) + ' ' + i['descricao']).casefold()]
    total = len(itens)
    return {'itens': itens[(pagina-1)*20:pagina*20], 'capturas': capturas,
            'paginacao': {'pagina': pagina, 'total': total, 'total_paginas': max(1, (total+19)//20)},
            'fonte': {'origem': c.origem, 'criada_em': c.criada_em.isoformat(), 'resumo': c.resumo} if c else None,
            'pendencia': '' if itens else 'Nenhum resultado para esta busca.' if disponivel else 'Catalogo ou relacao verificada indisponivel. Nenhum servico externo foi consultado.',
            'classificacao_aprovada': False}


def resolver(r, dados, contexto):
    """Descricao vem da captura referenciada, nunca do texto do browser."""
    ids = contexto.get('capturas_catalogos', {})
    descricoes = dict(contexto.get('descricoes', {}))
    for operacao, id in ids.items():
        c = obter(r.empresa, id, operacao)
        campo = MAPA.get(operacao)
        if not campo or not dados.get(campo):
            continue
        item = next((i for i in c.itens if str(i['codigo']) == str(dados[campo])), None)
        if not item:
            raise s.ErroMTR('CODIGO_FORA_CATALOGO', 'Selecione um codigo pertencente ao catalogo verificado.', 422,
                           pendencias={campo: 'Codigo nao encontrado na captura selecionada.'})
        descricoes[campo] = item['descricao']
        if operacao == 'residuos':
            dados['origem_codigo'] = 'captura_sigor'
    if ids:
        contexto['descricoes'] = descricoes
        contexto['fonte_catalogo'] = 'Capturas SIGOR com integridade conferida no servidor'
    return dados, contexto
