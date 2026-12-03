// @vitest-environment-options {"url":"https://fin05.example.test/"}
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, expect, it, vi } from "vitest";
import Pagina from "./PaginaCheckoutHospedado";
import { revisaoDemo } from "./demonstracao";
import type { RequisicaoCheckout, SessaoCheckout } from "./contrato";

const { requisitar } = vi.hoisted(() => ({ requisitar: vi.fn() }));
vi.mock("./transporte-api", () => ({ transporteCheckoutApi: requisitar }));
vi.mock("@/contexts/AuthContext", () => ({
  useAuth: () => ({ user: { id: "A", razaoSocial: "Compradora sintética" }, isAuthenticated: true, sessionVersion: 1 }),
}));

afterEach(() => {
  cleanup();
  vi.unstubAllEnvs();
  requisitar.mockReset();
});

it("o retorno approved só lê status e a consulta explícita conserva o estado em conciliação", async () => {
  vi.stubEnv("VITE_FIN05_CHECKOUT_ORDERS", "true");
  vi.stubEnv("VITE_API_URL", "/api");
  window.scrollTo = vi.fn();
  const revisao = revisaoDemo("A");
  const tentativa: SessaoCheckout = {
    tentativa_id: "tentativa-sintetica", pedido_id: revisao.pedido_id, finalidade: "material",
    modo: "MERCADO_PAGO_HOMOLOG", moeda: "BRL", valor_centavos: revisao.material_centavos,
    snapshot_digest: revisao.snapshot_digest, situacao: "pendente",
    expira_em: new Date(Date.now() + 60000).toISOString(),
    checkout_url: "https://www.mercadopago.com.br/checkout/v1/redirect?order_id=ORDTST000000000001",
    redirect_confirmado: true, conciliacao_pendente: false, recibo_id: null,
  };
  const estado = {
    pedido_id: revisao.pedido_id, snapshot_digest: revisao.snapshot_digest, tentativa,
    valor_confirmado_centavos: 0, ultima_conferencia: new Date().toISOString(), pendencias: [],
  };
  requisitar.mockImplementation(async (r: RequisicaoCheckout) => {
    if (r.caminho.endsWith("/checkout-review/")) return revisao;
    if (r.metodo === "GET") return estado;
    if (r.caminho === `/fin05/orders/${revisao.pedido_id}/consultar/`) {
      return { ...estado, tentativa: { ...tentativa, situacao: "indeterminado", conciliacao_pendente: true },
        pendencias: ["PROVA_PROVEDOR_INCOMPLETA"] };
    }
    throw new Error("Rota não prevista no ensaio");
  });
  render(<MemoryRouter initialEntries={[`/checkout/hospedado/pedido/${revisao.pedido_id}/status?approved=true`]}>
    <Routes><Route path="/checkout/hospedado/*" element={<Pagina/>}/></Routes>
  </MemoryRouter>);
  expect(await screen.findByRole("heading", { name: "Aguardando pagamento" })).toBeVisible();
  expect(screen.getByRole("button", { name: "Ir ao checkout de teste" })).toBeEnabled();
  expect(requisitar.mock.calls.every(([r]) => r.metodo === "GET")).toBe(true);
  fireEvent.click(screen.getByRole("button", { name: "Consultar pagamento" }));
  expect(await screen.findByRole("heading", { name: "Pagamento em conciliação" })).toBeVisible();
  expect(screen.queryByRole("button", { name: "Ir ao checkout de teste" })).toBeNull();
  expect(requisitar.mock.calls.filter(([r]) => r.metodo === "POST")).toHaveLength(1);
});
