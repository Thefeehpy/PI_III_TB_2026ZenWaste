import { webcrypto } from "node:crypto";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { canonicalizarMkt, normalizarCorpo, normalizarChave, normalizarDecimal, normalizarTexto, jsonCanonico, caminhoContrato, queryContrato, sha256 } from "../mkt-c1";
import { lerJsonEstrito } from "../validacao";
import { vetoresMkt } from "./vetores.fixture";
import { ids, entradaControle, entradaProposta, preparar } from "./fixtures";
import type { Entradas } from "../contratos";
import { comandosMkt, contratosMarketplace, type ComandoMktId, type ContratoId } from "../catalogo";

beforeEach(() => vi.stubGlobal("crypto", webcrypto));
afterEach(() => vi.unstubAllGlobals());
describe("mkt-c1 — referência normativa e vetores Python independentes", () => {
  it.each(vetoresMkt)("$id: bytes e SHA-256 cruzados", async v => {
    const id = v.documento.acao === "mkt.I02.v1" ? "I02" : "P03";
    const oportunidade_id = v.documento.caminho.split("/")[5];
    const r = id === "I02" ? await canonicalizarMkt(id, v.documento.autora, { oportunidade_id }, v.raw as unknown as Entradas["I02"]) :
      await canonicalizarMkt(id, v.documento.autora, { oportunidade_id }, v.raw as Entradas["P03"]);
    expect(r.canonico).toBe(v.canonico);
    expect(r.resumo).toBe(v.resumo);
    expect(r.documento).toEqual(v.documento);
  });
  it("VC03 preserva acentos NFC e difere do VC04 literal com interrogações", () => {
    expect(vetoresMkt[2].documento.corpo.observacao).toBe("Observação\nFictícia");
    expect(vetoresMkt[2].resumo).not.toBe(vetoresMkt[3].resumo);
  });
  it("o documento mkt-c1 não é o digest legado caminho+JSON", async () => {
    const r = await canonicalizarMkt("P03", "17", { oportunidade_id: ids.oportunidade }, entradaProposta);
    const legado = await sha256(`${r.documento.caminho}\n${jsonCanonico(r.documento.corpo)}`);
    expect(r.resumo).not.toBe(legado);
    expect(r.documento.versao).toBe("mkt-c1");
  });
  it.each(["1.001", "NaN", "Infinity", "1e2", "1,00", "-1", "+1", "1.", "10000000000", 1200, null])("recusa moeda inválida %s sem arredondar", v => {
    expect(() => normalizarDecimal(v)).toThrow();
  });
  it("preserva o máximo Decimal(12,2), zero e escala", () => {
    expect(normalizarDecimal("9999999999.99")).toBe("9999999999.99");
    expect(normalizarDecimal("000.0")).toBe("0.00");
  });
  it.each([true, 1.5, 0, 2147483648, "2", null])("recusa prazo inválido %s", prazo_dias => {
    expect(() => normalizarCorpo("P03", { ...entradaProposta, prazo_dias } as Entradas["P03"])).toThrow();
  });
  it("não faz trim de NBSP, NFKC, casefold, nem usa tamanho UTF-16", () => {
    expect(normalizarTexto("\u00a0Ａa\u00a0", 4)).toBe("\u00a0Ａa\u00a0");
    expect(normalizarTexto("😀".repeat(1000), 1000)).toHaveLength(2000);
    expect(() => normalizarTexto("\ud800", 1000)).toThrow();
  });
  it("preserva os bytes do token e não recebe autoria ou chave no corpo", async () => {
    const token = " pc1.não-normalizar\t";
    const a = await canonicalizarMkt("P03", "17", { oportunidade_id: ids.oportunidade }, { ...entradaProposta, precondicao: token });
    expect(a.documento.corpo.precondicao).toBe(token);
    expect(() => normalizarCorpo("P03", { ...entradaProposta, autora: "18" } as Entradas["P03"])).toThrow();
    expect(() => normalizarCorpo("P03", { ...entradaProposta, chave: "nova" } as Entradas["P03"])).toThrow();
    await expect(canonicalizarMkt("P03", "017", { oportunidade_id: ids.oportunidade }, entradaProposta)).rejects.toThrow();
  });
  it("omissão de município não apaga valor, null não é comando e defaults são explícitos", () => {
    expect(normalizarCorpo("O03", preparar)).toEqual({ ...preparar, observacoes: "", demanda_origem_id: null });
    expect(normalizarCorpo("O04", { ...preparar, municipio_origem_codigo: "3550308" })).toHaveProperty("municipio_origem_codigo", "3550308");
    expect(() => normalizarCorpo("O04", { ...preparar, municipio_destino_codigo: null })).toThrow();
    expect(() => normalizarCorpo("P03", { ...entradaProposta, observacao: null })).toThrow();
  });
  it("convites são conjuntos únicos, numéricos, limitados e não revogam por omissão", () => {
    expect(normalizarCorpo("I02", { ...entradaControle, transportadoras: [100, 2, 17] }).transportadoras).toEqual([2, 17, 100]);
    expect(() => normalizarCorpo("I02", { ...entradaControle, transportadoras: [17, 17] })).toThrow();
    expect(() => normalizarCorpo("I02", { ...entradaControle, transportadoras: new Array(2) })).toThrow();
    expect(() => normalizarCorpo("I02", { ...entradaControle, transportadoras: [] })).toThrow();
    expect(() => normalizarCorpo("I02", { ...entradaControle, transportadoras: Array.from({ length: 101 }, (_, i) => i + 1) })).toThrow();
    expect(() => normalizarCorpo("O03", { ...preparar, transportadoras_convidadas: [] })).toThrow();
    expect(normalizarCorpo("O03", { ...preparar, alcance: "convite", transportadoras_convidadas: [] })).not.toHaveProperty("transportadoras_convidadas");
  });
  it.each(comandosMkt)("%s tem normalização específica sem campos desconhecidos", id => {
    let entrada: unknown = entradaControle;
    if (["A02", "A04"].includes(id)) entrada = { ...entradaControle, papel_responsavel: "compradora", aceite_da_propria_empresa: true };
    if (id === "A08") entrada = { ...entradaControle, decisao: "aceite" };
    if (["O03", "O04"].includes(id)) entrada = preparar;
    if (["P03", "P07", "P09"].includes(id)) entrada = entradaProposta;
    if (id === "I02") entrada = { ...entradaControle, transportadoras: [17] };
    if (id === "S01") entrada = { ...entradaControle, versao_proposta_id: ids.versao.toUpperCase() };
    expect(normalizarCorpo(id, entrada as Entradas[ComandoMktId])).toHaveProperty("precondicao", entradaControle.precondicao);
    expect(() => normalizarCorpo(id, { ...(entrada as object), orçamento: "privado" } as unknown as Entradas[ComandoMktId])).toThrow();
  });
  it("chaves são sensíveis a caixa e só removem espaço e tab nas extremidades", () => {
    expect(normalizarChave(" \tAbC-1\t ")).toBe("AbC-1");
    expect(normalizarChave("AbC")).not.toBe(normalizarChave("abc"));
    for (const v of ["", "a b", "a\tb", "\na", "á", "x".repeat(129)]) expect(() => normalizarChave(v)).toThrow();
  });
  it.each(['{"a":1,"a":2}', '{"a":1,"\\u0061":2}', '{"a":1.0}', '{"a":1e0}', '{"a":9007199254740992}', '{"a":NaN}', '[1,]', '{"a":"\\ud800"}', '{}x', '{"a":undefined}'])("JSON bruto estrito recusa %s", json => expect(() => lerJsonEstrito(json)).toThrow());
  it("JSON preserva chaves perigosas como dados e serializa por codepoint", () => {
    const obj = lerJsonEstrito('{"__proto__":{"poluido":true},"a":1}');
    expect(Object.getPrototypeOf(obj)).toBe(null);
    expect({}).not.toHaveProperty("poluido");
    expect(jsonCanonico({ "😀": 1, "\ue000": 2 })).toBe('{"":2,"😀":1}');
  });
  it("41 caminhos, parâmetros e queries têm limites, sem traversal ou extensão de acesso", () => {
    expect(Object.keys(contratosMarketplace)).toHaveLength(41);
    expect(comandosMkt).toHaveLength(18);
    for (const id of Object.keys(contratosMarketplace) as ContratoId[]) {
      const parametros = Object.fromEntries(Object.keys(contratosMarketplace[id].path_parameters).map(k => [k, ids.oportunidade.toUpperCase()]));
      expect(caminhoContrato(id, parametros as never)).not.toMatch(/[{}A-F]/);
      expect(() => caminhoContrato(id, { ...parametros, perfil: "parte" } as never)).toThrow();
    }
    expect(() => caminhoContrato("O02", { oportunidade_id: "../privado" })).toThrow();
    expect(() => queryContrato("O01", { escopo: "disponiveis", situacao: "contratada" })).toThrow();
    expect(() => queryContrato("M01", { tamanho_pagina: 101 })).toThrow();
    expect(() => queryContrato("P01", { perfil: "admin" } as never)).toThrow();
    expect(() => queryContrato("X01", { acao: "L01" })).toThrow();
    expect(queryContrato("M01", { busca: "São Paulo", uf: "SP" })).toBe("?busca=S%C3%A3o+Paulo&uf=SP");
  });
});
