"""Projeção de agregados e identificadores assinados vinculados à empresa."""
from dataclasses import asdict

from django.core import signing

from .contratos import POLITICA

SAL_SERIE = "zenwaste.intelligence.interno.serie.v1"
SAL_CURSOR = "zenwaste.intelligence.interno.cursor.v1"


def assinar(dados, sal):
    return signing.Signer(salt=sal).sign_object(dados, compress=True)


def ler_assinado(valor, sal):
    if not isinstance(valor, str) or not 0 < len(valor) <= 4096:
        raise signing.BadSignature("IDENTIFICADOR_INVALIDO")
    try:
        dados = signing.Signer(salt=sal).unsign_object(valor)
    except (ValueError, TypeError, UnicodeError, OverflowError, RecursionError):
        raise signing.BadSignature("IDENTIFICADOR_INVALIDO") from None
    if not isinstance(dados, dict):
        raise signing.BadSignature("IDENTIFICADOR_INVALIDO")
    return dados


def identidade(grupo, empresa_id, perspectiva):
    return {"v": POLITICA, "empresa": empresa_id, "perspectiva": perspectiva, "grupo": asdict(grupo)}


def metricas(valor):
    return {"operacoes": valor.operacoes,
            "media": str(valor.media) if valor.media is not None else None,
            "mediana": str(valor.mediana) if valor.mediana is not None else None,
            "volume": str(valor.volume) if valor.volume is not None else None,
            "operacoes_atipicas": len(valor.atipicas)}


def item(indicador, consulta, empresa_id, perspectiva):
    grupo = indicador.grupo
    return {"serie_id": assinar(identidade(grupo, empresa_id, perspectiva), SAL_SERIE),
            **consulta.rotulos[grupo], "moeda": grupo.moeda, "unidade": grupo.unidade,
            "qualidade": grupo.qualidade, "regiao": grupo.regiao,
            "atual": metricas(indicador.atual), "anterior": metricas(indicador.anterior),
            "variacao_percentual": str(indicador.variacao_percentual) if indicador.variacao_percentual is not None else None,
            "tendencia": indicador.tendencia, "situacao_dados": indicador.situacao_dados,
            "limitacoes": list(indicador.limitacoes)}


def envelope(consulta, perspectiva):
    r = consulta.resultado
    return {"origem": "interno", "perspectiva": perspectiva, "politica_elegibilidade": POLITICA,
            "metodologia": asdict(r.metodologia), "referencia": r.referencia.isoformat(),
            "referencia_temporal": "pagamento_e_recebimento_integral_confirmados",
            "janela_atual": {"inicio": r.janela_atual.inicio.isoformat(), "fim": r.janela_atual.fim.isoformat()},
            "janela_anterior": {"inicio": r.janela_anterior.inicio.isoformat(), "fim": r.janela_anterior.fim.isoformat()},
            "janela_historico": {"inicio": r.janela_historico.inicio.isoformat(), "fim": r.janela_historico.fim.isoformat()},
            "snapshot_digest": consulta.digest, "situacao": consulta.situacao, "limitacoes": list(consulta.limitacoes)}
