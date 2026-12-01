"""Configuracao resolvida no servidor por empresa/unidade. Nenhum arquivo privado e aberto."""
import os
import re
from dataclasses import dataclass
from django.conf import settings
from mtr.sigor.leitura import ClienteSIGORLeitura,TransporteHTTPSHomologacao
from mtr.sigor.privacidade import CredenciaisSIGOR,ErroSeguro
from mtr.sigor_contrato import identificador

@dataclass(frozen=True,repr=False)
class ContaServidor:
    empresa_id: int
    operador_id: int
    unidade: int
    gerador_cnpj: str
    credencial_ref: str
    def __repr__(self): return '<Conta SIGOR privada e vinculada>'

def conta_da_empresa(empresa,vinculo,operador):
    contas = getattr(settings,'MTR_SIGOR_CONTAS',{})
    return _conferir_conta(empresa,vinculo,operador,contas.get(str(empresa.pk)) if isinstance(contas,dict) else None)


def _conferir_conta(empresa,vinculo,operador,v):
    try:
        if not isinstance(v,dict) or set(v)!={'unidade','gerador_cnpj','credencial_ref','operador_id'}: raise ValueError()
        ref=v['credencial_ref']
        if not isinstance(ref,str) or not re.fullmatch(r'[A-Z][A-Z0-9_]{0,63}',ref): raise ValueError()
        documento_empresa=identificador(empresa.cnpj)
        if type(v['unidade']) is not int or v['unidade']!=vinculo.unidade or v['gerador_cnpj']!=documento_empresa or vinculo.cpf_cnpj!=documento_empresa or vinculo.papel!='GERADOR' or vinculo.empresa_id!=empresa.pk: raise ValueError()
        if type(v['operador_id']) is not int or v['operador_id']!=operador.pk or operador.empresa_id!=empresa.pk or not operador.ativo: raise ValueError()
        return ContaServidor(empresa.pk,operador.pk,v['unidade'],v['gerador_cnpj'],ref)
    except Exception: raise ErroSeguro('CONFIGURACAO_PRIVADA_INVALIDA') from None

def conta_escopo_api10(empresa, vinculo, operador, contexto):
    """Resolve a estrutura privada. O chamador ainda precisa comprovar cada ação API10."""
    from mtr.sigor.preparacao import metadata, pendencias

    v = metadata()
    if set(pendencias(empresa, v, operador)) - {"PERMISSOES_INDIVIDUAIS_NAO_VERIFICADAS"}:
        raise ErroSeguro("CONFIGURACAO_PRIVADA_INVALIDA")
    if (v["responsavel_usuario"] != operador.usuario.get_username()
            or contexto.get("evidencia_participantes") != v["evidencia_representacao_sha256"]
            or contexto.get("evidencia_classificacao") != v["evidencia_ambiental_sha256"]
            or getattr(settings, "MTR_SIGOR_EXECUTOR_REFERENCIA", "") != v["executor_ref"]):
        raise ErroSeguro("CONFIGURACAO_PRIVADA_INVALIDA")
    candidata = {
        "unidade": v["unidade"], "gerador_cnpj": v["cnpj_informado"],
        "credencial_ref": v["credencial_ref"], "operador_id": operador.pk,
    }
    for fonte in ("MTR_SIGOR_CONTAS", "MTR_SIGOR_CONTAS_ESTATICAS"):
        mapa = getattr(settings, fonte, {})
        if not isinstance(mapa, dict) or (str(empresa.pk) in mapa and mapa[str(empresa.pk)] != candidata):
            raise ErroSeguro("CONFIGURACAO_PRIVADA_INVALIDA")
    return _conferir_conta(empresa, vinculo, operador, candidata)


