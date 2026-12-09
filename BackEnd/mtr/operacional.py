"""Fluxo de homologação do produto, reutilizando revisão/despacho SIGOR existentes."""
from mtr.models import (RascunhoMTR, RevisaoAmbientalSIGOR, DespachoSIGOR,
                        SolicitacaoEmissaoSIGOR)
from mtr import servicos_mvp as s
from mtr.catalogos_mvp import catalogos_mvp
from mtr.sigor_contrato import validar_dados, inteiro, identificador
from mtr.sigor import ambiental as a

TIPOS = {'unidades-medida': 'uniCodigo', 'tratamentos': 'traCodigo', 'estados-fisicos': 'tieCodigo',
         'acondicionamentos': 'tiaCodigo', 'classes': 'claCodigo'}
CAMPOS = {'gerador_cnpj','gerador_unidade','transportador_cnpj','transportador_unidade',
          'destinador_cnpj','destinador_unidade','resCodigoIbama','marQuantidade',
          'uniCodigo','traCodigo','tieCodigo','tiaCodigo','claCodigo','origem_codigo'}
CONFIRMACOES = {'participantes','quantidade','classificacao','tratamento_destinador','sem_condicionais','ciencia_homologacao'}


def exigir_ausencia_resultado_pendente(empresa, unidade=None, excluir=None):
    # Chamado sob lock empresarial. Unidade desconhecida continua bloqueando tudo;
    # outra geradora não deve impedir operações de uma unidade distinta.
    alvo = inteiro(unidade) if unidade is not None else None
    pendentes = DespachoSIGOR.objects.filter(rascunho__empresa=empresa,
        estado__in=['EM_DESPACHO', 'INDETERMINADA']).select_related('revisao', 'rascunho')
    if excluir is not None:
        pendentes = pendentes.exclude(pk=excluir)
    for pendente in pendentes:
        try:
            anterior = inteiro(pendente.revisao.snapshot['vinculos']['GERADOR']['unidade'])
            if inteiro(pendente.rascunho.dados['gerador_unidade']) != anterior:
                anterior = None
        except (ValueError, KeyError, TypeError):
            anterior = None
        if alvo is not None and anterior is not None and alvo != anterior:
            continue
        raise s.ErroMTR('RESULTADO_INDETERMINADO',
            f'Reconcilie a tentativa pendente da unidade {anterior} antes de outra emissão nessa unidade.' if anterior else
            'Reconcilie a tentativa anterior antes de criar outro manifesto ou referência.',
            rascunho_id=str(pendente.rascunho_id), unidade_pendente=str(anterior) if anterior is not None else '')


def criar(empresa, dados):
    s.checar_campos(dados, {'tipo', 'finalidade', 'unidade_geradora'})
    finalidade = dados.get('finalidade', 'ENVIO_SIGOR_HML')
    if finalidade not in {'SIMULACAO_LOCAL', 'ENVIO_SIGOR_HML'}:
        raise s.ErroMTR('FINALIDADE_INVALIDA', 'Escolha simulação local ou envio ao SIGOR de homologação.', 400)
    unidade = dados.get('unidade_geradora')
    if unidade is not None:
        unidade = inteiro(unidade)
        from mtr.models import ConexaoSIGOR
        if finalidade != 'ENVIO_SIGOR_HML' or not ConexaoSIGOR.objects.filter(empresa=empresa,
                operador__isnull=True, unidade=unidade, revogada_em__isnull=True).exists():
            raise s.ErroMTR('CONEXAO_SIGOR_NECESSARIA', 'Selecione uma unidade com conexão SIGOR ativa desta empresa.', 422)
    exigir_ausencia_resultado_pendente(empresa, unidade)
    identificacao = {p+'_cnpj':empresa.cnpj for p in ['gerador','transportador','destinador']}
    if unidade is not None:
        identificacao.update({p+'_unidade':str(unidade) for p in ['gerador','transportador','destinador']})
    r = RascunhoMTR.objects.create(empresa=empresa, frete=None, ambiente='HOMOLOGACAO',
        dados=identificacao,
        contexto={'dados_simulados':finalidade == 'SIMULACAO_LOCAL','descricoes':{},'fonte_catalogo':'','evidencia_participantes':'',
                  'evidencia_classificacao':'','licencas_ficticias_homologacao':False})
    s.evento(r,'homologacao_criada',origem='EMPRESA_AUTENTICADA',emissao_oficial=False,finalidade=finalidade)
    return detalhe(r),201


