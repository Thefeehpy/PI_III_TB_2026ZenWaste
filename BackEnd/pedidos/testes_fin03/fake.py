"""Servidor HTTP fictício em memória; fixtures inteiramente sintéticas."""
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import hmac
import json
from threading import RLock
from urllib.parse import parse_qs, urlsplit

from django.db import connection
from pedidos.pagamentos.orders.http import RespostaHTTP

TOKEN = "fixture-http-sem-credencial"
SEGREDO = "assinatura-sintetica-publica-fin03"
ORDER = "ORDTST000000000000000000000001"
PAYMENT = "PAYTST000000000000000000000001"


def fixture_order(referencia, valor="20.00", *, order=ORDER):
    return {"id": order, "type": "online", "processing_mode": "manual", "status": "created",
        "status_detail": "created", "external_reference": referencia, "total_amount": valor,
        "total_paid_amount": "0.00", "currency": "BRL", "country_code": "BRA", "user_id": "11111111",
        "integration_data": {"application_id": "22222222"},
        "checkout_url": "https://www.mercadopago.com.br/checkout/v1/redirect?order_id=" + order,
        "created_date": datetime.now(timezone.utc).isoformat(),
        "last_updated_date": datetime.now(timezone.utc).isoformat(), "transactions": {"payments": []},
        "payer": {"email": "pagadora@example.test"}, "client_token": "privado-sintetico-nao-propagar"}


def assinatura(order=ORDER, *, evento="evento-1", status="order.processed", ts=None):
    ts = str(int(datetime.now(timezone.utc).timestamp())) if ts is None else str(ts)
    request = "fixture-request-1"
    manifest = f"id:{order};request-id:{request};ts:{ts};"
    digest = hmac.new(SEGREDO.encode(), manifest.encode(), hashlib.sha256).hexdigest()
    headers = {"x-signature": f"ts={ts},v1={digest}", "x-request-id": request}
    query = {"data.id": order, "type": "order"}
    body = json.dumps({"type": "order", "id": evento, "action": status, "live_mode": True,
        "data": {"id": order, "status": "processed", "total_paid_amount": "999999.00"}}).encode()
    return headers, query, body


class HTTPOrdersFake:
    sem_rede = True

    def __init__(self):
        self.orders = {}
        self.chaves = {}
        self.chamadas = []
        self.perder_resposta = False
        self.respostas = []
        self.antes_http = None
        self.lock = RLock()

    def requisitar(self, metodo, url, *, cabecalhos, corpo, timeout, limite_bytes):
        assert not connection.in_atomic_block, "HTTP_DENTRO_DE_TRANSACAO"
        assert timeout == 10 and limite_bytes == 262144
        assert cabecalhos["Authorization"] == "Bearer " + TOKEN
        assert url.startswith("https://api.mercadopago.com/v1/orders")
        with self.lock:
            self.chamadas.append((metodo, url, deepcopy(cabecalhos), corpo))
            if self.antes_http:
                self.antes_http(metodo, url, corpo)
            if self.respostas:
                resposta = self.respostas.pop(0)
                if isinstance(resposta, Exception):
                    raise resposta
                return resposta
            partes = urlsplit(url)
            if metodo == "POST":
                dados = json.loads(corpo)
                chave = cabecalhos["X-Idempotency-Key"]
                if chave in self.chaves:
                    anterior, order = self.chaves[chave]
                    assert anterior == corpo, "CHAVE_COM_OUTRO_CORPO"
                else:
                    order = "ORDTST" + str(len(self.orders)+1).zfill(24)
                    self.orders[order] = fixture_order(dados["external_reference"], dados["total_amount"], order=order)
                    self.chaves[chave] = (corpo, order)
                if self.perder_resposta:
                    self.perder_resposta = False
                    raise TimeoutError("token e corpo privados sintéticos")
                return RespostaHTTP(201, json.dumps(self.orders[order]).encode())
            if partes.path == "/v1/orders":
                ref = parse_qs(partes.query)["external_reference"][0]
                encontrados = [o for o in self.orders.values() if o["external_reference"] == ref]
                return RespostaHTTP(200, json.dumps({"data": encontrados,
                    "paging": {"total": str(len(encontrados)), "total_pages": "1", "offset": "0", "limit": "100"}}).encode())
            order = partes.path.rsplit("/", 1)[1]
            return RespostaHTTP(200, json.dumps(self.orders[order]).encode()) if order in self.orders else RespostaHTTP(404, b"{}")

    def pagar(self, order):
        o = self.orders[order]
        o.update(status="processed", status_detail="accredited", total_paid_amount=o["total_amount"],
            last_updated_date=datetime.now(timezone.utc).isoformat())
        o["transactions"] = {"payments": [{"id": PAYMENT, "status": "processed", "status_detail": "accredited",
            "amount": o["total_amount"], "paid_amount": o["total_amount"]}]}