def diagnostico_fontes_api10():
    """Exibe presença e precedência. Nunca abre o arquivo de credenciais."""
    from mtr.sigor.preparacao import metadata

    v = metadata()
    referencia = v["credencial_ref"] if v else None
    ref_valida = isinstance(referencia, str) and re.fullmatch(r"[A-Z][A-Z0-9_]{0,63}", referencia)
    return {
        "configuracao_privada_indicada": bool(os.getenv("MTR_SIGOR_CONFIGURACAO_ARQUIVO")),
        "cadastro_privado_indicado": bool(os.getenv("MTR_SIGOR_CADASTRO_API10")),
        "fonte_credenciais": "ARQUIVO" if os.getenv("MTR_SIGOR_CREDENCIAIS_ARQUIVO") else "VARIAVEIS_POR_REFERENCIA",
        "referencia_privada_valida": bool(ref_valida),
        "variaveis_por_referencia_presentes": bool(ref_valida and all(
            referencia + sufixo in os.environ for sufixo in ("_CPF_CNPJ", "_SENHA", "_UNIDADE")
        )),
        "chave_api10_presente": "MTR_SIGOR_API10_CHAVE_B64" in os.environ,
        "executor_configurado": bool(getattr(settings, "MTR_SIGOR_EXECUTOR_REFERENCIA", "")),
    }


def provedor_ambiente(ref):
    """Chamado apenas em runtime autorizado. O Codex nao precisa ler valores reais."""
    if not isinstance(ref,str) or not re.fullmatch(r'[A-Z][A-Z0-9_]{0,63}',ref): raise ErroSeguro('CONFIGURACAO_PRIVADA_INVALIDA')
    try:
        caminho = os.environ.get('MTR_SIGOR_CREDENCIAIS_ARQUIVO')
        if caminho:
            import json
            from pathlib import Path
            p = Path(caminho).expanduser().resolve()
            repo = Path(__file__).resolve().parents[3]
            if p.is_relative_to(repo) or not p.is_file() or p.stat().st_size > 16384: raise ValueError()
            dado = json.loads(p.read_text(encoding='utf-8'))[ref]
            if set(dado) != {'cpfCnpj','senha','unidade'} or not re.fullmatch('[0-9]{11}',dado['cpfCnpj']): raise ValueError()
            return CredenciaisSIGOR(dado['cpfCnpj'],dado['senha'],dado['unidade'])
        return CredenciaisSIGOR(os.environ[ref+'_CPF_CNPJ'],os.environ[ref+'_SENHA'],os.environ[ref+'_UNIDADE'])
    except Exception: raise ErroSeguro('CONFIGURACAO_PRIVADA_INVALIDA') from None

def cliente_leitura(empresa,vinculo,operacao,operador):
    # Operacoes precisam de liberacao individual no servidor, mesmo com rede habilitada.
    if operacao not in getattr(settings,'MTR_SIGOR_OPERACOES_LEITURA',()): raise ErroSeguro('REDE_NAO_AUTORIZADA')
    conta=conta_da_empresa(empresa,vinculo,operador)
    provedor=getattr(settings,'MTR_SIGOR_PROVEDOR_CREDENCIAL',provedor_ambiente)
    transporte_factory=getattr(settings,'MTR_SIGOR_TRANSPORTE_LEITURA',None)
    if transporte_factory is None:
        transporte=TransporteHTTPSHomologacao(autorizacao_explicita=getattr(settings,'MTR_SIGOR_REDE_LEITURA_AUTORIZADA',False))
    else:
        transporte=transporte_factory()
        if getattr(transporte,'rede_real',True) is not False: raise ErroSeguro('REDE_NAO_AUTORIZADA')
    try:
        credenciais=provedor(conta.credencial_ref)
        if not isinstance(credenciais,CredenciaisSIGOR) or int(credenciais._payload_autenticacao()['unidade'])!=conta.unidade: raise ValueError()
        return ClienteSIGORLeitura(credenciais,transporte),getattr(transporte,'rede_real',True) is False
    except Exception: raise ErroSeguro('CONFIGURACAO_PRIVADA_INVALIDA') from None
