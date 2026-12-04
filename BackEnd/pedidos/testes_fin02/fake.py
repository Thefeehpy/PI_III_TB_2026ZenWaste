"""PSP fictício durável INDEPENDENTE do PostgreSQL da aplicação.

SQLite representa exclusivamente o processo externo fake. Nenhum dado real,
rede, credencial ou caminho selecionado por usuário do produto.
"""
from datetime import datetime
from contextlib import contextmanager
import json
import os
import sqlite3
import uuid

from django.db import connection
from django.utils import timezone
from pedidos.financeiro import (AmbienteFinanceiro, ContextoFinanceiro, EstadoFinanceiro,
    FatoFinanceiroPosterior, FinalidadeFinanceira, ModoFinanceiro, NotificacaoFinanceira,
    ObrigacaoFinanceira, ObservacaoPagamento, ProvedorFinanceiro, ProvenienciaFinanceira,
    RecebedorAutorizado, RecursoFinanceiro, SessaoCheckout, SituacaoFinanceira, TipoRecursoFinanceiro)
from pedidos.pagamentos.contratos import ConsultaAdapter, RecursoMockDesconhecido, serializar


def reconstruir(d):
    o = d["obrigacao"]
    obrigacao = ObrigacaoFinanceira(o["pedido_id"], FinalidadeFinanceira(o["finalidade"]), o["empresa_pagadora_id"],
        o["empresa_recebedora_id"], o["valor_centavos"], o["moeda"])
    r = d["recebedor"]
    p = r["proveniencia"]
    prov = ProvenienciaFinanceira(ModoFinanceiro(p["modo"]), ProvedorFinanceiro(p["provedor"]),
        AmbienteFinanceiro(p["ambiente"]), p["conta_recebedora_ref"], p["aplicacao_ref"])
    return ContextoFinanceiro(obrigacao, RecebedorAutorizado(r["empresa_id"], FinalidadeFinanceira(r["finalidade"]), prov),
        d["tentativa_id"], d["referencia_externa"], d["chave_idempotencia"], datetime.fromisoformat(d["expira_em"]))


class PSPFakeDuravel:
    modo = "MOCK"
    sem_rede = True
    garantia_idempotencia = True

    def __init__(self, caminho):
        self.caminho = str(caminho)
        self.perder_resposta = False
        self.interromper = False
        self.antes_consulta = None
        with self._db() as db:
            db.execute("CREATE TABLE IF NOT EXISTS sessoes(ref TEXT PRIMARY KEY, contexto TEXT, payment TEXT UNIQUE, status TEXT, instante TEXT, revisao INTEGER, posteriores TEXT)")

    @contextmanager
    def _db(self):
        db = sqlite3.connect(self.caminho, timeout=10)
        try:
            with db:
                yield db
        finally:
            db.close()

    def _fora(self):
        assert not connection.in_atomic_block, "ADAPTER_DENTRO_DE_TRANSACAO"

    def _ler(self, ref):
        with self._db() as db:
            r = db.execute("SELECT * FROM sessoes WHERE ref=?", (ref,)).fetchone()
        if r is None:
            raise RecursoMockDesconhecido()
        return r

    def _sessao(self, c, r):
        assert reconstruir(json.loads(r[1])) == c
        recurso = RecursoFinanceiro(TipoRecursoFinanceiro.SESSAO, "sess-" + r[0], c.recebedor.proveniencia)
        return SessaoCheckout(EstadoFinanceiro(c, SituacaoFinanceira(r[3]), "mock"), recurso)

    def criar_sessao(self, c):
        self._fora()
        # Verificar a intenção/lease COMMITADA antes do efeito no PSP fake.
        from pedidos.models import DespachoPagamento
        assert DespachoPagamento.objects.filter(tentativa_id=c.tentativa_id, operacao="criar", estado="enviando").exists()
        with self._db() as db:
            db.execute("INSERT OR IGNORE INTO sessoes VALUES (?,?,?,?,?,?,?)", (c.referencia_externa,
                json.dumps(serializar(c)), "pay-" + uuid.uuid4().hex, "pendente", timezone.now().isoformat(), 1, "[]"))
        if self.interromper:
            os._exit(77)  # Interrupção real depois do commit EXTERNO, antes da resposta.
        if self.perder_resposta:
            self.perder_resposta = False
            raise TimeoutError("detalhe externo privado não deve ser persistido")
        return self._sessao(c, self._ler(c.referencia_externa))

    def recuperar_sessao(self, c):
        self._fora()
        return self._sessao(c, self._ler(c.referencia_externa))

    def cancelar_sessao(self, c):
        self._fora()
        r = self._ler(c.referencia_externa)
        original = reconstruir(json.loads(r[1]))
        assert original == c, "CONTEXTO_DA_CONSULTA_DIVERGENTE"
        if r[3] != "confirmado":
            self.definir(c, "cancelado")
        return self.recuperar_sessao(c)

    def definir(self, c, status, *, instante=None, posteriores=()):
        with self._db() as db:
            db.execute("UPDATE sessoes SET status=?, instante=?, revisao=revisao+1, posteriores=? WHERE ref=?",
                (status, (instante or timezone.now()).isoformat(), json.dumps(list(posteriores)), c.referencia_externa))

    def consultar(self, c):
        self._fora()
        if self.antes_consulta:
            self.antes_consulta()
        r = self._ler(c.referencia_externa)
        original = reconstruir(json.loads(r[1]))
        assert original == c, "CONTEXTO_DA_CONSULTA_DIVERGENTE"
        recurso = RecursoFinanceiro(TipoRecursoFinanceiro.PAYMENT, r[2], c.recebedor.proveniencia)
        obs = ObservacaoPagamento(c.correlacao, recurso, SituacaoFinanceira(r[3]), r[3], c.obrigacao.moeda,
            c.obrigacao.valor_centavos, datetime.fromisoformat(r[4]))
        posteriores = tuple(FatoFinanceiroPosterior(RecursoFinanceiro(TipoRecursoFinanceiro(p["tipo"]), p["id"],
            c.recebedor.proveniencia), recurso, "BRL", p["valor"]) for p in json.loads(r[6]))
        return ConsultaAdapter(obs, posteriores, r[5], True, pagadora_id=original.obrigacao.empresa_pagadora_id)

    def notificacao(self, c, *, evento="evento-fake", tipo=None):
        q = self.consultar(c)
        recurso = q.observacao.recurso if tipo is None else q.posteriores[tipo].recurso
        return NotificacaoFinanceira(evento, recurso)

    def consultar_evento(self, n):
        self._fora()
        with self._db() as db:
            rows = db.execute("SELECT * FROM sessoes").fetchall()
        for r in rows:
            c = reconstruir(json.loads(r[1]))
            q = self.consultar(c)
            if n.recurso in (q.observacao.recurso, *(p.recurso for p in q.posteriores)):
                from dataclasses import replace
                return replace(q, recurso_origem=n.recurso)
        raise RecursoMockDesconhecido()

    def quantidade_sessoes(self):
        with self._db() as db:
            return db.execute("SELECT count(*) FROM sessoes").fetchone()[0]
