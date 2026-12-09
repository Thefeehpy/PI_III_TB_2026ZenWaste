import { fireEvent, render, screen, waitFor, cleanup } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import MarketIntelligence from "@/pages/MarketIntelligence";
import type { Serie } from "./contratos";
const auth=vi.hoisted(() => ({atual:{user:null,isAuthenticated:false,isLoading:false,sessionStatus:"anonymous",sessionVersion:1,retrySession:vi.fn()}}));
vi.mock("@/contexts/AuthContext",()=>({useAuth:()=>auth.atual}));
vi.mock("./graficos",()=>({GraficoHistorico:({serie}:{serie:Serie})=><p>Gráfico de {serie.material}</p>}));
const abrir=() => render(<MemoryRouter><MarketIntelligence /></MemoryRouter>);
const demo=async () => {
  fireEvent.change(screen.getByLabelText("Modo de visualização"),{target:{value:"demonstracao"}});
  await screen.findByText("Gráfico de PEAD granulado");
};
describe("página INT-05",()=>{
  beforeEach(()=>{auth.atual={user:null,isAuthenticated:false,isLoading:false,sessionStatus:"anonymous",sessionVersion:1,retrySession:vi.fn()};});
  afterEach(()=>{cleanup();vi.unstubAllEnvs();});
  it("abre conectado, sem dados fictícios nem preço privado anônimo",()=>{
    abrir(); expect(screen.getByText("Entre para consultar suas negociações")).toBeInTheDocument();
    expect(screen.queryByText("Demonstração: dados fictícios")).not.toBeInTheDocument();
  });
  it("demonstração é opt-in e permite filtrar categoria e unidade sem misturar séries",async()=>{
    abrir(); await demo();
    expect(screen.getByText("Demonstração: dados fictícios")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Categoria"),{target:{value:"Metais"}});
    await screen.findByText("Gráfico de Alumínio segregado");
    expect(screen.queryByText("Gráfico de PEAD granulado")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button",{name:"Limpar filtros"}));
    fireEvent.change(screen.getByLabelText("Unidade"),{target:{value:"t"}});
    await screen.findByText("Gráfico de Papelão ondulado");
  });
  it.each([["insuficiente","Amostra insuficiente"],["nao_comparavel","Dados não comparáveis"],["financeiro","Aguardando evidência financeira"],["vazio","Nenhuma negociação elegível"],["erro","Consulta indisponível"],["carregando","Carregando indicadores"]])("mostra cenário explícito %s",async(cenario,texto)=>{
    abrir(); await demo();
    fireEvent.change(screen.getByLabelText("Cenário de demonstração"),{target:{value:cenario}});
    await waitFor(()=>expect(screen.getAllByText(texto).length).toBeGreaterThan(0));
  });
  it("separa referências e mantém bloqueios de licença e câmbio",async()=>{
    abrir();
    fireEvent.mouseDown(screen.getByRole("tab",{name:"Referências externas"}),{button:0,ctrlKey:false});
    expect(await screen.findByText("Referências externas aguardando liberação")).toBeInTheDocument();
    expect(screen.getByText(/publicação das séries depende da validação da licença/)).toBeInTheDocument();
    expect(screen.getByText(/cobertura cambial validada/)).toBeInTheDocument();
  });
  it("não oferece demonstração em produção",()=>{
    vi.stubEnv("DEV",false);vi.stubEnv("MODE","production");abrir();
    expect(screen.queryByRole("option",{name:/Demonstração/})).not.toBeInTheDocument();
  });
  it("abre preenchido no build publicado quando a demonstração está configurada",async()=>{
    vi.stubEnv("DEV",false);vi.stubEnv("MODE","production");vi.stubEnv("VITE_INTELLIGENCE_DEMO","true");
    abrir();
    expect(screen.getByRole("heading",{name:"ZenWaste Intelligence"})).toBeInTheDocument();
    expect(await screen.findByText("Gráfico de PEAD granulado")).toBeInTheDocument();
    expect(screen.getByText("Demonstração: dados fictícios")).toBeInTheDocument();
    for(const [aba,titulo] of [["Ofertas","Ofertas de demonstração"],["Referências externas","Referências externas de demonstração"],["Interpretação","Interpretação de demonstração"]]) {
      fireEvent.mouseDown(screen.getByRole("tab",{name:aba}),{button:0,ctrlKey:false});
      expect(await screen.findByText(titulo)).toBeInTheDocument();
    }
    fireEvent.change(screen.getByLabelText("Modo de visualização"),{target:{value:"conectado"}});
    expect(screen.queryByText("Demonstração: dados fictícios")).not.toBeInTheDocument();
    expect(await screen.findByText("Interpretação ainda não disponível")).toBeInTheDocument();
  });
});
