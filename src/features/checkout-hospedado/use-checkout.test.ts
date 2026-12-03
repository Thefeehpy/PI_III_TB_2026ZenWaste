import { act, cleanup, renderHook, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { criarClienteCheckout } from "./cliente";
import { useCheckoutHospedado } from "./use-checkout";
import { criarTransporteDemo, estadoDemo, iniciarDemo, PEDIDO_DEMO, revisaoDemo } from "./demonstracao";
import { ErroCheckout, type RevisaoCheckout } from "./contrato";
import { lerIntencao } from "./intencao";

beforeEach(() => { localStorage.clear(); iniciarDemo("A", "normal"); iniciarDemo("B", "normal"); });
afterEach(cleanup);
function abrir(cenario: Parameters<typeof iniciarDemo>[1] = "normal") {
  iniciarDemo("A", cenario);
  const transporte = vi.fn(criarTransporteDemo("A", 0)), cliente = criarClienteCheckout(transporte, "A");
  return { transporte, cliente, ...renderHook(() => useCheckoutHospedado(cliente, "A", PEDIDO_DEMO, "sessao-A")) };
}
describe("coordenação da intenção hospedada", () => {
  it("duplo clique produz um POST e uma intenção", async () => {
    const { result, transporte } = abrir();
    await waitFor(() => expect(result.current.estado).not.toBeNull());
    await act(async () => { await Promise.all([result.current.criarOuRecuperar(), result.current.criarOuRecuperar()]); });
    expect(transporte.mock.calls.filter(([r]) => r.metodo === "POST")).toHaveLength(1);
    expect(result.current.estado?.tentativa?.tentativa_id).toBe("tentativa-demo-A");
  });
  it("resposta perdida é recuperada por consulta; recarregar não faz novo POST", async () => {
    const f = abrir("resposta_perdida");
    await waitFor(() => expect(f.result.current.estado).not.toBeNull());
    await act(async () => f.result.current.criarOuRecuperar());
    expect(f.result.current.erro).toBeNull();
    const i = lerIntencao("A", PEDIDO_DEMO);
    f.unmount();
    const recarga = renderHook(() => useCheckoutHospedado(f.cliente, "A", PEDIDO_DEMO, "sessao-A"));
    await waitFor(() => expect(recarga.result.current.estado?.tentativa?.tentativa_id).toBe("tentativa-demo-A"));
    expect(lerIntencao("A", PEDIDO_DEMO)).toEqual(i);
    expect(f.transporte.mock.calls.filter(([r]) => r.metodo === "POST")).toHaveLength(1);
  });
  it("sem ID após recarga, replay usa exatamente a chave e o conteúdo originais", async () => {
    const f = abrir("sem_id");
    await waitFor(() => expect(f.result.current.estado).not.toBeNull());
    await act(async () => f.result.current.criarOuRecuperar());
    expect(f.result.current.erro).toContain("indisponível");
    const i = lerIntencao("A", PEDIDO_DEMO);
    f.unmount();
    const recarga = renderHook(() => useCheckoutHospedado(f.cliente, "A", PEDIDO_DEMO, "sessao-A"));
    await waitFor(() => expect(recarga.result.current.estado).not.toBeNull());
    await act(async () => recarga.result.current.criarOuRecuperar());
    const posts = f.transporte.mock.calls.filter(([r]) => r.metodo === "POST").map(([r]) => r);
    expect(posts).toHaveLength(2);
    expect(posts[1].cabecalhos).toEqual(posts[0].cabecalhos);
    expect(posts[1].corpo).toEqual(posts[0].corpo);
    expect(lerIntencao("A", PEDIDO_DEMO)?.chave).toBe(i?.chave);
    expect(recarga.result.current.estado?.tentativa?.tentativa_id).toBe("tentativa-demo-A");
  });
  it("conflito mantém a intenção e não reenvia outra revisão com a chave antiga", async () => {
    const f = abrir("conflito");
    await waitFor(() => expect(f.result.current.estado).not.toBeNull());
    await act(async () => f.result.current.criarOuRecuperar());
    const i = lerIntencao("A", PEDIDO_DEMO);
    act(() => f.result.current.atualizar());
    await waitFor(() => expect(f.result.current.revisao?.snapshot_digest).toBe("c".repeat(64)));
    await act(async () => f.result.current.criarOuRecuperar());
    expect(lerIntencao("A", PEDIDO_DEMO)).toEqual(i);
    expect(f.transporte.mock.calls.filter(([r]) => r.metodo === "POST")).toHaveLength(1);
    expect(f.result.current.erro).toContain("revisão");
  });
  it("resposta atrasada de outra empresa não substitui a empresa atual", async () => {
    let liberar!: (r: RevisaoCheckout) => void;
    const lenta = new Promise<RevisaoCheckout>(r => { liberar = r; });
    const clienteA = criarClienteCheckout(req => req.caminho.includes("review") ? lenta : Promise.resolve(estadoDemo("A")), "A");
    const clienteB = criarClienteCheckout(criarTransporteDemo("B", 0), "B");
    const { result, rerender } = renderHook(({ empresa }) => useCheckoutHospedado(empresa === "A" ? clienteA : clienteB, empresa, PEDIDO_DEMO, empresa), { initialProps: { empresa: "A" } });
    rerender({ empresa: "B" });
    expect(result.current.revisao).toBeNull();
    await waitFor(() => expect(result.current.revisao?.empresa_id).toBe("B"));
    await act(async () => liberar(revisaoDemo("A")));
    expect(result.current.revisao?.empresa_id).toBe("B");
  });
  it("troca de token durante a consulta descarta resposta mesmo sem evento", async () => {
    let liberar!: (r: RevisaoCheckout) => void;
    const p = new Promise<RevisaoCheckout>(r => { liberar = r; });
    const cliente = criarClienteCheckout(async req => req.caminho.includes("review") ? p : { pedido_id: PEDIDO_DEMO, snapshot_digest: "a".repeat(64), tentativa: null, valor_confirmado_centavos: 0, ultima_conferencia: new Date().toISOString(), pendencias: [] }, "A");
    const { result } = renderHook(() => useCheckoutHospedado(cliente, "A", PEDIDO_DEMO, "A"));
    localStorage.setItem("zenwaste.auth-token", "sessao-B-sintetica");
    await act(async () => liberar(revisaoDemo("A")));
    expect(result.current.revisao).toBeNull();
  });
  it("falha do serviço não ativa outro transporte nem cria uma cobrança", async () => {
    const transporte = vi.fn().mockRejectedValue(new ErroCheckout("OFFLINE", 503));
    const cliente = criarClienteCheckout(transporte, "A");
    const { result } = renderHook(() => useCheckoutHospedado(cliente, "A", PEDIDO_DEMO, "A"));
    await waitFor(() => expect(result.current.erro).toContain("indisponível"));
    expect(result.current.estado).toBeNull();
    expect(transporte.mock.calls).toHaveLength(1);
    expect(lerIntencao("A", PEDIDO_DEMO)).toBeNull();
  });
  it("sem ID e sem permissão de replay, mantém chave e não reenvia", async () => {
    const f = abrir("sem_id");
    await waitFor(() => expect(f.result.current.estado).not.toBeNull());
    await act(async () => f.result.current.criarOuRecuperar());
    const i = lerIntencao("A", PEDIDO_DEMO); f.unmount();
    vi.spyOn(f.cliente, "revisar").mockResolvedValue({ ...revisaoDemo("A"), replay_permitido: false });
    const recarga = renderHook(() => useCheckoutHospedado(f.cliente, "A", PEDIDO_DEMO, "sessao-A"));
    await waitFor(() => expect(recarga.result.current.estado).not.toBeNull());
    await act(async () => recarga.result.current.criarOuRecuperar());
    expect(f.transporte.mock.calls.filter(([r]) => r.metodo === "POST")).toHaveLength(1);
    expect(lerIntencao("A", PEDIDO_DEMO)).toEqual(i);
  });
  it("sem armazenamento durável não faz POST", async () => {
    const f = abrir();
    await waitFor(() => expect(f.result.current.estado).not.toBeNull());
    const spy = vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => { throw new Error("sem espaco"); });
    await act(async () => f.result.current.criarOuRecuperar());
    spy.mockRestore();
    expect(f.transporte.mock.calls.filter(([r]) => r.metodo === "POST")).toHaveLength(0);
    expect(f.result.current.erro).toContain("preservar a intenção");
  });
});
