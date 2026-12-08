import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { FilaMTR } from "./FilaMTR";
import { PainelMTROperacional } from "./PainelMTROperacional";
import { operacionalMTR as api } from "./operacional-api";
import { lerExclusaoMTR, rotuloItemMTR, type ItemPainelMTR, type PainelMTR } from "./painel-api";
import { ErroApi } from "@/services/cliente-http";

const rascunho: ItemPainelMTR = { id: "r-teste", rascunho_id: "r-teste", frete_id: null, versao: 1,
  referencia: "Rascunho de teste", material: "Resíduo de teste", quantidade: "2", unidade: "KG", compradora: null, transportadora: null,
  situacao: "rascunho", processamento: "RASCUNHO", simulado: false, emissao_oficial: false, pode_excluir: true, atualizado_em: "2026-11-29T12:00:00Z" };
const carga: ItemPainelMTR = { ...rascunho, id: "frete-1", rascunho_id: "r-pago", frete_id: "frete-1", referencia: "Pedido pago",
  situacao: "aguardando_emissao", pode_excluir: false, compradora: "Compradora de teste", transportadora: "Transportadora de teste" };
const pagamento: ItemPainelMTR = { ...carga, id: "frete-2", frete_id: "frete-2", referencia: "Pedido não pago", rascunho_id: null, versao: null, situacao: "aguardando_pagamento" };
const contagens = { aguardando_pagamento: 1, aguardando_emissao: 1, rascunhos: 1, historico: 0 };
function lista(resultados: ItemPainelMTR[] = []): PainelMTR {
  return { resultados, contagens, paginacao: { pagina: 1, total_paginas: 1, tamanho_pagina: 10, total: resultados.length } };
}
beforeEach(() => {
  sessionStorage.clear(); localStorage.clear(); window.history.replaceState({}, "", "/");
  vi.spyOn(api, "painel").mockImplementation(async c => lista(c.secao === "cargas" ? [carga, pagamento] : c.secao === "rascunhos" ? [rascunho] : []));
});
afterEach(() => { cleanup(); vi.restoreAllMocks(); sessionStorage.clear(); });
function trocar(nome: string) { fireEvent.mouseDown(screen.getByRole("tab", { name: new RegExp(`^${nome}`) }), { button: 0, ctrlKey: false }); }
function renderFila(abrir = vi.fn(), excluir = vi.fn()) {
  render(<MemoryRouter><FilaMTR reload={0} bloqueado={false} abrir={abrir} excluir={excluir} /></MemoryRouter>);
  return { abrir, excluir };
}

it("simulação concluída mantém a carga paga aguardando emissão oficial", () => {
  expect(rotuloItemMTR({ ...carga, simulado: true, processamento: "CONFIRMADA" })).toBe("Aguardando emissão do MTR");
  expect(rotuloItemMTR({ ...rascunho, situacao: "processado", simulado: true, processamento: "CONFIRMADA" })).toBe("Simulação concluída");
  expect(rotuloItemMTR({ ...rascunho, situacao: "processado", emissao_oficial: true, processamento: "CONFIRMADA" })).toBe("MTR emitido");
  expect(rotuloItemMTR({ ...rascunho, situacao: "processado", emissao_oficial: true, processamento: "CONFIRMADA",
    homologacao_ensaio: true })).toBe("HOMOLOGAÇÃO — ENSAIO · confirmado");
});

it("distingue frete acordado não pago de carga paga aguardando emissão", async () => {
  const { abrir } = renderFila();
  expect(await screen.findByText("Aguardando emissão do MTR")).toBeVisible();
  expect(screen.getByText("Aguardando pagamento")).toBeVisible();
  expect(screen.queryByRole("button", { name: /Excluir rascunho/ })).not.toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Ver frete" })).toHaveAttribute("href", "/dashboard/freight-audit?frete=frete-2");
  fireEvent.click(screen.getByRole("button", { name: "Conferir MTR" }));
  expect(abrir).toHaveBeenCalledExactlyOnceWith("r-pago");
});

it("envia período, operação e situação ao servidor antes da paginação", async () => {
  renderFila();
  await screen.findByText("Pedido pago");
  fireEvent.change(screen.getByLabelText("Operação"), { target: { value: "frete" } });
  fireEvent.change(screen.getByLabelText("Situação"), { target: { value: "emissao" } });
  fireEvent.change(screen.getByLabelText("Atualizado de"), { target: { value: "2026-11-29" } });
  fireEvent.change(screen.getByLabelText("Atualizado até"), { target: { value: "2026-12-02" } });
  fireEvent.click(screen.getByRole("button", { name: "Buscar" }));
  await waitFor(() => expect(api.painel).toHaveBeenLastCalledWith(
    expect.objectContaining({ pagina: 1, operacao: "frete", situacao: "emissao", de: "2026-11-29", ate: "2026-12-02" }),
    expect.any(AbortSignal),
  ));
});

