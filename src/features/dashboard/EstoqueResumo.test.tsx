import { fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { EstoqueResumo } from "./EstoqueResumo";
import { resumirEstoque } from "./estoque";
import type { ItemEstoque } from "@/types/estoque";

const item: ItemEstoque = { id: "1", name: "Papelão", type: "Papel", quantity: 120, availableQuantity: 100, committedQuantity: 20, unit: "kg", description: "", targetQuantity: 0, deadline: "", status: "concluido", createdAt: "", updatedAt: "" };
const materiais = resumirEstoque([item, { ...item, id: "2", name: "Caixas", unit: "un", availableQuantity: 5 }]).materiais;

describe("tabela compacta da Visão geral", () => {
  it("busca sem depender de acentos, calcula o subtotal visível e preserva itens sem estimativa", () => {
    render(<MemoryRouter><EstoqueResumo materiais={materiais} carregando={false} erro={null} atualizar={vi.fn()} /></MemoryRouter>);
    expect(screen.getByText("Caixas")).toBeVisible();
    expect(screen.getByRole("row", { name: /Caixas/ })).toHaveTextContent("Sem estimativa");
    fireEvent.change(screen.getByLabelText("Buscar material no estoque"), { target: { value: "papelao" } });
    expect(screen.queryByText("Caixas")).not.toBeInTheDocument();
    const subtotal = screen.getByRole("row", { name: /Subtotal da busca/ });
    expect(subtotal).toHaveTextContent("100 kg");
    expect(subtotal).toHaveTextContent("62,00");
    fireEvent.change(screen.getByLabelText("Buscar material no estoque"), { target: { value: "inexistente" } });
    expect(screen.getByText("Nenhum material corresponde à busca.")).toBeVisible();
    expect(screen.queryByRole("row", { name: /Subtotal da busca/ })).not.toBeInTheDocument();
  });

  it("oculta o retrato antigo quando a consulta falha e permite tentar novamente", () => {
    const atualizar = vi.fn();
    render(<MemoryRouter><EstoqueResumo materiais={materiais} carregando={false} erro="Estoque indisponível" atualizar={atualizar} /></MemoryRouter>);
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
    fireEvent.click(within(screen.getByRole("alert")).getByRole("button", { name: "Tentar novamente" }));
    expect(atualizar).toHaveBeenCalledOnce();
  });
});
