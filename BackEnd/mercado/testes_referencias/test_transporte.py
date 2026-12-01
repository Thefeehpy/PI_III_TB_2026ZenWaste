from email.message import Message
from io import BytesIO
import ssl
from unittest.mock import Mock, patch
from urllib.error import URLError

from django.test import SimpleTestCase

from mercado.referencias.contratos import FalhaImportacao
from mercado.referencias.fontes import PINK, PINK_URL, PTAX
from mercado.referencias.transporte import baixar, SemRedirecionamento, url_fonte


class TransporteTestes(SimpleTestCase):
    def resposta(self, conteudo=b"sintetico", mime="application/json", tamanho=None):
        resposta = BytesIO(conteudo)
        resposta.status = 200
        resposta.headers = Message()
        resposta.headers["Content-Type"] = mime
        if tamanho:
            resposta.headers["Content-Length"] = tamanho
        return resposta

    def test_allowlist_sem_url_usuario(self):
        self.assertEqual(url_fonte(PINK, {}), PINK_URL)
        for fonte, parametros in (("http://127.0.0.1", {}), (PINK, {"url": "https://exemplo.test"}),
                                   (PTAX, {"inicio": "2026-01-01", "fim": "2026-03-01"}),
                                   (PTAX, {"inicio": "invalido", "fim": "2026-01-01"})):
            with self.subTest(fonte=fonte), self.assertRaises(FalhaImportacao):
                url_fonte(fonte, parametros)

    def test_t13_redirecionamento_recusado(self):
        with self.assertRaisesMessage(FalhaImportacao, "REDIRECIONAMENTO_RECUSADO"):
            SemRedirecionamento().redirect_request(None, None, 302, "", {}, "http://127.0.0.1")

    def test_t13_orcamento_total_de_download(self):
        cliente = Mock()
        cliente.open.return_value = self.resposta()
        with patch("mercado.referencias.transporte.build_opener", return_value=cliente), \
                patch("mercado.referencias.transporte.time.monotonic", side_effect=[0, 46]), \
                self.assertRaisesMessage(FalhaImportacao, "TIMEOUT"):
            baixar(PTAX, {"inicio": "2026-05-01", "fim": "2026-05-02"})

    def test_tls_padrao_timeout_sem_credenciais(self):
        cliente = Mock()
        cliente.open.return_value = self.resposta()
        with patch("mercado.referencias.transporte.build_opener", return_value=cliente) as construir:
            self.assertEqual(baixar(PTAX, {"inicio": "2026-05-01", "fim": "2026-05-02"}), b"sintetico")
        request = cliente.open.call_args.args[0]
        self.assertTrue(request.full_url.startswith("https://olinda.bcb.gov.br/"))
        self.assertNotIn("Authorization", request.headers)
        self.assertEqual(cliente.open.call_args.kwargs["timeout"], 15)
        proxy, https, _ = construir.call_args.args
        self.assertEqual(proxy.proxies, {})
        self.assertEqual(https._context.verify_mode, ssl.CERT_REQUIRED)
        self.assertTrue(https._context.check_hostname)

    def test_t13_html_tamanho_timeout_e_erro_sanitizado(self):
        for resposta in (self.resposta(mime="text/html"), self.resposta(tamanho="999999999"),
                         self.resposta(conteudo=b"x" * 100)):
            cliente = Mock()
            cliente.open.return_value = resposta
            with patch("mercado.referencias.transporte.build_opener", return_value=cliente), \
                    patch("mercado.referencias.transporte.LIMITE_BYTES", 50), self.assertRaises(FalhaImportacao):
                baixar(PTAX, {"inicio": "2026-05-01", "fim": "2026-05-02"})
        for erro in (TimeoutError("segredo"), URLError("segredo")):
            cliente = Mock()
            cliente.open.side_effect = erro
            with patch("mercado.referencias.transporte.build_opener", return_value=cliente):
                with self.assertRaises(FalhaImportacao) as falha:
                    baixar(PTAX, {"inicio": "2026-05-01", "fim": "2026-05-02"})
                self.assertNotIn("segredo", str(falha.exception))
