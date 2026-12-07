import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { InventoryReservations } from "./InventoryReservations";
import { servicoReservas } from "@/services/servico-reservas";
import type { Reserva } from "@/types/reserva";

const mocks = vi.hoisted(() => ({ atualizarEstoque: vi.fn(), erroEstoque: null as string | null }));
vi.mock("@/contexts/AuthContext", () => ({ useAuth: () => ({ user: { id: "empresa-1" } }) }));
vi.mock("@/contexts/InventoryContext", () => ({ useEstoque: () => ({ itens: [{ id: "1", name: "Papelão", unit: "kg", quantity: 1500, committedQuantity: 500, availableQuantity: 1000 }], atualizarEstoque: mocks.atualizarEstoque, erro: mocks.erroEstoque, carregando: false }) }));
vi.mock("@/services/servico-reservas", () => ({ servicoReservas: { listarReservas: vi.fn(), atualizarSituacao: vi.fn(), atualizarReserva: vi.fn(), cadastrarReserva: vi.fn() } }));

const reserva: Reserva = { id: "r1", itemId: "1", itemName: "Papelão", itemType: "Papel", unit: "kg", currentQuantity: 1500, missingQuantity: 0, buyerCompanyId: 2, orderId: null, modality: "compromisso", buyerName: "Compradora Alfa", buyerPhone: "11999990001", quantity: 500, unitPrice: 1, totalPrice: 500, status: "pronta", note: "", deadline: "2027-12-10", reservedAt: "2026-12-07", finalizedAt: "" };
function montar() { return render(<MemoryRouter><InventoryReservations /></MemoryRouter>); }
async function expandir() { fireEvent.click(await screen.findByRole("button", { name: /Detalhes da reserva de Papelão/ })); }

describe("reservas na tela de estoque", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mocks.erroEstoque = null;
    vi.mocked(servicoReservas.listarReservas).mockResolvedValue({ items: [reserva] });
    vi.mocked(servicoReservas.atualizarSituacao).mockResolvedValue({ reservation: { ...reserva, status: "finalizada" } });
  });

  it("só registra a saída após confirmação e atualiza estoque e reservas", async () => {
    montar();
    await expandir();
    fireEvent.click(screen.getByRole("button", { name: "Registrar saída e concluir" }));
    expect(servicoReservas.atualizarSituacao).not.toHaveBeenCalled();
    const confirmacao = screen.getByRole("alertdialog");
    expect(within(confirmacao).getByText(/Saldo após a saída: 1.000 kg/)).toBeVisible();
    fireEvent.click(within(confirmacao).getByRole("button", { name: "Confirmar" }));
    await waitFor(() => expect(servicoReservas.atualizarSituacao).toHaveBeenCalledWith("r1", "finalizada"));
    await waitFor(() => expect(mocks.atualizarEstoque).toHaveBeenCalledTimes(1));
    expect(servicoReservas.listarReservas).toHaveBeenCalledTimes(2);
  });

  it("encaminha reservas de pedidos sem oferecer baixa manual", async () => {
    vi.mocked(servicoReservas.listarReservas).mockResolvedValue({ items: [{ ...reserva, orderId: "pedido-1" }] });
    montar(); await expandir();
    expect(screen.getByRole("link", { name: "Abrir pedido" })).toHaveAttribute("href", "/orders/pedido-1");
    expect(screen.queryByRole("button", { name: "Registrar saída e concluir" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Cancelar reserva" })).not.toBeInTheDocument();
  });

  it("não permite concluir captação incompleta e edita a reserva selecionada", async () => {
    vi.mocked(servicoReservas.listarReservas).mockResolvedValue({ items: [{ ...reserva, id: "meta-2", modality: "captacao", status: "em_captacao", missingQuantity: 200, quantity: 1700 }] });
    vi.mocked(servicoReservas.atualizarReserva).mockResolvedValue({ reservation: reserva });
    montar(); await expandir();
    expect(screen.getByRole("button", { name: "Concluir meta de captação" })).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: "Editar" }));
    fireEvent.change(screen.getByLabelText(/Quantidade/), { target: { value: "1600" } });
    fireEvent.click(screen.getByRole("button", { name: "Salvar reserva" }));
    await waitFor(() => expect(servicoReservas.atualizarReserva).toHaveBeenCalledWith("meta-2", { quantity: 1600, deadline: "2027-12-10" }));
  });

  it("preserva a confirmação com erro do servidor e bloqueia envio repetido", async () => {
    let rejeitar!: (e: Error) => void;
    vi.mocked(servicoReservas.atualizarSituacao).mockImplementation(() => new Promise((_, reject) => { rejeitar = reject; }));
    montar(); await expandir();
    fireEvent.click(screen.getByRole("button", { name: "Registrar saída e concluir" }));
    fireEvent.click(screen.getByRole("button", { name: "Confirmar" }));
    expect(screen.getByRole("button", { name: "Salvando…" })).toBeDisabled();
    rejeitar(new Error("Saldo insuficiente"));
    expect(await screen.findByRole("alert")).toHaveTextContent("Saldo insuficiente");
    expect(screen.getByRole("alertdialog")).toBeVisible();
    expect(servicoReservas.atualizarSituacao).toHaveBeenCalledTimes(1);
    expect(mocks.atualizarEstoque).not.toHaveBeenCalled();
  });

  it("orienta o cadastro pelos materiais sem oferecer criação nesta aba", async () => {
    vi.mocked(servicoReservas.listarReservas).mockResolvedValue({ items: [] });
    montar();
    expect(await screen.findByText("As reservas criadas nos materiais aparecerão aqui.")).toBeVisible();
    expect(screen.queryByRole("button", { name: "Nova reserva" })).not.toBeInTheDocument();
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Ir para materiais" })).toHaveAttribute("href", "/dashboard/inventory");
    expect(servicoReservas.cadastrarReserva).not.toHaveBeenCalled();
  });

  it("mantém histórico pesquisável sem oferecer ações em registros encerrados", async () => {
    vi.mocked(servicoReservas.listarReservas).mockResolvedValue({ items: [reserva, { ...reserva, id: "encerrada", itemName: "Vidro", status: "finalizada" }] });
    montar(); await screen.findByText("Compradora Alfa");
    expect(screen.queryByText("Vidro", { exact: true })).not.toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Filtrar reservas"), { target: { value: "historico" } });
    fireEvent.click(screen.getByRole("button", { name: /Detalhes da reserva de Vidro/ }));
    expect(screen.queryByRole("button", { name: "Registrar saída e concluir" })).not.toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Buscar material ou comprador"), { target: { value: "inexistente" } });
    expect(screen.getByText("Nenhuma reserva corresponde aos filtros.")).toBeVisible();
  });
});
