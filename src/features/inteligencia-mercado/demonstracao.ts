/** Dados fictícios, habilitados no build publicado apenas com VITE_INTELLIGENCE_DEMO=true. */
import type { Cenario, Envelope, Historico, Indicadores, Metricas, Perspectiva, Serie } from "./contratos";

const m = (n: number, valor: number | null, volume = "1600"): Metricas => ({ operacoes:n, media:valor === null ? null : String(valor),
  mediana:valor === null ? null : String(valor), volume:valor === null ? null : volume, operacoes_atipicas:0 });
export function baseDemo(perspectiva: Perspectiva): Envelope {
  return { origem:"interno", perspectiva, politica_elegibilidade:"zw-int-elegibilidade-v1",
    metodologia:{ codigo:"zw-intelligence-v1", timezone:"America/Sao_Paulo", dias_janela:30, dias_historico:90, minimo_tendencia:10 },
    referencia:"2026-12-02T12:00:00Z", referencia_temporal:"pagamento_e_recebimento_integral_confirmados",
    janela_atual:{inicio:"2026-11-02T03:00:00Z",fim:"2026-12-02T03:00:00Z"},
    janela_anterior:{inicio:"2026-10-03T03:00:00Z",fim:"2026-11-02T03:00:00Z"},
    janela_historico:{inicio:"2026-09-03T03:00:00Z",fim:"2026-12-02T03:00:00Z"},
    snapshot_digest:(perspectiva === "comprador" ? "a" : "b").repeat(64), situacao:"disponivel", limitacoes:[] };
}
export function indicadoresDemo(perspectiva: Perspectiva, cenario: Cenario = "disponivel"): Indicadores {
  const venda = perspectiva === "vendedor";
  const resultados: Serie[] = [
    { serie_id:"DEMO-ZW-PEAD", material:"PEAD granulado", categoria:"Plásticos", moeda:"BRL", unidade:"kg", qualidade:"Lavado", regiao:"Sudeste",
      atual:m(18,venda ? 3.45 : 3.15), anterior:m(15,venda ? 3.22 : 2.92), variacao_percentual:venda ? "7.14" : "7.88", tendencia:"alta", situacao_dados:"disponivel", limitacoes:[] },
    { serie_id:"DEMO-ZW-ALUMINIO", material:"Alumínio segregado", categoria:"Metais", moeda:"BRL", unidade:"kg", qualidade:"Segregado", regiao:"Sudeste",
      atual:m(14,venda ? 6.80 : 6.40), anterior:m(12,venda ? 7.10 : 6.70), variacao_percentual:venda ? "-4.23" : "-4.48", tendencia:"queda", situacao_dados:"disponivel", limitacoes:[] },
    { serie_id:"DEMO-ZW-PAPELAO", material:"Papelão ondulado", categoria:"Papel", moeda:"BRL", unidade:"t", qualidade:"Prensado", regiao:"Sul",
      atual:m(12,venda ? 620 : 580,"15"), anterior:m(11,venda ? 615 : 575,"12"), variacao_percentual:venda ? "0.81" : "0.87", tendencia:"estavel", situacao_dados:"disponivel", limitacoes:[] },
  ];
  if (cenario === "insuficiente") resultados.forEach(s => { s.situacao_dados="insuficiente"; s.atual.operacoes=4; s.variacao_percentual=null; s.tendencia="indeterminada"; s.limitacoes=["AMOSTRA_MENOR_QUE_10_POR_JANELA"]; });
  if (cenario === "nao_comparavel") resultados.forEach(s => { s.situacao_dados="nao_comparavel"; s.regiao=null; s.qualidade=null;
    s.atual=m(12,null); s.anterior=m(11,null); s.variacao_percentual=null; s.tendencia="indeterminada"; s.limitacoes=["DIMENSOES_EXIGIDAS_AUSENTES"]; });
  return { ...baseDemo(perspectiva), resultados:cenario === "vazio" || cenario === "financeiro" ? [] : resultados, proximo_cursor:null,
    situacao:cenario === "financeiro" ? "aguardando_evidencia_financeira" : cenario === "vazio" ? "sem_negociacoes_elegiveis" : "disponivel",
    limitacoes:cenario === "financeiro" ? ["PROVENIENCIA_REAL_NAO_COMPROVADA"] : [] };
}
export function historicoDemo(perspectiva: Perspectiva, cenario: Cenario, id: string): Historico {
  const resposta = indicadoresDemo(perspectiva, cenario);
  const serie = resposta.resultados.find(s => s.serie_id === id);
  if (!serie) throw new Error("Série fictícia não encontrada.");
  const historico = Array.from({ length:90 }, (_,i) => {
    const dia = new Date(Date.UTC(2026,8,3+i)).toISOString().slice(0,10);
    const periodo = i < 60 ? serie.anterior : serie.atual;
    const n = i < 30 ? 10 : periodo.operacoes;
    const posicao = i % 30 - (30-n);
    if (posicao < 0) return {dia,...m(0,null)};
    const valor = periodo.media === null ? null : Number((Number(periodo.media)*(1+(posicao-(n-1)/2)*0.002)).toFixed(2));
    const volumeMil = Math.round(Number(periodo.volume)*1000);
    const volume = (Math.floor(volumeMil/n)+(posicao < volumeMil%n ? 1 : 0))/1000;
    return {dia,...m(1,valor,String(volume))};
  });
  return { ...baseDemo(perspectiva), serie, historico };
}
