import { ErroCheckout, permiteConectado, permiteDemo, type RevisaoCheckout, type SessaoCheckout, type EstadoCheckout, type ComandoCheckout, type TransporteCheckout } from "./contrato";

const objeto = (v: unknown): v is Record<string, unknown> => !!v && typeof v === "object" && !Array.isArray(v);
const texto = (v: unknown): v is string => typeof v === "string" && v.length > 0 && v.length <= 1024;
const dinheiro = (v: unknown): v is number => Number.isSafeInteger(v) && Number(v) >= 0;
const digest = (v: unknown): v is string => typeof v === "string" && /^[a-f0-9]{64}$/.test(v);
const data = (v: unknown) => texto(v) && Number.isFinite(Date.parse(v));
const invalido = () => new ErroCheckout("RESPOSTA_INCOMPATIVEL");

export function validarRevisao(v: unknown, pedido: string, empresa: string): RevisaoCheckout {
  if (!objeto(v) || v.pedido_id !== pedido || v.empresa_id !== empresa || !texto(v.numero)
      || !objeto(v.item) || !texto(v.item.nome) || !texto(v.item.unidade) || typeof v.item.quantidade !== "string"
      || !/^\d+(\.\d{1,3})?$/.test(v.item.quantidade) || !Number.isFinite(Number(v.item.quantidade)) || Number(v.item.quantidade) <= 0
      || !dinheiro(v.material_centavos) || v.material_centavos === 0 || v.moeda !== "BRL" || !digest(v.snapshot_digest)
      || typeof v.replay_permitido !== "boolean" || !(v.recebedora === null || (objeto(v.recebedora) && texto(v.recebedora.id) && texto(v.recebedora.nome)))
      || !objeto(v.frete) || !(v.frete.valor_centavos === null || dinheiro(v.frete.valor_centavos)) || !texto(v.frete.descricao)) throw invalido();
  return v as unknown as RevisaoCheckout;
}
export function validarSessao(v: unknown, revisao: RevisaoCheckout): SessaoCheckout {
  if (!objeto(v) || !texto(v.tentativa_id) || v.pedido_id !== revisao.pedido_id || v.finalidade !== "material"
      || !["MOCK", "MERCADO_PAGO_HOMOLOG", "ASAAS_PIX_SANDBOX"].includes(String(v.modo)) || v.moeda !== "BRL"
      || v.valor_centavos !== revisao.material_centavos || v.snapshot_digest !== revisao.snapshot_digest
      || !["sessao_criada", "pendente", "indeterminado", "confirmado", "expirado"].includes(String(v.situacao))
      || !data(v.expira_em) || !(v.checkout_url === null || texto(v.checkout_url)) || typeof v.redirect_confirmado !== "boolean"
      || !(v.checkout_resource_id === undefined || v.checkout_resource_id === null || texto(v.checkout_resource_id))
      || typeof v.conciliacao_pendente !== "boolean" || !(v.recibo_id === null || texto(v.recibo_id))) throw invalido();
  return v as unknown as SessaoCheckout;
}
export function validarEstado(v: unknown, revisao: RevisaoCheckout): EstadoCheckout {
  if (!objeto(v) || v.pedido_id !== revisao.pedido_id || !digest(v.snapshot_digest)
      || !dinheiro(v.valor_confirmado_centavos) || !data(v.ultima_conferencia)
      || !Array.isArray(v.pendencias) || !v.pendencias.every(texto)) throw invalido();
  if (v.snapshot_digest !== revisao.snapshot_digest) throw new ErroCheckout("REVISAO_ALTERADA", 409);
  if (v.tentativa !== null) validarSessao(v.tentativa, revisao);
  return v as unknown as EstadoCheckout;
}
export function criarClienteCheckout(transporte: TransporteCheckout, empresa: string) {
  const base = (pedido: string) => `/orders/${encodeURIComponent(pedido)}`;
  return {
    async revisar(pedido: string, signal: AbortSignal) {
      return validarRevisao(await transporte({ metodo: "GET", caminho: `${base(pedido)}/checkout-review/`, signal }), pedido, empresa);
    },
    async status(r: RevisaoCheckout, signal: AbortSignal) {
      return validarEstado(await transporte({ metodo: "GET", caminho: `${base(r.pedido_id)}/payment-status/`, signal }), r);
    },
    async criar(r: RevisaoCheckout, comando: ComandoCheckout, chave: string, signal: AbortSignal) {
      if (comando.finalidade !== "material" || comando.snapshot_digest !== r.snapshot_digest
          || !/^[a-f0-9]{8}(-[a-f0-9]{4}){3}-[a-f0-9]{12}$/.test(chave)) throw new ErroCheckout("INTENCAO_DIVERGENTE", 409);
      const valor = await transporte({ metodo: "POST", caminho: `${base(r.pedido_id)}/checkout/`,
        cabecalhos: { "Idempotency-Key": chave }, corpo: { finalidade: "material", snapshot_digest: comando.snapshot_digest }, signal });
      return valor === null ? null : validarSessao(valor, r);
    },
    async recuperar(r: RevisaoCheckout, id: string, signal: AbortSignal) {
      const sessao = validarSessao(await transporte({ metodo: "GET", caminho: `${base(r.pedido_id)}/checkout/${encodeURIComponent(id)}/`, signal }), r);
      if (sessao.tentativa_id !== id) throw invalido();
      return sessao;
    },
  };
}
export type ClienteCheckout = ReturnType<typeof criarClienteCheckout>;

