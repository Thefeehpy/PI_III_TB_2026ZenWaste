import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { ConexaoSIGOR } from "./ConexaoSIGOR";
import { conexaoSIGOR, type VinculoConexaoSIGOR } from "./conexao-api";
import { servicoMTR } from "./servico";

const vinculo: VinculoConexaoSIGOR = { id: "conexao-1", unidade: 12345, estado: "VERIFICADA", verificada_em: "2026-12-07T12:00:00Z", autoriza_emissao: false };
function estado(disponivel = true, conexoes: VinculoConexaoSIGOR[] = []) {
  vi.spyOn(conexaoSIGOR, "consultar").mockResolvedValue({ disponivel, ambiente: "HOMOLOGACAO", conexoes, autoriza_emissao: false });
}
afterEach(() => { cleanup(); vi.restoreAllMocks(); });

it("permite conectar pela sessão da empresa sem exigir identificação individual", async () => {
  estado();
  const conectar = vi.spyOn(conexaoSIGOR, "conectar");
  const declarar = vi.spyOn(servicoMTR, "declararResponsavel");
  render(<ConexaoSIGOR empresa="Empresa teste" voltar={vi.fn()} />);
  await screen.findByText("Não conectado");
  expect(screen.getByRole("button", { name: "Verificar e conectar" })).toBeEnabled();
  expect(screen.getByLabelText("Senha do SIGOR")).toBeEnabled();
  expect(screen.getByText("Conexão não é autorização")).toBeInTheDocument();
  expect(conectar).not.toHaveBeenCalled();
  expect(declarar).not.toHaveBeenCalled();
  expect(screen.queryByLabelText("Usuário pessoal")).not.toBeInTheDocument();
  expect(screen.queryByLabelText("Senha pessoal")).not.toBeInTheDocument();
  expect(screen.queryByText("Dados da empresa")).not.toBeInTheDocument();
});

it("envia acesso somente sob comando e limpa a senha após sucesso", async () => {
  estado();
  const conectar = vi.spyOn(conexaoSIGOR, "conectar").mockResolvedValue(vinculo);
  const voltar = vi.fn();
  render(<ConexaoSIGOR empresa="Empresa teste" voltar={voltar} />);
  await waitFor(() => expect(screen.getByLabelText("Senha do SIGOR")).toBeEnabled());
  fireEvent.change(screen.getByLabelText("CPF ou CNPJ de acesso ao SIGOR"), { target: { value: "00.000.000/0000-01" } });
  fireEvent.change(screen.getByLabelText("Senha do SIGOR"), { target: { value: " SENHA-FICTICIA " } });
  fireEvent.change(screen.getByLabelText("Código da unidade"), { target: { value: "12345" } });
  expect(conectar).not.toHaveBeenCalled();
  fireEvent.submit(screen.getByRole("button", { name: "Verificar e conectar" }).closest("form")!);
  await screen.findByText("Acesso verificado");
  expect(conectar).toHaveBeenCalledExactlyOnceWith("00000000000001", " SENHA-FICTICIA ", 12345);
  expect(screen.getByLabelText("Senha do SIGOR")).toHaveValue("");
  fireEvent.click(screen.getByRole("button", { name: "Continuar no MTR" }));
  expect(voltar).toHaveBeenCalledOnce();
});

it("falha de autenticação limpa senha e não cria estado conectado", async () => {
  estado(); vi.spyOn(conexaoSIGOR, "conectar").mockRejectedValue(new Error("Não foi possível confirmar o acesso."));
  render(<ConexaoSIGOR empresa="Empresa teste" voltar={vi.fn()} />);
  await waitFor(() => expect(screen.getByLabelText("Senha do SIGOR")).toBeEnabled());
  fireEvent.change(screen.getByLabelText("Senha do SIGOR"), { target: { value: "FICTICIA" } });
  fireEvent.submit(screen.getByRole("button", { name: "Verificar e conectar" }).closest("form")!);
  await screen.findByRole("alert");
  expect(screen.getByLabelText("Senha do SIGOR")).toHaveValue("");
  expect(screen.getByText("Não conectado")).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Continuar no MTR" })).not.toBeInTheDocument();
});

it("permite o CPF do usuário SIGOR sem login pessoal adicional do ZenWaste", async () => {
  estado();
  const conectar = vi.spyOn(conexaoSIGOR, "conectar").mockResolvedValue(vinculo);
  render(<ConexaoSIGOR empresa="Empresa teste" voltar={vi.fn()} />);
  await waitFor(() => expect(screen.getByLabelText("Senha do SIGOR")).toBeEnabled());
  fireEvent.change(screen.getByLabelText("CPF ou CNPJ de acesso ao SIGOR"), { target: { value: "123.456.789-01" } });
  fireEvent.change(screen.getByLabelText("Senha do SIGOR"), { target: { value: "SENHA-FICTICIA" } });
  fireEvent.change(screen.getByLabelText("Código da unidade"), { target: { value: "12345" } });
  fireEvent.submit(screen.getByRole("button", { name: "Verificar e conectar" }).closest("form")!);
  await screen.findByText("Acesso verificado");
  expect(conectar).toHaveBeenCalledExactlyOnceWith("12345678901", "SENHA-FICTICIA", 12345);
});

it("revoga somente após confirmação do backend e reflete indisponibilidade do ambiente", async () => {
  estado(true, [vinculo]);
  const revogar = vi.spyOn(conexaoSIGOR, "revogar").mockResolvedValue({ ...vinculo, estado: "REVOGADA" });
  render(<ConexaoSIGOR empresa="Empresa teste" voltar={vi.fn()} />);
  fireEvent.click(await screen.findByRole("button", { name: "Revogar conexão" }));
  await screen.findByText("Não conectado");
  expect(revogar).toHaveBeenCalledExactlyOnceWith(vinculo.id);
});

it("não oferece autenticação quando o servidor não habilitou a conexão", async () => {
  estado(false);
  render(<ConexaoSIGOR empresa="Empresa teste" voltar={vi.fn()} />);
  await screen.findByText(/precisa ser habilitada/);
  expect(screen.getByRole("button", { name: "Verificar e conectar" })).toBeDisabled();
});
