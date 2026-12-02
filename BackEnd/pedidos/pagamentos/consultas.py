"""Leitura server-side, sem ativar indicadores nem depender da INT-03 pendente."""
from dataclasses import dataclass

from django.db import connection, transaction

from pedidos.financeiro import FatoFinanceiroConfirmado, FatoFinanceiroPosterior, SituacaoConciliacao
from pedidos.models import EfeitoComercialPagamento, EventoWebhook, ObrigacaoPagamento

from .conciliacao import carregar_estado
from .contratos import ErroFIN02, digest, fora_de_transacao
from .persistencia import snapshot_pedido


@dataclass(frozen=True)
class EvidenciaLeitura:
    fato: FatoFinanceiroConfirmado
    pagadora_id: str
    producao_comprovada: bool
    comprovacao_ref: str
    snapshot_comercial_sha256: str
    conciliacao: SituacaoConciliacao
    eventos_completos: bool
    fatos_posteriores: tuple[FatoFinanceiroPosterior, ...]
    revisao: str
    efeito_comercial: str
    snapshot_versao: str


class FonteFinanceiraPersistida:
    disponivel = True

    def ler(self, *, empresa_id, perspectiva, pedidos_ids):
        fora_de_transacao()
        if perspectiva not in ("comprador", "vendedor"):
            raise ErroFIN02("PERSPECTIVA_INVALIDA")
        resultados = []
        with transaction.atomic():
            # O primeiro comando da transação fixa o snapshot de todas as tabelas.
            with connection.cursor() as cursor:
                cursor.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
            filtro = {"pagadora_id" if perspectiva == "comprador" else "recebedora_id": empresa_id}
            obrigacoes = ObrigacaoPagamento.objects.filter(pedido_id__in=pedidos_ids, finalidade="material", moeda="BRL", **filtro)
            for o in obrigacoes.select_related("pedido__anuncio__produto").order_by("pedido_id"):
                for t in o.tentativas.filter(confirmacao__isnull=False).select_related("obrigacao", "confirmacao__recurso__tentativa", "checkpoint"):
                    estado = carregar_estado(t)
                    checkpoint = t.checkpoint.dados if t.checkpoint else {}
                    efeito = EfeitoComercialPagamento.objects.filter(obrigacao=o).first()
                    efeito_estado = efeito.estado if efeito else "ausente"
                    pendencias = list(EventoWebhook.objects.filter(financeiro_versao=2, provedor=t.provedor,
                        ambiente=t.ambiente, conta_recebedora_ref=t.conta_recebedora_ref, aplicacao_ref=t.aplicacao_ref,
                        processado=False).order_by("pk").values_list("pk", "estado", "conteudo_sha256"))
                    despachos = t.despachos_financeiros.exclude(estado="concluido").exists()
                    completo = (checkpoint.get("completo") is True and not pendencias and not despachos
                        and sorted({digest(p) for p in estado.fatos_posteriores}) == checkpoint.get("posteriores_sha256"))
                    try:
                        integro = (o.snapshot_versao == "zw-int-snapshot-v1" and digest(o.snapshot) == o.snapshot_sha256
                            and o.pedido.anuncio.produto.empresa_id == o.recebedora_id and o.pedido.empresa_compradora_id == o.pagadora_id
                            and o.pedido.snapshot_financeiro == o.snapshot and o.pedido.snapshot_financeiro_sha256 == o.snapshot_sha256
                            and digest(snapshot_pedido(o.pedido, o.recebedora_id)) == o.snapshot_sha256)
                    except (ErroFIN02, ValueError):
                        integro = False
                    conciliacao = estado.conciliacao
                    if not integro:
                        conciliacao = SituacaoConciliacao.DIVERGENCIA
                    elif efeito_estado != "aplicado" and conciliacao is SituacaoConciliacao.REGULAR:
                        conciliacao = SituacaoConciliacao.CUMPRIMENTO_INELEGIVEL
                    revisao = digest({"obrigacao": str(o.pk), "registros": o.revisao, "checkpoint": str(t.checkpoint_id),
                        "pendencias": pendencias, "despachos_pendentes": despachos, "completo": completo and integro,
                        "conciliacao": conciliacao, "efeito": efeito_estado, "snapshot": o.snapshot_sha256})
                    resultados.append(EvidenciaLeitura(estado.confirmacao, str(o.pagadora_id), False,
                        f"fin02:mock:{t.confirmacao_id}", o.snapshot_sha256, conciliacao, completo and integro,
                        estado.fatos_posteriores, revisao, efeito_estado, o.snapshot_versao))
        return tuple(resultados)
