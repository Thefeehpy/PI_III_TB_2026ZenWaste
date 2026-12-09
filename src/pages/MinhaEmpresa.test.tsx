import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { MemoryRouter } from "react-router-dom";
import MinhaEmpresa from "./MinhaEmpresa";
import type { EmpresaAutenticada } from "@/types/empresa";

const estado = vi.hoisted(() => ({ user: null as EmpresaAutenticada | null, retrySession: vi.fn(), isLoading: false }));
vi.mock("@/contexts/AuthContext", () => ({ useAuth: () => estado }));
const empresa: EmpresaAutenticada = { id: "1", razaoSocial: "Empresa de teste", cnpj: "11222333000181", email: "conta@example.test", telefone: "11999999999", segmento: "Indústria", ativo: true, roles: ["vendedora", "compradora"] };
beforeEach(() => { estado.user = empresa; estado.isLoading = false; estado.retrySession.mockReset(); });
afterEach(() => { cleanup(); vi.restoreAllMocks(); vi.unstubAllGlobals(); });
const pagina = () => <MemoryRouter><MinhaEmpresa /></MemoryRouter>;

it("copia email e CNPJ da sessao sem usar mascara ou dados de outra empresa", async () => {
  const writeText = vi.fn().mockResolvedValue(undefined);
  vi.stubGlobal("navigator", { clipboard: { writeText } });
  render(pagina());
  fireEvent.click(screen.getByRole("button", { name: "Copiar E-mail de acesso ao ZenWaste" }));
  expect(await screen.findByText("E-mail copiado.")).toBeVisible();
  expect(writeText).toHaveBeenLastCalledWith(empresa.email);
  fireEvent.click(screen.getByRole("button", { name: "Copiar CNPJ" }));
  expect(await screen.findByText("CNPJ copiado.")).toBeVisible();
  expect(writeText).toHaveBeenLastCalledWith(empresa.cnpj);
});

it("oferece copia manual se o navegador bloquear a area de transferencia", async () => {
  vi.stubGlobal("navigator", { clipboard: { writeText: vi.fn().mockRejectedValue(new Error("Bloqueado")) } });
  render(pagina());
  fireEvent.click(screen.getByRole("button", { name: "Copiar CNPJ" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("copie manualmente");
});

it("acompanha troca e encerramento da sessao sem manter o cadastro anterior", () => {
  const { rerender } = render(pagina());
  expect(screen.getByText(empresa.email)).toBeVisible();
  estado.user = { ...empresa, id: "2", email: "outra@example.test" };
  rerender(pagina());
  expect(screen.queryByText(empresa.email)).not.toBeInTheDocument();
  expect(screen.getByText("outra@example.test")).toBeVisible();
  estado.user = null; rerender(pagina());
  expect(screen.queryByText("outra@example.test")).not.toBeInTheDocument();
  expect(screen.getByRole("status")).toHaveTextContent("Aguardando confirmação");
});

it("atualiza a identidade pelo mecanismo existente de sessao", () => {
  render(pagina());
  fireEvent.click(screen.getByRole("button", { name: "Atualizar dados" }));
  expect(estado.retrySession).toHaveBeenCalledOnce();
  expect(screen.getByRole("link", { name: "Acessar MTR Inteligente" })).toHaveAttribute("href", "/dashboard/mtr");
});
