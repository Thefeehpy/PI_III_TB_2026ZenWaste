"""Adapter Checkout Pro online/manual. Sem transporte real ou ativação pública.

Os campos publicados não bastam para atestar pagadora/ambiente/completude.
Mesmo uma order processed/accredited retorna pendências explícitas à FIN-02.
"""
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import re
from urllib.parse import parse_qs, urlencode, urlsplit
import uuid

from pedidos.financeiro import (AmbienteFinanceiro, ContextoFinanceiro, EstadoFinanceiro,
    FinalidadeFinanceira, ModoFinanceiro, NotificacaoFinanceira, ObservacaoPagamento,
    ProvedorFinanceiro, ProvenienciaFinanceira, RecursoFinanceiro, SessaoCheckout,
    SituacaoConciliacao, SituacaoFinanceira, TipoRecursoFinanceiro)
from ..contratos import ConsultaAdapter, fora_de_transacao, identificador
from .assinatura import id_order, verificar_notificacao
from .http import ClienteOrders, ErroOrders, ORIGEM_API


def identidade(valor):
    if type(valor) is int:
        valor = str(valor)
    if not isinstance(valor, str) or not re.fullmatch(r"[1-9][0-9]{0,127}", valor):
        raise ErroOrders("ORDERS_IDENTIDADE_INVALIDA")
    return valor


def centavos(valor):
    if not isinstance(valor, str) or not re.fullmatch(r"[0-9]{1,12}(?:\.[0-9]{1,2})?", valor):
        raise ErroOrders("ORDERS_MONTANTE_INVALIDO")
    return int(Decimal(valor) * 100)


def instante(valor):
    try:
        if not isinstance(valor, str) or len(valor) > 64:
            raise ValueError()
        data = datetime.fromisoformat(valor.replace("Z", "+00:00"))
        if data.utcoffset() is None:
            raise ValueError()
        return data.astimezone(timezone.utc)
    except (ValueError, OverflowError):
        raise ErroOrders("ORDERS_DATA_INVALIDA") from None


def validar_chave(chave):
    try:
        if not isinstance(chave, str) or str(uuid.UUID(chave)) != chave:
            raise ValueError()
    except (ValueError, AttributeError):
        raise ErroOrders("ORDERS_CHAVE_UUID_INVALIDA") from None


@dataclass(frozen=True)
class ConfiguracaoOrders:
    empresa_recebedora_id: str
    conta_recebedora_ref: str
    aplicacao_ref: str
    token: str = field(repr=False)
    segredo_webhook: str = field(repr=False)
    origem_api: str = ORIGEM_API

    def __post_init__(self):
        identificador(self.empresa_recebedora_id)
        identidade(self.conta_recebedora_ref)
        identidade(self.aplicacao_ref)
        if not isinstance(self.segredo_webhook, str) or not 16 <= len(self.segredo_webhook) <= 4096:
            raise ErroOrders("ORDERS_CONFIGURACAO_INVALIDA")

    @property
    def proveniencia(self):
        return ProvenienciaFinanceira(ModoFinanceiro.MERCADO_PAGO_HOMOLOG, ProvedorFinanceiro.MERCADO_PAGO,
            AmbienteFinanceiro.HOMOLOGACAO, self.conta_recebedora_ref, self.aplicacao_ref)


