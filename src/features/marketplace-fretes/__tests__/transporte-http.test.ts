import { beforeEach, afterEach, describe, expect, it, vi } from "vitest";
import { criarTransporteMarketplace, ErroHttpMarketplace } from "../transporte-http";
import { errosMarketplace } from "../catalogo";

const caminho = "/api/fretes/marketplace/operacoes-confirmadas/?acao=P03";
const comando = "/api/fretes/marketplace/oportunidades/11111111-1111-4111-8111-111111111111/propostas/";
const sessao = { empresaId: "17", token: "token-ficticio" };
function resposta(body: string, status = 200, contentType = "application/json") {
  return new Response(body, { status, headers: { "Content-Type": contentType } });
}
beforeEach(() => vi.stubGlobal("fetch", vi.fn(() => { throw new Error("Teste sem rede"); })));
afterEach(() => vi.unstubAllGlobals());
describe("transporte HTTP real da biblioteca, com fetch inteiramente simulado", () => {
  it("centraliza URL, Bearer, chave em header e proteção contra redirect/cache", async () => {
    const fetch = vi.fn(async () => resposta('{"ok":true}'));
    const cliente = criarTransporteMarketplace({ sessao: () => sessao, token: () => sessao.token, fetch });
    await cliente.enviar(caminho, "GET", undefined, "AbC");
    const [url, init] = fetch.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe("http://127.0.0.1:8000/api" + caminho.slice(4));
    expect(url).not.toContain("AbC");
    const headers = new Headers(init.headers);
    expect(headers.get("Authorization")).toBe("Bearer token-ficticio");
    expect(headers.get("Idempotency-Key")).toBe("AbC");
    expect(init).toMatchObject({ cache: "no-store", redirect: "error", credentials: "omit" });
    expect(init.body).toBeUndefined();
  });
  it.each(['{"a":1,"a":2}', '{"prazo_dias":1.0}', '{"texto":"\\udfff"}', '', '<html>falha</html>'])("recusa JSON incompatível %s sem expor corpo", async body => {
    const fetch = vi.fn(async () => resposta(body));
    const cliente = criarTransporteMarketplace({ sessao: () => sessao, token: () => sessao.token, fetch });
    await expect(cliente.enviar(caminho, "GET")).rejects.toMatchObject({ codigo: "RESPOSTA_INCOMPATIVEL", rejeicaoComprovada: false });
  });
  it("recusa bytes UTF-8 inválidos e content-type incorreto", async () => {
    const fetch = vi.fn(async () => new Response(new Uint8Array([0xff]), { headers: { "Content-Type": "application/json" } }));
    const cliente = criarTransporteMarketplace({ sessao: () => sessao, token: () => sessao.token, fetch });
    await expect(cliente.enviar(caminho, "GET")).rejects.toBeInstanceOf(ErroHttpMarketplace);
    fetch.mockImplementation(async () => resposta('{}', 200, "text/html"));
    await expect(cliente.enviar(caminho, "GET")).rejects.toMatchObject({ codigo: "RESPOSTA_INCOMPATIVEL" });
  });
  it.each(Object.entries(errosMarketplace))("%s preserva código/status e usa mensagem segura do catálogo", async (code, especificacao) => {
    const fetch = vi.fn(async () => resposta(JSON.stringify({ code, message: "Orçamento privado", errors: { segredo: ["privado"] }, contexto: { concorrente: 999 }, efeitos_sistema: [{ privado: "segredo" }] }), especificacao.http));
    const cliente = criarTransporteMarketplace({ sessao: () => sessao, token: () => sessao.token, fetch });
    let erro: ErroHttpMarketplace;
    try { await cliente.enviar(caminho, "GET"); } catch (e) { erro = e as ErroHttpMarketplace; }
    expect(erro!).toMatchObject({ status: especificacao.http, codigo: code, message: especificacao.message });
    expect(JSON.stringify(erro!)).not.toMatch(/privado|segredo|concorrente/);
    if (code === "CHAVE_REUTILIZADA" || especificacao.http >= 500) expect(erro!.rejeicaoComprovada).toBe(false);
  });
  it("código desconhecido ou divergente do status não comprova rejeição", async () => {
    const fetch = vi.fn(async () => resposta('{"code":"ENTRADA_INVALIDA","message":"segredo"}', 500));
    const cliente = criarTransporteMarketplace({ sessao: () => sessao, token: () => sessao.token, fetch });
    await expect(cliente.enviar(comando, "POST", "{}", "chave")).rejects.toMatchObject({ rejeicaoComprovada: false, codigo: "RESPOSTA_INCOMPATIVEL" });
  });
  it("sem token ou após trocar de sessão rejeita resposta e não expõe dados antigos", async () => {
    let atual = { ...sessao };
    const fetch = vi.fn(async () => { atual = { empresaId: "18", token: "outro" }; return resposta('{}'); });
    const cliente = criarTransporteMarketplace({ sessao: () => atual, token: () => atual.token, fetch });
    await expect(cliente.enviar(comando, "POST", "{}", "chave")).rejects.toMatchObject({ codigo: "SESSAO_ALTERADA" });
    const semToken = criarTransporteMarketplace({ sessao: () => sessao, token: () => null, fetch });
    await expect(semToken.enviar(caminho, "GET")).rejects.toMatchObject({ codigo: "SESSAO_ALTERADA" });
    expect(fetch).toHaveBeenCalledTimes(1);
  });
  it("não usa o transporte marketplace para chamar detalhes ou comandos legados", async () => {
    const fetch = vi.fn(async () => resposta('{}'));
    const cliente = criarTransporteMarketplace({ sessao: () => sessao, token: () => sessao.token, fetch });
    await expect(cliente.enviar("/api/fretes/123/", "GET")).rejects.toThrow();
    await expect(cliente.enviar("/api/fretes/marketplace/../", "GET")).rejects.toThrow();
    await expect(cliente.enviar("/api/fretes/marketplace/%2e%2e/", "GET")).rejects.toThrow();
    await expect(cliente.enviar(caminho + "&perfil=parte", "GET")).rejects.toThrow();
    await expect(cliente.enviar(caminho + "&acao=P07", "GET")).rejects.toThrow();
    expect(fetch).not.toHaveBeenCalled();
  });
});
