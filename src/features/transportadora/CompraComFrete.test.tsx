import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { marketplaceItems } from "@/test/fixtures/anuncios";
import type { PaymentOrder } from "@/types/payment";
import { CompraComFrete } from "./CompraComFrete";

const mocks = vi.hoisted(() => ({ createPix: vi.fn() }));
vi.mock("@/hooks/use-payments", () => ({
  usePayments: () => ({ service: { createPix: mocks.createPix }, scope: "empresa-teste" }),
}));
vi.mock("@/contexts/AuthContext", () => ({
  useAuth: () => ({ user: { id: "empresa-teste" }, sessionVersion: 1 }),
}));
vi.mock("@/features/auditoria-fretes/servico-http-auditoria-fretes", () => ({
  criarServicoHttpAuditoriaFretes: () => ({ obter: async () => ({ cotacoes: [] }) }),
}));

function abrir(alteracoes: Partial<PaymentOrder> = {}) {
  const order: PaymentOrder = {
    id: "pedido-teste", number: "ZW-TESTE", createdAt: "2026-12-08T12:00:00Z",
    item: marketplaceItems[0], quantity: 1, totalCents: 14550, installments: 1,
    buyer: { name: "Compradora", email: "teste@example.invalid", document: "", phone: "" },
    fulfillment: "quote", status: "awaiting_payment",
    shipping: {
      freightId: "frete-teste", status: "aguardando_pagamento", materialCents: 2000,
      freightCents: 12550, origin: "Origem", destination: "Destino", loadConditions: "",
      expiresAt: "2026-12-09T12:00:00Z", selectedQuoteId: "cotacao", payoutStatus: "pendente",
      quotes: [{ id: "cotacao", carrier: "Transportadora", amountCents: 12550, days: 2, conditions: "" }],
      pickupAt: null, carrierDeliveredAt: null, received: false,
      mtr: { status: "", number: null, documentAvailable: false },
    },
    ...alteracoes,
  };
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter><CompraComFrete order={order} /></MemoryRouter>
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  vi.stubEnv("DEV", true);
  vi.stubEnv("VITE_PAYMENT_MODE", "backend");
  vi.stubEnv("VITE_FIN04_CHECKOUT_ASAAS_SANDBOX", "true");
  window.scrollTo = vi.fn();
});
afterEach(() => {
  cleanup();
  vi.clearAllMocks();
  vi.unstubAllEnvs();
});

describe("Pix no pedido com frete", () => {
  it("abre a revisão hospedada para pagar somente o material", () => {
    abrir();
    expect(screen.getByRole("link", { name: "Pagar material com Pix no Asaas Sandbox" }))
      .toHaveAttribute("href", "/checkout/hospedado/pedido/pedido-teste");
    expect(screen.queryByRole("button", { name: "Continuar com Pix de homologação" })).not.toBeInTheDocument();
    expect(mocks.createPix).not.toHaveBeenCalled();
  });

  it("abre o acompanhamento de uma tentativa existente", () => {
    abrir({ status: "pending", method: "checkout" });
    expect(screen.getByRole("link", { name: "Acompanhar Pix do material" }))
      .toHaveAttribute("href", "/checkout/hospedado/pedido/pedido-teste/status");
  });

  it("mantém o botão anterior fora do Sandbox Asaas", () => {
    vi.stubEnv("VITE_FIN04_CHECKOUT_ASAAS_SANDBOX", "false");
    abrir();
    expect(screen.getByRole("button", { name: "Continuar com Pix de homologação" })).toBeInTheDocument();
  });
});
