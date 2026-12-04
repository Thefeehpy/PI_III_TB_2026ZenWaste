"""Aciona o ensaio oficial somente após a verificação do cluster pelo executor."""

from datetime import datetime
from getpass import getpass, GetPassWarning
from http.client import HTTPSConnection, HTTPException
import json
import logging
from secrets import token_urlsafe
import ssl
import sys
from warnings import catch_warnings, simplefilter
from urllib.parse import urlsplit
from uuid import UUID
from wsgiref.simple_server import WSGIRequestHandler, make_server

from django.core.wsgi import get_wsgi_application
from django.test import override_settings
from django.utils import timezone

from pedidos.models import Pedido
from pedidos.pagamentos.orders.adapter import ConfiguracaoOrders, identidade
from pedidos.pagamentos.orders.ensaio import AdapterOrdersEnsaio, AutorizacaoEnsaio, RECUPERAVEIS
from pedidos.pagamentos.orders.http import ErroOrders, json_limitado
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
    verificacao = dados.get("verificacao_unica_orders_autorizada", False)
    confirmada = dados.get("credencial_teste_orders_confirmada")
    if (set(dados) - {"verificacao_unica_orders_autorizada"} != campos
            or type(verificacao) is not bool or type(confirmada) is not bool or verificacao == confirmada
            or any(not isinstance(dados[k], str) for k in campos - {"credencial_teste_orders_confirmada"})):
        raise ValueError("Manifesto exige autorização de verificação única ou confirmação anterior da credencial.")
    autorizacao = AutorizacaoEnsaio(
        UUID(dados["pedido_id"]), dados["compradora_id"], dados["conta_compradora_teste"],
        dados["origem_zenwaste"], datetime.fromisoformat(dados["inicio"]), datetime.fromisoformat(dados["fim"]),
        dados["registro_painel_teste"],
    )
    return autorizacao, dados


def conferir_recebedora(configuracao):
    """Leitura autenticada da conta, sem enviar dados de pedido ou registrar o corpo."""
    conexao = HTTPSConnection("api.mercadolibre.com", port=443, timeout=8, context=ssl.create_default_context())
    try:
        conexao.request("GET", "/users/me", headers={"Authorization": "Bearer " + configuracao.token,
                                                       "Accept": "application/json"})
        resposta = conexao.getresponse()
        if resposta.status != 200:
            raise ErroOrders("FIN05_IDENTIDADE_RECEBEDORA_INDISPONIVEL")
        conta = json_limitado(resposta.read(65_537))
        tags = conta.get("tags")
        if (identidade(conta.get("id")) != configuracao.conta_recebedora_ref or conta.get("site_id") != "MLB"
                or not isinstance(tags, list) or "test_user" not in tags):
            raise ErroOrders("FIN05_RECEBEDORA_TESTE_NAO_COMPROVADA")
    finally:
        conexao.close()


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
    verificacao = dados.get("verificacao_unica_orders_autorizada", False)
    resultado = manifesto.with_suffix(".resultado.json")
    if verificacao and (resultado.exists() or pedido.pagamentos.exists()):
        raise ValueError("A verificação exige a tentativa sintética ainda não utilizada.")
    with catch_warnings():
        simplefilter("error", GetPassWarning)
        configuracao = ConfiguracaoOrders(
            dados["vendedora_id"], dados["conta_recebedora_teste"], dados["aplicacao_id"],
            getpass("Access Token da aba Teste da aplicação indicada: "), getpass("Assinatura do webhook de Teste: "),
        )
    encerrado = False

    def observar(status, codigo):
        nonlocal encerrado
        with resultado.open("x", encoding="utf-8") as arquivo:
            json.dump({"horario": timezone.now().isoformat(), "status_http": status, "codigo": codigo,
                       "credencial_teste_orders_confirmada": status == 201}, arquivo)
        print(f"FIN05 POST /v1/orders {status} {codigo}", flush=True)
        encerrado = 400 <= status < 500 and status != 429

    adapter = AdapterOrdersEnsaio(
        configuracao, TransporteOrdersTLS(observar if verificacao else None), autorizacao,
    )
    adapter.validar_pedido(pedido)
    if verificacao:
        identidade_local = manifesto.with_suffix(".recebedora.json")
        try:
            conferir_recebedora(configuracao)
        except (ErroOrders, HTTPException, OSError) as erro:
            codigo = erro.codigo if isinstance(erro, ErroOrders) else "FIN05_IDENTIDADE_RECEBEDORA_INDISPONIVEL"
            identidade_local.write_text(json.dumps({"recebedora_teste_confirmada": False, "codigo": codigo}),
                                        encoding="utf-8")
            print(f"FIN05 {codigo}. Nenhum POST enviado.", flush=True)
            return
        identidade_local.write_text(json.dumps({"recebedora_teste_confirmada": True, "origem": "GET /users/me"}),
                                    encoding="utf-8")
        autorizacao.conferir_janela()
        print("FIN05 recebedora de teste conferida em GET /users/me. Aceitação Orders ainda pendente.", flush=True)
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
                while not encerrado and timezone.now() < autorizacao.fim:
                    servidor.handle_request()
                    if verificacao and not encerrado:
                        tentativa = adapter.tentativa()
                        if tentativa is None:
                            continue
                        despacho = tentativa.despachos_financeiros.get(operacao="criar")
                        if despacho.estado != "indeterminado":
                            continue
                        try:
                            adapter.sincronizar(tentativa)
                        except ErroOrders as erro:
                            if erro.codigo not in RECUPERAVEIS | {"AGUARDAR_RETRY", "FIN05_LIMITE_CONSULTAS"}:
                                encerrado = True
            except KeyboardInterrupt:
                pass
