import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { StatusConexaoSIGOR } from "./StatusConexaoSIGOR";
import { conexaoSIGOR, type EstadoConexaoSIGOR } from "./conexao-api";

const vinculo = { id: "CONEXAO-FICTICIA", unidade: 99001, estado: "VERIFICADA" as const,
  verificada_em: "2026-12-07T12:00:00Z", autoriza_emissao: false as const };
const conectado: EstadoConexaoSIGOR = { disponivel: true, ambiente: "HOMOLOGACAO", conexoes: [vinculo], autoriza_emissao: false };
afterEach(() => { cleanup(); vi.restoreAllMocks(); });

it("só mostra conectado após consulta confirmada da unidade correta", async () => {
  let resolver!: (v: EstadoConexaoSIGOR) => void;
  vi.spyOn(conexaoSIGOR, "consultar").mockReturnValue(new Promise(r => { resolver = r; }));
  render(<StatusConexaoSIGOR unidade={99001} />);
  expect(screen.getByRole("status")).toHaveTextContent("Verificando SIGOR…");
  expect(screen.queryByText("SIGOR conectado")).not.toBeInTheDocument();
  await act(async () => resolver(conectado));
  expect(await screen.findByText(/SIGOR conectado/)).toBeInTheDocument();
  expect(screen.getByText(/Verificada em/)).toHaveTextContent(new Date(vinculo.verificada_em).toLocaleString("pt-BR"));
  expect(screen.getByTitle(/Não representa sessão permanente nem autorização de emissão/)).toBeInTheDocument();
});

it("conexão de outra unidade não ativa o indicador do manifesto", async () => {
  vi.spyOn(conexaoSIGOR, "consultar").mockResolvedValue(conectado);
  render(<StatusConexaoSIGOR unidade={99002} />);
  expect(await screen.findByText("SIGOR não conectado")).toBeInTheDocument();
});

it("na fila geral mostra conexão cadastrada, sem atribuir unidade a um manifesto", async () => {
  vi.spyOn(conexaoSIGOR, "consultar").mockResolvedValue(conectado);
  render(<StatusConexaoSIGOR />);
  expect(await screen.findByText("SIGOR conectado")).toBeInTheDocument();
});

it.each([[
  { ...vinculo, estado: "REVOGADA" as const },
], [
  { ...vinculo, verificada_em: "invalida" },
]])("não promove conexão revogada ou data inválida a acesso verificado", async v => {
  vi.spyOn(conexaoSIGOR, "consultar").mockResolvedValue({ ...conectado, conexoes: [v] });
  render(<StatusConexaoSIGOR unidade={99001} />);
  expect(await screen.findByText("SIGOR não conectado")).toBeInTheDocument();
});

it("falha de consulta remove verde antigo sem revogar credencial", async () => {
  const consultar = vi.spyOn(conexaoSIGOR, "consultar").mockResolvedValueOnce(conectado).mockRejectedValueOnce(new Error("rede"));
  const revogar = vi.spyOn(conexaoSIGOR, "revogar");
  render(<StatusConexaoSIGOR unidade={99001} />);
  await screen.findByText(/SIGOR conectado/);
  fireEvent(window, new Event("focus"));
  expect(await screen.findByText("Status SIGOR indisponível")).toBeInTheDocument();
  expect(screen.queryByText(/Verificada em/)).not.toBeInTheDocument();
  expect(consultar).toHaveBeenCalledTimes(2);
  expect(revogar).not.toHaveBeenCalled();
});

it("descarta resposta antiga quando uma consulta mais recente já terminou", async () => {
  let antiga!: (v: EstadoConexaoSIGOR) => void;
  const consultar = vi.spyOn(conexaoSIGOR, "consultar")
    .mockReturnValueOnce(new Promise(r => { antiga = r; }))
    .mockResolvedValueOnce({ ...conectado, conexoes: [] });
  render(<StatusConexaoSIGOR />);
  fireEvent(window, new Event("focus"));
  await screen.findByText("SIGOR não conectado");
  await act(async () => antiga(conectado));
  expect(screen.getByText("SIGOR não conectado")).toBeInTheDocument();
  expect(consultar).toHaveBeenCalledTimes(2);
});

it("não anuncia conexão ativa quando a funcionalidade está desabilitada", async () => {
  vi.spyOn(conexaoSIGOR, "consultar").mockResolvedValue({ ...conectado, disponivel: false });
  render(<StatusConexaoSIGOR />);
  expect(await screen.findByText("Conexão SIGOR indisponível")).toBeInTheDocument();
});

it("limpa timers e não atualiza componente após sair da empresa", async () => {
  const timer = vi.spyOn(window, "clearInterval");
  let responder!: (v: EstadoConexaoSIGOR) => void;
  vi.spyOn(conexaoSIGOR, "consultar").mockReturnValue(new Promise(r => { responder = r; }));
  const { unmount } = render(<StatusConexaoSIGOR />);
  unmount();
  await act(async () => responder(conectado));
  await waitFor(() => expect(timer).toHaveBeenCalled());
  expect(screen.queryByRole("status")).not.toBeInTheDocument();
});
