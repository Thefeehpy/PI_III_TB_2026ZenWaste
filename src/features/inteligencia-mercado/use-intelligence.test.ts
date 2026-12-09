import { act, renderHook, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { indicadoresDemo, historicoDemo } from "./demonstracao";
import type { Indicadores, Perspectiva } from "./contratos";
import { servicoIntelligence } from "./servico";
import { permiteDemonstracao, useIndicadores, useHistorico } from "./use-intelligence";

const diferida = <T,>() => { let resolver:(v:T) => void; const promessa=new Promise<T>(r => {resolver=r;}); return {promessa, resolver:(v:T) => resolver(v)}; };
const opcoes = { identidade:"empresa-A:1", ativo:true, perspectiva:"comprador" as Perspectiva, modo:"conectado" as const, cenario:"disponivel" as const };
describe("isolamento de consultas Intelligence", () => {
  beforeEach(() => localStorage.clear());
  afterEach(() => { vi.restoreAllMocks(); vi.unstubAllEnvs(); });
  it("descarta resposta atrasada da empresa anterior, mesmo ignorando AbortSignal", async () => {
    const a=diferida<Indicadores>(); const b=diferida<Indicadores>();
    const mock=vi.spyOn(servicoIntelligence,"listar").mockReturnValueOnce(a.promessa).mockReturnValueOnce(b.promessa);
    const {result,rerender}=renderHook(p => useIndicadores(p),{initialProps:opcoes});
    rerender({...opcoes,identidade:"empresa-B:2"});
    expect(result.current.dados).toBeNull();
    const nova=indicadoresDemo("comprador"); nova.resultados[0].material="EMPRESA B";
    await act(async () => b.resolver(nova));
    await act(async () => a.resolver(indicadoresDemo("comprador")));
    expect(result.current.dados.resultados[0].material).toBe("EMPRESA B");
    expect(mock.mock.calls[0][2].aborted).toBe(true);
  });
  it("limpa imediatamente dados ao trocar perspectiva", async () => {
    const b=diferida<Indicadores>();
    vi.spyOn(servicoIntelligence,"listar").mockResolvedValueOnce(indicadoresDemo("comprador")).mockReturnValueOnce(b.promessa);
    const {result,rerender}=renderHook(p => useIndicadores(p),{initialProps:opcoes});
    await waitFor(() => expect(result.current.dados).not.toBeNull());
    rerender({...opcoes,perspectiva:"vendedor"});
    expect(result.current.dados).toBeNull();
    await act(async () => b.resolver(indicadoresDemo("vendedor")));
    expect(result.current.dados.perspectiva).toBe("vendedor");
  });
  it("não carrega dados privados sem sessão e não ativa demo ao falhar", async () => {
    const mock=vi.spyOn(servicoIntelligence,"listar").mockRejectedValue(new Error("falha"));
    const {result,rerender}=renderHook(p => useIndicadores(p),{initialProps:{...opcoes,ativo:false}});
    expect(mock).not.toHaveBeenCalled();
    rerender({...opcoes,ativo:true});
    await waitFor(() => expect(result.current.erro).toContain("demonstração não é ativada"));
    expect(result.current.dados).toBeNull();
  });
  it("recusa combinar páginas de snapshots distintos", async () => {
    const primeira={...indicadoresDemo("comprador"),proximo_cursor:"assinado"};
    vi.spyOn(servicoIntelligence,"listar").mockResolvedValueOnce(primeira).mockResolvedValueOnce({...primeira,snapshot_digest:"c".repeat(64)});
    const {result}=renderHook(() => useIndicadores(opcoes));
    await waitFor(() => expect(result.current.dados).not.toBeNull());
    act(() => result.current.carregarMais());
    await waitFor(() => expect(result.current.erro).toContain("base mudou"));
    expect(result.current.dados).toBeNull();
  });
  it("anexa páginas assinadas do mesmo snapshot sem duplicar séries", async () => {
    const r=indicadoresDemo("comprador");
    const mock=vi.spyOn(servicoIntelligence,"listar").mockResolvedValueOnce({...r,resultados:r.resultados.slice(0,1),proximo_cursor:"assinado"}).mockResolvedValueOnce({...r,resultados:r.resultados.slice(1)});
    const {result}=renderHook(() => useIndicadores(opcoes));
    await waitFor(() => expect(result.current.dados?.proximo_cursor).toBe("assinado"));
    act(() => result.current.carregarMais());
    await waitFor(() => expect(result.current.dados?.resultados).toHaveLength(3));
    expect(mock.mock.calls[1][1]).toBe("assinado");
  });
  it("descarta histórico atrasado da série anterior e recusa digest diferente", async () => {
    const a=diferida<ReturnType<typeof historicoDemo>>();
    vi.spyOn(servicoIntelligence,"historico").mockReturnValueOnce(a.promessa).mockResolvedValueOnce({...historicoDemo("comprador","disponivel","DEMO-ZW-ALUMINIO"),snapshot_digest:"c".repeat(64)});
    const base={...opcoes,id:"DEMO-ZW-PEAD",digest:"a".repeat(64)};
    const {result,rerender}=renderHook(p => useHistorico(p),{initialProps:base});
    rerender({...base,id:"DEMO-ZW-ALUMINIO"});
    await waitFor(() => expect(result.current.erro).toContain("base mudou"));
    await act(async () => a.resolver(historicoDemo("comprador","disponivel","DEMO-ZW-PEAD")));
    expect(result.current.dados).toBeNull();
  });
  it("não aceita resposta após mudança do token, sem evento de sessão", async () => {
    const a=diferida<Indicadores>();
    vi.spyOn(servicoIntelligence,"listar").mockReturnValue(a.promessa);
    const {result}=renderHook(() => useIndicadores(opcoes));
    localStorage.setItem("zenwaste.auth-token","outro-token-sintetico");
    await act(async () => a.resolver(indicadoresDemo("comprador")));
    expect(result.current.dados).toBeNull();
  });
  it("desabilita demonstração no ambiente de produção", () => {
    vi.stubEnv("DEV",false); vi.stubEnv("MODE","production");
    expect(permiteDemonstracao()).toBe(false);
  });
  it("carrega indicadores e histórico fictícios no build publicado apenas com configuração explícita",async()=>{
    vi.stubEnv("DEV",false);vi.stubEnv("MODE","production");vi.stubEnv("VITE_INTELLIGENCE_DEMO","true");
    const listar=vi.spyOn(servicoIntelligence,"listar");
    const historico=vi.spyOn(servicoIntelligence,"historico");
    const {result}=renderHook(()=>useIndicadores({...opcoes,ativo:false,modo:"demonstracao"}));
    await waitFor(()=>expect(result.current.dados?.resultados).toHaveLength(3));
    const h=renderHook(()=>useHistorico({...opcoes,modo:"demonstracao",id:"DEMO-ZW-PEAD",digest:"a".repeat(64)}));
    await waitFor(()=>expect(h.result.current.dados?.historico).toHaveLength(90));
    expect(listar).not.toHaveBeenCalled();expect(historico).not.toHaveBeenCalled();
  });
});