def conferir_contexto(r, dados, documento):
    if r.frete_id:
        if r.frete.modalidade == 'retirada_cliente' and r.frete.pedido_id:
            p = r.frete.pedido
            if p.modalidade_entrega != 'pickup' or p.situacao != 'paid' or p.situacao_coleta != 'approved' or p.cancelamento_solicitado or r.frete.situacao == 'cancelado':
                raise s.ErroMTR('RETIRADA_PENDENTE', 'Pedido pago e coleta própria aprovada são necessários.', 422)
            a.conferir_transportador_frete(r.frete, dados, documento)
            return
        t = getattr(r.frete, 'contratacao_pedido', None)
        if r.ambiente == 'HOMOLOGACAO' and (not t or t.situacao != 'contratado' or r.frete.pedido.situacao != 'paid'):
            raise s.ErroMTR('PAGAMENTO_NECESSARIO','O manifesto exige pedido pago e transporte contratado.',422)
        a.conferir_transportador_frete(r.frete,dados,documento)
        return
    if r.ambiente!='HOMOLOGACAO':
        raise s.ErroMTR('AMBIENTE_INVALIDO','Cenário independente disponível somente em homologação.',403)
    try:
        documentos=[identificador(dados[p+'_cnpj']) for p in ['gerador','transportador','destinador']]
        unidades=[inteiro(dados[p+'_unidade']) for p in ['gerador','transportador','destinador']]
        empresarial=identificador(r.empresa.cnpj)
        if any(x!=empresarial for x in documentos) or identificador(documento)!=empresarial or len(set(unidades))!=1:
            raise ValueError()
    except (ValueError,KeyError):
        raise s.ErroMTR('CENARIO_INDEPENDENTE_INVALIDO','Este primeiro ensaio exige a empresa geradora e a mesma unidade nos três papéis. Nenhum frete comercial será criado.',422) from None


def fingerprint_operacao(r):
    if r.frete_id:return s.fingerprint(r.frete)
    return s.hash_dados({'empresa':r.empresa_id,'cnpj':r.empresa.cnpj,'ambiente':r.ambiente,'tipo':'HOMOLOGACAO_INDEPENDENTE'})


def procedencia(r):
    if r.frete_id:
        revisao=RevisaoAmbientalSIGOR.objects.filter(rascunho=r, snapshot__versao_rascunho=r.versao).order_by('-criada_em').first()
        return revisao.snapshot['procedencia'] if revisao else s.fonte_comercial(r.empresa,r.frete)
    return {'origem':'EMPRESA_AUTENTICADA_E_DECLARACAO_OPERADOR','empresa_id':r.empresa_id,
            'quantidade':'INFORMADA_PELO_OPERADOR','frete_inferido':False,'validacao_governamental':False}


def _texto_contexto(valor, campo, limite):
    import re
    rotulos = {'uniCodigo': 'Unidade de medida', 'traCodigo': 'Tratamento',
        'tieCodigo': 'Estado físico', 'tiaCodigo': 'Acondicionamento',
        'claCodigo': 'Classe', 'fonte_catalogo': 'Fonte dos códigos'}
    if not isinstance(valor, str) or len(valor) > limite or any(ord(x) < 32 and x not in '\t\r\n' for x in valor):
        mensagem = f'{rotulos.get(campo, 'Res?duo')}: informe texto de até {limite} caracteres, sem caracteres de controle.'
        raise s.ErroMTR('CONTEXTO_INVALIDO', mensagem, 400, pendencias={campo: mensagem})
    # Tabelas/documentos copiados podem acrescentar TAB/CR/LF invisíveis.
    return re.sub(r'[\t\r\n]+', ' ', valor).strip()


