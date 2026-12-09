"""Configuração sem segredos, carregada pelo processo Django, nunca pelo navegador."""
import json
import os
from pathlib import Path
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

PERMITIDOS = {"MTR_ISOLADO_ESPERADO", "MTR_SIGOR_CONTAS", "MTR_SIGOR_CONTAS_RECEBIMENTO",
    "MTR_SIGOR_EXECUTOR_REFERENCIA", "MTR_SIGOR_DOCUMENTOS_REDE_AUTORIZADA", "MTR_SIGOR_API10_REDE_EXPLICITA",
    "MTR_SIGOR_CONFERENCIAS_COMERCIAIS", "MTR_SIGOR_OPERACOES_LEITURA", "MTR_SIGOR_REDE_LEITURA_AUTORIZADA"}


def carregar_configuracao():
    caminho = os.environ.get("MTR_SIGOR_CONFIGURACAO_ARQUIVO")
    if not caminho:
        return
    try:
        p = Path(caminho).expanduser().resolve()
        if p.stat().st_size > 32768:
            raise ValueError()
        dados = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(dados, dict) or set(dados) - PERMITIDOS:
            raise ValueError()
        if "MTR_SIGOR_OPERACOES_LEITURA" in dados:
            from mtr.sigor.conferencia_comercial import OPERACAO
            operacoes = dados["MTR_SIGOR_OPERACOES_LEITURA"]
            if operacoes not in ([], [OPERACAO]):
                raise ValueError()
        if "MTR_SIGOR_CONFERENCIAS_COMERCIAIS" in dados and not isinstance(dados["MTR_SIGOR_CONFERENCIAS_COMERCIAIS"], dict):
            raise ValueError()
        if dados.get("MTR_SIGOR_REDE_LEITURA_AUTORIZADA") is True and (
                not dados.get("MTR_SIGOR_OPERACOES_LEITURA") or not dados.get("MTR_SIGOR_CONFERENCIAS_COMERCIAIS")):
            raise ValueError()
        if not settings.DEBUG and (dados.get("MTR_SIGOR_CONFERENCIAS_COMERCIAIS")
                                   or any(dados.get(k) is True for k in PERMITIDOS if k.endswith(("REDE_AUTORIZADA", "REDE_EXPLICITA")))):
            raise ValueError()
        for k, v in dados.items():
            if k.endswith(("REDE_AUTORIZADA", "REDE_EXPLICITA")) and type(v) is not bool:
                raise ValueError()
            if k in ("MTR_SIGOR_CONTAS", "MTR_SIGOR_CONTAS_RECEBIMENTO"):
                if not isinstance(v, dict): raise ValueError()
                for conta in v.values():
                    if not isinstance(conta, dict) or set(conta) - {"unidade", "gerador_cnpj", "credencial_ref", "operador_id"}:
                        raise ValueError()
            if k == "MTR_SIGOR_CONTAS":
                settings.MTR_SIGOR_CONTAS_ESTATICAS = v.copy()
            setattr(settings, k, v)
    except Exception:
        raise ImproperlyConfigured("Configuração SIGOR de homologação inválida. Nenhum dado privado foi registrado no log.") from None
