import { requisitar } from "@/services/cliente-http";

export type UnidadeAmbiental = { vinculo_id: string; unidade: number; papel: "GERADOR" | "DESTINADOR" };
export type PerfisAmbientais = { unidades: UnidadeAmbiental[]; preparacao_geradora_disponivel: boolean };
type Participante = { documento: string; unidade: number; nome: string };
export type ResiduoRecebimento = { indice: number; resCodigoIbama: string; descricao: string; marQuantidade: string; marQuantidadeRecebida: string | null; uniCodigo: number; uniDescricao: string; traCodigo: number; traDescricao: string; tieCodigo: number; tieDescricao: string; tiaCodigo: number; tiaDescricao: string; claCodigo: number; claDescricao: string };
export type ConferenciaRecebimento = { data: string; motorista: string; placa: string; observacoes: string; itens: { indice: number; quantidade: string; tratamento: number; justificativa: string }[] };
export type Recebimento = { id: string; numero: string; unidade: number; ambiente: "HOMOLOGACAO"; versao: number; estado: string; original_sha256: string;
  original: { numero: string; geradora: Participante; transportadora: Participante; destinadora: Participante; situacao: string; data_emissao: number | null; motorista: string; placa: string; residuos: ResiduoRecebimento[] };
  dados: Partial<ConferenciaRecebimento>; revisao_sha256: string; revisao: { escopo?: { operador?: { nome: string } } }; tentativas: number;
  resultado: { origem?: string; codigo?: string; verificado_em?: string; confirmado_sigor?: boolean }; autorizado_projeto: boolean; editavel: boolean;
  historico: { id: string; acao: string; criado_em: string; detalhes: Record<string, unknown> }[] };
export type ListaDestinadora = { resultados: Recebimento[]; conhecidos: { numero: string; geradora: string; unidade: number; situacao: string }[] };
const base = "/mtr/sigor/destinadora";
function objeto(v: unknown): Record<string, unknown> {
  if (!v || typeof v !== "object" || Array.isArray(v)) throw new Error("Resposta de recebimento incompatível.");
  return v as Record<string, unknown>;
}
export function lerRecebimento(v: unknown): Recebimento {
  const r = objeto(v); const o = objeto(r.original);
  if (r.ambiente !== "HOMOLOGACAO" || typeof r.id !== "string" || typeof r.numero !== "string" || !Number.isInteger(r.versao) || !Number.isInteger(r.unidade) || typeof r.estado !== "string" || typeof r.editavel !== "boolean" || !Array.isArray(o.residuos) || !Array.isArray(r.historico)) throw new Error("Resposta de recebimento incompatível.");
  for (const item of o.residuos) { const i = objeto(item); if (typeof i.resCodigoIbama !== "string" || typeof i.marQuantidade !== "string" || !Number.isInteger(i.indice)) throw new Error("Resíduo incompatível."); }
  return r as unknown as Recebimento;
}
export const destinadoraAPI = {
  async tratamentos(vinculo: string, signal?: AbortSignal) {
    const v = objeto(await requisitar(`${base}/tratamentos/?vinculo_id=${encodeURIComponent(vinculo)}`, { signal }));
    if (!Array.isArray(v.itens)) throw new Error("Catálogo indisponível.");
    return v.itens.map(raw => { const t = objeto(raw); if (!Number.isInteger(t.codigo) || typeof t.descricao !== "string") throw new Error("Tratamento incompatível."); return t as { codigo: number; descricao: string }; });
  },
  async perfis(signal?: AbortSignal): Promise<PerfisAmbientais> {
    const v = objeto(await requisitar("/mtr/sigor/perfis-ambientais/", { signal }));
    if (v.ambiente !== "HOMOLOGACAO" || !Array.isArray(v.unidades) || (v.preparacao_geradora_disponivel !== undefined && typeof v.preparacao_geradora_disponivel !== "boolean")) throw new Error("Perfis ambientais indisponíveis.");
    const unidades = v.unidades.map(raw => { const u = objeto(raw); if (!Number.isInteger(u.unidade) || typeof u.vinculo_id !== "string" || !["GERADOR", "DESTINADOR"].includes(String(u.papel))) throw new Error("Unidade ambiental incompatível."); return u as UnidadeAmbiental; });
    return { unidades, preparacao_geradora_disponivel: v.preparacao_geradora_disponivel === true };
  },
  async listar(vinculo: string, busca: string, signal?: AbortSignal): Promise<ListaDestinadora> {
    const v = objeto(await requisitar(`${base}/recebimentos/?vinculo_id=${encodeURIComponent(vinculo)}&busca=${encodeURIComponent(busca)}`, { signal }));
    if (!Array.isArray(v.resultados) || !Array.isArray(v.conhecidos)) throw new Error("Lista de recebimentos incompatível.");
    return { resultados: v.resultados.map(lerRecebimento), conhecidos: v.conhecidos as ListaDestinadora["conhecidos"] };
  },
  consultar(vinculo: string, numero: string) { return requisitar(`${base}/consultar/`, { method: "POST", body: JSON.stringify({ vinculo_id: vinculo, numero }) }).then(lerRecebimento); },
  obter(id: string, signal?: AbortSignal) { return requisitar(`${base}/recebimentos/${encodeURIComponent(id)}/`, { signal }).then(lerRecebimento); },
  comando(r: Recebimento, acao: "salvar" | "revisar" | "preparar" | "enviar" | "conciliar", token: string, chave: string, dados?: ConferenciaRecebimento) {
    const body = acao === "salvar" ? { versao: r.versao, dados } : acao === "conciliar" ? {} : { versao: r.versao, confirmar: true, ...(acao !== "revisar" ? { revisao_sha256: r.revisao_sha256 } : {}) };
    return requisitar(`${base}/recebimentos/${encodeURIComponent(r.id)}/${acao === "salvar" ? "" : acao + "/"}`, {
      method: acao === "salvar" ? "PATCH" : "POST", headers: { "X-MTR-Actor-Token": token, "Idempotency-Key": chave }, body: JSON.stringify(body),
    }).then(lerRecebimento);
  },
};
