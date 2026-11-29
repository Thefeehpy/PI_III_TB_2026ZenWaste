import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { empresaR1 } from "@/test/fixtures/acesso";
import { marketplaceItems } from "@/test/fixtures/anuncios";
import type { PaymentOrder } from "@/types/payment";
import { AgendamentoColeta } from "./AgendamentoColeta";
import { servicoPedidos } from "@/services/servico-pedidos";

vi.mock("@/contexts/AuthContext", () => ({ useAuth: () => ({ user: empresaR1, sessionVersion: 1 }) }));
vi.mock("@/services/servico-pedidos", () => ({ servicoPedidos: { decidirColeta: vi.fn(), proporColeta: vi.fn() } }));
let pedido: PaymentOrder;
beforeEach(() => {
  pedido = { id: "pedido", number: "ZW-TESTE", item: marketplaceItems[0], buyer: { name: "Empresa FICTÍCIA", email: "teste@example.invalid", phone: "11999999999", document: "11222333000181" }, quantity: 1, totalCents: 100, status: "awaiting_payment", fulfillment: "pickup", installments: 1, createdAt: new Date().toISOString(), reservationExpiresAt: new Date(Date.now()+3600000).toISOString(), pickup: { date: "2099-12-01", status: "pending", version: 1, rejectionReason: "", respondedAt: null } };
});
afterEach(() => vi.resetAllMocks());
function abrir(vendedora = false) {
  const cache = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(<QueryClientProvider client={cache}><MemoryRouter><AgendamentoColeta order={pedido} vendedora={vendedora} /></MemoryRouter></QueryClientProvider>);
  return cache;
}

describe("proposta de dia de coleta", () => {
  it("orienta a vendedora a aguardar o pagamento da compradora após aprovar o dia", () => {
    pedido.pickup = { ...pedido.pickup!, status: "approved" };
    abrir(true);
    expect(screen.getByText(/Aguarde a confirmação do pagamento da compradora/)).toBeInTheDocument();
    expect(screen.queryByText(/Conclua o pagamento até/)).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /continuar para pagamento/ })).not.toBeInTheDocument();
  });

  it("permite voltar ao Pix pendente sem iniciar outra negociação", () => {
    pedido.pickup = { ...pedido.pickup!, status: "approved" };
    pedido.status = "pending"; pedido.method = "pix"; pedido.pix = { id: "pix", copyPaste: "teste", expiresAt: pedido.reservationExpiresAt! };
    abrir(); expect(screen.getByRole("link", { name: "Acompanhar Pix deste pedido" })).toHaveAttribute("href", "/checkout/pix/pedido");
    expect(screen.queryByRole("button", { name: "Alterar dia proposto" })).not.toBeInTheDocument();
  });

  it("mostra que a compradora aguarda aprovação e impede o atalho para pagar", () => {
    abrir(); expect(screen.getByText("Aguardando aprovação da vendedora")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /continuar para pagamento/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Aprovar dia da coleta" })).not.toBeInTheDocument();
  });
  it("exige o motivo antes da vendedora recusar a data", () => {
    abrir(true); fireEvent.click(screen.getByRole("button", { name: "Recusar dia e pedir outra data" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Informe o motivo");
    expect(servicoPedidos.decidirColeta).not.toHaveBeenCalled();
  });
  it("envia aprovação com a versão revisada e atualiza o pedido", async () => {
    vi.mocked(servicoPedidos.decidirColeta).mockResolvedValue({ ...pedido, pickup: { ...pedido.pickup!, status: "approved", version: 2 } });
    const cache = abrir(true); fireEvent.click(screen.getByRole("button", { name: "Aprovar dia da coleta" }));
    await waitFor(() => expect(servicoPedidos.decidirColeta).toHaveBeenCalledWith("pedido", true, "", 1, expect.any(String)));
    expect(cache.getQueryData(["payment-order", empresaR1.id, "pedido"])).toBeUndefined();
  });
  it("permite que a compradora proponha outro dia após a recusa", async () => {
    pedido.pickup = { ...pedido.pickup!, status: "rejected", rejectionReason: "Equipe indisponível", version: 2 };
    vi.mocked(servicoPedidos.proporColeta).mockResolvedValue({ ...pedido, pickup: { ...pedido.pickup!, date: "2099-12-02", status: "pending", version: 3 } });
    abrir(); expect(screen.getByText(/Equipe indisponível/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Propor outra data" }));
    fireEvent.change(screen.getByLabelText("Nova data proposta para a coleta"), { target: { value: "2099-12-02" } });
    fireEvent.click(screen.getByRole("button", { name: "Enviar nova data à vendedora" }));
    await waitFor(() => expect(servicoPedidos.proporColeta).toHaveBeenCalledWith("pedido", "2099-12-02", 2, expect.any(String)));
  });
});
