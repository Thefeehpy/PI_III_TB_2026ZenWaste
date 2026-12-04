"""Política, orçamento durável e adapter do ensaio Orders autorizado."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
import re
from urllib.parse import parse_qs, urlsplit
from uuid import UUID

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from pedidos.financeiro import NotificacaoFinanceira, RecursoFinanceiro, TipoRecursoFinanceiro
from pedidos.models import EventoWebhook, TentativaPagamento

from ..contratos import contexto, fora_de_transacao
from ..inbox import processar_notificacao, receber_notificacao
from ..persistencia import bloquear_tentativa, registrar
from .adapter import AdapterOrdersSimulado, ConfiguracaoOrders, centavos, identidade
from .assinatura import verificar_notificacao
from .http import ClienteOrders, ErroOrders, json_limitado
from .tls import TransporteOrdersTLS


RECUPERAVEIS = {
    "ORDERS_LIMITE_REQUISICOES", "ORDERS_PROVEDOR_INDISPONIVEL", "ORDERS_RESULTADO_INDETERMINADO",
    "ORDERS_TRANSPORTE_INDISPONIVEL", "ORDERS_RECUPERACAO_PENDENTE", "ORDERS_RECURSO_NAO_ENCONTRADO",
}


@dataclass(frozen=True)
class AutorizacaoEnsaio:
    pedido_id: UUID
    compradora_id: str
    conta_compradora_teste: str
    origem_zenwaste: str
    inicio: datetime
    fim: datetime
    registro_painel_teste: str

    def __post_init__(self):
        origem = urlsplit(self.origem_zenwaste)
        if (not isinstance(self.pedido_id, UUID) or self.inicio.utcoffset() is None or self.fim.utcoffset() is None
                or not timedelta() < self.fim - self.inicio <= timedelta(minutes=30)
                or origem.scheme != "https" or origem.netloc != origem.hostname
                or not re.fullmatch(r"[a-z0-9-]+(?:\.[a-z0-9-]+)+", origem.hostname or "")
                or origem.path or origem.query or origem.fragment
                or not re.fullmatch(r"[a-zA-Z0-9_-]{8,128}", self.registro_painel_teste)):
            raise ErroOrders("FIN05_AUTORIZACAO_INVALIDA")
        identidade(self.compradora_id)
        identidade(self.conta_compradora_teste)

    def conferir_janela(self):
        if not self.inicio <= timezone.now() < self.fim:
            raise ErroOrders("FIN05_JANELA_FECHADA")

    def retorno(self):
        return f"{self.origem_zenwaste}/checkout/hospedado/pedido/{self.pedido_id}/status"


class ClienteOrdersEnsaio(ClienteOrders):
    def __init__(self, transporte, token, *, origem, autorizacao):
        super().__init__(transporte, token, origem=origem)
        self.autorizacao = autorizacao

    def _transporte_permitido(self, transporte):
        return type(transporte) is TransporteOrdersTLS or super()._transporte_permitido(transporte)

    def executar(self, metodo, caminho, **opcoes):
        self.autorizacao.conferir_janela()
        return super().executar(metodo, caminho, **opcoes)


class AdapterOrdersEnsaio(AdapterOrdersSimulado):
    garantia_idempotencia = False  # Recuperação pode consultar a order. A criação é de uso único.

    def __init__(self, configuracao, transporte, autorizacao):
        if not isinstance(autorizacao, AutorizacaoEnsaio) or not isinstance(configuracao, ConfiguracaoOrders):
            raise ErroOrders("FIN05_AUTORIZACAO_INVALIDA")
        if autorizacao.conta_compradora_teste == configuracao.conta_recebedora_ref:
            raise ErroOrders("FIN05_CONTAS_DE_TESTE_DEVEM_SER_DISTINTAS")
        self.autorizacao = autorizacao
        self.configuracao = configuracao
        self.cliente = ClienteOrdersEnsaio(
            transporte, configuracao.token, origem=configuracao.origem_api, autorizacao=autorizacao,
        )
        self._resolver_contexto = None
        self._resolver_order = None

    def validar_ensaio(self):
        self.autorizacao.conferir_janela()

    def validar_pedido(self, pedido):
        self.validar_ensaio()
        if (pedido.pk != self.autorizacao.pedido_id
                or str(pedido.empresa_compradora_id) != self.autorizacao.compradora_id):
            raise ErroOrders("PEDIDO_NAO_ENCONTRADO")
        if pedido.reserva_expira_em < self.autorizacao.fim:
            raise ErroOrders("FIN05_RESERVA_INSUFICIENTE")
        if (pedido.quantidade != Decimal("10") or pedido.preco_unitario != Decimal("2")
                or pedido.modalidade_entrega != "quote" or pedido.valor_total != Decimal("145.50")
                or getattr(getattr(pedido, "transporte", None), "valor_frete", None) != Decimal("125.50")):
            raise ErroOrders("FIN05_CONTEXTO_NAO_AUTORIZADO")

    def validar_contexto(self, c):
        self.validar_ensaio()
        super().validar_contexto(c)
        if (c.obrigacao.pedido_id != str(self.autorizacao.pedido_id)
                or c.obrigacao.empresa_pagadora_id != self.autorizacao.compradora_id
                or c.obrigacao.valor_centavos != 2000 or c.expira_em < self.autorizacao.fim):
            raise ErroOrders("FIN05_CONTEXTO_NAO_AUTORIZADO")

    def _validar(self, dados, c, *, esperado=None):
        order = super()._validar(dados, c, esperado=esperado)
        if (dados.get("country_code") != "BRA" or not order.startswith("ORDTST")
                or ("live_mode" in dados and dados["live_mode"] is not False)):
            raise ErroOrders("FIN05_AMBIENTE_DIVERGENTE")
        return order

    def _corpo_criacao(self, c):
        dados = super()._corpo_criacao(c)
        restante = int((self.autorizacao.fim - timezone.now()).total_seconds())
        if restante < 60:
            raise ErroOrders("FIN05_JANELA_FECHADA")
        dados["expiration_time"] = f"PT{restante}S"
        online = dados["config"]["online"]
        for campo in ("success_url", "failure_url", "pending_url"):
            online[campo] = self.autorizacao.retorno()
        online["auto_return"] = "all"
        online["allowed_user_type"] = "account_only"
        return dados

    def criar_sessao(self, c):
        fora_de_transacao()
        self.validar_contexto(c)
        with transaction.atomic():
            pedido, _, t = bloquear_tentativa(c.tentativa_id)
            self.validar_pedido(pedido)
            d = t.despachos_financeiros.select_for_update().get(operacao="criar")
            if (pedido.cancelamento_solicitado or contexto(t) != c or d.estado != "enviando"
                    or d.tentativas != 1 or not d.lease_ate or d.lease_ate <= timezone.now()
                    or t.registros_financeiros.filter(dados__codigo="FIN05_POST_RESERVADO").exists()):
                raise ErroOrders("FIN05_POST_NAO_AUTORIZADO")
            registrar(t, "auditoria", {"codigo": "FIN05_POST_RESERVADO", "autorizacao": self.autorizacao.registro_painel_teste})
        return super().criar_sessao(c)

    def _sessao(self, dados, c, *, esperado=None, exigir_url=False):
        sessao = super()._sessao(dados, c, esperado=esperado, exigir_url=exigir_url)
        url = sessao.checkout_url
        if url:
            destino = urlsplit(url)
            if destino.path != "/checkout/v1/redirect" or parse_qs(destino.query, keep_blank_values=True) != {
                "order_id": [sessao.recurso.identificador],
            }:
                raise ErroOrders("ORDERS_URL_INVALIDA")
            if (dados.get("status"), dados.get("status_detail")) == ("created", "created") and centavos(dados.get("total_paid_amount")) == 0:
                with transaction.atomic():
                    _, _, t = bloquear_tentativa(c.tentativa_id)
                    registrar(t, "auditoria", {"codigo": "FIN05_REDIRECT_VALIDADO", "order": sessao.recurso.identificador})
        return sessao

    def tentativa(self):
        p = self.proveniencia
        return TentativaPagamento.objects.select_related("obrigacao").filter(
            pedido_id=self.autorizacao.pedido_id, obrigacao__pagadora_id=self.autorizacao.compradora_id,
            modo=self.modo, ambiente=p.ambiente.value, provedor=p.provedor.value,
            conta_recebedora_ref=p.conta_recebedora_ref, aplicacao_ref=p.aplicacao_ref, finalidade="material",
        ).first()

    def interromper(self, t, codigo):
        with transaction.atomic():
            _, _, bloqueada = bloquear_tentativa(t.pk)
            registrar(bloqueada, "auditoria", {"codigo": "FIN05_SYNC_DIVERGENTE", "motivo": codigo})

    def _eventos(self, t):
        return EventoWebhook.objects.filter(
            financeiro_versao=2, modo=self.modo, provedor=t.provedor, ambiente=t.ambiente,
            aplicacao_ref=t.aplicacao_ref, conta_recebedora_ref=t.conta_recebedora_ref,
            referencia_externa=t.referencia_externa,
        )

    def notificacao_recebida(self, t):
        return self._eventos(t).exists()

    def _aguardar(self, t, erro):
        if t is not None and erro.aguardar_segundos:
            ate = timezone.now() + timedelta(seconds=erro.aguardar_segundos)
            t.despachos_financeiros.filter(operacao="criar").filter(
                Q(proxima_tentativa_em__isnull=True) | Q(proxima_tentativa_em__lt=ate),
            ).update(proxima_tentativa_em=ate)

    def consultar_evento(self, notificacao):
        try:
            return super().consultar_evento(notificacao)
        except ErroOrders as erro:
            self._aguardar(self.tentativa(), erro)
            raise

    def receber_webhook(self, cabecalhos, parametros, corpo, *, agora=None):
        fora_de_transacao()
        self.validar_ensaio()
        sinal = verificar_notificacao(cabecalhos, parametros, corpo, self.configuracao.segredo_webhook, agora=agora)
        t = self.tentativa()
        if (t is None or not sinal.recurso_id.startswith("ORDTST")
                or not t.registros_financeiros.filter(dados__codigo="FIN05_POST_RESERVADO").exists()):
            raise ErroOrders("EVENTO_ORFAO")
        c = contexto(t)
        vinculado = self._order_vinculada(c)
        if vinculado and vinculado != sinal.recurso_id:
            raise ErroOrders("ORDERS_RECURSO_DIVERGENTE")
        if json_limitado(corpo).get("live_mode") is True:
            self.interromper(t, "FIN05_AMBIENTE_DIVERGENTE")
            raise ErroOrders("FIN05_AMBIENTE_DIVERGENTE")
        recurso = RecursoFinanceiro(TipoRecursoFinanceiro.ORDER, sinal.recurso_id, self.proveniencia)
        return receber_notificacao(NotificacaoFinanceira(sinal.evento_id, recurso),
                                   referencia_externa=t.referencia_externa, adapter=self)

    def sincronizar(self, t):
        fora_de_transacao()
        c = contexto(t)
        self.validar_contexto(c)
        with transaction.atomic():
            _, _, t = bloquear_tentativa(t.pk)
            if t.registros_financeiros.filter(dados__codigo="FIN05_SYNC_DIVERGENTE").exists():
                raise ErroOrders("FIN05_ENSAIO_INTERROMPIDO")
            ciclos = t.registros_financeiros.filter(dados__codigo="FIN05_CONSULTA_RESERVADA")
            if ciclos.count() >= 3:
                raise ErroOrders("FIN05_LIMITE_CONSULTAS")
            d = t.despachos_financeiros.get(operacao="criar")
            if not d.tentativas or (d.lease_ate and d.lease_ate > timezone.now()):
                raise ErroOrders("AGUARDAR_RETRY")
            if d.proxima_tentativa_em and d.proxima_tentativa_em > timezone.now():
                raise ErroOrders("AGUARDAR_RETRY")
            anterior = ciclos.order_by("-criado_em").first()
            if anterior and anterior.criado_em + timedelta(seconds=60) > timezone.now():
                raise ErroOrders("AGUARDAR_RETRY")
            registrar(t, "auditoria", {"codigo": "FIN05_CONSULTA_RESERVADA", "numero": ciclos.count() + 1})
        evento = self._eventos(t).filter(
            processado=False, estado__in=("recebido", "pendente", "orfao"),
        ).order_by("-recebido_em").first()
        try:
            if evento:
                resultado = processar_notificacao(evento.pk, self)
                if resultado.codigo_erro and resultado.codigo_erro != "CONCILIACAO_PENDENTE":
                    raise ErroOrders(resultado.codigo_erro)
                return
            from ..conciliacao import conciliar_consulta, guardar_sessao
            if not self._order_vinculada(c):
                guardar_sessao(t.pk, self.recuperar_sessao(c))
            conciliar_consulta(t.pk, self.consultar(c))
        except ErroOrders as erro:
            if erro.codigo not in RECUPERAVEIS:
                self.interromper(t, erro.codigo)
            self._aguardar(t, erro)
            raise