def _contexto(c):
    import re
    obrigatorios={'dados_simulados','descricoes','fonte_catalogo','evidencia_participantes','evidencia_classificacao','licencas_ficticias_homologacao'}
    if not isinstance(c,dict) or not obrigatorios <= set(c) or set(c)-obrigatorios-{'vinculos_reutilizados','capturas_catalogos','justificativa_quantidade'}:
        raise s.ErroMTR('CONTEXTO_INVALIDO','Informe procedência, descrições e evidências do cenário.',400)
    if type(c['dados_simulados']) is not bool or type(c['licencas_ficticias_homologacao']) is not bool:
        raise s.ErroMTR('CONTEXTO_INVALIDO','Informe a natureza simulada e das licenças.',400)
    if not isinstance(c['descricoes'],dict) or set(c['descricoes'])-(set(TIPOS.values())|{'resCodigoIbama'}):
        raise s.ErroMTR('CONTEXTO_INVALIDO','Estrutura das descrições incompatível. Atualize a página antes de tentar novamente.',400)
    descricoes = {campo: _texto_contexto(valor, campo, 2000 if campo == 'resCodigoIbama' else 200) for campo, valor in c['descricoes'].items()}
    fonte = _texto_contexto(c['fonte_catalogo'], 'fonte_catalogo', 300)
    for campo in ['evidencia_participantes','evidencia_classificacao']:
        if not isinstance(c[campo],str) or c[campo] and not re.fullmatch('[0-9a-f]{64}',c[campo]):
            raise s.ErroMTR('EVIDENCIA_INVALIDA','Evidência deve ser SHA-256 ou ficar pendente.',400)
    for nome,permitidos in [('vinculos_reutilizados',a.PAPEIS),('capturas_catalogos',a.CAMPOS)]:
        refs=c.get(nome,{})
        if not isinstance(refs,dict) or set(refs)-set(permitidos):
            raise s.ErroMTR('REFERENCIAS_INVALIDAS','Confira as referencias ambientais selecionadas.',400)
        for id in refs.values():a.uuid_valido(id)
    justificativa=c.get('justificativa_quantidade','')
    if not isinstance(justificativa,str) or len(justificativa)>1000 or any(ord(x)<32 for x in justificativa):
        raise s.ErroMTR('JUSTIFICATIVA_INVALIDA','Informe justificativa textual com ate 1000 caracteres.',400)
    return {**c, 'descricoes': descricoes, 'fonte_catalogo': fonte}


def salvar(empresa,id,entrada):
    r=s.rascunho_da_empresa(empresa,id,True);s.versao(r,entrada['versao'])
    if r.ambiente != 'HOMOLOGACAO':raise s.ErroMTR('FLUXO_INVALIDO','Utilize o contrato do frete existente.',400)
    if r.estado!='RASCUNHO' or DespachoSIGOR.objects.filter(rascunho=r).exists():
        raise s.ErroMTR('SNAPSHOT_CONGELADO','Revisão aprovada ou intenção existente: os dados não podem ser alterados.')
    s.checar_campos(entrada['dados'],CAMPOS)
    if any(v is not None and not isinstance(v,str) for v in entrada['dados'].values()):
        raise s.ErroMTR('DADOS_INVALIDOS','Informe valores ambientais textuais, sem objetos ou credenciais.',400)
    from mtr.preenchimento import completar
    from mtr.catalogos_locais import resolver
    dados,contexto=completar(r,{**r.dados,**entrada['dados']},_contexto(entrada['contexto']))
    r.dados,r.contexto=resolver(r,dados,contexto)
    r.versao+=1;r.save()
    s.evento(r,'homologacao_atualizada',versao=r.versao,origem='DECLARACAO_OPERADOR')
    return detalhe(r),200


def _catalogo(r):
    if r.contexto.get('capturas_catalogos'):
        try:
            from mtr.catalogos_locais import obter
            ids=r.contexto['capturas_catalogos']
            caps={op:obter(r.empresa,id,op) for op,id in ids.items()}
            catalogo={tipo:caps[op].itens if op in caps else [] for tipo,op in a.TIPOS.items()}
            catalogo['residuos']=[{**item,'perigoso':None,'origem':'captura_sigor'} for item in caps['residuos'].itens] if 'residuos' in caps else []
            return catalogo
        except s.ErroMTR:
            return None
    ref=catalogos_mvp()
    residuos=[i for i in ref['residuos'] if i['codigo']==r.dados.get('resCodigoIbama') and i['origem']==r.dados.get('origem_codigo')]
    if len(residuos)!=1:return None
    cat={'residuos':residuos}
    for nome,campo in [('unidades','uniCodigo'),('tratamentos','traCodigo'),('estados','tieCodigo'),('acondicionamentos','tiaCodigo'),('classes','claCodigo')]:
        try:codigo=inteiro(r.dados.get(campo))
        except ValueError:codigo=0
        cat[nome]=[{'codigo':codigo,'descricao':r.contexto.get('descricoes',{}).get(campo,'')}]
    return cat


