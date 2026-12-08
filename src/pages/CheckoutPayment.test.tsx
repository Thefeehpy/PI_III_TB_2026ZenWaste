import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { marketplaceItems } from "@/test/fixtures/anuncios";
import type { PaymentOrder } from "@/types/payment";
import CheckoutPayment from "./CheckoutPayment";

const mocks = vi.hoisted(() => ({ order: {} as PaymentOrder, cancelar: vi.fn(), atualizar: vi.fn() }));
vi.mock("@/hooks/use-payments", () => ({ usePaymentOrder: () => ({
  data: mocks.order, isPending: false, error: null, scope: "empresa-teste", service: { mode: "demo", cancelOrder: mocks.cancelar },
}) }));
vi.mock("@/contexts/MarketplaceContext", () => ({ useAnuncios: () => ({ atualizarAnuncios: mocks.atualizar }) }));

function abrir() {
  return render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <MemoryRouter initialEntries={["/checkout/payment/pedido-teste"]}><Routes>
      <Route path="/checkout/payment/:orderId" element={<CheckoutPayment />} />
      <Route path="/checkout/hospedado/pedido/:orderId" element={<p>Revisar Pix Asaas</p>} />
      <Route path="/checkout/hospedado/pedido/:orderId/status" element={<p>Acompanhar Pix Asaas</p>} />
      <Route path="/checkout/:itemId" element={<p>Revisar nova entrega</p>} />
      <Route path="/orders/:orderId" element={<p>Acompanhar pedido</p>} />
    </Routes></MemoryRouter>
  </QueryClientProvider>);
}

beforeEach(() => {
  vi.resetAllMocks(); vi.stubEnv("VITE_PAYMENT_MODE", "backend");
  window.scrollTo = vi.fn();
  mocks.order = { id: "pedido-teste", number: "ZW-TESTE", createdAt: "2026-11-28T12:00:00Z", item: marketplaceItems[0], quantity: 1, totalCents: 1000,
    buyer: { name: "Empresa de teste", email: "teste@example.invalid", document: "11222333000181", phone: "11999999999" },
    fulfillment: "pickup", status: "awaiting_payment", installments: 1 };
  mocks.cancelar.mockImplementation(async () => ({ ...mocks.order, status: "canceled" }));
  mocks.atualizar.mockResolvedValue(undefined);
});
afterEach(() => { vi.restoreAllMocks(); vi.unstubAllEnvs(); });

describe("entrega na etapa de pagamento", () => {
  it("bloqueia a tela de pagamento enquanto a coleta aguarda aprovação", async () => {
    mocks.order.pickup = { date: "2099-12-01", status: "pending", version: 1, rejectionReason: "", respondedAt: null };
    abrir(); await screen.findByText("Acompanhar pedido");
    expect(screen.queryByRole("heading", { name: "Como você prefere pagar?" })).not.toBeInTheDocument();
  });

  it("explica a retirada e só abre outra revisão após cancelamento confirmado e atualização do estoque", async () => {
    vi.spyOn(window, "confirm").mockReturnValue(true);
    abrir();
    expect(screen.getByRole("heading", { name: "Forma de entrega deste pedido" })).toBeInTheDocument();
    expect(screen.getByText(/valor deste pedido inclui somente o material/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Alterar para retirada ou cotação de frete" }));
    await screen.findByText("Revisar nova entrega");
    expect(mocks.cancelar).toHaveBeenCalledExactlyOnceWith("pedido-teste");
    expect(mocks.atualizar).toHaveBeenCalledTimes(1);
    expect(mocks.cancelar.mock.invocationCallOrder[0]).toBeLessThan(mocks.atualizar.mock.invocationCallOrder[0]);
  });

  it("preserva pedido e reserva se a pessoa desistir da alteração", () => {
    vi.spyOn(window, "confirm").mockReturnValue(false); abrir();
    fireEvent.click(screen.getByRole("button", { name: "Alterar para retirada ou cotação de frete" }));
    expect(mocks.cancelar).not.toHaveBeenCalled();
    expect(mocks.atualizar).not.toHaveBeenCalled();
  });

  it("impede uma nova reserva se o cancelamento não estiver confirmado", async () => {
    vi.spyOn(window, "confirm").mockReturnValue(true);
    mocks.cancelar.mockResolvedValue(mocks.order); abrir();
    fireEvent.click(screen.getByRole("button", { name: "Alterar para retirada ou cotação de frete" }));
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("Aguarde a confirmação do cancelamento"));
    expect(mocks.atualizar).not.toHaveBeenCalled();
    expect(screen.queryByText("Revisar nova entrega")).not.toBeInTheDocument();
  });

  it("encaminha pedidos com cotação para o acompanhamento das propostas", async () => {
    mocks.order = { ...mocks.order, fulfillment: "quote", shipping: {} as NonNullable<PaymentOrder["shipping"]> }; abrir();
    await screen.findByText("Acompanhar pedido");
    expect(mocks.cancelar).not.toHaveBeenCalled();
  });

  it("abre a revisão Asaas para pagar o material quando o Sandbox está habilitado", async () => {
    vi.stubEnv("VITE_FIN04_CHECKOUT_ASAAS_SANDBOX", "true");
    abrir();
    await screen.findByText("Revisar Pix Asaas");
  });

  it("recupera o acompanhamento de um Pix Asaas já iniciado", async () => {
    vi.stubEnv("VITE_FIN04_CHECKOUT_ASAAS_SANDBOX", "true");
    mocks.order = { ...mocks.order, status: "pending", method: "checkout" };
    abrir();
    await screen.findByText("Acompanhar Pix Asaas");
  });

  it("preserva o Pix legado já iniciado quando o Sandbox Asaas está habilitado", async () => {
    vi.stubEnv("VITE_FIN04_CHECKOUT_ASAAS_SANDBOX", "true");
    mocks.order = { ...mocks.order, status: "pending", method: "pix" };
    abrir();
    expect(await screen.findByRole("button", { name: /Gerar Pix/ })).toBeInTheDocument();
  });
});
