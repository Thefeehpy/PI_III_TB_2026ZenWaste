import { fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { PortalTransportadora } from "./PortalTransportadora";

vi.mock("@/components/theme-toggle", () => ({ ThemeToggle: () => null }));

const transporte = vi.fn();
beforeEach(() => { transporte.mockReset(); vi.stubGlobal("fetch", transporte); });
afterEach(() => vi.unstubAllGlobals());
function abrir() { return render(<MemoryRouter><PortalTransportadora /></MemoryRouter>); }

describe("portal demonstrativo da transportadora", () => {
  it("combina busca sem acentos, filtros e paginação e recupera uma consulta vazia", () => {
    abrir();
    expect(screen.getByRole("button", { name: "Ver detalhes do frete FRT-1042" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Próxima página" }));
    expect(screen.getByRole("button", { name: "Ver detalhes do frete FRT-1047" })).toBeInTheDocument();
    fireEvent.change(screen.getByRole("textbox", { name: "Buscar frete, origem ou destino" }), { target: { value: "plastico" } });
    expect(screen.getByRole("button", { name: "Ver detalhes do frete FRT-1042" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Ver detalhes do frete FRT-1046" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Filtros" }));
    fireEvent.change(screen.getByLabelText("Entrega prevista até"), { target: { value: "2026-11-25" } });
    expect(screen.queryByRole("button", { name: "Ver detalhes do frete FRT-1046" })).not.toBeInTheDocument();
    fireEvent.change(screen.getByRole("textbox", { name: "Buscar frete, origem ou destino" }), { target: { value: "inexistente" } });
    expect(screen.getByRole("heading", { name: "Nenhuma oportunidade encontrada" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Limpar busca e filtros" }));
    expect(screen.getByRole("button", { name: "Ver detalhes do frete FRT-1042" })).toBeInTheDocument();
  });

  it("preserva rascunhos por frete e impede que simular proposta contrate transporte ou faça HTTP", () => {
    abrir();
    fireEvent.change(screen.getByLabelText("Valor total do frete"), { target: { value: "1.250,00" } });
    fireEvent.change(screen.getByLabelText("Prazo de entrega (dias)"), { target: { value: "2" } });
    fireEvent.click(screen.getByRole("button", { name: "Ver detalhes do frete FRT-1043" }));
    expect(screen.getByLabelText("Valor total do frete")).toHaveValue("");
    fireEvent.click(screen.getByRole("button", { name: "Ver detalhes do frete FRT-1042" }));
    expect(screen.getByLabelText("Valor total do frete")).toHaveValue("1.250,00");
    fireEvent.click(screen.getByRole("button", { name: "Simular proposta" }));
    expect(screen.getByRole("button", { name: "Proposta simulada" })).toBeDisabled();
    expect(screen.queryByRole("button", { name: "Ver detalhes do frete FRT-1042" })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Ver minhas cotações" }));
    expect(screen.getByRole("heading", { level: 1, name: "Minhas cotações" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Ver detalhes do frete FRT-1042" })).toBeInTheDocument();
    expect(screen.getAllByText(/1\.250,00/).length).toBeGreaterThan(0);
    fireEvent.click(within(screen.getByRole("navigation", { name: "Navegação da transportadora" })).getByRole("button", { name: "Fretes contratados" }));
    expect(screen.queryByRole("button", { name: "Ver detalhes do frete FRT-1042" })).not.toBeInTheDocument();
    expect(transporte).not.toHaveBeenCalled();
  });

  it("rejeita preço e prazo inválidos sem criar cotação e mantém os dados editáveis", () => {
    abrir();
    fireEvent.change(screen.getByLabelText("Valor total do frete"), { target: { value: "-50" } });
    fireEvent.change(screen.getByLabelText("Prazo de entrega (dias)"), { target: { value: "0" } });
    fireEvent.click(screen.getByRole("button", { name: "Simular proposta" }));
    expect(screen.getByLabelText("Valor total do frete")).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByLabelText("Prazo de entrega (dias)")).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByLabelText("Valor total do frete")).toHaveFocus();
    expect(screen.getByRole("button", { name: "Ver detalhes do frete FRT-1042" })).toBeInTheDocument();
    expect(transporte).not.toHaveBeenCalled();
  });

  it("mantém recebimento confirmado e divergência de auditoria como fatos independentes", () => {
    abrir();
    fireEvent.click(screen.getByRole("button", { name: "Histórico" }));
    fireEvent.click(screen.getByRole("button", { name: "Ver detalhes do frete FRT-1029" }));
    expect(screen.getByText("Confirmado pela compradora")).toBeInTheDocument();
    expect(screen.getByText("Divergência no CT-e em análise")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /confirmar.*recebimento/i })).not.toBeInTheDocument();
  });
});
