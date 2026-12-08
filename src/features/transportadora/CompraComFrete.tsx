import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Truck, RefreshCw } from "lucide-react";
import { useAuth } from "@/contexts/AuthContext";
import { usePayments } from "@/hooks/use-payments";
import { requisitar, obterTokenAutenticacao } from "@/services/cliente-http";
import { Button } from "@/components/ui/button";
import { CheckoutShell, PaymentPanel, OrderSummary } from "@/components/payment/CheckoutUI";
import { criarServicoHttpAuditoriaFretes } from "@/features/auditoria-fretes/servico-http-auditoria-fretes";
import { formatMoney, formatDate } from "@/lib/payment";
import type { PaymentOrder } from "@/types/payment";
import { caminhoPixAsaas } from "@/features/checkout-hospedado/contrato";
import { NegociacaoCotacao } from "./NegociacaoCotacao";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { lerValorCentavos } from "./modelo";

const rotulos = { aguardando_carga: "Aguardando dados da vendedora", cotando: "Recebendo propostas", aguardando_pagamento: "Proposta escolhida · revise e pague", contratado: "Frete contratado em homologação", cancelado: "Solicitação encerrada" };

export function CompraComFrete({ order }: { order: PaymentOrder }) {
  const { user, sessionVersion } = useAuth();
  return <PainelCompra key={`${user?.id}:${sessionVersion}:${order.id}`} order={order} />;
}