export function situacaoPagamento(e: EstadoCheckout) {
  const t = e.tentativa;
  if (!t) return "aguardando";
  if (t.conciliacao_pendente || e.pendencias.length || t.situacao === "indeterminado") return "conciliacao";
  if (t.situacao === "confirmado") return t.recibo_id && e.valor_confirmado_centavos === t.valor_centavos ? "confirmado" : "conciliacao";
  if (t.situacao === "expirado" || Date.parse(t.expira_em) <= Date.now()) return "expirado";
  return "aguardando";
}

/** Aceita somente uma URL fresca, vinculada à tentativa, fornecida pelo serviço. */
export function destinoCheckout(t: SessaoCheckout, empresaDemo?: string, origem = window.location.origin) {
  if (!t.redirect_confirmado || !t.checkout_url || Date.parse(t.expira_em) <= Date.now()
      || !["sessao_criada", "pendente"].includes(t.situacao) || t.conciliacao_pendente) throw new ErroCheckout("REDIRECT_NAO_AUTORIZADO");
  let u: URL;
  try { u = new URL(t.checkout_url, origem); } catch { throw new ErroCheckout("URL_INVALIDA"); }
  if (u.username || u.password || u.hash) throw new ErroCheckout("URL_INVALIDA");
  if (t.modo === "MOCK") {
    if (u.origin !== origem) throw new ErroCheckout("URL_INVALIDA");
    const tentativa = encodeURIComponent(t.tentativa_id);
    if (empresaDemo) {
      if (!permiteDemo() || u.pathname !== `/checkout/hospedado/simulador/${tentativa}`
          || u.searchParams.get("demo") !== empresaDemo || [...u.searchParams.keys()].join() !== "demo") throw new ErroCheckout("URL_INVALIDA");
      return u.pathname + u.search;
    }
    const pedido = encodeURIComponent(t.pedido_id);
    if (!permiteConectado() || u.pathname !== `/checkout/hospedado/pedido/${pedido}/simulador/${tentativa}` || u.search) {
      throw new ErroCheckout("URL_INVALIDA");
    }
    return u.pathname;
  }
  if (t.modo === "ASAAS_PIX_SANDBOX") {
    if (u.protocol !== "https:" || u.origin !== "https://asaas.com"
        || u.pathname !== "/checkoutSession/show" || !u.searchParams.get("id")
        || [...u.searchParams.keys()].join() !== "id"
        || !t.checkout_resource_id || u.searchParams.get("id") !== t.checkout_resource_id) throw new ErroCheckout("URL_INVALIDA");
    return u.href;
  }
  if (u.protocol !== "https:" || u.origin !== "https://www.mercadopago.com.br" || !u.pathname.startsWith("/checkout/")) throw new ErroCheckout("URL_INVALIDA");
  return u.href;
}
