/** Serviço fictício local, importado somente em desenvolvimento/testes. Sem HTTP. */
import { ErroCheckout, type CenarioDemo, type EstadoCheckout, type RevisaoCheckout, type SessaoCheckout, type TransporteCheckout } from "./contrato";
export const PEDIDO_DEMO = "pedido-demo-fin04";
export type EscolhaRetorno = "aguardando" | "conciliacao" | "confirmado" | "expirado";
interface BaseDemo {
  cenario: CenarioDemo; revisao: RevisaoCheckout; tentativa: SessaoCheckout | null;
  chave: string | null; comando: string | null; oculto: boolean; posts: number;
}
const armazenamento = (empresa: string) => `zw.fin04.servidor-demo.v1:${empresa}`;
export function revisaoDemo(empresa: string): RevisaoCheckout {
  return { pedido_id: PEDIDO_DEMO, empresa_id: empresa, numero: "DEMO-2026-004",
    item: { nome: empresa === "A" ? "Papelão ondulado · lote fictício" : "PEAD lavado · lote fictício", quantidade: "10.000", unidade: "kg" },
    material_centavos: empresa === "A" ? 2000 : 4300, moeda: "BRL",
    recebedora: { id: `recebedora-${empresa}`, nome: empresa === "A" ? "ReciclaSul · fictícia" : "Núcleo Circular · fictícia" },
    frete: { valor_centavos: 12550, descricao: "Cotação fictícia; contratação e pagamento separados" },
    snapshot_digest: (empresa === "A" ? "a" : "b").repeat(64), replay_permitido: true };
}
function gravar(empresa: string, b: BaseDemo) { localStorage.setItem(armazenamento(empresa), JSON.stringify(b)); }
function ler(empresa: string): BaseDemo {
  const valor = localStorage.getItem(armazenamento(empresa));
  if (!valor) throw new ErroCheckout("PEDIDO_DEMO_NAO_ABERTO", 404);
  return JSON.parse(valor) as BaseDemo;
}
export function iniciarDemo(empresa: string, cenario: CenarioDemo) {
  if (!["A", "B"].includes(empresa)) throw new ErroCheckout("EMPRESA_INVALIDA");
  gravar(empresa, { cenario, revisao: revisaoDemo(empresa), tentativa: null, chave: null, comando: null, oculto: false, posts: 0 });
}
export function garantirDemo(empresa: string) { if (!localStorage.getItem(armazenamento(empresa))) iniciarDemo(empresa, "normal"); }
export function estadoDemo(empresa: string): EstadoCheckout {
  const b = ler(empresa), t = b.oculto ? null : b.tentativa;
  return { pedido_id: PEDIDO_DEMO, snapshot_digest: b.revisao.snapshot_digest, tentativa: t,
    valor_confirmado_centavos: t?.situacao === "confirmado" ? t.valor_centavos : 0,
    ultima_conferencia: new Date().toISOString(), pendencias: t?.conciliacao_pendente ? ["EVIDENCIA_FINANCEIRA_PENDENTE"] : [] };
}
export function registrarRetornoDemo(empresa: string, tentativa: string, escolha: EscolhaRetorno) {
  const b = ler(empresa), t = b.tentativa;
  if (!t || t.tentativa_id !== tentativa) throw new ErroCheckout("TENTATIVA_NAO_ENCONTRADA", 404);
  if (t.situacao === "confirmado" || escolha === "aguardando") return;
  t.conciliacao_pendente = escolha === "conciliacao";
  t.situacao = escolha === "confirmado" ? "confirmado" : escolha === "expirado" ? "expirado" : "indeterminado";
  t.recibo_id = escolha === "confirmado" ? `recibo-ficticio-${tentativa}` : null;
  t.checkout_url = null;
  t.redirect_confirmado = false;
  gravar(empresa, b);
}
export function criarTransporteDemo(empresa: string, atraso = 250): TransporteCheckout {
  return async req => {
    await new Promise<void>((resolve, reject) => {
      if (req.signal.aborted) { reject(new DOMException("Cancelada", "AbortError")); return; }
      const cancelar = () => { clearTimeout(timer); reject(new DOMException("Cancelada", "AbortError")); };
      const timer = setTimeout(() => { req.signal.removeEventListener("abort", cancelar); resolve(); }, atraso);
      req.signal.addEventListener("abort", cancelar, { once: true });
    });
    const b = ler(empresa), base = `/orders/${PEDIDO_DEMO}`;
    if (b.cenario === "indisponivel") throw new ErroCheckout("SERVICO_INDISPONIVEL", 503);
    if (req.metodo === "GET" && req.caminho === `${base}/checkout-review/`) return structuredClone(b.revisao);
    if (req.metodo === "GET" && req.caminho === `${base}/payment-status/`) return estadoDemo(empresa);
    if (req.metodo === "GET" && b.tentativa && req.caminho === `${base}/checkout/${b.tentativa.tentativa_id}/`) return structuredClone(b.tentativa);
    if (req.metodo !== "POST" || req.caminho !== `${base}/checkout/`) throw new ErroCheckout("ROTA_NAO_ENCONTRADA", 404);
    const chave = req.cabecalhos?.["Idempotency-Key"], comando = JSON.stringify(req.corpo);
    if (!chave || req.corpo?.finalidade !== "material") throw new ErroCheckout("COMANDO_INVALIDO", 400);
    if (b.cenario === "conflito") { b.revisao.snapshot_digest = "c".repeat(64); gravar(empresa, b); throw new ErroCheckout("REVISAO_ALTERADA", 409); }
    if (req.corpo.snapshot_digest !== b.revisao.snapshot_digest) throw new ErroCheckout("REVISAO_ALTERADA", 409);
    if (b.chave && (b.chave !== chave || b.comando !== comando)) throw new ErroCheckout("INTENCAO_ATIVA", 409);
    b.posts++;
    if (!b.tentativa) {
      const id = `tentativa-demo-${empresa}`;
      b.tentativa = { tentativa_id: id, pedido_id: PEDIDO_DEMO, finalidade: "material", modo: "MOCK", moeda: "BRL",
        valor_centavos: b.revisao.material_centavos, snapshot_digest: b.revisao.snapshot_digest,
        situacao: b.cenario === "expirado" ? "expirado" : "sessao_criada",
        expira_em: new Date(Date.now() + (b.cenario === "expirado" ? -1000 : 30*60*1000)).toISOString(),
        checkout_url: b.cenario === "url_invalida" ? "https://fora.example/checkout" : `/checkout/hospedado/simulador/${id}?demo=${empresa}`,
        redirect_confirmado: true, conciliacao_pendente: false, recibo_id: null };
      b.chave = chave; b.comando = comando;
      b.oculto = b.cenario === "sem_id";
      gravar(empresa, b);
      if (["sem_id", "resposta_perdida"].includes(b.cenario)) throw new ErroCheckout("RESPOSTA_PERDIDA", 503);
    }
    b.oculto = false;
    gravar(empresa, b);
    return structuredClone(b.tentativa);
  };
}
