import { webcrypto } from "node:crypto";
import { beforeEach, afterEach, describe, expect, it, vi } from "vitest";
import { criarClienteMarketplace } from "../cliente";
import { ErroHttpMarketplace } from "../transporte-http";
import { lerIntencoesMarketplace, PREFIXO_INTENCOES_MKT } from "../registro-intencoes";
import { criarProtecaoIntencoes, lerIntencoesFrete } from "@/features/auditoria-fretes/intencoes-frete";
import * as f from "./fixtures";

beforeEach(() => {
  vi.stubGlobal("crypto", webcrypto);
  vi.stubGlobal("fetch", vi.fn(() => { throw new Error("Rede externa proibida neste teste"); }));
});
afterEach(() => vi.unstubAllGlobals());
function ambiente(empresaId = "17", habilitado = true) {
  let sessao = { empresaId, token: "token-ficticio" };
  const enviar = vi.fn(async (_caminho: string, _metodo: "GET" | "POST", _corpo?: string, _chave?: string): Promise<{ status: number; dados: unknown }> => {
    throw new ErroHttpMarketplace(0, "REDE");
  });
  const storage = f.storageFicticio(), locks = f.locksFicticios();
  const cliente = criarClienteMarketplace({ habilitado, sessao: () => sessao, transporte: { enviar }, storage, locks });
  return { cliente, enviar, storage, locks, mudarSessao: (nova: typeof sessao) => { sessao = nova; } };
}
const preparar = (a: ReturnType<typeof ambiente>) => a.cliente.preparar("P03", { oportunidade_id: f.ids.oportunidade }, f.entradaProposta,
  f.contextoCarrier, { escopo: `oportunidade:${f.ids.oportunidade}` });
const respostaPositiva = (resumo: string, recurso: unknown = f.proposta, repetida = false) => ({ status: 201, dados: { operacao: { ...f.recibo("P03", resumo), repetida }, recurso, meta: f.meta } });
const pendente = (a: ReturnType<typeof ambiente>, empresa = "17") => lerIntencoesMarketplace(empresa, a.storage)[0];

