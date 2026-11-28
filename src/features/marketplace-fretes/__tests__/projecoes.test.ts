import { describe, expect, it } from "vitest";
import { comandosMkt, contratosMarketplace, type ContratoId, type ComandoMktId } from "../catalogo";
import { validarResposta, conferirRecibo } from "../projecoes";
import { municipiosDoRascunho, criarAdaptadorL01 } from "../compatibilidade-legada";
import * as d from "../dtos";
import { apresentarContagemPropostas, apresentarMoeda } from "@/features/auditoria-fretes/apresentacao-api";
import * as f from "./fixtures";

const clone = <T>(v: T): T => JSON.parse(JSON.stringify(v));
const transportadora = ["P01", "P03", "P07", "P08", "P09", "S04", "S05", "S06"];
describe("DTOs estritos por projeção — fixtures, sem backend implementado", () => {
  for (const id of Object.keys(contratosMarketplace) as ContratoId[]) {
    if (id === "L01") continue;
    it(`${id}: resposta autorizada e campo extra recusado`, () => {
      const c = { ...(transportadora.includes(id) ? f.contextoCarrier : f.contextoParte), transporteConfirmado: id === "R01" };
      let resposta = f.respostas[id] === undefined ? undefined : clone(f.respostas[id]);
      if (comandosMkt.includes(id as ComandoMktId)) resposta = { operacao: f.recibo(id as ComandoMktId), recurso: clone(f.recursos[id as ComandoMktId]), meta: f.meta };
      if (id === "X01") { const { repetida: _, ...r } = f.recibo("P03"); resposta = r; }
      expect(validarResposta(id, resposta, c)).toEqual(resposta);
      expect(() => validarResposta(id, { ...(resposta as object), valor_sugerido: "privado" }, c)).toThrow();
    });
  }
  it.each(["valor_sugerido", "orcamento", "empresa_vendedora", "empresa_compradora", "endereco", "frete_id", "pedido_id", "propostas_concorrentes", "cte", "divergencias"])("projeção pública recusa %s", campo => {
    expect(() => validarResposta("O02", { ...f.oportunidadePublica, [campo]: "segredo" }, f.contextoCarrier)).toThrow();
  });
  it("projeção privada não é convertida em pública por cast nem query", () => {
    expect(() => validarResposta("O02", f.oportunidadeParte, f.contextoCarrier)).toThrow();
    expect(() => validarResposta("P02", f.pagina(f.proposta), f.contextoCarrier)).toThrow();
    expect(() => validarResposta("I01", f.pagina(f.convite), f.contextoCarrier)).toThrow();
    expect(() => validarResposta("R01", f.operacaoTransporte, f.contextoCarrier)).toThrow();
    expect(validarResposta("R01", f.operacaoTransporte, { ...f.contextoCarrier, transporteConfirmado: true })).toEqual(f.operacaoTransporte);
  });
  it("objetos internos também recusam vazamentos e catálogo inconsistente", () => {
    const publico = clone(f.oportunidadePublica);
    expect(() => validarResposta("O02", { ...publico, carga: { ...publico.carga, preco_mercadoria: "200.00" } }, f.contextoCarrier)).toThrow();
    expect(() => validarResposta("O02", { ...publico, rota: { ...publico.rota, origem: { ...publico.rota.origem, endereco_completo: "privado" } } }, f.contextoCarrier)).toThrow();
    expect(() => validarResposta("O02", { ...publico, rota: { ...publico.rota, versao_catalogo: "b".repeat(64) } }, f.contextoCarrier)).toThrow();
  });
  it("null e preenchimento parcial são exclusivos de rascunho; catálogo nunca é fabricado", () => {
    const semRota = { ...f.oportunidadeParte, rota: { origem: null, destino: null, versao_catalogo: null } };
    const parcial = { ...semRota, rota: { origem: f.municipio, destino: null, versao_catalogo: f.hashCatalogo } };
    expect(d.oportunidadeParte.ler(semRota)).toEqual(semRota);
    expect(municipiosDoRascunho(d.oportunidadeParte.ler(parcial))).toEqual({ municipio_origem_codigo: "3550308", municipio_destino_codigo: null, versao_catalogo: f.hashCatalogo });
    expect(() => d.oportunidadeParte.ler({ ...parcial, rota: { ...parcial.rota, versao_catalogo: null } })).toThrow();
    for (const situacao of ["aberta", "aguardando_confirmacao", "aguardando_decisao", "contratada", "encerrada", "cancelada"])
      expect(() => d.oportunidadeParte.ler({ ...parcial, situacao })).toThrow();
    expect(() => validarResposta("O02", { ...f.oportunidadePublica, rota: parcial.rota }, f.contextoCarrier)).toThrow();
    expect(() => d.oportunidadeParte.ler({ ...semRota, rota: { origem: null, destino: null, versao_catalogo: f.hashCatalogo } })).toThrow();
  });
  it("família, versão, seleção e autoria são conferidas nas projeções próprias", () => {
    expect(() => validarResposta("P04", { ...f.proposta, transportadora: { id: 18, razao_social: "Outra fictícia" } }, f.contextoCarrier)).toThrow();
    expect(() => validarResposta("P04", { ...f.proposta, versao_vigente: { ...f.versao, proposta_id: f.ids.outro } }, f.contextoCarrier)).toThrow();
    expect(() => validarResposta("P05", f.pagina(f.versao), { ...f.contextoCarrier, propostaId: f.ids.outro })).toThrow();
    expect(() => validarResposta("S02", f.selecao, { ...f.contextoCarrier, propostaId: undefined })).toThrow();
    expect(() => validarResposta("S07", { ...f.disponibilidade, empresa_autora_id: 18 }, f.contextoCarrier)).toThrow();
    expect(() => validarResposta("O08", f.pagina({ ...f.evento, sequencia: 100 }), f.contextoCarrier)).toThrow();
    expect(() => validarResposta("O08", f.pagina({ ...f.evento, referencias: [{ tipo: "proposta", id: f.ids.outro }] }), f.contextoCarrier)).toThrow();
  });
  it("revogação conserva somente histórico próprio, sem carga, rota, comandos ou links concorrentes", () => {
    expect(validarResposta("P04", f.historica, f.contextoCarrier)).toEqual(f.historica);
    expect(() => validarResposta("P04", { ...f.historica, carga: f.carga }, f.contextoCarrier)).toThrow();
    expect(() => validarResposta("P04", { ...f.historica, links_historico: { ...f.historica.links_historico, versoes: `/api/fretes/marketplace/propostas/${f.ids.outro}/versoes/` } }, f.contextoCarrier)).toThrow();
    const permitida = { permitida: true, codigo_bloqueio: null, mensagem: null, precondicao: "pc1.teste" };
    expect(() => validarResposta("P04", { ...f.historica, acoes: { P09: permitida } }, f.contextoCarrier)).toThrow();
    expect(() => validarResposta("O02", { ...f.oportunidadePublica, acoes: { S01: permitida } }, f.contextoCarrier)).toThrow();
    expect(() => validarResposta("O02", { ...f.oportunidadePublica, acesso: "historico_proprio" }, f.contextoCarrier)).toThrow();
  });
  it("prazo é exatamente 24 horas e detalhes operacionais exigem confirmação", () => {
    expect(() => d.selecao.ler({ ...f.selecao, limite_confirmacao_em: "2026-11-15T12:00:01Z" })).toThrow();
    expect(() => d.selecao.ler({ ...f.selecao, operacao_transporte_url: `/api/fretes/${f.ids.frete}/` })).toThrow();
    const url = `/api/fretes/marketplace/oportunidades/${f.ids.oportunidade}/operacao-transporte/`;
    expect(() => d.selecao.ler({ ...f.selecao, operacao_transporte_url: url })).toThrow();
    expect(d.selecao.ler({ ...f.selecao, situacao: "confirmada", operacao_transporte_url: url })).toHaveProperty("operacao_transporte_url", url);
  });
  it("recibos não aceitam namespace, digest, alvo ou recursos de outra operação", () => {
    const r = f.recibo("P03"), prova = { acao: "P03" as const, resumo: r.resumo_requisicao, alvo: { tipo: "oportunidade" as const, id: f.ids.oportunidade } };
    expect(conferirRecibo(r, prova, true)).toEqual(r);
    for (const alteracao of [{ acao: "mkt.P07.v1" }, { resumo_requisicao: "c".repeat(64) }, { alvo: { tipo: "acordo", id: f.ids.acordo } }, { recursos_criados: [{ tipo: "convite", id: f.ids.outro }] }])
      expect(() => conferirRecibo({ ...r, ...alteracao }, prova, true)).toThrow();
    expect(() => conferirRecibo(r, prova, false)).toThrow();
    expect(() => d.comando(d.proposta).ler({ operacao: r, recurso: null, meta: f.meta })).toThrow();
    expect(d.comando(d.proposta).ler({ operacao: { ...r, repetida: true }, recurso: null, meta: f.meta })).toHaveProperty("recurso", null);
  });
  it("DC05 legado distingue valor/contagem restritos de zero", () => {
    expect(apresentarMoeda(null)).toBe("Não informado ou restrito");
    expect(apresentarMoeda("0.00")).toContain("0,00");
    expect(apresentarContagemPropostas(null)).toBe("Contagem não informada ou restrita");
    expect(apresentarContagemPropostas(0)).toBe("0 cotação(ões) interna(s)");
  });
  it("L01 preserva executor/digest legados e não presume suporte à extensão marketplace", async () => {
    let chamadas = 0;
    const executar = criarAdaptadorL01(async () => { chamadas++; return {} as never; });
    await expect(executar({ fluxo_cotacao: "marketplace" } as never)).rejects.toThrow("homologação");
    expect(chamadas).toBe(0);
    await executar({ fluxo_cotacao: "interno" } as never);
    expect(chamadas).toBe(1);
  });
});
