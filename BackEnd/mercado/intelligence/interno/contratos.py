from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Protocol

from pedidos.financeiro import FatoFinanceiroConfirmado, FatoFinanceiroPosterior, SituacaoConciliacao

POLITICA = "zw-int-elegibilidade-v1"
SNAPSHOT_COMERCIAL_VERSAO = "zw-int-snapshot-v1"


class ConsultaIndisponivel(Exception):
    pass


@dataclass(frozen=True)
class Remessa:
    id: str
    quantidade: Decimal
    unidade: str
    vendedora_id: str
    compradora_id: str
    cancelada: bool
    confirmadora_id: str | None
    tipo_recebimento: str | None
    ressalva: bool
    confirmado_em: datetime | None


@dataclass(frozen=True)
class Negociacao:
    id: str
    compradora_id: str
    vendedora_id: str
    situacao: str
    cancelamento_solicitado: bool
    quantidade: Decimal
    preco_unitario: Decimal
    valor_material: Decimal | None
    categoria: str
    material: str
    unidade: str
    regiao: str | None
    qualidade: str | None
    pago_em: datetime | None
    remessas: tuple[Remessa, ...]


@dataclass(frozen=True)
class EvidenciaFinanceira:
    """Somente para um adapter de servidor com evidências persistidas/revisadas.

    Não é prova independente de produção. O adapter deve atestar essa origem e a
    completude de estornos/contestações. A FIN-01 em memória não satisfaz a porta.
    Não aceitar este objeto, comprovacao_ref ou flags em payloads de clientes.
    """
    fato: FatoFinanceiroConfirmado
    pagadora_id: str
    producao_comprovada: bool
    comprovacao_ref: str
    snapshot_comercial_sha256: str
    conciliacao: SituacaoConciliacao
    eventos_completos: bool
    fatos_posteriores: tuple[FatoFinanceiroPosterior, ...]
    revisao: str


class FonteFinanceira(Protocol):
    disponivel: bool

    def ler(self, *, empresa_id: str, perspectiva: str,
            pedidos_ids: tuple[str, ...]) -> tuple[EvidenciaFinanceira, ...]: ...


class FinanceiroPendenteFIN02:
    """Não promover TentativaPagamento/EventoWebhook legados a evidência real."""
    disponivel = False

    def ler(self, **kwargs):
        return ()
