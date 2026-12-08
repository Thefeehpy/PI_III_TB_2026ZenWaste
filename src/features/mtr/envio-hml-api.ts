import { requisitar } from "@/services/cliente-http";
import { lerManifestoOperacional, operacionalMTR, type ManifestoOperacional } from "./operacional-api";

export interface EstadoEnvioHML {
  ambiente: "HOMOLOGACAO"; habilitado: boolean; pendencias: string[]; versao: number;
  conexao_id: string | null; conexao_verificada_em: string | null;
  despacho_id: string | null; payload_sha256: string | null; revisao_sha256: string | null;
  referencia: string | null; consulta_disponivel: boolean;
}
const path = (id: string) => `/mtr/sigor/rascunhos/${encodeURIComponent(id)}/envio-hml/`;
function validar(raw: unknown): EstadoEnvioHML {
  const v = raw as EstadoEnvioHML;
  if (!v || v.ambiente !== "HOMOLOGACAO" || typeof v.habilitado !== "boolean"
    || typeof v.consulta_disponivel !== "boolean" || !Number.isSafeInteger(v.versao) || v.versao < 1
    || !Array.isArray(v.pendencias) || v.pendencias.some(x => typeof x !== "string")
    || [v.conexao_id, v.conexao_verificada_em, v.despacho_id, v.payload_sha256, v.revisao_sha256, v.referencia].some(x => x !== null && typeof x !== "string")
    || (v.habilitado && (!v.conexao_id || !v.conexao_verificada_em || !/^[0-9a-f]{64}$/.test(v.revisao_sha256 || "") || v.pendencias.length)))
    throw new Error("Não foi possível conferir a disponibilidade de envio ao SIGOR.");
  return v;
}
function post(id: string, action: string, body: unknown, token: string, key?: string) {
  return requisitar<unknown>(path(id) + action + "/", { method: "POST",
    headers: { "X-MTR-Actor-Token": token, ...(key ? { "Idempotency-Key": key } : {}) }, body: JSON.stringify(body) });
}
export const envioHML = {
  async estado(id: string, signal?: AbortSignal) { return validar(await requisitar<unknown>(path(id), { signal })); },
  async preparar(r: ManifestoOperacional, e: EstadoEnvioHML, token: string, key: string) {
    if (!e.habilitado || e.versao !== r.versao || e.despacho_id) throw new Error("Atualize o manifesto antes de preparar o envio.");
    return lerManifestoOperacional(await post(r.id, "preparar", { versao: r.versao, revisao_sha256: e.revisao_sha256, confirmar_preparacao: true }, token, key));
  },
  async enviar(r: ManifestoOperacional, e: EstadoEnvioHML, token: string, key: string) {
    if (!e.habilitado || e.versao !== r.versao || !r.despacho || r.despacho.simulado
      || r.despacho.tentativas !== 0 || r.despacho.estado !== "PREPARADA"
      || e.despacho_id !== r.despacho.id || e.payload_sha256 !== r.despacho.payload_sha256)
      throw new Error("A intenção mudou ou já possui uma tentativa. Consulte o resultado antes de continuar.");
    const ack = await post(r.id, "enviar", { versao: r.versao, despacho_id: e.despacho_id,
      payload_sha256: e.payload_sha256, revisao_sha256: e.revisao_sha256, conexao_id: e.conexao_id,
      conexao_verificada_em: e.conexao_verificada_em, confirmar_envio: true }, token, key) as Record<string, unknown>;
    if (!ack || ack.id !== r.despacho.id || ack.aceito !== true || ack.emissao_real_habilitada !== false)
      throw new Error("Recibo de envio incompatível. Consulte o comando original; não repita o envio.");
    try { return await operacionalMTR.obter(r.id); }
    catch { throw new Error("Envio aceito, mas o resultado não pôde ser consultado. Recupere o comando original; não repita o envio."); }
  },
  async consultar(id: string, token: string) { return lerManifestoOperacional(await post(id, "consultar", {}, token)); },
};
