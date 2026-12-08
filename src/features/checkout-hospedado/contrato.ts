import type { PaymentOrder } from "@/types/payment";

/** Contrato do checkout hospedado e das fixtures locais. */
export interface RevisaoCheckout {
  pedido_id: string; empresa_id: string; numero: string;
  item: { nome: string; quantidade: string; unidade: string };
  material_centavos: number; moeda: "BRL";
  recebedora: { id: string; nome: string } | null;
  frete: { valor_centavos: number | null; descricao: string };
  snapshot_digest: string; replay_permitido: boolean;
}
export type SituacaoSessao = "sessao_criada" | "pendente" | "indeterminado" | "confirmado" | "expirado";
export interface SessaoCheckout {
  tentativa_id: string; pedido_id: string; finalidade: "material";
  modo: "MOCK" | "MERCADO_PAGO_HOMOLOG" | "ASAAS_PIX_SANDBOX"; moeda: "BRL"; valor_centavos: number;
  snapshot_digest: string; situacao: SituacaoSessao; expira_em: string;
  checkout_url: string | null; checkout_resource_id?: string | null; redirect_confirmado: boolean;
  conciliacao_pendente: boolean; recibo_id: string | null;
}
export interface EstadoCheckout {
  pedido_id: string; snapshot_digest: string; tentativa: SessaoCheckout | null;
  valor_confirmado_centavos: number; ultima_conferencia: string; pendencias: string[];
}
export interface ComandoCheckout { finalidade: "material"; snapshot_digest: string }
export interface IntencaoLocal { chave: string; comando: ComandoCheckout; tentativa_id: string | null }
export interface RequisicaoCheckout {
  metodo: "GET" | "POST"; caminho: string; signal: AbortSignal;
  cabecalhos?: Record<string, string>; corpo?: ComandoCheckout;
}
export type TransporteCheckout = (requisicao: RequisicaoCheckout) => Promise<unknown>;
export type CenarioDemo = "normal" | "resposta_perdida" | "sem_id" | "conflito" | "expirado" | "indisponivel" | "url_invalida";

export class ErroCheckout extends Error {
  constructor(public codigo: string, public status = 0) { super(codigo); }
}
export const permiteDemo = () => import.meta.env.DEV || import.meta.env.MODE === "test";
export const permiteConectado = () => import.meta.env.DEV && (
  import.meta.env.VITE_FIN04_CHECKOUT_MOCK === "true" || import.meta.env.VITE_FIN04_CHECKOUT_ASAAS_SANDBOX === "true"
);
export const modoCheckoutConectado = () => import.meta.env.DEV && import.meta.env.VITE_FIN04_CHECKOUT_ASAAS_SANDBOX === "true"
  ? "ASAAS_PIX_SANDBOX" as const
  : permiteConectado() ? "MOCK" as const : null;

export function caminhoPixAsaas(order: Pick<PaymentOrder, "id" | "method" | "status">): string | null {
  if (modoCheckoutConectado() !== "ASAAS_PIX_SANDBOX" || import.meta.env.VITE_PAYMENT_MODE === "demo") return null;
  if (order.method && order.method !== "checkout") return null;
  const caminho = `/checkout/hospedado/pedido/${encodeURIComponent(order.id)}`;
  if (order.status === "awaiting_payment") return caminho;
  if (order.status === "pending" || (order.status === "paid" && order.method === "checkout")) return caminho + "/status";
  return null;
}
