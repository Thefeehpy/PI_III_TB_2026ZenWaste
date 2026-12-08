import { beforeEach, describe, expect, it, vi } from "vitest";
import { criarClienteCheckout, destinoCheckout, situacaoPagamento, validarRevisao, validarSessao, validarEstado } from "./cliente";
import { ErroCheckout } from "./contrato";
import { criarTransporteDemo, estadoDemo, iniciarDemo, PEDIDO_DEMO, revisaoDemo, registrarRetornoDemo } from "./demonstracao";
import { guardarIntencao, lerIntencao, obterIntencao } from "./intencao";
const signal = () => new AbortController().signal;
beforeEach(() => { localStorage.clear(); vi.unstubAllEnvs(); iniciarDemo("A", "normal"); });
async function sessao() {
  const transporte = vi.fn(criarTransporteDemo("A", 0)), cliente = criarClienteCheckout(transporte, "A"), r = revisaoDemo("A");
  const i = obterIntencao("A", r), t = await cliente.criar(r, i.comando, i.chave, signal());
  return { transporte, cliente, r, i, t: t! };
}
describe("cliente hospedado e intenção", () => {
  it("envia somente finalidade, digest e chave estáveis; cifra e recebedora não são entrada", async () => {
    const { transporte, i } = await sessao();
    expect(transporte.mock.calls[0][0]).toMatchObject({ metodo: "POST", caminho: `/orders/${PEDIDO_DEMO}/checkout/`,
      cabecalhos: { "Idempotency-Key": i.chave }, corpo: { finalidade: "material", snapshot_digest: "a".repeat(64) } });
    expect(Object.keys(transporte.mock.calls[0][0].corpo!).sort()).toEqual(["finalidade", "snapshot_digest"]);
  });
  it("encaminha IDs opacos codificados e exige a tentativa solicitada", async () => {
    const { t, r } = await sessao();
    const transporte = vi.fn().mockResolvedValue({ ...t, tentativa_id: "id/assinado+1" });
    const c = criarClienteCheckout(transporte, "A");
    await c.recuperar(r, "id/assinado+1", signal());
    expect(transporte.mock.calls[0][0].caminho).toContain("id%2Fassinado%2B1/");
    await expect(c.recuperar(r, "outro", signal())).rejects.toThrow("INCOMPATIVEL");
  });
  it.each([{ moeda: "USD" }, { empresa_id: "B" }, { material_centavos: 14550.5 }, { snapshot_digest: "invalido" }, { item: { nome: "Lote", quantidade: "NaN", unidade: "kg" } }])("rejeita revisão incompatível %j", alteracao => {
    expect(() => validarRevisao({ ...revisaoDemo("A"), ...alteracao }, PEDIDO_DEMO, "A")).toThrow();
  });
  it("não aceita total incluindo frete nem digest de outra revisão na sessão", async () => {
    const { r, t } = await sessao();
    expect(() => validarSessao({ ...t, valor_centavos: 14550 }, r)).toThrow();
    expect(() => validarSessao({ ...t, snapshot_digest: "b".repeat(64) }, r)).toThrow();
    expect(() => validarEstado({ ...estadoDemo("A"), pedido_id: "outro" }, r)).toThrow();
  });
  it("preserva chave e conteúdo após recarga; empresas têm namespaces distintos", () => {
    const a = obterIntencao("A", revisaoDemo("A"));
    expect(lerIntencao("A", PEDIDO_DEMO)).toEqual(a);
    expect(obterIntencao("A", revisaoDemo("A"))).toEqual(a);
    expect(obterIntencao("B", revisaoDemo("B")).chave).not.toBe(a.chave);
    expect(Object.keys(a).sort()).toEqual(["chave", "comando", "tentativa_id"]);
  });
  it("revisão alterada conserva intenção original sem trocar chave ou conteúdo", () => {
    const a = obterIntencao("A", revisaoDemo("A"));
    expect(() => obterIntencao("A", { ...revisaoDemo("A"), snapshot_digest: "c".repeat(64) })).toThrow("REVISAO_ALTERADA");
    expect(lerIntencao("A", PEDIDO_DEMO)).toEqual(a);
  });
  it("falha de armazenamento fecha criação e conteúdo local adulterado não vira intenção nova", () => {
    const falha = vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => { throw new Error(); });
    expect(() => obterIntencao("A", revisaoDemo("A"))).toThrow("INDISPONIVEL");
    falha.mockRestore();
    localStorage.setItem(`zw.fin04.intencao.v1:A:${PEDIDO_DEMO}`, "nao-json");
    expect(() => lerIntencao("A", PEDIDO_DEMO)).toThrow("INDISPONIVEL");
  });
  it("somente recibo e valor confirmados sem pendências resultam em confirmação", async () => {
    const { t } = await sessao();
    registrarRetornoDemo("A", t.tentativa_id, "confirmado");
    const e = estadoDemo("A");
    expect(situacaoPagamento(e)).toBe("confirmado");
    expect(situacaoPagamento({ ...e, valor_confirmado_centavos: 0 })).toBe("conciliacao");
    expect(situacaoPagamento({ ...e, pendencias: ["AGUARDAR"] })).toBe("conciliacao");
    expect(situacaoPagamento({ ...e, tentativa: { ...e.tentativa!, recibo_id: null } })).toBe("conciliacao");
  });
  it("permite somente checkout local da mesma tentativa no demo", async () => {
    const { t } = await sessao();
    expect(destinoCheckout(t, "A")).toContain(`/simulador/${t.tentativa_id}?demo=A`);
    expect(() => destinoCheckout(t, "B")).toThrow();
    expect(() => destinoCheckout({ ...t, checkout_url: "/checkout/hospedado/simulador/outra?demo=A" }, "A")).toThrow();
    expect(() => destinoCheckout({ ...t, redirect_confirmado: false }, "A")).toThrow();
  });
  it("prepara validação HTTPS para URL confirmada pelo backend sem navegar", async () => {
    const { t } = await sessao();
    const pro = { ...t, modo: "MERCADO_PAGO_HOMOLOG" as const, checkout_url: "https://www.mercadopago.com.br/checkout/v1/redirect?order_id=ORDTST1" };
    expect(destinoCheckout(pro)).toBe(pro.checkout_url);
    for (const url of ["http://www.mercadopago.com.br/checkout/", "https://fora.example/checkout/", "javascript:alert(1)",
      "https://user@www.mercadopago.com.br/checkout/", "https://www.mercadopago.com.br:444/checkout/", "https://www.mercadopago.com.br/checkout/#segredo"]) {
      expect(() => destinoCheckout({ ...pro, checkout_url: url })).toThrow();
    }
  });
  it("sessão expirada e conciliação não permitem redirecionar", async () => {
    const { t } = await sessao();
    expect(() => destinoCheckout({ ...t, expira_em: new Date(0).toISOString() }, "A")).toThrow();
    expect(() => destinoCheckout({ ...t, conciliacao_pendente: true }, "A")).toThrow();
  });
  it("abre somente o checkout Asaas Sandbox vinculado ao recurso da tentativa", async () => {
    const { t } = await sessao();
    const id = "131ca662-56c8-4479-b5b3-fd61a413fce7";
    const url = `https://sandbox.asaas.com/checkoutSession/show/${id}`;
    const asaas = { ...t, modo: "ASAAS_PIX_SANDBOX" as const, checkout_url: url, checkout_resource_id: id };
    expect(destinoCheckout(asaas)).toBe(url);
    for (const checkout_url of [url.replace("sandbox.asaas.com", "asaas.com"), url + "?id=" + id,
      url.replace(id, "outra-sessao"), url.replace("https://", "http://")]) {
      expect(() => destinoCheckout({ ...asaas, checkout_url })).toThrow("URL_INVALIDA");
    }
  });
  it("produção não permite nem URL local de demonstração", async () => {
    const { t } = await sessao(); vi.stubEnv("DEV", false); vi.stubEnv("MODE", "production");
    expect(() => destinoCheckout(t, "A")).toThrow();
    vi.unstubAllEnvs();
  });
  it("serviço fictício não apaga confirmação ao receber retorno antigo", async () => {
    const { t } = await sessao();
    registrarRetornoDemo("A", t.tentativa_id, "confirmado");
    registrarRetornoDemo("A", t.tentativa_id, "expirado");
    expect(situacaoPagamento(estadoDemo("A"))).toBe("confirmado");
  });
  it("não grava URL ou estado financeiro no cache da intenção", async () => {
    const { r, i, t } = await sessao();
    guardarIntencao("A", r.pedido_id, { ...i, tentativa_id: t.tentativa_id });
    const local = lerIntencao("A", r.pedido_id);
    expect(local).toEqual({ ...i, tentativa_id: t.tentativa_id });
    expect(JSON.stringify(local)).not.toContain("checkout_url");
    expect(JSON.stringify(local)).not.toContain("confirmado");
    expect(new ErroCheckout("SINTETICO").message).toBe("SINTETICO");
  });
});
