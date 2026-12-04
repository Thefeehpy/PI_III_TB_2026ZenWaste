import { beforeEach, describe, expect, it, vi } from "vitest";
import { requisitar } from "@/services/cliente-http";
import { indicadoresDemo, historicoDemo } from "./demonstracao";
import { servicoIntelligence, validarIndicadores, validarHistorico } from "./servico";
vi.mock("@/services/cliente-http", async original => ({ ...await original<typeof import("@/services/cliente-http")>(), requisitar:vi.fn() }));

describe("contrato INT-03 do cliente", () => {
  beforeEach(() => vi.clearAllMocks());
  it("envia apenas filtros contratados e preserva cursor opaco e signal", async () => {
    vi.mocked(requisitar).mockResolvedValue(indicadoresDemo("vendedor"));
    const signal = new AbortController().signal;
    await servicoIntelligence.listar("vendedor","assinado:abc+def=",signal);
    const [path,opcoes] = vi.mocked(requisitar).mock.calls[0];
    const url = new URL(String(path),"http://example.test");
    expect([...url.searchParams.keys()].sort()).toEqual(["cursor","limit","origem","perspectiva"]);
    expect(url.searchParams.get("cursor")).toBe("assinado:abc+def=");
    expect(url.searchParams.get("perspectiva")).toBe("vendedor");
    expect(opcoes.signal).toBe(signal);
  });
  it("codifica serie assinada no path e valida a mesma identidade", async () => {
    const h = historicoDemo("comprador","disponivel","DEMO-ZW-PEAD");
    h.serie.serie_id="assinado:a/b";
    vi.mocked(requisitar).mockResolvedValue(h);
    await servicoIntelligence.historico("comprador",h.serie.serie_id,new AbortController().signal);
    expect(vi.mocked(requisitar).mock.calls[0][0]).toContain("assinado%3Aa%2Fb/history/");
    expect(() => validarHistorico(h,"comprador","outro")).toThrow();
  });
  it("mantém lacunas e decimais como recebidos", () => {
    const h = historicoDemo("comprador","disponivel","DEMO-ZW-PEAD");
    expect(validarHistorico(h,"comprador",h.serie.serie_id).historico[0].media).toBeNull();
    expect(validarIndicadores(indicadoresDemo("comprador"),"comprador").resultados[0].atual.media).toBe("3.15");
  });
  it("fixtures conciliam a amostra diária com os períodos exibidos", () => {
    for (const perspectiva of ["comprador","vendedor"] as const) for (const cenario of ["disponivel","insuficiente"] as const) {
      const r=indicadoresDemo(perspectiva,cenario);
      for (const s of r.resultados) {
        const h=historicoDemo(perspectiva,cenario,s.serie_id);
        for (const [janela,metricas] of [[r.janela_atual,s.atual],[r.janela_anterior,s.anterior]] as const) {
          const pontos=h.historico.filter(p=>p.dia>=janela.inicio.slice(0,10)&&p.dia<janela.fim.slice(0,10));
          expect(pontos.reduce((n,p)=>n+p.operacoes,0)).toBe(metricas.operacoes);
          const media=pontos.reduce((n,p)=>n+Number(p.media??0)*p.operacoes,0)/metricas.operacoes;
          expect(media.toFixed(2)).toBe(Number(metricas.media).toFixed(2));
        }
      }
    }
  });
  it.each(["perspectiva","origem","metodologia","snapshot_digest"])("recusa envelope incompatível: %s", campo => {
    const r = { ...indicadoresDemo("comprador"), [campo]:"incompativel" };
    expect(() => validarIndicadores(r,"comprador")).toThrow();
  });
  it.each(["NaN","Infinity","1e309"])("recusa número não finito: %s", v => {
    const r = indicadoresDemo("comprador"); r.resultados[0].atual.media=v;
    expect(() => validarIndicadores(r,"comprador")).toThrow();
  });
  it.each(["DEPENDENCIA_FIN02","PROVENIENCIA_REAL_NAO_COMPROVADA","MOCK"])("bloqueia indicadores com limitação %s mesmo se houver resultados", limite => {
    const r = indicadoresDemo("comprador"); r.limitacoes=[limite];
    const validada = validarIndicadores(r,"comprador");
    expect(validada.resultados).toEqual([]);
    expect(validada.situacao).toBe("aguardando_evidencia_financeira");
    expect(() => validarHistorico({...historicoDemo("comprador","disponivel","DEMO-ZW-PEAD"), limitacoes:[limite]},"comprador","DEMO-ZW-PEAD")).toThrow();
  });
});