def validar(r):
    cat=_catalogo(r)
    erros=validar_dados(r.dados,r.empresa.cnpj,catalogo=cat) if cat else {'resCodigoIbama':'Selecione um código e sua procedência no catálogo de referência.'}
    try:conferir_contexto(r,r.dados,r.dados.get('transportador_cnpj') if r.frete_id else r.empresa.cnpj)
    except s.ErroMTR as e:erros['participantes']=str(e.detail['message'])
    for campo in TIPOS.values():
        if not r.contexto.get('descricoes',{}).get(campo,'').strip():erros[campo]='Informe a descrição e fonte deste código. Não inferir pelo número.'
    for campo in ['fonte_catalogo','evidencia_participantes','evidencia_classificacao']:
        if campo=='evidencia_participantes' and set(r.contexto.get('vinculos_reutilizados',{}))==set(a.PAPEIS):
            continue
        if not r.contexto.get(campo):erros[campo]='Registre a fonte/evidência, identificando dados fictícios quando for teste.'
    if not r.contexto.get('dados_simulados') and r.dados.get('origem_codigo')=='fixture_fase1a':
        erros['resCodigoIbama']='Código fictício não pode compor preparação com dados de homologação.'
    if not r.contexto.get('dados_simulados'):
        mock=catalogos_mvp()
        for nome,campo in [('unidades','uniCodigo'),('tratamentos','traCodigo'),('estados','tieCodigo'),('acondicionamentos','tiaCodigo'),('classes','claCodigo')]:
            if str(r.dados.get(campo)) in {str(i['codigo']) for i in mock[nome]}:
                erros[campo]='Código identificado como fixture de teste; não promover para homologação.'
        for campo in ['evidencia_participantes','evidencia_classificacao']:
            if r.contexto.get(campo) in {'1'*64,'2'*64}:
                erros[campo]='Hash do exemplo fictício não é evidência de habilitação/classificação.'
    if r.frete_id:
        from mtr.preenchimento import completar,conferir_quantidade
        try:completar(r,r.dados,r.contexto)
        except (s.ErroMTR,ValueError):erros['participantes']='Os documentos ambientais divergem do cadastro comercial ou o vinculo esta inativo.'
        # Mantem declaracoes ambientais com fonte/evidencia do fluxo publicado.
        # Capturas selecionadas continuam verificadas integralmente abaixo.
        try:conferir_quantidade(r)
        except s.ErroMTR:erros['justificativa_quantidade']='Justifique a diferenca entre a quantidade ambiental e a remessa.'
    if r.contexto.get('capturas_catalogos'):
        ids=r.contexto['capturas_catalogos']
        for op in set(a.CAMPOS)-set(ids):
            campo=TIPOS.get(op,'resCodigoIbama' if op=='residuos' else 'claCodigo' if op=='classes-por-residuo' else 'tiaCodigo')
            erros[campo]='Selecione o codigo e sua fonte verificada; relacoes ambientais tambem precisam estar disponiveis.'
        if set(ids)==set(a.CAMPOS) and not erros:
            try:a.catalogos_da_revisao(r.empresa,ids,r.dados)
            except s.ErroMTR:erros['catalogos']='Confira a compatibilidade entre residuo/classe e estado/acondicionamento nas capturas selecionadas.'
    return {'valido_para_preparacao':not erros,'pendencias':erros,'emissao_real_habilitada':False,
            'habilitacao_governamental_automatica':False,'avisos':['Pré-preenchimento e hash de evidência não comprovam habilitação SIGOR.',
            'A compatibilidade entre classe e tratamento exige revisão ambiental, inclusive Classe II B / Aterro Classe I.',
            'Licenças fictícias, quando declaradas, são exclusivas de homologação.']}


