import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, afterEach, expect, it, vi } from "vitest";
import { AuditoriaIntegrada } from "@/features/auditoria-fretes/AuditoriaIntegrada";
import { criarServicoHttpAuditoriaFretes } from "@/features/auditoria-fretes/servico-http-auditoria-fretes";
import { listaFretesSintetica } from "@/test/fixtures/fretes";

vi.mock("@/contexts/AuthContext", () => ({ useAuth: () => ({ user: { id: "1", roles: ["vendedora"] }, retrySession: vi.fn() }) }));
beforeEach(() => {
  localStorage.clear();
  vi.stubGlobal("fetch", vi.fn(() => { throw new Error("Teste sem rede"); }));
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

it.each([null, 0, 3])("AuditoriaIntegrada real renderiza demanda com contagem %s sem confundir restrição e zero", async propostas => {
  const servico = criarServicoHttpAuditoriaFretes();
  const paginacao = { pagina: 1, tamanho_pagina: 6, total: 1, total_paginas: 1 };
  vi.spyOn(servico, "listar").mockResolvedValue(listaFretesSintetica());
  vi.spyOn(servico, "listarPedidosDisponiveis").mockResolvedValue({ resultados: [], paginacao });
  vi.spyOn(servico, "listarDemandas").mockResolvedValue({ resultados: [{
    id: "demanda-ficticia", frete_id: "frete-ficticio", numero_pedido: "PED-FICTICIO", material: "Material fictício", origem: "Local A", destino: "Local B",
    peso_toneladas: null, cubagem_m3: null, valor_sugerido: propostas === null ? null : "0.00", janela_coleta: "Manhã", tipo_veiculo: "Fictício", observacoes: "", publicado_em: "2026-11-14T12:00:00Z", propostas,
  }], paginacao });
  render(<AuditoriaIntegrada servico={servico} />);
  fireEvent.mouseDown(screen.getByRole("tab", { name: "Em acompanhamento" }), { button: 0, ctrlKey: false });
  fireEvent.click(await screen.findByText("Demandas internas de transporte"));
  const texto = propostas === null ? /Não informado ou restrito.*Contagem não informada ou restrita/ : new RegExp(`0,00.*${propostas} cotação`);
  expect(await screen.findByText(texto)).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Cadastrar frete" })).toBeEnabled();
  expect(fetch).not.toHaveBeenCalled();
});
