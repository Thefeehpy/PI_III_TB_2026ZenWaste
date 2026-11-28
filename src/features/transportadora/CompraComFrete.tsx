import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Truck, RefreshCw } from "lucide-react";
import { useAuth } from "@/contexts/AuthContext";
import { usePayments } from "@/hooks/use-payments";
import { requisitar, obterTokenAutenticacao } from "@/services/cliente-http";
import { Button } from "@/components/ui/button";
import { CheckoutShell, PaymentPanel, OrderSummary } from "@/components/payment/CheckoutUI";
import { ConvitesFrete } from "@/features/auditoria-fretes/components/ConvitesFrete";
import { criarServicoHttpAuditoriaFretes } from "@/features/auditoria-fretes/servico-http-auditoria-fretes";
import { formatMoney, formatDate } from "@/lib/payment";
import type { PaymentOrder } from "@/types/payment";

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
  const locked = useRef(false);
  const ativo = useRef(true);
  const token = useRef(obterTokenAutenticacao()).current;
  useEffect(() => { ativo.current = true; return () => { ativo.current = false; }; }, []);
  const key = useRef(crypto.randomUUID());
  const q = useQuery({ queryKey: ["compra-frete", scope, shipping.freightId], queryFn: ({ signal }) => api.obter(shipping.freightId, signal), refetchInterval: busy ? false : 15000, retry: false });
  const proposta = shipping.quotes.find(c => c.id === (shipping.selectedQuoteId || selected));
  const total = shipping.materialCents + (proposta?.amountCents ?? shipping.freightCents);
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
    <div className="mb-6 rounded-2xl border border-primary/20 bg-primary/5 p-4 text-sm">Homologação: pagamento de teste. O repasse à transportadora permanece em aberto. A emissão do MTR depende do cadastro SIGOR e da revisão ambiental.</div>
    <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_360px]">
      <div className="space-y-5">
        <PaymentPanel title="Acompanhe sua compra" icon={<Truck className="h-5 w-5" />}>
          <ol className="grid gap-3 text-sm sm:grid-cols-3">{["1. Carga e destino", "2. Propostas de frete", "3. Revisão e pagamento", "4. Revisão e emissão do MTR", "5. Coleta e transporte", "6. Recebimento e baixa ambiental"].map(t => <li key={t} className="rounded-xl bg-muted p-3">{t}</li>)}</ol>
          <dl className="mt-5 space-y-2 text-sm"><div><dt className="font-semibold">Origem</dt><dd>{shipping.origin}</dd></div><div><dt className="font-semibold">Destino</dt><dd>{shipping.destination}</dd></div>{shipping.loadConditions && <div><dt className="font-semibold">Condições de carga</dt><dd>{shipping.loadConditions}</dd></div>}</dl>
          {aberto && order.reservationExpiresAt && <p className="mt-4 text-sm text-muted-foreground">Reserva válida até {formatDate(order.reservationExpiresAt)}. Após esse prazo será necessário criar outro pedido.</p>}
          <Button className="mt-4" variant="outline" disabled={busy} onClick={refresh}><RefreshCw className="mr-2 h-4 w-4" />Atualizar acompanhamento</Button>
        </PaymentPanel>
        {shipping.status === "aguardando_carga" && <PaymentPanel title="A vendedora está preparando a carga"><p>Antes de convidar transportadoras, a vendedora precisa confirmar endereço de coleta, peso, volume e condições de carregamento na auditoria de fretes.</p></PaymentPanel>}
        {q.error && <p role="alert">{q.error.message}</p>}
        {q.data && <ConvitesFrete frete={q.data} podeConvidar={shipping.status === "cotando"} executando={busy} consultar={api.listarTransportadoras} enviar={async ids => {
          if (locked.current) return null;
          locked.current = true; setBusy(true); setErro("");
          try { const f = await api.convidarTransportadoras(shipping.freightId, ids); refresh(); return f; }
          catch (e) { setErro(e instanceof Error ? e.message : "Falha ao enviar convites."); return null; }
          finally { locked.current = false; setBusy(false); }
        }} />}
        <PaymentPanel title="Propostas de transporte">
          {!shipping.quotes.length ? <p className="text-sm text-muted-foreground">Nenhuma proposta recebida. Convide transportadoras após a confirmação da carga e acompanhe as respostas aqui.</p> : <fieldset disabled={busy || shipping.status !== "cotando"} className="space-y-3"><legend className="sr-only">Escolher proposta</legend>{shipping.quotes.map(c => <label key={c.id} className="flex cursor-pointer items-start gap-3 rounded-xl border border-border bg-muted/40 p-4"><input className="mt-1" type="radio" name="quote" checked={(shipping.selectedQuoteId || selected) === c.id} onChange={() => { setSelected(c.id); setAccepted(false); key.current = crypto.randomUUID(); }} /><span className="min-w-0 flex-1"><strong className="block">{c.carrier}</strong><span className="block">{formatMoney(c.amountCents)} · {c.days} dia(s)</span><span className="break-words text-sm text-muted-foreground">{c.conditions || "Sem condições adicionais."}</span></span></label>)}</fieldset>}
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
        {shipping.status === "cotando" && <><label className="flex items-start gap-2 text-sm"><input type="checkbox" checked={accepted} disabled={!proposta || busy} onChange={e => setAccepted(e.target.checked)} />Revisei a proposta, suas condições e o total com frete.</label><Button className="w-full" disabled={!proposta || !accepted || busy} onClick={() => void executar(() => requisitar<PaymentOrder>(`/orders/${order.id}/shipping/select/`, { method: "POST", headers: { "Idempotency-Key": key.current }, body: JSON.stringify({ cotacao_id: proposta!.id, confirmar_total: true, total_centavos: total }) }))}>Confirmar proposta e total</Button></>}
        {shipping.status === "aguardando_pagamento" && <><p className="text-sm">{order.status === "pending" ? "Pagamento pendente de confirmação pelo backend." : "Proposta escolhida. O transporte será contratado após a confirmação do pagamento de teste."}</p><Button className="w-full" disabled={busy} onClick={() => void executar(() => service.createPix(order.id, key.current), true)}>Continuar com Pix de homologação</Button></>}
        {aberto && <Button variant="outline" className="w-full" disabled={busy} onClick={() => { if (window.confirm("Cancelar este pedido e encerrar as cotações?")) void executar(() => service.cancelOrder(order.id)); }}>Cancelar pedido</Button>}
        {shipping.status === "cancelado" && <Button asChild className="w-full"><Link to="/marketplace">Iniciar nova compra</Link></Button>}
      </OrderSummary>
    </div>
  </CheckoutShell>;
}
