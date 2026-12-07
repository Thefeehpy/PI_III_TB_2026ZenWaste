import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import Dashboard from "./Dashboard";
import { consultarPainelMTR } from "@/features/mtr/painel-api";
import { servicoPedidos } from "@/services/servico-pedidos";
import type { PaymentOrder } from "@/types/payment";

const estado = vi.hoisted(() => ({ roles: ["vendedora"], erroEstoque: null as string | null }));
vi.mock("@/contexts/AuthContext", () => ({ useAuth: () => ({ user: { id: "empresa-1", razaoSocial: "Empresa de teste", roles: estado.roles }, sessionVersion: 1 }) }));
vi.mock("@/contexts/InventoryContext", () => ({ useEstoque: () => ({ itens: [], movimentacoes: [], carregando: false, erro: estado.erroEstoque, erroMovimentacoes: null, atualizarEstoque: vi.fn() }) }));
vi.mock("@/contexts/MarketplaceContext", () => ({ useAnuncios: () => ({ anunciosEmpresa: [], carregandoEmpresa: false, erroEmpresa: null, atualizarAnunciosEmpresa: vi.fn() }) }));
vi.mock("@/features/mtr/painel-api", async original => ({ ...await original<typeof import("@/features/mtr/painel-api")>(), consultarPainelMTR: vi.fn() }));
vi.mock("@/services/servico-pedidos", () => ({ servicoPedidos: { listarColetasVendedora: vi.fn() } }));
const painel = { resultados: [], contagens: { aguardando_emissao: 17, aguardando_pagamento: 4, rascunhos: 0, historico: 0 }, paginacao: { pagina: 1, tamanho_pagina: 10, total: 17, total_paginas: 2 } };
const pedido = (status: PaymentOrder["status"]): PaymentOrder => ({ id: status, number: "ZW-TESTE", createdAt: "2026-12-01", quantity: 100, totalCents: 10000, status, fulfillment: "pickup", installments: 1, buyer: { name: `Compradora ${status}`, email: "teste@example.test", phone: "11999990000", document: "11222333000181" }, item: { id: "1", name: "Papelão", type: "Papel", unit: "kg", quantity: 100, price: 1, description: "", imageUrl: "", company: "Teste", location: "" }, pickup: { date: "2099-12-01", status: "approved", version: 1, rejectionReason: "", respondedAt: null } });

function abrir() {
  const cache = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: 0 } } });
  return render(<QueryClientProvider client={cache}><MemoryRouter><Dashboard /></MemoryRouter></QueryClientProvider>);
}

describe("nova composição da Visão geral", () => {
  beforeEach(() => {
    vi.clearAllMocks(); estado.roles = ["vendedora"]; estado.erroEstoque = null;
    vi.mocked(consultarPainelMTR).mockResolvedValue(painel);
    vi.mocked(servicoPedidos.listarColetasVendedora).mockResolvedValue([pedido("paid"), pedido("awaiting_payment")]);
  });

  it("usa contagens do servidor e mostra só a coleta aprovada e paga, sem inventar horário", async () => {
    abrir();
    const proximas = screen.getByRole("region", { name: "Próximas coletas" });
    expect(await within(proximas).findByText("Compradora paid")).toBeVisible();
    expect(within(proximas).queryByText("Compradora awaiting_payment")).not.toBeInTheDocument();
    expect(proximas).not.toHaveTextContent("09:00");
    expect(screen.getByRole("link", { name: /Coletas agendadas/ })).toHaveTextContent("1");
    expect(screen.getByRole("region", { name: "MTR Inteligente" })).toHaveTextContent("17");
    expect(consultarPainelMTR).toHaveBeenCalledTimes(1);
    expect(screen.getByRole("link", { name: "Ver agenda" })).toHaveAttribute("href", "/dashboard/coletas");
  });

  it("informa indisponibilidade sem transformar falhas em zero ou agenda vazia", async () => {
    estado.erroEstoque = "Falha no estoque";
    vi.mocked(servicoPedidos.listarColetasVendedora).mockRejectedValue(new Error("Falha nas coletas"));
    vi.mocked(consultarPainelMTR).mockRejectedValue(new Error("Falha no MTR"));
    abrir();
    expect(await screen.findByText("Não foi possível carregar as coletas.")).toBeVisible();
    expect(screen.getByRole("link", { name: /Coletas agendadas/ })).toHaveTextContent("—");
    expect(screen.getByRole("link", { name: /Estoque disponível/ })).toHaveTextContent("—");
    expect(screen.queryByText("Nenhuma coleta confirmada para hoje ou os próximos dias.")).not.toBeInTheDocument();
    expect(screen.queryByText("Nenhuma pendência no momento.")).not.toBeInTheDocument();
  });

  it("não consulta a agenda da vendedora nem oferece criar anúncio para uma compradora", async () => {
    estado.roles = ["compradora"];
    abrir();
    await waitFor(() => expect(consultarPainelMTR).toHaveBeenCalledOnce());
    expect(servicoPedidos.listarColetasVendedora).not.toHaveBeenCalled();
    expect(screen.queryByRole("link", { name: "Criar anúncio" })).not.toBeInTheDocument();
    expect(screen.getByText("Disponível para empresas vendedoras.")).toBeVisible();
  });
});
