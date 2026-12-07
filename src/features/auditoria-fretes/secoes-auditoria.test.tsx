import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { AuditoriaIntegrada } from "./AuditoriaIntegrada";
import { criarServicoHttpAuditoriaFretes } from "./servico-http-auditoria-fretes";
import { freteSintetico, listaFretesSintetica } from "@/test/fixtures/fretes";
import type { FreteDetalheDTO } from "./tipos-api";

const auth = vi.hoisted(() => ({ roles: ["vendedora"] }));
vi.mock("@/contexts/AuthContext", () => ({ useAuth: () => ({ user: { id: "1", roles: auth.roles }, retrySession: vi.fn() }) }));

beforeEach(() => {
  localStorage.clear();
  window.history.replaceState({}, "", "/");
  auth.roles = ["vendedora"];
  vi.stubGlobal("fetch", vi.fn(() => { throw new Error("Teste sem rede"); }));
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

function preparar() {
  let detalhe = freteSintetico({ pedido_id: "pedido-teste", numero_pedido: "PED-ETAPAS", contratacao_compra: {
    situacao: "aguardando_carga", expira_em: "2099-01-01T00:00:00Z", condicoes_carga: "", contratante: "compradora", cotacao_publica: true,
    entrega_informada: false, mtr: { draftId: null, documentAvailable: false, status: null, number: null },
  } });
  if (auth.roles[0] === "compradora") detalhe = { ...detalhe, permissoes: { gerenciar: false, confirmar_entrega: false, registrar_retirada: false, contratar: true } };
  const servico = criarServicoHttpAuditoriaFretes();
  vi.spyOn(servico, "listar").mockImplementation(async consulta => {
    const pendente = detalhe.contratacao_compra.situacao === "aguardando_carga" && detalhe.permissoes.gerenciar;
    const resultados = (consulta.secao === "aguardando_aprovacao") === pendente ? [detalhe] : [];
    return { ...listaFretesSintetica(), resultados, paginacao: { pagina: 1, tamanho_pagina: 10, total: resultados.length, total_paginas: 1 } };
  });
  const vazia = { resultados: [], paginacao: { pagina: 1, tamanho_pagina: 6, total: 0, total_paginas: 1 } };
  vi.spyOn(servico, "listarPedidosDisponiveis").mockResolvedValue(vazia);
  vi.spyOn(servico, "listarDemandas").mockResolvedValue(vazia);
  vi.spyOn(servico, "obter").mockImplementation(async () => detalhe);
  const concluir = (situacao: "cotando" | "cancelado", motivo?: string): FreteDetalheDTO => {
    detalhe = { ...detalhe, situacao: situacao === "cotando" ? "em_cotacao" : "cancelado", contratacao_compra: { ...detalhe.contratacao_compra, situacao, motivo_recusa_carga: motivo } };
    return detalhe;
  };
  vi.spyOn(servico, "confirmarCarga").mockImplementation(async () => concluir("cotando"));
  vi.spyOn(servico, "recusarCarga").mockImplementation(async (_, motivo) => concluir("cancelado", motivo));
  render(<MemoryRouter><AuditoriaIntegrada servico={servico} /></MemoryRouter>);
  return servico;
}

it("mostra apenas a decisão simples e passa ao acompanhamento após confirmar", async () => {
  const servico = preparar();
  fireEvent.click(await screen.findByRole("button", { name: /Revisar carga do/ }));
  const carga = within(await screen.findByRole("region", { name: "Confirmação da carga" }));
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  expect(carga.queryByText("Cobrança atual")).not.toBeInTheDocument();
  expect(screen.queryByText("Mais filtros")).not.toBeInTheDocument();
  fireEvent.click(carga.getByRole("button", { name: "Aprovar e abrir cotação" }));
  await waitFor(() => expect(screen.getByText("Em acompanhamento", { exact: true })).toHaveAttribute("aria-selected", "true"));
  expect(servico.confirmarCarga).toHaveBeenCalledWith(freteSintetico().id, {});
  const modal = within(await screen.findByRole("dialog"));
  expect(await modal.findByRole("tab", { name: "Histórico" })).toBeVisible();
  expect(modal.queryByRole("button", { name: "Aprovar e abrir cotação" })).not.toBeInTheDocument();
  await waitFor(() => expect(servico.listar).toHaveBeenLastCalledWith(expect.objectContaining({ secao: "acompanhamento", pagina: 1 }), expect.anything()));
});

it("preserva a justificativa de recusa e move o processo encerrado ao acompanhamento", async () => {
  const servico = preparar();
  fireEvent.click(await screen.findByRole("button", { name: /Revisar carga do/ }));
  const carga = within(await screen.findByRole("region", { name: "Confirmação da carga" }));
  fireEvent.click(carga.getByRole("button", { name: "Recusar carga" }));
  fireEvent.change(carga.getByLabelText("Motivo da recusa"), { target: { value: "Material indisponível" } });
  fireEvent.click(carga.getByRole("button", { name: "Confirmar recusa" }));
  const modal = within(await screen.findByRole("dialog"));
  expect(await modal.findByText("Recusa: Material indisponível")).toBeVisible();
  expect(servico.recusarCarga).toHaveBeenCalledWith(freteSintetico().id, "Material indisponível");
  expect(screen.getByText("Em acompanhamento", { exact: true })).toHaveAttribute("aria-selected", "true");
});

it("a compradora acompanha a carga pendente sem ações de aprovação", async () => {
  auth.roles = ["compradora"];
  preparar();
  fireEvent.click(await screen.findByRole("button", { name: "Ver detalhes" }));
  const modal = within(await screen.findByRole("dialog"));
  expect(screen.queryByRole("tab", { name: "Aguardando aprovação" })).not.toBeInTheDocument();
  expect(modal.queryByRole("button", { name: "Aprovar e abrir cotação" })).not.toBeInTheDocument();
  expect(await modal.findByRole("tab", { name: "Histórico" })).toBeVisible();
});

it("ao trocar de seção e falhar a leitura não exibe a lista de aprovação como acompanhamento", async () => {
  const servico = preparar();
  await screen.findByRole("button", { name: /Revisar carga do/ });
  vi.mocked(servico.listar).mockRejectedValue(new Error("Consulta indisponível"));
  await act(async () => fireEvent.mouseDown(screen.getByRole("tab", { name: "Em acompanhamento" }), { button: 0, ctrlKey: false }));
  await screen.findAllByText("Consulta indisponível");
  expect(screen.queryByRole("button", { name: /Revisar carga do/ })).not.toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Ver detalhes" })).not.toBeInTheDocument();
});

it("mantém falha de aprovação na linha, sem abrir acompanhamento nem repetir o comando", async () => {
  const servico = preparar();
  vi.mocked(servico.confirmarCarga).mockRejectedValue(new Error("Carga indisponível no servidor"));
  fireEvent.click(await screen.findByRole("button", { name: /Revisar carga do/ }));
  fireEvent.click(await screen.findByRole("button", { name: "Aprovar e abrir cotação" }));
  await screen.findAllByText("Carga indisponível no servidor");
  expect(screen.getByRole("tab", { name: "Aguardando aprovação" })).toHaveAttribute("aria-selected", "true");
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  expect(servico.confirmarCarga).toHaveBeenCalledTimes(1);
});

it("permite fechar a linha e mantém cadastro avulso somente no acompanhamento", async () => {
  preparar();
  const linha = await screen.findByRole("button", { name: /Revisar carga do/ });
  expect(screen.queryByRole("button", { name: "Cadastrar frete" })).not.toBeInTheDocument();
  fireEvent.click(linha);
  await screen.findByRole("region", { name: "Confirmação da carga" });
  fireEvent.click(linha);
  expect(linha).toHaveAttribute("aria-expanded", "false");
  expect(screen.queryByRole("region", { name: "Confirmação da carga" })).not.toBeInTheDocument();
  await act(async () => fireEvent.mouseDown(screen.getByRole("tab", { name: "Em acompanhamento" }), { button: 0, ctrlKey: false }));
  expect(screen.getByRole("button", { name: "Cadastrar frete" })).toBeVisible();
});
