import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";
import { NegociacaoCotacao } from "./NegociacaoCotacao";
import type { CotacaoFreteDTO } from "@/features/auditoria-fretes/tipos-api";

const api = vi.hoisted(() => ({ negociarCotacao: vi.fn(), aceitarContraproposta: vi.fn() }));
vi.mock("@/features/auditoria-fretes/servico-http-auditoria-fretes", () => ({ criarServicoHttpAuditoriaFretes: () => api }));
const cotacao = (compradora = false): CotacaoFreteDTO => ({ id: "cotacao", transportadora: { id: 3, razao_social: "Transportadora teste" }, valor: "125.50", prazo_dias: 2, observacao: "Seguro incluso", aprovada: false, versao_negociacao: 2, ofertada_por_id: compradora ? 2 : 3 });
beforeEach(() => { vi.resetAllMocks(); api.negociarCotacao.mockResolvedValue({}); api.aceitarContraproposta.mockResolvedValue({}); });

it("envia contraproposta com a versão revisada e só atualiza após confirmação", async () => {
  const atualizar = vi.fn();
  render(<NegociacaoCotacao freteId="frete" cotacao={cotacao()} papel="compradora" aberta atualizar={atualizar} />);
  fireEvent.click(screen.getByRole("button", { name: "Fazer contraproposta" }));
  fireEvent.change(screen.getByLabelText("Novo valor total do frete (R$)"), { target: { value: "110,00" } });
  fireEvent.change(screen.getByLabelText("Mensagem para a outra empresa"), { target: { value: "Podemos fechar?" } });
  fireEvent.click(screen.getByRole("button", { name: "Enviar contraproposta" }));
  await waitFor(() => expect(atualizar).toHaveBeenCalledTimes(1));
  expect(api.negociarCotacao).toHaveBeenCalledExactlyOnceWith("frete", { cotacao_id: "cotacao", versao: 2, valor: "110.00", prazo_dias: 2, observacao: "Podemos fechar?" });
});

it("permite à transportadora aceitar sem reenviar um valor diferente", async () => {
  const atualizar = vi.fn();
  render(<NegociacaoCotacao freteId="frete" cotacao={cotacao(true)} papel="transportadora" aberta atualizar={atualizar} />);
  fireEvent.click(screen.getByRole("button", { name: /Aceitar contraproposta de/ }));
  await waitFor(() => expect(atualizar).toHaveBeenCalledTimes(1));
  expect(api.aceitarContraproposta).toHaveBeenCalledExactlyOnceWith("frete", "cotacao", 2);
  expect(api.negociarCotacao).not.toHaveBeenCalled();
});

it("a compradora aguarda resposta da própria contraproposta", () => {
  render(<NegociacaoCotacao freteId="frete" cotacao={cotacao(true)} papel="compradora" aberta atualizar={vi.fn()} />);
  expect(screen.getByText(/aguardando resposta da transportadora/)).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Fazer contraproposta" })).not.toBeInTheDocument();
});

it("preserva a oferta digitada quando a versão está desatualizada", async () => {
  api.negociarCotacao.mockRejectedValue(new Error("A negociação mudou. Atualize a proposta."));
  const atualizar = vi.fn();
  render(<NegociacaoCotacao freteId="frete" cotacao={cotacao()} papel="compradora" aberta atualizar={atualizar} />);
  fireEvent.click(screen.getByRole("button", { name: "Fazer contraproposta" }));
  fireEvent.change(screen.getByLabelText("Novo valor total do frete (R$)"), { target: { value: "110,00" } });
  fireEvent.click(screen.getByRole("button", { name: "Enviar contraproposta" }));
  await screen.findByRole("alert");
  expect(screen.getByLabelText("Novo valor total do frete (R$)")).toHaveValue("110,00");
  expect(atualizar).not.toHaveBeenCalled();
});

it("encerra as ações de negociação quando a proposta já foi escolhida", () => {
  render(<NegociacaoCotacao freteId="frete" cotacao={cotacao(true)} papel="transportadora" aberta={false} atualizar={vi.fn()} />);
  expect(screen.queryByRole("button")).not.toBeInTheDocument();
});