function PainelCompra({ order }: { order: PaymentOrder }) {
  const { service, scope } = usePayments();
  const navigate = useNavigate();
  const cache = useQueryClient();
  const api = useMemo(() => criarServicoHttpAuditoriaFretes(), []);
  const shipping = order.shipping!;
  const [selected, setSelected] = useState("");
  const [accepted, setAccepted] = useState(false);
  const [busy, setBusy] = useState(false);
  const [erro, setErro] = useState("");
  const [valorSugerido, setValorSugerido] = useState("");
  const locked = useRef(false);
  const ativo = useRef(true);
  const token = useRef(obterTokenAutenticacao()).current;
  useEffect(() => { ativo.current = true; return () => { ativo.current = false; }; }, []);
  const key = useRef(crypto.randomUUID());
  const q = useQuery({ queryKey: ["compra-frete", scope, shipping.freightId], queryFn: ({ signal }) => api.obter(shipping.freightId, signal), refetchInterval: busy ? false : 15000, retry: false });
  const proposta = shipping.quotes.find(c => c.id === (shipping.selectedQuoteId || selected));
  const revisaoPropostas = shipping.quotes.map(c => `${c.id}:${c.version}:${c.amountCents}:${c.days}:${c.conditions}:${c.awaitingCarrier}`).join("|");
  useEffect(() => { setAccepted(false); key.current = crypto.randomUUID(); }, [revisaoPropostas]);
  const total = shipping.materialCents + (proposta?.amountCents ?? shipping.freightCents);
  const pixAsaas = caminhoPixAsaas(order);
  const aberto = ["aguardando_carga", "cotando", "aguardando_pagamento"].includes(shipping.status);
  const refresh = () => { void cache.invalidateQueries({ queryKey: ["payment-order", scope, order.id] }); void q.refetch(); };
  async function executar(fn: () => Promise<PaymentOrder>, pagamento = false) {
    if (locked.current) return;
    locked.current = true; setBusy(true); setErro("");
    try {
      const updated = await fn();
      if (!ativo.current || obterTokenAutenticacao() !== token) return;
      cache.setQueryData(["payment-order", scope, order.id], updated);
      void cache.invalidateQueries({ queryKey: ["payment-orders", scope] });
      refresh();
      if (pagamento) navigate(`/checkout/pix/${updated.id}`);
    } catch (e) { if (ativo.current && obterTokenAutenticacao() === token) setErro(e instanceof Error ? e.message : "Não foi possível concluir."); }
    finally { locked.current = false; if (ativo.current) setBusy(false); }
  }
  return <CheckoutShell step={order.status === "paid" ? 3 : 1} title="Cotações e entrega" description={`Pedido ${order.number} · ${rotulos[shipping.status]}`} backTo="/orders" backLabel="Minhas compras">
    <p className="mb-5 text-xs text-muted-foreground">Homologação · pagamentos de teste.</p>
    <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_360px]">
      <div className="space-y-5">
        <PaymentPanel title="Acompanhe seu frete" icon={<Truck className="h-5 w-5" />}>
          {shipping.status === "aguardando_carga" && <p className="text-sm">Aguardando confirmação da carga por {order.item.company}.</p>}
          {shipping.status === "cotando" && <p className="text-sm">Cotação aberta para todas as transportadoras ativas.</p>}
          {shipping.loadRejectionReason && <p role="status" className="text-sm">A vendedora recusou a carga: {shipping.loadRejectionReason}</p>}
          <div className="mt-4 flex flex-wrap gap-2"><Button asChild variant="outline"><Link to={`/dashboard/freight-audit?frete=${shipping.freightId}`}>Acompanhar na auditoria de frete</Link></Button><Button variant="ghost" disabled={busy} onClick={refresh}><RefreshCw className="mr-2 h-4 w-4" />Atualizar acompanhamento</Button></div>
          <details className="mt-4 text-sm"><summary className="cursor-pointer text-muted-foreground">Detalhes da carga</summary><dl className="mt-3 space-y-2"><div><dt className="font-semibold">Origem</dt><dd>{shipping.origin}</dd></div><div><dt className="font-semibold">Destino</dt><dd>{shipping.destination}</dd></div>{shipping.loadConditions && <div><dt className="font-semibold">Condições de carga</dt><dd>{shipping.loadConditions}</dd></div>}</dl>{aberto && order.reservationExpiresAt && <p className="mt-3 text-muted-foreground">Reserva até {formatDate(order.reservationExpiresAt)}.</p>}</details>
        </PaymentPanel>
        {q.error && <p role="alert">{q.error.message}</p>}
        {shipping.suggestedFreightCents != null && <p className="text-sm">Seu valor sugerido: <strong>{formatMoney(shipping.suggestedFreightCents)}</strong></p>}
        {(shipping.status === "aguardando_carga" || shipping.status === "cotando") && !shipping.quotes.length && <details className="rounded-xl border p-4 text-sm" open={shipping.suggestedFreightCents == null ? true : undefined}><summary className="cursor-pointer font-medium">{shipping.suggestedFreightCents == null ? "Informar valor sugerido" : "Alterar valor sugerido"}</summary>
          <form onSubmit={e => { e.preventDefault(); const centavos = lerValorCentavos(valorSugerido); if (centavos === null) { setErro("Informe um valor positivo para sugerir o frete."); return; } void executar(async () => { await api.sugerirValor(shipping.freightId, (centavos / 100).toFixed(2)); return service.getOrder(order.id); }); }}><fieldset disabled={busy} className="space-y-3"><Label htmlFor="sugestao-frete-pedido">Valor total sugerido (R$)</Label><Input id="sugestao-frete-pedido" inputMode="decimal" maxLength={18} value={valorSugerido} onChange={e => setValorSugerido(e.target.value)} placeholder="Ex.: 100,00" /><p className="text-sm text-muted-foreground">Após receber cotações, você pode negociar individualmente com cada transportadora.</p><Button type="submit">Salvar valor sugerido</Button></fieldset></form>
        </details>}
        <PaymentPanel title="Propostas de transporte">
          {!shipping.quotes.length ? <p className="text-sm text-muted-foreground">Nenhuma proposta recebida. Os convites preparados ficam disponíveis após a confirmação da carga.</p> : <fieldset disabled={busy || shipping.status !== "cotando"} className="space-y-3"><legend className="sr-only">Escolher proposta</legend>{shipping.quotes.map(c => <div key={c.id}><label className="flex cursor-pointer items-start gap-3 rounded-xl border border-border bg-muted/40 p-4"><input disabled={c.awaitingCarrier} className="mt-1" type="radio" name="quote" checked={(shipping.selectedQuoteId || selected) === c.id} onChange={() => { setSelected(c.id); setAccepted(false); key.current = crypto.randomUUID(); }} /><span className="min-w-0 flex-1"><strong className="block">{c.carrier}</strong><span className="block">{formatMoney(c.amountCents)} · {c.days} dia(s)</span><span className="break-words text-sm text-muted-foreground">{c.conditions || "Sem condições adicionais."}</span>{c.awaitingCarrier && <span className="mt-2 block text-primary">Aguardando aceite da transportadora.</span>}</span></label>{q.data?.cotacoes.find(item => item.id === c.id) && <NegociacaoCotacao key={`${c.id}:${c.version}`} freteId={shipping.freightId} cotacao={q.data.cotacoes.find(item => item.id === c.id)!} papel="compradora" aberta={shipping.status === "cotando"} atualizar={refresh} />}</div>)}</fieldset>}
        </PaymentPanel>
        {order.status === "paid" && <PaymentPanel title="Documentos e entrega">
          <p className="text-sm">Pagamento de homologação confirmado. MTR: {shipping.mtr.number || "aguardando revisão e emissão pela geradora"}.</p>
          <p className="mt-3 text-sm">{shipping.pickupAt ? "Coleta registrada pela vendedora." : "Coleta aguardando MTR e liberação da vendedora."} {shipping.carrierDeliveredAt ? "Transportadora informou a entrega." : "Entrega ainda não informada pela transportadora."}</p>
          <p className="mt-3 text-sm">{shipping.received ? "Recebimento comercial confirmado." : "Confirme o recebimento comercial na área de fretes após a entrega."} Baixa ambiental: {shipping.mtr.receiptStatus || "pendente"}.</p>
          {shipping.mtr.documentAvailable && <Button className="mt-4" variant="outline" onClick={() => void import("@/features/mtr/documento").then(m => m.baixarDocumentoMTR(shipping.freightId)).catch(e => setErro(e.message))}>Baixar MTR de homologação</Button>}
          <Button asChild variant="outline" className="ml-2 mt-4"><Link to="/dashboard/freight-audit">Acompanhar recebimento</Link></Button>
        </PaymentPanel>}
        {erro && <p role="alert" className="rounded-xl border border-destructive/30 p-4 text-destructive">{erro}</p>}
      </div>
      <OrderSummary item={order.item} quantity={order.quantity} totalCents={total} shipping={{ materialCents: shipping.materialCents, freightCents: proposta?.amountCents ?? shipping.freightCents, quoted: Boolean(proposta), destination: shipping.destination }}>
        {shipping.status === "cotando" && <><label className="flex items-start gap-2 text-sm"><input type="checkbox" checked={accepted} disabled={!proposta || proposta.awaitingCarrier || busy} onChange={e => setAccepted(e.target.checked)} />Revisei a proposta, suas condições e o total com frete.</label><Button className="w-full" disabled={!proposta || proposta.awaitingCarrier || !accepted || busy} onClick={() => void executar(() => requisitar<PaymentOrder>(`/orders/${order.id}/shipping/select/`, { method: "POST", headers: { "Idempotency-Key": key.current }, body: JSON.stringify({ cotacao_id: proposta!.id, versao_cotacao: proposta!.version ?? 0, confirmar_total: true, total_centavos: total }) }))}>Confirmar proposta e total</Button></>}
        {shipping.status === "aguardando_pagamento" && (pixAsaas ? <>
          <p className="text-sm">O Pix do Asaas Sandbox cobre o material. O frete é tratado separadamente.</p>
          <Button asChild className="w-full"><Link to={pixAsaas}>{order.status === "awaiting_payment" ? "Pagar material com Pix no Asaas Sandbox" : "Acompanhar Pix do material"}</Link></Button>
        </> : <><p className="text-sm">{order.status === "pending" ? "Pagamento pendente de confirmação pelo backend." : "Proposta escolhida. O transporte será contratado após a confirmação do pagamento de teste."}</p><Button className="w-full" disabled={busy} onClick={() => void executar(() => service.createPix(order.id, key.current), true)}>Continuar com Pix de homologação</Button></>)}
        {aberto && <Button variant="outline" className="w-full" disabled={busy} onClick={() => { if (window.confirm("Cancelar este pedido e encerrar as cotações?")) void executar(() => service.cancelOrder(order.id)); }}>Cancelar pedido</Button>}
        {shipping.status === "cancelado" && <Button asChild className="w-full"><Link to="/marketplace">Iniciar nova compra</Link></Button>}
      </OrderSummary>
    </div>
  </CheckoutShell>;
}
