import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { PortalTransportadora } from "./PortalTransportadora";
import { freteSintetico } from "@/test/fixtures/fretes";
import { adaptarFrete } from "./use-portal-transportadora";
import { ErroApi } from "@/services/cliente-http";
import type { FretePortalDTO } from "@/features/auditoria-fretes/tipos-api";

const api = vi.hoisted(() => ({ listarPortalTransportadora: vi.fn(), enviarCotacao: vi.fn() }));
vi.mock("@/features/auditoria-fretes/servico-http-auditoria-fretes", () => ({ criarServicoHttpAuditoriaFretes: () => api }));
vi.mock("@/contexts/AuthContext", () => ({ useAuth: () => ({ user: { id: "3", razaoSocial: "Transportadora teste", roles: ["transportadora"] }, sessionVersion: 1, logout: vi.fn(), retrySession: vi.fn() }) }));
vi.mock("@/components/theme-toggle", () => ({ ThemeToggle: () => null }));
const frete = (): FretePortalDTO => ({ ...freteSintetico({ situacao: "em_cotacao", modalidade: "cotar" }), cotacao_propria: null, situacao_cotacao: null, retirada_registrada: null, pode_enviar_cotacao: true });
const proposta = { id: "proposta", transportadora: { id: 3, razao_social: "Transportadora teste" }, valor: "1250.50", prazo_dias: 2, observacao: "Coleta agendada", aprovada: false };
beforeEach(() => {
  vi.resetAllMocks();
  api.listarPortalTransportadora.mockImplementation(async consulta => ({
    resultados: consulta.secao === "cotacoes" ? [{ ...frete(), cotacao_propria: proposta, situacao_cotacao: "em_analise", pode_enviar_cotacao: false }] : [frete()],
    paginacao: { pagina: consulta.pagina, tamanho_pagina: 3, total: 7, total_paginas: 3 }, materiais: ["Material sintético"],
    indicadores: { aguardando_cotacao: 7, propostas_em_analise: 2, fretes_contratados: 1, recebimentos_pendentes: 0 },
  }));
  api.enviarCotacao.mockResolvedValue(freteSintetico({ cotacoes: [proposta] }));
});
async function abrir() {
  render(<QueryClientProvider client={new QueryClient()}><MemoryRouter><PortalTransportadora /></MemoryRouter></QueryClientProvider>);
  fireEvent.click(await screen.findByRole("button", { name: `Ver detalhes do frete ${frete().id}` }));
}
function preencher() {
  fireEvent.change(screen.getByLabelText("Valor total do frete"), { target: { value: "1.250,50" } });
  fireEvent.change(screen.getByLabelText("Prazo de entrega (dias)"), { target: { value: "2" } });
  fireEvent.change(screen.getByLabelText("Observações (opcional)"), { target: { value: "Coleta agendada" } });
}
describe("portal integrado da transportadora", () => {
  it("envia a proposta e aguarda confirmação real", async () => {
    await abrir(); preencher(); fireEvent.click(screen.getByRole("button", { name: "Enviar proposta" }));
    await screen.findByRole("button", { name: "Proposta enviada" });
    expect(api.enviarCotacao).toHaveBeenCalledExactlyOnceWith(frete().id, { valor: "1250.50", prazo_dias: 2, observacao: "Coleta agendada" });
    expect(screen.getByRole("heading", { name: "Minhas cotações", level: 1 })).toBeInTheDocument();
    expect(screen.queryByText("Proposta aprovada")).not.toBeInTheDocument();
  });
  it("preserva o rascunho na falha e permite repetir sem submissão simultânea", async () => {
    api.enviarCotacao.mockRejectedValueOnce(new ErroApi("Resultado incerto", 503));
    await abrir(); preencher(); fireEvent.click(screen.getByRole("button", { name: "Enviar proposta" }));
    await screen.findByRole("alert");
    expect(screen.getByLabelText("Valor total do frete")).toHaveValue("1.250,50");
    const botao = screen.getByRole("button", { name: "Enviar proposta" }); fireEvent.click(botao); fireEvent.click(botao);
    await screen.findByRole("button", { name: "Proposta enviada" }); expect(api.enviarCotacao).toHaveBeenCalledTimes(2);
  });
  it("envia filtros e página ao servidor", async () => {
    await abrir(); fireEvent.click(screen.getByRole("button", { name: "Próxima página" }));
    await waitFor(() => expect(api.listarPortalTransportadora).toHaveBeenLastCalledWith(expect.objectContaining({ pagina: 2 }), expect.anything()));
    fireEvent.change(screen.getByRole("textbox", { name: "Buscar frete, origem ou destino" }), { target: { value: "plástico" } });
    await waitFor(() => expect(api.listarPortalTransportadora).toHaveBeenLastCalledWith(expect.objectContaining({ pagina: 1, busca: "plástico" }), expect.anything()));
  });
  it("rejeita dados inválidos antes do envio", async () => {
    await abrir(); fireEvent.click(screen.getByRole("button", { name: "Enviar proposta" }));
    expect(screen.getByLabelText("Valor total do frete")).toHaveFocus(); expect(api.enviarCotacao).not.toHaveBeenCalled();
  });
  it("mantém medidas e previsão ausentes quando a unidade não permite calcular massa", () => {
    const adaptado = adaptarFrete({ ...frete(), unidade: "un", peso_toneladas: null, cubagem_m3: null, quantidade_volumes: null, previsao_entrega: null });
    expect(adaptado.pesoKg).toBeNull(); expect(adaptado.entregaPrevista).toBeNull();
  });
});