def revisar(empresa,id,entrada,op):
    r=s.rascunho_da_empresa(empresa,id,True);s.versao(r,entrada['versao'])
    op=s.operador_transacional(op,empresa,'pode_revisar',rascunho=r)
    if r.estado!='RASCUNHO':raise s.ErroMTR('REVISAO_EXISTENTE','Retome a revisão existente sem reescrever os dados.')
    v=validar(r)
    if not v['valido_para_preparacao']:raise s.ErroMTR('PENDENCIAS_AMBIENTAIS','Corrija as pendências antes da revisão.',422,pendencias=v['pendencias'])
    from mtr.preenchimento import conferir_quantidade,quantidade_divergente
    conferir_quantidade(r,entrada['confirmacoes'])
    esperadas=CONFIRMACOES | ({'divergencia_quantidade'} if quantidade_divergente(r) else set())
    if set(entrada['confirmacoes'])!=esperadas or any(x is not True for x in entrada['confirmacoes'].values()):
        raise s.ErroMTR('CONFIRMACOES_NECESSARIAS','Confirme individualmente participantes, quantidade, classificação, tratamento, condicionais e homologação.',422)
    sim=r.contexto['dados_simulados'];ids={}
    for papel,prefix in [('GERADOR','gerador'),('TRANSPORTADOR','transportador'),('DESTINADOR','destinador')]:
        reutilizado=r.contexto.get('vinculos_reutilizados',{}).get(papel)
        if reutilizado:
            v=a.obter_vinculo(empresa,reutilizado,papel,True)
            if v.simulado or v.cpf_cnpj!=identificador(r.dados[prefix+'_cnpj']) or v.unidade!=inteiro(r.dados[prefix+'_unidade']):
                raise s.ErroMTR('PARTICIPANTE_DIVERGENTE','Revise o cadastro ambiental selecionado.',422)
            ids[papel]=str(v.pk)
            continue
        registro,_=a.registrar_vinculo(empresa,{'papel':papel,'cpf_cnpj':r.dados[prefix+'_cnpj'],
            'unidade':inteiro(r.dados[prefix+'_unidade']),'simulado':sim,'confirmar_habilitacao':True,
            'evidencia_sha256':r.contexto['evidencia_participantes']},op,rascunho=r)
        ids[papel]=registro['id']
    catalogo=_catalogo(r);caps={}
    # Capturas são declarações versionadas revisadas, não consultas governamentais fabricadas.
    residuo=catalogo['residuos'][0]
    for operacao,(cod,desc) in a.CAMPOS.items():
        reutilizada=r.contexto.get('capturas_catalogos',{}).get(operacao)
        if reutilizada:
            from mtr.catalogos_locais import obter
            caps[operacao]=str(obter(empresa,reutilizada,operacao).pk)
            continue
        campo=TIPOS.get(operacao,'claCodigo' if operacao=='classes-por-residuo' else 'tiaCodigo')
        item={cod:r.dados['resCodigoIbama'] if operacao=='residuos' else inteiro(r.dados[campo]),
              desc:residuo['descricao'] if operacao=='residuos' else r.contexto['descricoes'][campo]}
        parametro=r.dados['resCodigoIbama'] if operacao=='classes-por-residuo' else str(r.dados['tieCodigo']) if operacao=='acondicionamentos-por-estado' else ''
        c=a.capturar(empresa,operacao,[item],parametro=parametro,simulado=sim,
            origem='SIMULACAO' if sim else 'OPERADOR_REFERENCIA',metodo=None,
            fonte_sha256=r.contexto['evidencia_classificacao'])
        caps[operacao]=str(c.pk)
    r.estado='APROVADO';r.versao+=1;r.save()
    a.revisar_ambiental(empresa,id,{'versao':r.versao,'vinculos':ids,'catalogos':caps,'confirmacoes':entrada['confirmacoes']},op,piloto_independente=True)
    s.evento(r,'revisao_responsavel_aprovada',op,versao=r.versao,simulado=sim)
    return detalhe(r),201


def preparar(empresa,id,entrada,op):
    r=s.rascunho_da_empresa(empresa,id,True);s.versao(r,entrada['versao'])
    if r.estado!='APROVADO':raise s.ErroMTR('REVISAO_NECESSARIA','Aprove a revisão antes de preparar a intenção.')
    if entrada['modo']=='HOMOLOGACAO' and r.contexto['dados_simulados']:
        raise s.ErroMTR('EVIDENCIAS_NAO_COMPROVADAS','Dados simulados ou pessoa sem habilitação conferida não podem preparar envio governamental.',422)
    rev=RevisaoAmbientalSIGOR.objects.filter(rascunho=r).latest('criada_em')
    a.preparar_despacho(empresa,id,{'revisao_id':str(rev.pk),'modo':entrada['modo'],'confirmar_preparacao':entrada['confirmar_preparacao']},op,piloto_independente=True)
    r.estado='PREPARADA';r.save(update_fields=['estado','atualizado_em'])
    s.evento(r,'intencao_operacional_preparada',op,emissao_oficial=False)
    return detalhe(r),201


