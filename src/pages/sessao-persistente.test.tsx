import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { Link, MemoryRouter, Route, Routes, useNavigate } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AuthProvider, useAuth } from "@/contexts/AuthContext";
import { ProtectedRoute } from "@/components/ProtectedRoute";
import { armazenarTokenAutenticacao, ErroApi, obterTokenAutenticacao, removerTokenAutenticacao } from "@/services/cliente-http";
import { empresaR1, promessaControlada } from "@/test/fixtures/acesso";
import type { EmpresaAutenticada } from "@/types/empresa";
import Index from "./Index";
import Login from "./Login";

const servico = vi.hoisted(() => ({ obterEmpresaAtual: vi.fn(), entrar: vi.fn(), sair: vi.fn(), cadastrar: vi.fn() }));
vi.mock("@/services/servico-autenticacao", () => ({ servicoAutenticacao: servico }));
vi.mock("@/components/theme-toggle", () => ({ ThemeToggle: () => null }));
vi.mock("@/hooks/use-toast", () => ({ useToast: () => ({ toast: vi.fn() }) }));

function PainelTeste({ transportadora = false }: { transportadora?: boolean }) {
  const { logout } = useAuth();
  const navigate = useNavigate();
  return <main><h1>{transportadora ? "Painel da transportadora" : "Painel da empresa"}</h1><Link to="/">Voltar à landing</Link><button onClick={() => { logout(); navigate("/"); }}>Sair da conta</button></main>;
}

function abrir(caminho = "/", from?: string) {
  return render(<AuthProvider><MemoryRouter initialEntries={[{ pathname: caminho, state: { from } }]}><Routes>
    <Route path="/" element={<Index />} />
    <Route path="/login" element={<Login />} />
    <Route element={<ProtectedRoute />}>
      <Route path="/dashboard" element={<PainelTeste />} />
      <Route path="/carrier/dashboard" element={<PainelTeste transportadora />} />
      <Route path="/orders/pedido-teste" element={<h1>Pedido solicitado</h1>} />
    </Route>
  </Routes></MemoryRouter></AuthProvider>);
}

beforeEach(() => {
  vi.resetAllMocks();
  removerTokenAutenticacao();
  servico.obterEmpresaAtual.mockResolvedValue({ user: empresaR1 });
  servico.entrar.mockResolvedValue({ user: empresaR1, token: "token-sintetico-novo" });
  servico.sair.mockResolvedValue({ message: "Sessão encerrada" });
  vi.stubGlobal("IntersectionObserver", class { observe() {} unobserve() {} disconnect() {} });
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); removerTokenAutenticacao(); });

describe("retorno à landing com sessão persistente", () => {
  it("entra uma vez e volta da landing ao painel sem pedir as credenciais novamente", async () => {
    abrir("/login");
    fireEvent.change(await screen.findByLabelText("E-mail"), { target: { value: empresaR1.email } });
    fireEvent.change(screen.getByLabelText("Senha", { exact: true }), { target: { value: "senha-ficticia" } });
    fireEvent.click(screen.getByRole("button", { name: "Entrar", exact: true }));
    await screen.findByRole("heading", { name: "Painel da empresa" });
    fireEvent.click(screen.getByRole("link", { name: "Voltar à landing" }));
    const acessos = await screen.findAllByRole("link", { name: "Acessar meu painel" });
    expect(screen.queryByRole("link", { name: "Entrar" })).not.toBeInTheDocument();
    fireEvent.click(acessos[0]);
    await screen.findByRole("heading", { name: "Painel da empresa" });
    expect(servico.entrar).toHaveBeenCalledTimes(1);
    expect(obterTokenAutenticacao()).toBe("token-sintetico-novo");
  });

  it("aguarda a validação do token salvo e volta ao pedido solicitado", async () => {
    armazenarTokenAutenticacao("token-sintetico-salvo");
    const consulta = promessaControlada<{ user: EmpresaAutenticada }>();
    servico.obterEmpresaAtual.mockReturnValue(consulta.promessa);
    abrir("/login", "/orders/pedido-teste");
    expect(screen.getByRole("status")).toHaveTextContent("Restaurando sua sessão");
    expect(screen.queryByLabelText("E-mail")).not.toBeInTheDocument();
    await act(() => consulta.resolver({ user: empresaR1 }));
    await screen.findByRole("heading", { name: "Pedido solicitado" });
    expect(servico.entrar).not.toHaveBeenCalled();
    expect(obterTokenAutenticacao()).toBe("token-sintetico-salvo");
  });

  it("restaura a empresa ao remontar o aplicativo e reaproveita a sessão em /login", async () => {
    armazenarTokenAutenticacao("token-sintetico-salvo");
    const pagina = abrir();
    await screen.findAllByRole("link", { name: "Acessar meu painel" });
    pagina.unmount();
    abrir("/login");
    await screen.findByRole("heading", { name: "Painel da empresa" });
    expect(servico.obterEmpresaAtual).toHaveBeenCalledTimes(2);
    expect(servico.entrar).not.toHaveBeenCalled();
    expect(obterTokenAutenticacao()).toBe("token-sintetico-salvo");
  });

  it("retoma o portal correto para uma empresa exclusivamente transportadora", async () => {
    armazenarTokenAutenticacao("token-sintetico-transportadora");
    servico.obterEmpresaAtual.mockResolvedValue({ user: { ...empresaR1, roles: ["transportadora"] } });
    const pagina = abrir();
    const acessos = await screen.findAllByRole("link", { name: "Acessar meu painel" });
    expect(acessos.every(link => link.getAttribute("href") === "/carrier/dashboard")).toBe(true);
    pagina.unmount();
    abrir("/login");
    await screen.findByRole("heading", { name: "Painel da transportadora" });
    expect(servico.entrar).not.toHaveBeenCalled();
  });

  it("pede login quando o backend confirma que a sessão expirou", async () => {
    armazenarTokenAutenticacao("token-sintetico-expirado");
    servico.obterEmpresaAtual.mockRejectedValue(new ErroApi("Sessão expirada", 401));
    abrir("/login");
    await screen.findByLabelText("E-mail");
    expect(obterTokenAutenticacao()).toBeNull();
    expect(screen.queryByRole("heading", { name: "Painel da empresa" })).not.toBeInTheDocument();
  });

  it("mantém a credencial durante indisponibilidade e recupera sem novo login", async () => {
    armazenarTokenAutenticacao("token-sintetico-salvo");
    servico.obterEmpresaAtual.mockRejectedValueOnce(new ErroApi("Indisponível", 503)).mockResolvedValue({ user: empresaR1 });
    abrir("/login");
    await screen.findByRole("heading", { name: "Não foi possível confirmar sua sessão" });
    expect(obterTokenAutenticacao()).toBe("token-sintetico-salvo");
    fireEvent.click(screen.getByRole("button", { name: /Tentar novamente/i }));
    await screen.findByRole("heading", { name: "Painel da empresa" });
    expect(servico.entrar).not.toHaveBeenCalled();
  });

  it("encerra a persistência ao escolher Sair e mantém a landing acessível", async () => {
    armazenarTokenAutenticacao("token-sintetico-salvo");
    abrir("/login");
    fireEvent.click(await screen.findByRole("button", { name: "Sair da conta" }));
    await screen.findAllByRole("link", { name: "Entrar" });
    await waitFor(() => expect(obterTokenAutenticacao()).toBeNull());
    expect(servico.sair).toHaveBeenCalledTimes(1);
    expect(screen.queryByRole("link", { name: "Acessar meu painel" })).not.toBeInTheDocument();
  });
});
