import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { BotaoNotificacoes } from "./BotaoNotificacoes";
import { AppSidebar } from "./AppSidebar";
import { SidebarProvider } from "./ui/sidebar";
import { AtualizacoesNotificacoes } from "./AtualizacoesNotificacoes";

const mocks = vi.hoisted(() => ({
  marcar: vi.fn(),
  toast: vi.fn(),
  refetch: vi.fn(),
  dados: {
    unreadCount: 1, pendingCounts: { coletas: 2 },
    items: [{ id: "evento-1", title: "Coleta atualizada", description: "A data foi confirmada.",
      target: "/orders/pedido-1", createdAt: "2026-12-06T12:00:00Z", readAt: null }],
  },
}));
vi.mock("@/hooks/use-notificacoes", () => ({
  useNotificacoes: () => ({
    lista: { data: mocks.dados, isPending: false, isError: false, refetch: mocks.refetch },
    marcar: { mutate: mocks.marcar }, marcarTodas: { mutate: vi.fn() },
  }),
}));
vi.mock("@/contexts/AuthContext", () => ({
  useAuth: () => ({ user: { id: "empresa-1", razaoSocial: "Empresa de teste" }, sessionVersion: 1, logout: vi.fn() }),
}));
vi.mock("sonner", () => ({ toast: Object.assign(mocks.toast, { dismiss: vi.fn() }) }));
afterEach(() => { cleanup(); vi.clearAllMocks(); });
describe("Painel do sino", () => {
  it("abre a prévia, informa leitura e navega para o registro", () => {
    render(<MemoryRouter><BotaoNotificacoes /></MemoryRouter>);
    fireEvent.click(screen.getByRole("button", { name: "Notificações: 1 não lidas" }));
    const link = screen.getByRole("link", { name: /Coleta atualizada/ });
    expect(link.getAttribute("href")).toBe("/orders/pedido-1");
    fireEvent.click(link);
    expect(mocks.marcar).toHaveBeenCalledWith({ id: "evento-1", read: true });
  });
  it("exibe pendências da sidebar independentemente da leitura", () => {
    mocks.dados.unreadCount = 0;
    render(<MemoryRouter><SidebarProvider><AppSidebar /></SidebarProvider></MemoryRouter>);
    expect(screen.getByRole("status", { name: "2 ações pendentes em Coletas" })).toBeTruthy();
    expect(screen.queryByRole("link", { name: "Notificações" })).toBeNull();
    mocks.dados.unreadCount = 1;
  });
  it("remove o badge quando a última pendência foi resolvida", () => {
    mocks.dados.pendingCounts.coletas = 0;
    render(<MemoryRouter><SidebarProvider><AppSidebar /></SidebarProvider></MemoryRouter>);
    expect(screen.queryByRole("status")).toBeNull();
    mocks.dados.pendingCounts.coletas = 2;
  });
  it("avisa apenas sobre eventos novos e evita repetir o toast", () => {
    const vista = render(<MemoryRouter><AtualizacoesNotificacoes /></MemoryRouter>);
    expect(mocks.toast).not.toHaveBeenCalled();
    const antigos = mocks.dados;
    mocks.dados = { ...antigos, items: [{ ...antigos.items[0], id: "evento-novo" }, ...antigos.items] };
    vista.rerender(<MemoryRouter><AtualizacoesNotificacoes /></MemoryRouter>);
    expect(mocks.toast).toHaveBeenCalledTimes(1);
    expect(mocks.toast).toHaveBeenCalledWith("Coleta atualizada", expect.objectContaining({
      closeButton: true, position: "top-right", duration: 6000,
    }));
    mocks.dados = { ...mocks.dados };
    vista.rerender(<MemoryRouter><AtualizacoesNotificacoes /></MemoryRouter>);
    expect(mocks.toast).toHaveBeenCalledTimes(1);
    mocks.dados = antigos;
  });
});