class AdapterOrdersSimulado:
    modo = "MERCADO_PAGO_HOMOLOG"
    garantia_idempotencia = True

    def __init__(self, configuracao, transporte, *, resolver_contexto=None, resolver_order=None):
        if not isinstance(configuracao, ConfiguracaoOrders):
            raise ErroOrders("ORDERS_CONFIGURACAO_INVALIDA")
        self.configuracao = configuracao
        self.cliente = ClienteOrders(transporte, configuracao.token, origem=configuracao.origem_api)
        self._resolver_contexto = resolver_contexto
        self._resolver_order = resolver_order

    @property
    def sem_rede(self):
        return getattr(self.cliente.transporte, "sem_rede", None) is True

    @property
    def proveniencia(self):
        return self.configuracao.proveniencia

    def validar_contexto(self, contexto):
        if (not isinstance(contexto, ContextoFinanceiro) or contexto.recebedor.proveniencia != self.proveniencia
                or contexto.obrigacao.finalidade is not FinalidadeFinanceira.MATERIAL
                or contexto.obrigacao.moeda != "BRL"
                or contexto.recebedor.empresa_id != self.configuracao.empresa_recebedora_id):
            raise ErroOrders("ORDERS_CONTEXTO_DIVERGENTE")
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", contexto.referencia_externa):
            raise ErroOrders("ORDERS_REFERENCIA_INVALIDA")

    def _validar(self, dados, c, *, esperado=None):
        self.validar_contexto(c)
        order = id_order(dados.get("id"))
        if esperado is not None and order != esperado:
            raise ErroOrders("ORDERS_RECURSO_DIVERGENTE")
        if dados.get("type") != "online" or dados.get("processing_mode") != "manual":
            raise ErroOrders("ORDERS_VARIANTE_DIVERGENTE")
        if dados.get("external_reference") != c.referencia_externa:
            raise ErroOrders("ORDERS_REFERENCIA_DIVERGENTE")
        if dados.get("currency") != "BRL":
            raise ErroOrders("ORDERS_MOEDA_DIVERGENTE")
        if centavos(dados.get("total_amount")) != c.obrigacao.valor_centavos:
            raise ErroOrders("ORDERS_VALOR_DIVERGENTE")
        if identidade(dados.get("user_id")) != self.configuracao.conta_recebedora_ref:
            raise ErroOrders("ORDERS_RECEBEDORA_DIVERGENTE")
        integracao = dados.get("integration_data")
        if not isinstance(integracao, dict) or identidade(integracao.get("application_id")) != self.configuracao.aplicacao_ref:
            raise ErroOrders("ORDERS_APLICACAO_DIVERGENTE")
        if "live_mode" in dados and dados["live_mode"] is not False:
            raise ErroOrders("ORDERS_AMBIENTE_DIVERGENTE")
        if dados.get("country_code", "BRA") != "BRA":
            raise ErroOrders("ORDERS_PAIS_DIVERGENTE")
        return order

    def _sessao(self, dados, c, *, esperado=None, exigir_url=False):
        order = self._validar(dados, c, esperado=esperado)
        url = dados.get("checkout_url")
        if url is None and exigir_url:
            raise ErroOrders("ORDERS_URL_AUSENTE")
        if url is not None:
            if not isinstance(url, str) or len(url) > 4096:
                raise ErroOrders("ORDERS_URL_INVALIDA")
            try:
                partes = urlsplit(url)
                permitido = (partes.scheme == "https" and partes.hostname == "www.mercadopago.com.br"
                    and partes.port in (None, 443) and not partes.username and not partes.password
                    and not partes.fragment and partes.path.startswith("/checkout/")
                    and parse_qs(partes.query).get("order_id") == [order])
            except ValueError:
                permitido = False
            if not permitido:
                raise ErroOrders("ORDERS_URL_INVALIDA")
        estado = EstadoFinanceiro(c, SituacaoFinanceira.SESSAO_CRIADA, "orders_sessao")
        return SessaoCheckout(estado, RecursoFinanceiro(TipoRecursoFinanceiro.ORDER, order, self.proveniencia), url)

    def _corpo_criacao(self, contexto):
        valor = format(Decimal(contexto.obrigacao.valor_centavos) / 100, ".2f")
        return {"type": "online", "processing_mode": "manual", "total_amount": valor,
            "external_reference": contexto.referencia_externa,
            "items": [{"title": "Lote de material ZenWaste", "quantity": 1, "unit_price": valor}],
            "config": {"online": {"retries": {"allowed": False}}}}

    def criar_sessao(self, contexto):
        fora_de_transacao()
        self.validar_contexto(contexto)
        validar_chave(contexto.chave_idempotencia)
        dados = self._corpo_criacao(contexto)
        resposta = self.cliente.executar("POST", "/v1/orders", dados=dados, chave=contexto.chave_idempotencia)
        return self._sessao(resposta, contexto, exigir_url=True)

    def _order_vinculada(self, c):
        if self._resolver_order is not None:
            return self._resolver_order(c)
        from pedidos.models import RecursoPagamento
        ids = list(RecursoPagamento.objects.filter(tentativa_id=c.tentativa_id, tipo="order",
            provedor="mercado_pago", ambiente="homologacao", conta_recebedora_ref=self.configuracao.conta_recebedora_ref,
            aplicacao_ref=self.configuracao.aplicacao_ref).values_list("identificador", flat=True)[:2])
        if len(ids) > 1:
            raise ErroOrders("ORDERS_RECURSOS_CONFLITANTES")
        return ids[0] if ids else None

    def _buscar(self, c):
        # Janela estável derivada do contexto, nunca do relógio de cada retry.
        parametros = {"external_reference": c.referencia_externa,
            "begin_date": (c.expira_em-timedelta(days=7)).isoformat(),
            "end_date": (c.expira_em+timedelta(days=1)).isoformat(), "limit": "100"}
        resultado = self.cliente.executar("GET", "/v1/orders?" + urlencode(parametros))
        encontrados = resultado.get("data")
        if not isinstance(encontrados, list) or len(encontrados) != 1:
            raise ErroOrders("ORDERS_RECUPERACAO_PENDENTE")
        paging = resultado.get("paging")
        if (not isinstance(paging, dict) or str(paging.get("total")) != "1"
                or str(paging.get("total_pages", "1")) != "1" or str(paging.get("offset", "0")) != "0"):
            raise ErroOrders("ORDERS_BUSCA_INCOMPLETA")
        if not isinstance(encontrados[0], dict):
            raise ErroOrders("ORDERS_RESPOSTA_INVALIDA")
        order = self._validar(encontrados[0], c)
        dados = self._obter(order)
        self._validar(dados, c, esperado=order)
        return dados

    def _obter(self, order):
        return self.cliente.executar("GET", "/v1/orders/" + id_order(order))

    def recuperar_sessao(self, contexto):
        fora_de_transacao()
        self.validar_contexto(contexto)
        order = self._order_vinculada(contexto)
        dados = self._obter(order) if order else self._buscar(contexto)
        return self._sessao(dados, contexto, esperado=order)

    def _consulta(self, dados, c, *, esperado):
        order = self._validar(dados, c, esperado=esperado)
        atualizado = instante(dados.get("last_updated_date"))
        status = (dados.get("status"), dados.get("status_detail"))
        if any(not isinstance(v, str) or not 1 <= len(v) <= 64 for v in status):
            raise ErroOrders("ORDERS_ESTADO_INVALIDO")
        situacao = {("created", "created"): SituacaoFinanceira.SESSAO_CRIADA,
            ("processing", "in_process"): SituacaoFinanceira.PROCESSANDO,
            ("processing", "pending_review_manual"): SituacaoFinanceira.PROCESSANDO,
            ("action_required", "waiting_capture"): SituacaoFinanceira.PENDENTE,
            ("canceled", "canceled"): SituacaoFinanceira.CANCELADO}.get(status, SituacaoFinanceira.INDETERMINADO)
        if status[0] == "failed" and status[1] in {"bad_filled_card_data", "card_disabled", "insufficient_amount",
                "amount_limit_exceeded", "invalid_installments", "processing_error"}:
            situacao = SituacaoFinanceira.REJEITADO
        total_pago = centavos(dados.get("total_paid_amount"))
        recurso = RecursoFinanceiro(TipoRecursoFinanceiro.ORDER, order, self.proveniencia)
        if status == ("processed", "accredited"):
            transacoes = dados.get("transactions")
            pagamentos = transacoes.get("payments") if isinstance(transacoes, dict) else None
            if not isinstance(pagamentos, list) or len(pagamentos) != 1 or not isinstance(pagamentos[0], dict):
                raise ErroOrders("ORDERS_PAGAMENTOS_INDETERMINADOS")
            pagamento = pagamentos[0]
            if (pagamento.get("status"), pagamento.get("status_detail")) != ("processed", "accredited"):
                raise ErroOrders("ORDERS_PAGAMENTO_NAO_CONFIRMADO")
            if (centavos(pagamento.get("paid_amount")) != c.obrigacao.valor_centavos
                    or centavos(pagamento.get("amount")) != c.obrigacao.valor_centavos or total_pago != c.obrigacao.valor_centavos):
                raise ErroOrders("ORDERS_VALOR_PAGO_DIVERGENTE")
            payment_id = pagamento.get("id")
            if not isinstance(payment_id, str) or not re.fullmatch(r"PAY[A-Za-z0-9]{8,100}", payment_id):
                raise ErroOrders("ORDERS_PAYMENT_INVALIDO")
            recurso = RecursoFinanceiro(TipoRecursoFinanceiro.PAYMENT, payment_id, self.proveniencia)
            situacao = SituacaoFinanceira.CONFIRMADO
        elif total_pago != 0:
            situacao = SituacaoFinanceira.INDETERMINADO
        origem = RecursoFinanceiro(TipoRecursoFinanceiro.ORDER, order, self.proveniencia)
        # last_updated_date não prova data de liquidação ou completude de eventos.
        delta = atualizado - datetime(1970, 1, 1, tzinfo=timezone.utc)
        revisao = (delta.days * 86400 + delta.seconds) * 1_000_000 + delta.microseconds
        observacao = ObservacaoPagamento(c.correlacao, recurso, situacao, "orders_consultado", "BRL",
            c.obrigacao.valor_centavos, atualizado)
        return ConsultaAdapter(observacao, revisao=revisao, completo=False, recurso_origem=origem,
            pagadora_id="", pendencias=("PAGADORA_NAO_COMPROVADA", "AMBIENTE_A_CONFIRMAR_FIN05", "COMPLETUDE_NAO_COMPROVADA"))

    def consultar(self, contexto):
        fora_de_transacao()
        self.validar_contexto(contexto)
        order = self._order_vinculada(contexto)
        dados = self._obter(order) if order else self._buscar(contexto)
        return self._consulta(dados, contexto, esperado=order or dados.get("id"))

    def consultar_evento(self, notificacao):
        fora_de_transacao()
        if (not isinstance(notificacao, NotificacaoFinanceira) or notificacao.recurso.proveniencia != self.proveniencia
                or notificacao.recurso.tipo is not TipoRecursoFinanceiro.ORDER):
            raise ErroOrders("ORDERS_NOTIFICACAO_DIVERGENTE")
        order = id_order(notificacao.recurso.identificador)
        dados = self._obter(order)
        referencia = dados.get("external_reference")
        if self._resolver_contexto is not None:
            c = self._resolver_contexto(referencia)
        else:
            from pedidos.models import TentativaPagamento
            from ..contratos import contexto
            t = TentativaPagamento.objects.select_related("obrigacao").filter(referencia_externa=referencia,
                modo=self.modo, provedor="mercado_pago", ambiente="homologacao",
                conta_recebedora_ref=self.configuracao.conta_recebedora_ref, aplicacao_ref=self.configuracao.aplicacao_ref).first()
            c = contexto(t) if t else None
        if c is None:
            raise ErroOrders("EVENTO_ORFAO")
        return self._consulta(dados, c, esperado=order)

    def receber_webhook(self, cabecalhos, parametros, corpo, *, agora=None):
        fora_de_transacao()
        sinal = verificar_notificacao(cabecalhos, parametros, corpo, self.configuracao.segredo_webhook, agora=agora)
        from ..inbox import receber_notificacao
        recurso = RecursoFinanceiro(TipoRecursoFinanceiro.ORDER, sinal.recurso_id, self.proveniencia)
        return receber_notificacao(NotificacaoFinanceira(sinal.evento_id, recurso), adapter=self)

    def consultar_situacao(self, contexto):
        self.consultar(contexto)
        return EstadoFinanceiro(contexto, SituacaoFinanceira.INDETERMINADO, "orders_evidencia_incompleta",
            SituacaoConciliacao.INDETERMINADO)

    def cancelar_sessao(self, contexto):
        raise ErroOrders("FIN03_CANCELAMENTO_FORA_DO_ESCOPO")