describe("cliente FR02 — mocks de transporte e coordenação, sem efeito PostgreSQL", () => {
  it("gate padrão bloqueia GET/POST até homologação, sem fallback a endpoints legados", async () => {
    const a = ambiente("17", false);
    await expect(preparar(a)).rejects.toThrow("homologação");
    await expect(a.cliente.consultar("O02", { oportunidade_id: f.ids.oportunidade }, {}, f.contextoCarrier)).rejects.toThrow();
    expect(a.enviar).not.toHaveBeenCalled();
  });
  it("envia corpo normalizado, token original e chave segura; recibo positivo encerra a intenção", async () => {
    const a = ambiente(), p = await preparar(a);
    a.enviar.mockResolvedValue(respostaPositiva(p.resumo));
    const resultado = await a.cliente.executar(p);
    expect(resultado).toMatchObject({ estado: "confirmada", detalhe: "disponivel", recurso: f.proposta });
    expect(a.enviar.mock.calls[0]).toEqual([`/api/fretes/marketplace/oportunidades/${f.ids.oportunidade}/propostas/`, "POST", '{"observacao":"","prazo_dias":2,"precondicao":"pc1.teste.valor-opaco","valor":"1200.00"}', p.chave]);
    expect(lerIntencoesMarketplace("17", a.storage)).toEqual([]);
    await expect(a.cliente.executar(p)).rejects.toThrow();
    expect(a.enviar).toHaveBeenCalledTimes(1);
  });
  it("consulta tipada não aceita projeção de partes para transportadora", async () => {
    const a = ambiente();
    a.enviar.mockResolvedValue({ status: 200, dados: f.oportunidadeParte });
    await expect(a.cliente.consultar("O02", { oportunidade_id: f.ids.oportunidade }, {}, f.contextoCarrier)).rejects.toThrow();
    a.enviar.mockResolvedValue({ status: 200, dados: f.oportunidadePublica });
    await expect(a.cliente.consultar("O02", { oportunidade_id: f.ids.oportunidade }, {}, f.contextoCarrier)).resolves.toEqual(f.oportunidadePublica);
  });
  it("não permite pedidos de permissão/scope incompatíveis nem uma empresa aceitar por outra", async () => {
    const a = ambiente();
    await expect(a.cliente.consultar("I01", { oportunidade_id: f.ids.oportunidade }, {}, f.contextoCarrier)).rejects.toThrow();
    await expect(a.cliente.consultar("O01", {}, { escopo: "da_empresa" }, f.contextoCarrier)).rejects.toThrow();
    await expect(a.cliente.preparar("S01", { oportunidade_id: f.ids.oportunidade }, { ...f.entradaControle, versao_proposta_id: f.ids.versao }, f.contextoCarrier, { escopo: f.ids.frete })).rejects.toThrow();
    await expect(a.cliente.preparar("P03", { oportunidade_id: f.ids.oportunidade }, f.entradaProposta, { ...f.contextoCarrier, empresaId: "18" }, { escopo: `oportunidade:${f.ids.oportunidade}` })).rejects.toThrow();
    expect(a.enviar).not.toHaveBeenCalled();
  });
  it("intenção incerta persiste somente oito metadados, sem token, payload ou preço", async () => {
    const a = ambiente(), p = await preparar(a);
    await expect(a.cliente.executar(p)).rejects.toThrow();
    const r = pendente(a);
    expect(r.estado).toBe("incerta");
    expect(Object.keys(r)).toHaveLength(8);
    const texto = JSON.stringify(r);
    for (const proibido of ["token-ficticio", "pc1.", "1200", "prazo_dias", "Material", "observacao"])
      expect(texto).not.toContain(proibido);
    const nova = await preparar(a);
    expect(nova.chave).not.toBe(p.chave);
    await expect(a.cliente.executar(nova)).rejects.toThrow();
    expect(a.enviar).toHaveBeenCalledTimes(1);
  });
  it("retry explícito da MESMA instância conserva chave, corpo e digest", async () => {
    const a = ambiente(), p = await preparar(a);
    await expect(a.cliente.executar(p)).rejects.toThrow();
    a.enviar.mockResolvedValue(respostaPositiva(p.resumo, f.proposta, true));
    await expect(a.cliente.executar(p)).resolves.toMatchObject({ estado: "confirmada" });
    expect(a.enviar.mock.calls[1]).toEqual(a.enviar.mock.calls[0]);
  });
  it("novo token ou nova instância não substitui intenção incerta", async () => {
    const a = ambiente(), p = await preparar(a);
    await expect(a.cliente.executar(p)).rejects.toThrow();
    const outra = await a.cliente.preparar("P03", { oportunidade_id: f.ids.oportunidade }, { ...f.entradaProposta, precondicao: "pc1.novo" }, f.contextoCarrier, { escopo: `oportunidade:${f.ids.oportunidade}` });
    await expect(a.cliente.executar(outra)).rejects.toThrow();
    const outroCliente = criarClienteMarketplace({ habilitado: true, sessao: () => ({ empresaId: "17", token: "token-ficticio" }), transporte: { enviar: a.enviar }, storage: a.storage, locks: a.locks });
    const nova = await outroCliente.preparar("P03", { oportunidade_id: f.ids.oportunidade }, f.entradaProposta, f.contextoCarrier, { escopo: `oportunidade:${f.ids.oportunidade}` });
    await expect(outroCliente.executar(nova)).rejects.toThrow();
    expect(a.enviar).toHaveBeenCalledTimes(1);
  });
  it.each([404, 503, 0])("X01 %s é inconclusivo, sem apagar bloqueio ou liberar nova intenção", async status => {
    const a = ambiente(), p = await preparar(a);
    await expect(a.cliente.executar(p)).rejects.toThrow();
    const r = pendente(a);
    a.enviar.mockRejectedValue(new ErroHttpMarketplace(status, status === 404 ? "OPERACAO_NAO_LOCALIZADA" : "SERVICO_INDISPONIVEL"));
    await expect(a.cliente.recuperar(r, "P03", { tipo: "oportunidade", id: f.ids.oportunidade })).resolves.toEqual({ estado: "incerta" });
    expect(pendente(a)).toEqual(r);
    const nova = await preparar(a);
    await expect(a.cliente.executar(nova)).rejects.toThrow();
    expect(a.enviar.mock.calls.filter(c => c[1] === "POST")).toHaveLength(1);
  });
  it("X01 positivo compara namespace/hash/alvo e usa chave somente no header", async () => {
    const a = ambiente(), p = await preparar(a);
    await expect(a.cliente.executar(p)).rejects.toThrow();
    const r = pendente(a), { repetida: _, ...recibo } = f.recibo("P03", p.resumo);
    a.enviar.mockResolvedValue({ status: 200, dados: recibo });
    await expect(a.cliente.recuperar(r, "P03", { tipo: "oportunidade", id: f.ids.oportunidade })).resolves.toMatchObject({ estado: "confirmada", protecaoLocalRemovida: true });
    expect(a.enviar.mock.calls[1]).toEqual(["/api/fretes/marketplace/operacoes-confirmadas/?acao=P03", "GET", undefined, p.chave]);
    expect(lerIntencoesMarketplace("17", a.storage)).toHaveLength(0);
  });
  it.each(["digest", "alvo", "namespace", "dados_extras"])("X01 positivo incompatível (%s) mantém bloqueio", async alteracao => {
    const a = ambiente(), p = await preparar(a);
    await expect(a.cliente.executar(p)).rejects.toThrow();
    const r = pendente(a), { repetida: _, ...recibo } = f.recibo("P03", p.resumo);
    const alterado = { ...recibo } as Record<string, unknown>;
    if (alteracao === "digest") alterado.resumo_requisicao = "a".repeat(64);
    if (alteracao === "alvo") alterado.alvo = { tipo: "oportunidade", id: f.ids.outro };
    if (alteracao === "namespace") alterado.acao = "mkt.P07.v1";
    if (alteracao === "dados_extras") alterado.orcamento = "privado";
    a.enviar.mockResolvedValue({ status: 200, dados: alterado });
    await expect(a.cliente.recuperar(r, "P03", { tipo: "oportunidade", id: f.ids.oportunidade })).resolves.toEqual({ estado: "incerta" });
    expect(pendente(a)).toEqual(r);
  });
  it("resposta inválida sem prova positiva fica incerta; recibo positivo com DTO privado confirma somente o efeito", async () => {
    const a = ambiente(), p = await preparar(a);
    a.enviar.mockResolvedValue({ status: 201, dados: { recurso: f.proposta } });
    await expect(a.cliente.executar(p)).rejects.toThrow();
    expect(pendente(a).estado).toBe("incerta");
    a.enviar.mockResolvedValue(respostaPositiva(p.resumo, { ...f.proposta, orcamento: "privado" }, true));
    const r = await a.cliente.executar(p);
    expect(r).toMatchObject({ estado: "confirmada", detalhe: "resposta_incompativel", recurso: null });
    expect(JSON.stringify(r)).not.toContain("privado");
    expect(lerIntencoesMarketplace("17", a.storage)).toHaveLength(0);
  });
  it("replay com perda de acesso preserva recibo próprio e não fabrica um DTO", async () => {
    const a = ambiente(), p = await preparar(a);
    a.enviar.mockResolvedValue(respostaPositiva(p.resumo, null, true));
    await expect(a.cliente.executar(p)).resolves.toMatchObject({ estado: "confirmada", detalhe: "sem_acesso_atual", recurso: null });
  });
  it("400 definitivo na primeira tentativa permite corrigir; 409 após incerteza nunca prova rejeição original", async () => {
    const a = ambiente(), p = await preparar(a);
    a.enviar.mockRejectedValue(new ErroHttpMarketplace(400, "ENTRADA_INVALIDA", true));
    await expect(a.cliente.executar(p)).rejects.toThrow();
    expect(lerIntencoesMarketplace("17", a.storage)).toHaveLength(0);
    const outra = await preparar(a);
    a.enviar.mockRejectedValue(new ErroHttpMarketplace(0, "REDE"));
    await expect(a.cliente.executar(outra)).rejects.toThrow();
    a.enviar.mockRejectedValue(new ErroHttpMarketplace(409, "ESTADO_DESATUALIZADO", true));
    await expect(a.cliente.executar(outra)).rejects.toThrow();
    expect(pendente(a).chave).toBe(outra.chave);
  });
  it("CHAVE_REUTILIZADA não libera intenção mesmo na primeira resposta", async () => {
    const a = ambiente(), p = await preparar(a);
    a.enviar.mockRejectedValue(new ErroHttpMarketplace(409, "CHAVE_REUTILIZADA"));
    await expect(a.cliente.executar(p)).rejects.toThrow();
    expect(pendente(a).estado).toBe("incerta");
  });
  it("coordenador não permite dois comandos simultâneos no mesmo agregado", async () => {
    const a = ambiente(), p = await preparar(a);
    let resolver: (v: { status: number; dados: unknown }) => void;
    let entrou: () => void;
    const inicio = new Promise<void>(r => { entrou = r; });
    a.enviar.mockImplementation(() => { entrou!(); return new Promise(r => { resolver = r; }); });
    const primeiro = a.cliente.executar(p);
    await inicio;
    await expect(a.cliente.executar(p)).rejects.toThrow();
    resolver!(respostaPositiva(p.resumo));
    await primeiro;
    expect(a.enviar).toHaveBeenCalledTimes(1);
  });
  it("falha de limpeza após confirmação conserva certeza e impede novo POST", async () => {
    const a = ambiente(), p = await preparar(a);
    a.storage.removeItem = () => { throw new Error("Armazenamento indisponível"); };
    a.enviar.mockResolvedValue(respostaPositiva(p.resumo));
    await expect(a.cliente.executar(p)).resolves.toMatchObject({ estado: "confirmada" });
    await expect(a.cliente.executar(p)).rejects.toThrow();
    const outra = await preparar(a);
    await expect(a.cliente.executar(outra)).rejects.toThrow();
    expect(a.enviar).toHaveBeenCalledTimes(1);
  });
  it("sem criptografia, locks ou registro legível não envia comandos", async () => {
    const a = ambiente();
    vi.stubGlobal("crypto", {});
    await expect(preparar(a)).rejects.toThrow();
    vi.stubGlobal("crypto", webcrypto);
    const p = await preparar(a);
    a.storage.setItem(PREFIXO_INTENCOES_MKT + "17", "registro-invalido");
    await expect(a.cliente.executar(p)).rejects.toThrow();
    expect(a.enviar).not.toHaveBeenCalled();
    const semLocks = criarClienteMarketplace({ habilitado: true, sessao: () => ({ empresaId: "17", token: "ficticio" }), transporte: { enviar: a.enviar }, storage: f.storageFicticio(), locks: {} as LockManager });
    await expect(semLocks.preparar("P03", { oportunidade_id: f.ids.oportunidade }, f.entradaProposta, f.contextoCarrier, { escopo: `oportunidade:${f.ids.oportunidade}` })).rejects.toThrow();
    expect(a.enviar).not.toHaveBeenCalled();
  });
  it("alterar a entrada ou o contexto após preparar não altera a intenção congelada", async () => {
    const a = ambiente(), entrada = { ...f.entradaProposta }, contexto = { ...f.contextoCarrier };
    const p = await a.cliente.preparar("P03", { oportunidade_id: f.ids.oportunidade }, entrada, contexto, { escopo: `oportunidade:${f.ids.oportunidade}` });
    entrada.valor = "99"; entrada.precondicao = "pc1.outro"; contexto.empresaId = "18";
    a.enviar.mockResolvedValue(respostaPositiva(p.resumo));
    await a.cliente.executar(p);
    expect(a.enviar.mock.calls[0][2]).toContain('"valor":"1200.00"');
    expect(a.enviar.mock.calls[0][2]).toContain('"precondicao":"pc1.teste.valor-opaco"');
    expect(Object.isFrozen(p)).toBe(true);
  });
  it("troca de sessão antes ou durante a resposta não confirma efeito de outra empresa", async () => {
    const a = ambiente(), p = await preparar(a);
    a.enviar.mockImplementation(async () => { a.mudarSessao({ empresaId: "18", token: "outro-token" }); return respostaPositiva(p.resumo); });
    await expect(a.cliente.executar(p)).rejects.toThrow();
    expect(pendente(a).estado).toBe("em_andamento"); // Não altera registro de uma sessão que perdeu autoridade.
    await expect(a.cliente.executar(p)).rejects.toThrow();
    expect(a.enviar).toHaveBeenCalledTimes(1);
  });
  it("pendências novas e legadas bloqueiam-se nos dois sentidos, sem converter digest", async () => {
    const a = ambiente("1");
    const p = await a.cliente.preparar("O05", { oportunidade_id: f.ids.oportunidade }, f.entradaControle, f.contextoParte, { escopo: f.ids.frete });
    await expect(a.cliente.executar(p)).rejects.toThrow();
    const legado = criarProtecaoIntencoes("1", a.storage, a.locks), enviarLegado = vi.fn(async () => ({}));
    await expect(legado.executar(`/fretes/${f.ids.frete}/classificar/`, "a".repeat(64), crypto.randomUUID(), () => {}, enviarLegado)).rejects.toThrow();
    expect(enviarLegado).not.toHaveBeenCalled();
    const b = ambiente("1"), legadoB = criarProtecaoIntencoes("1", b.storage, b.locks);
    await expect(legadoB.executar(`/fretes/${f.ids.frete}/classificar/`, "a".repeat(64), crypto.randomUUID(), () => {}, async () => { throw new Error("Resposta perdida"); })).rejects.toThrow();
    const q = await b.cliente.preparar("O05", { oportunidade_id: f.ids.oportunidade }, f.entradaControle, f.contextoParte, { escopo: f.ids.frete });
    await expect(b.cliente.executar(q)).rejects.toThrow();
    expect(b.enviar).not.toHaveBeenCalled();
    expect(lerIntencoesFrete("1", b.storage)[0].resumo).toBe("a".repeat(64));
    expect(lerIntencoesMarketplace("1", b.storage)).toHaveLength(0);
  });
});
