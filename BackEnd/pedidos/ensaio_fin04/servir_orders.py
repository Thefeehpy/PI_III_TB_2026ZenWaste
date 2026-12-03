"""Aciona o ensaio oficial somente após a verificação do cluster pelo executor."""

from datetime import datetime
from getpass import getpass
import logging
from secrets import token_urlsafe
import sys
from urllib.parse import urlsplit
from uuid import UUID
from wsgiref.simple_server import WSGIRequestHandler, make_server

from django.core.wsgi import get_wsgi_application
from django.test import override_settings
from django.utils import timezone

from pedidos.models import Pedido
from pedidos.pagamentos.orders.adapter import ConfiguracaoOrders
from pedidos.pagamentos.orders.ensaio import AdapterOrdersEnsaio, AutorizacaoEnsaio
from pedidos.pagamentos.orders.http import json_limitado
from pedidos.pagamentos.orders.tls import TransporteOrdersTLS


class RequisicaoSemLog(WSGIRequestHandler):
    def log_message(self, formato, *argumentos):
        # A URL pode conter a referência do provedor. O diagnóstico da aplicação é sanitizado.
        pass


def ler_autorizacao(caminho):
    with caminho.open("rb") as arquivo:
        conteudo = arquivo.read(8193)
    if len(conteudo) > 8192:
        raise ValueError("Manifesto de ensaio acima do limite.")
    dados = json_limitado(conteudo)
    campos = {
        "pedido_id", "compradora_id", "vendedora_id", "conta_compradora_teste", "conta_recebedora_teste",
        "aplicacao_id", "origem_zenwaste", "inicio", "fim", "registro_painel_teste", "credencial_teste_orders_confirmada",
    }
    if (set(dados) != campos or dados["credencial_teste_orders_confirmada"] is not True
            or any(not isinstance(dados[k], str) for k in campos - {"credencial_teste_orders_confirmada"})):
        raise ValueError("Manifesto não comprova credencial de teste autorizada para Orders.")
    autorizacao = AutorizacaoEnsaio(
        UUID(dados["pedido_id"]), dados["compradora_id"], dados["conta_compradora_teste"],
        dados["origem_zenwaste"], datetime.fromisoformat(dados["inicio"]), datetime.fromisoformat(dados["fim"]),
        dados["registro_painel_teste"],
    )
    return autorizacao, dados


def servir(manifesto, porta):
    autorizacao, dados = ler_autorizacao(manifesto)
    autorizacao.conferir_janela()
    pedido = Pedido.objects.filter(
        pk=autorizacao.pedido_id, empresa_compradora_id=autorizacao.compradora_id,
        empresa_compradora__ativo=True, anuncio__produto__empresa_id=dados["vendedora_id"],
        anuncio__produto__empresa__ativo=True,
    ).first()
    if pedido is None or pedido.reserva_expira_em < autorizacao.fim:
        raise ValueError("O pedido ou a reserva não correspondem à autorização do ensaio.")
    if not sys.stdin.isatty():
        raise RuntimeError("O ensaio requer entrada local mascarada de credenciais.")
    configuracao = ConfiguracaoOrders(
        dados["vendedora_id"], dados["conta_recebedora_teste"], dados["aplicacao_id"],
        getpass("Access Token autorizado da aba Teste: "), getpass("Assinatura do webhook de teste: "),
    )
    adapter = AdapterOrdersEnsaio(configuracao, TransporteOrdersTLS(), autorizacao)
    adapter.validar_pedido(pedido)
    # O gateway local deve sobrescrever X-Forwarded-Proto e filtrar os caminhos públicos.
    host = urlsplit(autorizacao.origem_zenwaste).hostname
    with override_settings(
        DEBUG=False, SECRET_KEY=token_urlsafe(48), ALLOWED_HOSTS=[host],
        SECURE_PROXY_SSL_HEADER=("HTTP_X_FORWARDED_PROTO", "https"),
        ROOT_URLCONF="pedidos.pagamentos.orders.rotas_ensaio", FIN05_ORDERS_ENSAIO=adapter,
        INTEGRACAO_PAGAMENTO="disabled", SEGREDO_NOTIFICACAO_PAGAMENTO="", MIDDLEWARE=[],
    ):
        logging.getLogger("django.request").disabled = True
        logging.getLogger("fin05").setLevel(logging.INFO)
        logging.getLogger("fin05").addHandler(logging.StreamHandler())
        with make_server("127.0.0.1", porta, get_wsgi_application(), handler_class=RequisicaoSemLog) as servidor:
            servidor.timeout = 1
            print("Servidor Orders de teste pronto no loopback. Exposição depende do gateway autorizado.", flush=True)
            try:
                while timezone.now() < autorizacao.fim:
                    servidor.handle_request()
            except KeyboardInterrupt:
                pass
