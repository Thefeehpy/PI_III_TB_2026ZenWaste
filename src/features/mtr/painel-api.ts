import { requisitar } from "@/services/cliente-http";

export type SecaoMTR = "cargas" | "rascunhos" | "historico";
export interface ItemPainelMTR {
  pedido_id?: string; retirada_propria?: boolean;
  id: string; rascunho_id: string | null; frete_id: string | null; versao: number | null;
  referencia: string; material: string; quantidade: string; unidade: string;
  compradora: string | null; transportadora: string | null;
  situacao: "aguardando_pagamento" | "aguardando_emissao" | "rascunho" | "processado";
  processamento: string; simulado: boolean; emissao_oficial: boolean; pode_excluir: boolean; atualizado_em: string;
  homologacao_ensaio?: boolean;
}
export interface PainelMTR {
  resultados: ItemPainelMTR[];
  contagens: { aguardando_pagamento: number; aguardando_emissao: number; rascunhos: number; historico: number };
  paginacao: { pagina: number; tamanho_pagina: number; total: number; total_paginas: number };
}
export interface ConsultaPainelMTR {
  secao: SecaoMTR; pagina: number; busca: string;
  operacao?: string; situacao?: string; de?: string; ate?: string;
}
export function rotuloItemMTR(item: ItemPainelMTR): string {
  if (item.situacao === "aguardando_pagamento") return "Aguardando pagamento";
  if (item.situacao === "aguardando_emissao") return "Aguardando emissão do MTR";
  if (item.homologacao_ensaio) {
    if (item.emissao_oficial) return "HOMOLOGAÇÃO — ENSAIO · confirmado";
    if (item.processamento === "INDETERMINADA") return "HOMOLOGAÇÃO — ENSAIO · resultado incerto";
    if (item.processamento === "REJEITADA") return "HOMOLOGAÇÃO — ENSAIO · rejeitado";
    return "HOMOLOGAÇÃO — ENSAIO";
  }
  if (item.emissao_oficial) return "MTR emitido";
  if (item.simulado && item.processamento === "CONFIRMADA") return "Simulação concluída";
  return ({ RASCUNHO: item.simulado ? "Teste anterior · sem envio" : "Em preparação para envio", APROVADO: "Revisão aprovada", PREPARADA: item.simulado ? "Simulação preparada" : "Aguardando autorização",
    EM_DESPACHO: "Em processamento", INDETERMINADA: "Resultado incerto", REJEITADA: item.simulado ? "Simulação rejeitada" : "Emissão rejeitada" } as Record<string, string>)[item.processamento] || "Em acompanhamento";
}
export async function consultarPainelMTR(consulta: ConsultaPainelMTR, signal?: AbortSignal): Promise<PainelMTR> {
  const params = new URLSearchParams({ secao: consulta.secao, pagina: String(consulta.pagina), busca: consulta.busca });
  for (const filtro of ["operacao", "situacao", "de", "ate"] as const) {
    const valor = consulta[filtro];
    if (valor) params.set(filtro, valor);
  }
  const raw = await requisitar<PainelMTR>(`/mtr/painel/?${params}`, { signal });
  if (!raw || !Array.isArray(raw.resultados) || !raw.paginacao || !raw.contagens
    || ![raw.paginacao.pagina, raw.paginacao.total_paginas, raw.paginacao.tamanho_pagina].every(n => Number.isSafeInteger(n) && n >= 1)
    || ![raw.paginacao.total, ...Object.values(raw.contagens)].every(n => Number.isSafeInteger(n) && n >= 0)) throw new Error("Não foi possível conferir a fila de MTRs.");
  for (const item of raw.resultados) {
    if (typeof item.id !== "string" || typeof item.referencia !== "string" || typeof item.pode_excluir !== "boolean"
      || (item.homologacao_ensaio !== undefined && typeof item.homologacao_ensaio !== "boolean")
      || (item.homologacao_ensaio && (item.frete_id !== null || item.simulado))
      || !["aguardando_pagamento", "aguardando_emissao", "rascunho", "processado"].includes(item.situacao)
      || (item.pode_excluir && (item.frete_id !== null || !item.rascunho_id || !Number.isSafeInteger(item.versao)
        || item.situacao !== "rascunho" || item.emissao_oficial))) throw new Error("Registro MTR incompatível. Atualize a consulta.");
  }
  return raw;
}
export function lerExclusaoMTR(raw: unknown, id: string) {
  const v = raw as { id?: string; excluido?: boolean };
  if (!v || v.id !== id || v.excluido !== true) throw new Error("Exclusão ainda não confirmada. Consulte o comando original.");
  return { id, excluido: true };
}