it("exige confirmação para excluir apenas o rascunho permitido pelo servidor", async () => {
  const { excluir } = renderFila();
  await screen.findByText("Pedido pago"); trocar("A enviar");
  fireEvent.click(await screen.findByRole("button", { name: "Excluir rascunho Rascunho de teste" }));
  let modal = within(screen.getByRole("dialog"));
  expect(modal.getByText(/histórico ficará preservado/)).toBeVisible();
  fireEvent.click(modal.getByRole("button", { name: "Voltar" })); expect(excluir).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button", { name: "Excluir rascunho Rascunho de teste" }));
  modal = within(screen.getByRole("dialog")); fireEvent.click(modal.getByRole("button", { name: "Excluir rascunho" }));
  expect(excluir).toHaveBeenCalledExactlyOnceWith(rascunho);
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
});

it("consulta a seção e página no servidor e reinicia a busca ao mudar de aba", async () => {
  vi.mocked(api.painel).mockResolvedValue({ ...lista([carga]), paginacao: { pagina: 1, total_paginas: 3, tamanho_pagina: 10, total: 23 } });
  renderFila(); await screen.findByText("Pedido pago");
  fireEvent.click(screen.getByRole("button", { name: "Próxima" }));
  await waitFor(() => expect(api.painel).toHaveBeenLastCalledWith(expect.objectContaining({ secao: "cargas", pagina: 2 }), expect.anything()));
  trocar("Histórico");
  await waitFor(() => expect(api.painel).toHaveBeenLastCalledWith({ secao: "historico", pagina: 1, busca: "" }, expect.anything()));
});

it("ignora a resposta da aba anterior quando chega atrasada", async () => {
  let concluir: (v: PainelMTR) => void;
  vi.mocked(api.painel).mockImplementationOnce(() => new Promise(r => { concluir = r; }));
  renderFila(); trocar("A enviar");
  await screen.findByRole("button", { name: "Excluir rascunho Rascunho de teste" });
  await act(async () => concluir(lista([carga, pagamento])));
  expect(screen.queryByText("Pedido pago")).not.toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Excluir rascunho Rascunho de teste" })).toBeVisible();
});

it("permite recuperar uma consulta que falhou sem mostrar registros de outra aba", async () => {
  vi.mocked(api.painel).mockRejectedValueOnce(new Error("Fila indisponível"));
  renderFila(); expect(await screen.findByRole("alert")).toHaveTextContent("Fila indisponível");
  fireEvent.click(screen.getByRole("button", { name: "Tentar novamente" }));
  expect(await screen.findByText("Pedido pago")).toBeVisible();
});

it("confere o recibo da exclusão para o mesmo rascunho", () => {
  expect(lerExclusaoMTR({ id: "r1", excluido: true }, "r1")).toEqual({ id: "r1", excluido: true });
  expect(() => lerExclusaoMTR({ id: "outro", excluido: true }, "r1")).toThrow();
  expect(() => lerExclusaoMTR({ id: "r1", excluido: false }, "r1")).toThrow();
});

it("recupera exclusão incerta pelo recibo sem repetir comando nem buscar o rascunho excluído", async () => {
  let excluido = false;
  vi.mocked(api.painel).mockImplementation(async c => lista(c.secao === "rascunhos" && !excluido ? [rascunho] : []));
  vi.spyOn(api, "catalogos").mockResolvedValue({ residuos: [] } as never);
  const excluir = vi.spyOn(api, "excluir").mockRejectedValue(new ErroApi("rede", 0));
  const obter = vi.spyOn(api, "obter");
  vi.spyOn(api, "recibo").mockImplementation(async () => { excluido = true; return { id: rascunho.id, excluido: true }; });
  render(<MemoryRouter><PainelMTROperacional empresaId="1" abrirLegado={vi.fn()} /></MemoryRouter>);
  await screen.findByText("Nenhuma carga aguardando MTR."); trocar("A enviar");
  fireEvent.click(await screen.findByRole("button", { name: "Excluir rascunho Rascunho de teste" }));
  fireEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Excluir rascunho" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Resultado incerto");
  expect(JSON.parse(sessionStorage.getItem("zenwaste.mtr.pendente.1")!).rascunhoId).toBe(rascunho.id);
  fireEvent.click(screen.getByRole("button", { name: "Consultar comando original" }));
  expect(await screen.findByText("Resposta recuperada do servidor sem repetir o comando.")).toBeVisible();
  expect(await screen.findByText("Nenhum MTR aguardando preparação para envio.")).toBeVisible();
  expect(excluir).toHaveBeenCalledOnce(); expect(obter).not.toHaveBeenCalled();
  expect(sessionStorage.getItem("zenwaste.mtr.pendente.1")).toBeNull();
});