def reabrir_quantidade(empresa, id, entrada, op):
    from mtr.preenchimento import DIVERGENCIAS, quantidade_divergente

    r = s.rascunho_da_empresa(empresa, id, True)
    s.versao(r, entrada['versao'])
    op = s.operador_transacional(op, empresa, 'pode_revisar')
    erro = s.ErroMTR('REGULARIZACAO_NAO_APLICAVEL', 'Reabra apenas uma revisão comercial com divergência e sem intenção.', 409)
    if not r.frete_id or r.ambiente != 'HOMOLOGACAO' or r.estado != 'APROVADO' or DespachoSIGOR.objects.filter(rascunho=r).exists():
        raise erro
    rev = RevisaoAmbientalSIGOR.objects.filter(rascunho=r, snapshot__versao_rascunho=r.versao).order_by('-criada_em').first()
    if not rev or not (rev.snapshot.get('confirmacoes', {}).get('divergencia_quantidade')
                       or rev.snapshot.get('comparacao_quantidade') in DIVERGENCIAS or quantidade_divergente(r)):
        raise erro
    r.estado = 'RASCUNHO'
    r.versao += 1
    r.save(update_fields=['estado', 'versao', 'atualizado_em'])
    s.evento(r, 'revisao_reaberta_para_regularizacao', op, revisao_id=str(rev.pk), snapshot_sha256=rev.resumo)
    return detalhe(r), 200


def detalhe(r):
    from mtr.sigor.despacho import despacho_dto
    from mtr.sigor import conferencia_comercial
    rev=RevisaoAmbientalSIGOR.objects.filter(rascunho=r, snapshot__versao_rascunho=r.versao).order_by('-criada_em').first()
    d=DespachoSIGOR.objects.filter(rascunho=r).first()
    dto=despacho_dto(d) if d else None
    documento = getattr(r, 'documento_homologacao', None)
    documento_exibido = {'disponivel':bool(documento and documento.pdf),'motivo':'PDF de homologação recuperado da CETESB.' if documento and documento.pdf else 'Documento oficial ainda não recuperado por operação autorizada.'}
    if d and dto.get('homologacao_ensaio') and d.estado=='CONFIRMADA' and d.resultado.get('numero_nacional'):
        from mtr.sigor.leituras_independentes import projecao
        try:
            documento_exibido = projecao(d)
        except s.ErroMTR:
            pass
    if d and (escopo := conferencia_comercial.escopo(d)) is not None:
        documento_exibido['consulta'] = conferencia_comercial.estado(d, escopo)
    from mtr.preenchimento import projecao
    return {'preenchimento':projecao(r),'id':str(r.pk),'tipo':'HOMOLOGACAO_PEDIDO' if r.frete_id else 'HOMOLOGACAO_INDEPENDENTE','frete_id':str(r.frete_id) if r.frete_id else None,'ambiente':r.ambiente,
        'empresa':{'id':r.empresa_id,'razao_social':r.empresa.razao_social,'cnpj':identificador(r.empresa.cnpj)},
        'unidade_negociada':r.frete.unidade if r.frete_id else None,
        'versao':r.versao,'estado':r.estado,'dados':r.dados,'contexto':r.contexto,'criado_em':r.criado_em.isoformat(),
        'procedencia':procedencia(r),'revisao':{'id':str(rev.pk),'resumo':rev.resumo,
        'responsavel':rev.snapshot['responsavel']['nome'],
        'responsavel_matricula':rev.snapshot['responsavel'].get('matricula',''),
        'tipo_identificacao':rev.snapshot['responsavel'].get('tipo_identificacao','USUARIO_INDIVIDUAL_LEGADO')} if rev else None,
        'despacho':dto,'emissao_real_habilitada':bool(dto and dto['emissao_real_habilitada']),
        'documento':documento_exibido,
        'eventos':[{'id':str(e.pk),'acao':e.acao,'criado_em':e.criado_em.isoformat(),'detalhes':e.detalhes} for e in r.eventos.order_by('criado_em','id')]}


