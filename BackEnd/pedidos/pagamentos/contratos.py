from dataclasses import asdict, dataclass, is_dataclass
from datetime import datetime
from decimal import Decimal
from enum import Enum
import hashlib
import json

from django.db import connection

from pedidos.financeiro import (AmbienteFinanceiro, ContextoFinanceiro, ModoFinanceiro,
    ObrigacaoFinanceira, ProvenienciaFinanceira, ProvedorFinanceiro, RecebedorAutorizado, FinalidadeFinanceira,
    ObservacaoPagamento, FatoFinanceiroPosterior, RecursoFinanceiro)

MAX_TENTATIVAS = 3
LEASE_SEGUNDOS = 60
SNAPSHOT_VERSAO = "zw-int-snapshot-v1"


class ErroFIN02(ValueError):
    def __init__(self, codigo):
        self.codigo = codigo
        super().__init__(codigo)


class RecursoMockDesconhecido(ErroFIN02):
    def __init__(self):
        super().__init__("RECURSO_MOCK_DESCONHECIDO")


def validar_adapter(adapter):
    # Implementação selecionada/injetada pelo servidor, nunca pelo navegador.
    modo = getattr(adapter, "modo", None)
    if modo == "MOCK" and getattr(adapter, "sem_rede", None) is True:
        return
    if (modo == "ASAAS_PIX_SANDBOX" and getattr(adapter, "provedor", None) == "asaas"
            and getattr(adapter, "ambiente", None) == "sandbox"
            and getattr(adapter, "api_base_url", None) == "https://api-sandbox.asaas.com/v3"
            and getattr(adapter, "sem_rede", None) is False):
        return
    raise ErroFIN02("ADAPTER_NAO_AUTORIZADO")


def fora_de_transacao():
    if connection.in_atomic_block:
        raise ErroFIN02("FIN02_EXIGE_FRONTEIRA_DE_COMMIT")


def validar_modo(modo):
    if modo not in ("MOCK", "ASAAS_PIX_SANDBOX"):
        raise ErroFIN02("SOMENTE_MOCK_AUTORIZADO")


def identificador(valor):
    if (not isinstance(valor, str) or not 1 <= len(valor) <= 128
            or valor.strip() != valor or not valor.isprintable()):
        raise ErroFIN02("IDENTIFICADOR_INVALIDO")
    return valor


def serializar(valor):
    if is_dataclass(valor):
        return serializar(asdict(valor))
    if isinstance(valor, Decimal):
        texto = format(valor, "f")
        return texto.rstrip("0").rstrip(".") if "." in texto else texto
    if isinstance(valor, datetime):
        if valor.utcoffset() is None:
            raise ErroFIN02("INSTANTE_SEM_FUSO")
        return valor.isoformat()
    if isinstance(valor, Enum):
        return valor.value
    if isinstance(valor, dict):
        return {k: serializar(v) for k, v in valor.items()}
    if isinstance(valor, (tuple, list)):
        return [serializar(v) for v in valor]
    return valor


def digest(dados):
    return hashlib.sha256(json.dumps(serializar(dados), sort_keys=True, ensure_ascii=False,
                                      separators=(",", ":")).encode("utf-8")).hexdigest()


def contexto(tentativa, *, verificar=True):
    o = tentativa.obrigacao
    p = ProvenienciaFinanceira(ModoFinanceiro(tentativa.modo), ProvedorFinanceiro(tentativa.provedor),
        AmbienteFinanceiro(tentativa.ambiente), tentativa.conta_recebedora_ref, tentativa.aplicacao_ref)
    obrigacao = ObrigacaoFinanceira(str(o.pedido_id), FinalidadeFinanceira(o.finalidade), str(o.pagadora_id),
                                   str(o.recebedora_id), o.valor_centavos, o.moeda)
    c = ContextoFinanceiro(obrigacao, RecebedorAutorizado(str(o.recebedora_id), obrigacao.finalidade, p),
        str(tentativa.pk), tentativa.referencia_externa, tentativa.chave_idempotencia, tentativa.expira_em)
    if verificar and c.digest != tentativa.contexto_sha256:
        raise ErroFIN02("CONTEXTO_DIVERGENTE")
    return c


@dataclass(frozen=True)
class ConsultaAdapter:
    """Consulta completa de um recurso, não um body de webhook.

    Checkpoint é uma revisão atestada pelo adapter fake. Não certifica produção.
    Eventos posteriores são completos apenas para essa revisão consultada.
    """
    observacao: ObservacaoPagamento
    posteriores: tuple[FatoFinanceiroPosterior, ...] = ()
    revisao: int = 0
    completo: bool = False
    recurso_origem: RecursoFinanceiro | None = None
    pagadora_id: str = ""
