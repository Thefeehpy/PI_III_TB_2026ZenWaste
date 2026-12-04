import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import CentralESG, { type AnaliseESG } from "./CentralESG";
import { requisitar } from "@/services/cliente-http";

vi.mock("@/services/cliente-http", () => ({ requisitar: vi.fn() }));

const vazio: AnaliseESG = {
  versao_metodologica: "zenwaste-declaracoes-v1",
  indicadores: [{ id: "massa", nome: "Massa declarada", valor: "0", unidade: "kg", natureza: "declaracao", fonte: "Registros", formula: "Soma", limite: "Não comprova destinação" }],
  cobertura: { registros: 0, com_fator_evitado: 0, percentual_fator_evitado: null, com_fator_transporte: 0, percentual_fator_transporte: null, possiveis_duplicatas: 0 },
  evolucao_mensal: [], categorias: [], comparacao: null,
  indisponiveis: [
    { id: "social", nome: "Indicadores sociais", motivo: "Dados não disponíveis" },
    { id: "governanca", nome: "Cobertura documental", motivo: "Evidências não verificadas" },
  ],
  limitacoes: ["Os dados são declarados."],
};

describe("Central ESG", () => {
  it("mostra ausência de dados e orienta cadastro sem inventar indicadores", () => {
    render(<CentralESG analise={vazio} />);
    expect(screen.getByText(/ainda não há declarações/i)).toBeTruthy();
    expect(screen.getAllByText("Sem dados")).toHaveLength(2);
    expect(screen.getByText(/comece cadastrando/i)).toBeTruthy();
  });

  it("apresenta dimensões indisponíveis e metodologia ao navegar", () => {
    render(<CentralESG analise={vazio} />);
    fireEvent.click(screen.getByRole("button", { name: "Social" }));
    expect(screen.getByText("Indicadores sociais")).toBeTruthy();
    expect(screen.getByText("Dados não disponíveis")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Governança" }));
    expect(screen.getByText("Rastreabilidade das fontes declaradas")).toBeTruthy();
    expect(screen.getByText(/não significa evidência verificada/i)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Metodologia" }));
    expect(screen.getByText("zenwaste-declaracoes-v1")).toBeTruthy();
    expect(screen.getByText(/não comprova destinação/i)).toBeTruthy();
  });

  it("mantém o relatório utilizável quando a análise opcional não está habilitada", async () => {
    vi.mocked(requisitar).mockResolvedValue({ status: "indisponivel", mensagem: "A análise Gemini não está habilitada para este ambiente." });
    render(<CentralESG analise={vazio} />);
    fireEvent.click(screen.getByRole("button", { name: "Inteligência ESG" }));
    fireEvent.change(screen.getByLabelText("Pergunta sobre os indicadores"), { target: { value: "Resumo dos dados" } });
    fireEvent.click(screen.getByRole("button", { name: "Perguntar" }));
    await waitFor(() => expect(screen.getByText(/não está habilitada/i)).toBeTruthy());
    expect(vi.mocked(requisitar)).toHaveBeenCalledWith("/esg/inteligencia/", expect.objectContaining({ method: "POST" }));
    fireEvent.click(screen.getByRole("button", { name: "Visão geral" }));
    expect(screen.getByText(/ainda não há declarações/i)).toBeTruthy();
  });
});
