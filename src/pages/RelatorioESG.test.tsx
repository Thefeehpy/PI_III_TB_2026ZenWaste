import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import RelatorioESG from "./RelatorioESG";
import { requisitar } from "@/services/cliente-http";

vi.mock("@/contexts/AuthContext", () => ({ useAuth: () => ({ user: { id: "1" }, sessionVersion: 1 }) }));
vi.mock("@/services/cliente-http", () => ({ requisitar: vi.fn() }));

const relatorio = {
  empresa: "Empresa A", inicio: "", fim: "",
  resumo: { quantidade_kg: "0", registros: 0, co2_evitado_kg: null, registros_com_fator_evitado: 0, co2_transporte_kg: null, registros_com_transporte: 0 },
  operacao: { entregas_completas: 0, entregas_com_ressalva: 0, massa_entregue_kg: null, entregas_sem_massa: 0 },
  categorias: [], registros: [], produtos: [{ id: 1, nome: "Papelão", categoria: "Papel" }],
};

describe("relatório ambiental", () => {
  beforeEach(() => { vi.mocked(requisitar).mockReset(); vi.mocked(requisitar).mockResolvedValue(relatorio); });

  it("exibe dados indisponíveis sem inventar um valor de emissões", async () => {
    render(<RelatorioESG />);
    await screen.findByText("Empresa A · Todo o período");
    expect(screen.getAllByText("Não calculado").filter(el => !el.closest(".esg-impressao"))).toHaveLength(2);
    expect(screen.getAllByText(/não comprova reaproveitamento/i).length).toBeGreaterThan(0);
  });

  it("envia a declaração do material e dos fatores informados", async () => {
    render(<RelatorioESG />);
    await screen.findByText("Empresa A · Todo o período");
    fireEvent.click(screen.getByRole("button", { name: /novo registro/i }));
    fireEvent.change(screen.getByLabelText(/produto do estoque/i), { target: { value: "1" } });
    fireEvent.change(screen.getByLabelText(/quantidade reaproveitada/i), { target: { value: "1000" } });
    fireEvent.change(screen.getByLabelText(/^destino/i), { target: { value: "Recicladora" } });
    fireEvent.change(screen.getByLabelText(/referência do comprovante/i), { target: { value: "DOC-1" } });
    fireEvent.change(screen.getByLabelText(/fator de emissão evitada/i), { target: { value: "0.5" } });
    fireEvent.change(screen.getByLabelText(/^fonte do fator$/i), { target: { value: "Fonte A" } });
    fireEvent.click(screen.getByRole("button", { name: /salvar registro/i }));
    await waitFor(() => expect(vi.mocked(requisitar)).toHaveBeenCalledWith("/esg/registros/", expect.objectContaining({ method: "POST", body: expect.any(String) })));
    const chamada = vi.mocked(requisitar).mock.calls.find(([url]) => url === "/esg/registros/");
    const corpo = JSON.parse(String(chamada?.[1]?.body));
    expect(corpo).toMatchObject({ produto: 1, quantidade_kg: "1000", fator_evitado: "0.5", fonte_evitado: "Fonte A", distancia_km: null });
  });

  it("apresenta estimativas pequenas e valores grandes sem arredondar os números", async () => {
    vi.mocked(requisitar).mockResolvedValue({
      ...relatorio,
      resumo: { ...relatorio.resumo, quantidade_kg: "999999999.999", co2_evitado_kg: "0.000000001", co2_transporte_kg: "999999999997000000000.003000000000000" },
    });
    render(<RelatorioESG />);
    expect(await screen.findByText("0,000000001 kg CO₂e")).toBeTruthy();
    expect(screen.getByText("999.999.999.997.000.000.000,003 kg CO₂e")).toBeTruthy();
  });

  it("orienta a cadastrar um produto quando o estoque está vazio", async () => {
    vi.mocked(requisitar).mockResolvedValue({ ...relatorio, produtos: [] });
    render(<RelatorioESG />);
    await screen.findByText(/primeiro cadastre um produto ativo/i);
    expect(screen.getByRole("button", { name: /novo registro/i }).hasAttribute("disabled")).toBe(true);
  });

  it("não apresenta como calculada uma estimativa legada sem fonte no novo motor", async () => {
    vi.mocked(requisitar).mockResolvedValue({
      ...relatorio,
      resumo: { ...relatorio.resumo, registros: 1, co2_evitado_kg: "20", registros_com_fator_evitado: 1 },
      analise: {
        versao_metodologica: "zenwaste-declaracoes-v1",
        indicadores: [
          { id: "massa_declarada", valor: "1" },
          { id: "emissao_evitada", valor: null },
          { id: "emissao_transporte", valor: null },
        ],
        cobertura: { registros: 1, com_fator_evitado: 0, percentual_fator_evitado: "0", com_fator_transporte: 0, percentual_fator_transporte: "0", possiveis_duplicatas: 0 },
        evolucao_mensal: [], categorias: [], comparacao: null, indisponiveis: [], limitacoes: [],
      },
    });
    render(<RelatorioESG />);
    await screen.findByText("Empresa A · Todo o período");
    expect(screen.queryByText("20 kg CO₂e")).toBeNull();
    expect(screen.getAllByText("Não calculado").filter(el => !el.closest(".esg-impressao"))).toHaveLength(2);
  });
});
