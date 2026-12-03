import { cleanup, render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import Pagina from "./PaginaCheckoutHospedado";
vi.mock("@/contexts/AuthContext", () => ({ useAuth: () => ({ user: null, sessionVersion: 1 }) }));
const abrir = (path = "/checkout/hospedado") => render(<MemoryRouter initialEntries={[path]}><Routes><Route path="/checkout/hospedado/*" element={<Pagina/>}/></Routes></MemoryRouter>);
beforeEach(() => { localStorage.clear(); window.scrollTo = vi.fn(); });
afterEach(() => { cleanup(); vi.unstubAllEnvs(); });
describe("entrada do checkout hospedado", () => {
  it("inicia conectado indisponível e exige escolha explícita para demonstração", () => {
    abrir();
    expect(screen.getByText("Conectado · ainda não disponível")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Abrir pedido de demonstração" })).toBeInTheDocument();
    expect(screen.queryByText("Resumo do material")).not.toBeInTheDocument();
  });
  it("produção não oferece a demonstração", () => {
    vi.stubEnv("DEV", false); vi.stubEnv("MODE", "production"); abrir();
    expect(screen.queryByRole("button", { name: "Abrir pedido de demonstração" })).not.toBeInTheDocument();
    expect(screen.getByText("Conectado · ainda não disponível")).toBeInTheDocument();
  });
  it("query de demo ou approved em produção não habilita fixtures ou confirmação", () => {
    vi.stubEnv("DEV", false); vi.stubEnv("MODE", "production");
    abrir("/checkout/hospedado/pedido/pedido-demo-fin04/status?demo=A&approved=true");
    expect(screen.getByRole("heading", { name: "Checkout conectado ainda indisponível" })).toBeInTheDocument();
    expect(screen.queryByText("Demonstração · dados fictícios")).not.toBeInTheDocument();
    expect(screen.queryByText("Confirmado pelo serviço simulado")).not.toBeInTheDocument();
  });
});
