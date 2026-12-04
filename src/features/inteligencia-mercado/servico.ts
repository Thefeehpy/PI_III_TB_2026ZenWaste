import { ErroApi, requisitar } from "@/services/cliente-http";
import type { Envelope, Historico, Indicadores, Metricas, Perspectiva, Serie } from "./contratos";

const invalida = () => new ErroApi("Resposta de indicadores incompatível. Atualize a consulta.", 200, { tipo: "resposta_invalida" });
const objeto = (v: unknown): v is Record<string, unknown> => !!v && typeof v === "object" && !Array.isArray(v);
const texto = (v: unknown): v is string => typeof v === "string" && v.length > 0 && v.length <= 4096;
const decimal = (v: unknown) => v === null || (typeof v === "string" && /^-?\d+(\.\d+)?$/.test(v) && Number.isFinite(Number(v)));
const lista = (v: unknown): v is string[] => Array.isArray(v) && v.every(texto);
const data = (v: unknown) => texto(v) && Number.isFinite(Date.parse(v));
const janela = (v: unknown) => objeto(v) && data(v.inicio) && data(v.fim) && Date.parse(String(v.inicio)) < Date.parse(String(v.fim));
function metricas(v: unknown): v is Metricas {
  return objeto(v) && Number.isSafeInteger(v.operacoes) && Number(v.operacoes) >= 0 && Number.isSafeInteger(v.operacoes_atipicas)
    && Number(v.operacoes_atipicas) >= 0 && [v.media, v.mediana, v.volume].every(decimal);
}
function serie(v: unknown): v is Serie {
  return objeto(v) && [v.serie_id, v.material, v.categoria, v.unidade].every(texto) && v.moeda === "BRL"
    && (v.qualidade === null || texto(v.qualidade)) && (v.regiao === null || texto(v.regiao))
    && metricas(v.atual) && metricas(v.anterior) && decimal(v.variacao_percentual) && lista(v.limitacoes)
    && ["disponivel", "insuficiente", "nao_comparavel", "indisponivel"].includes(String(v.situacao_dados))
    && ["alta", "queda", "estavel", "indeterminada"].includes(String(v.tendencia));
}
function envelope(v: unknown, perspectiva: Perspectiva): v is Envelope {
  return objeto(v) && v.origem === "interno" && v.perspectiva === perspectiva && v.politica_elegibilidade === "zw-int-elegibilidade-v1"
    && objeto(v.metodologia) && v.metodologia.codigo === "zw-intelligence-v1" && texto(v.metodologia.timezone)
    && Number(v.metodologia.dias_janela) > 0 && Number(v.metodologia.dias_historico) > 0 && Number(v.metodologia.minimo_tendencia) > 0
    && data(v.referencia) && v.referencia_temporal === "pagamento_e_recebimento_integral_confirmados"
    && janela(v.janela_atual) && janela(v.janela_anterior) && janela(v.janela_historico)
    && typeof v.snapshot_digest === "string" && /^[a-f0-9]{64}$/.test(v.snapshot_digest) && lista(v.limitacoes)
    && ["disponivel", "sem_negociacoes_elegiveis", "aguardando_evidencia_financeira"].includes(String(v.situacao));
}
export function financeiroBloqueado(v: Envelope) {
  return v.situacao === "aguardando_evidencia_financeira" || v.limitacoes.some(c =>
    ["DEPENDENCIA_FIN02", "PROVENIENCIA_REAL_NAO_COMPROVADA", "MOCK"].includes(c));
}
export function validarIndicadores(v: unknown, perspectiva: Perspectiva): Indicadores {
  if (!envelope(v, perspectiva) || !objeto(v) || !Array.isArray(v.resultados) || !v.resultados.every(serie)
      || !(v.proximo_cursor === null || texto(v.proximo_cursor))) throw invalida();
  const resposta = v as unknown as Indicadores;
  return financeiroBloqueado(resposta) ? { ...resposta, situacao: "aguardando_evidencia_financeira", resultados: [], proximo_cursor: null } : resposta;
}
export function validarHistorico(v: unknown, perspectiva: Perspectiva, id: string): Historico {
  if (!envelope(v, perspectiva) || !objeto(v) || !serie(v.serie) || v.serie.serie_id !== id || !Array.isArray(v.historico)
      || !v.historico.every(p => objeto(p) && typeof p.dia === "string" && /^\d{4}-\d{2}-\d{2}$/.test(p.dia) && data(p.dia) && metricas(p))) throw invalida();
  if (financeiroBloqueado(v)) throw new ErroApi("Aguardando evidência financeira.", 503);
  return v as unknown as Historico;
}
export const servicoIntelligence = {
  async listar(perspectiva: Perspectiva, cursor: string | null, signal: AbortSignal) {
    const parametros = new URLSearchParams({ origem: "interno", perspectiva, limit: "20" });
    if (cursor) parametros.set("cursor", cursor);
    return validarIndicadores(await requisitar<unknown>(`/market/intelligence/?${parametros}`, { signal }), perspectiva);
  },
  async historico(perspectiva: Perspectiva, id: string, signal: AbortSignal) {
    const parametros = new URLSearchParams({ origem: "interno", perspectiva });
    return validarHistorico(await requisitar<unknown>(`/market/intelligence/series/${encodeURIComponent(id)}/history/?${parametros}`, { signal }), perspectiva, id);
  },
};
