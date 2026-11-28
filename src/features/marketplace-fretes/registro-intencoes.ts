import { objeto, texto, literal, hash, instante, lista, falhar, uuid, lerJsonEstrito, normalizarEmpresa } from "./validacao";

export const PREFIXO_INTENCOES_MKT = "zenwaste.marketplace.pendentes.v1.";
export interface RegistroIntencaoMkt {
  empresaId: string; escopo: string; caminho: string; resumo: string; chave: string;
  instancia: string; iniciadaEm: string; estado: "em_andamento" | "incerta";
}
export function validarEscopo(escopo: string): string {
  if (escopo === "cadastro") return escopo;
  uuid.ler(escopo.replace(/^(?:pedido|oportunidade):/, ""));
  return escopo;
}
const esquema = objeto({ empresaId: texto(16, 1), escopo: texto(80, 1), caminho: texto(256, 1), resumo: hash, chave: uuid,
  instancia: uuid, iniciadaEm: instante, estado: literal("em_andamento", "incerta") });
export function lerIntencoesMarketplace(empresaId: string, storage: Storage): RegistroIntencaoMkt[] {
  normalizarEmpresa(empresaId);
  const bruto = storage.getItem(PREFIXO_INTENCOES_MKT + empresaId);
  if (bruto === null) return [];
  const registros = lista(esquema, 0, 1000).ler(lerJsonEstrito(bruto));
  const escopos = new Set<string>();
  for (const r of registros) {
    validarEscopo(r.escopo);
    if (r.empresaId !== empresaId || !/^\/api\/fretes\/marketplace\/[a-z0-9/-]+\/$/.test(r.caminho) || escopos.has(r.escopo)) return falhar();
    escopos.add(r.escopo);
  }
  return registros;
}
/** Executado sob o MESMO mutex empresarial dos dois protocolos. Não lê payload nem converte digest. */
export function exigirAusenciaIntencaoMarketplace(empresaId: string, escopo: string, storage: Storage): void {
  if (lerIntencoesMarketplace(empresaId, storage).some(i => i.escopo === escopo)) return falhar();
}
export function gravarIntencoesMarketplace(empresaId: string, registros: RegistroIntencaoMkt[], storage: Storage): void {
  if (registros.length) storage.setItem(PREFIXO_INTENCOES_MKT + empresaId, JSON.stringify(registros));
  else storage.removeItem(PREFIXO_INTENCOES_MKT + empresaId);
}
