import { ErroCheckout, type IntencaoLocal, type RevisaoCheckout } from "./contrato";

const chaveLocal = (empresa: string, pedido: string) => `zw.fin04.intencao.v1:${encodeURIComponent(empresa)}:${encodeURIComponent(pedido)}`;
const uuid = (s: unknown): s is string => typeof s === "string" && /^[a-f0-9]{8}(-[a-f0-9]{4}){3}-[a-f0-9]{12}$/.test(s);
export function lerIntencao(empresa: string, pedido: string): IntencaoLocal | null {
  try {
    const texto = localStorage.getItem(chaveLocal(empresa, pedido));
    if (!texto) return null;
    const i = JSON.parse(texto) as IntencaoLocal;
    if (!uuid(i.chave) || i.comando?.finalidade !== "material" || !/^[a-f0-9]{64}$/.test(i.comando.snapshot_digest)
        || !(i.tentativa_id === null || (typeof i.tentativa_id === "string" && i.tentativa_id.length > 0))) throw new Error();
    return { chave: i.chave, comando: { finalidade: "material", snapshot_digest: i.comando.snapshot_digest }, tentativa_id: i.tentativa_id };
  } catch { throw new ErroCheckout("INTENCAO_LOCAL_INDISPONIVEL"); }
}
export function guardarIntencao(empresa: string, pedido: string, i: IntencaoLocal) {
  try { localStorage.setItem(chaveLocal(empresa, pedido), JSON.stringify(i)); }
  catch { throw new ErroCheckout("INTENCAO_LOCAL_INDISPONIVEL"); }
}
export function obterIntencao(empresa: string, r: RevisaoCheckout) {
  const antiga = lerIntencao(empresa, r.pedido_id);
  if (antiga) {
    if (antiga.comando.snapshot_digest !== r.snapshot_digest) throw new ErroCheckout("REVISAO_ALTERADA", 409);
    return antiga;
  }
  const i: IntencaoLocal = { chave: crypto.randomUUID(), comando: { finalidade: "material", snapshot_digest: r.snapshot_digest }, tentativa_id: null };
  guardarIntencao(empresa, r.pedido_id, i);
  return i;
}
export function limparIntencaoDemo(empresa: string, pedido: string) { localStorage.removeItem(chaveLocal(empresa, pedido)); }