def solicitar_emissao(empresa,id,op):
    from mtr.sigor.despacho import obter
    from mtr.sigor.habilitacao_api10 import restrita, escopo_solicitacao, negar
    d=obter(empresa,id,True)
    from mtr.sigor.ensaio_api10 import registrada as ensaio_registrado
    if ensaio_registrado(d):
        raise negar('INTENCAO_PERTENCE_AO_ENSAIO_LOCAL')
    if restrita(d):
        op=s.operador_transacional(op,empresa,None)
        if d.estado!='PREPARADA' or d.tentativas:
            raise negar('INTENCAO_API10_DIVERGENTE')
        scope=escopo_solicitacao(d,op)
        from mtr.sigor.despacho import conferir
        conferir(d,empresa)
        registro,_=SolicitacaoEmissaoSIGOR.objects.get_or_create(
            despacho=d, defaults={'operador':op,'escopo':scope,'resumo':s.hash_dados(scope)}
        )
        if registro.operador_id!=op.pk or registro.escopo!=scope or registro.resumo!=s.hash_dados(scope):
            raise negar('SOLICITACAO_API10_DIVERGENTE')
        return {'id':str(registro.pk),'escopo':registro.escopo,'estado':'AGUARDANDO_AUTORIZACAO_ESPECIFICA',
                'concedida':False,'emissao_real_habilitada':False},201
    op=s.operador_transacional(op,empresa,'pode_autorizar')
    if d.simulado:raise s.ErroMTR('INTENCAO_SIMULADA','Simulação não pode receber autorização de emissão real.',422)
    if d.estado!='PREPARADA' or d.tentativas:raise s.ErroMTR('TENTATIVA_EXISTENTE','Não criar autorização ou referência para contornar resultado indeterminado.')
    from mtr.sigor.despacho import conferir
    conferir(d,empresa)
    from mtr.sigor.configuracao import conta_da_empresa
    from mtr.sigor.privacidade import ErroSeguro
    from django.conf import settings
    gerador=a.obter_vinculo(empresa,d.revisao.snapshot['vinculos']['GERADOR']['id'],'GERADOR')
    try:conta=conta_da_empresa(empresa,gerador,op)
    except ErroSeguro:raise s.ErroMTR('CONTA_SERVIDOR_PENDENTE','Configure e confira a conta/unidade no servidor antes de solicitar autorização concreta.',422) from None
    executor=getattr(settings,'MTR_SIGOR_EXECUTOR_REFERENCIA','')
    if not isinstance(executor,str) or not executor or len(executor)>120:
        raise s.ErroMTR('EXECUTOR_PENDENTE','Identifique o executor do servidor antes de solicitar autorização.',422)
    scope={'finalidade':'API10_EMISSAO_HOMOLOGACAO','intencao_id':str(d.pk),'referencia':d.referencia,
        'snapshot_sha256':d.revisao.resumo,'payload_sha256':d.resumo,'empresa_id':empresa.pk,
        'conta_ref':conta.credencial_ref,'unidade':d.revisao.snapshot['vinculos']['GERADOR']['unidade'],
        'responsavel_usuario_id':d.revisao.snapshot['responsavel']['usuario_id'],'executor':executor,
        'ambiente':'https://mtrr-hom.cetesb.sp.gov.br/apiws/rest','metodo':'POST','rota':'/salvarManifestoLote',
        'max_tentativas':1,'inicio':None,'fim':None,'aprovador':None,'evidencia_aprovacao':None}
    if not op.usuario_id:
        scope.update(responsavel_operador_id=op.pk,responsavel_matricula=op.matricula,responsavel_nome=op.nome_responsavel)
    registro,_=SolicitacaoEmissaoSIGOR.objects.get_or_create(despacho=d,defaults={'operador':op,'escopo':scope,'resumo':s.hash_dados(scope)})
    return {'id':str(registro.pk),'escopo':registro.escopo,'estado':'AGUARDANDO_AUTORIZACAO_ESPECIFICA',
            'concedida':False,'emissao_real_habilitada':False},201
