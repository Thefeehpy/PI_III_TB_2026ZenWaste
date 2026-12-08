import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useAuth } from "@/contexts/AuthContext";
import { obterTokenAutenticacao } from "@/services/cliente-http";
import { servicoPedidos } from "@/services/servico-pedidos";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { CheckoutShell, DemoNotice, OrderSummary, PaymentPanel } from "@/components/payment/CheckoutUI";
import { hojeLocal } from "@/lib/endereco-entrega";
import { formatInventoryCalendarDate } from "@/lib/inventory";
import { formatDate, formatQuantity } from "@/lib/payment";
import type { PaymentOrder } from "@/types/payment";
import { caminhoPixAsaas } from "@/features/checkout-hospedado/contrato";

const rotulos = { pending: "Aguardando aprovação da vendedora", approved: "Dia da coleta aprovado", rejected: "A vendedora pediu outra data" };

export function AgendamentoColeta({ order, vendedora = false, aoAtualizar }: { order: PaymentOrder; vendedora?: boolean; aoAtualizar?: () => Promise<void> }) {
  const { user, sessionVersion } = useAuth();
  return <FormularioColeta key={`${user?.id}:${sessionVersion}:${order.id}:${order.pickup?.version}`} order={order} vendedora={vendedora} aoAtualizar={aoAtualizar} />;
}

function FormularioColeta({ order, vendedora, aoAtualizar }: { order: PaymentOrder; vendedora: boolean; aoAtualizar?: () => Promise<void> }) {
  const { user } = useAuth();
  const coleta = order.pickup!;
  const cache = useQueryClient();
  const [data, setData] = useState(coleta.date);
  const [motivo, setMotivo] = useState("");
  const [alterando, setAlterando] = useState(false);
  const [busy, setBusy] = useState(false);
  const [erro, setErro] = useState("");
  const chave = useRef(crypto.randomUUID());
  const travado = useRef(false);
  const ativo = useRef(true);
  const token = useRef(obterTokenAutenticacao()).current;
  useEffect(() => { ativo.current = true; return () => { ativo.current = false; }; }, []);
  const reservaVigente = Boolean(order.reservationExpiresAt && Date.parse(order.reservationExpiresAt) > Date.now());
  const vigente = order.status === "awaiting_payment" && reservaVigente;
  const encerrado = order.status === "canceled" || (order.status === "expired" && !reservaVigente);
  const pixAsaas = coleta.status === "approved" ? caminhoPixAsaas(order) : null;
  async function executar(acao: "propor" | "aprovar" | "recusar" | "cancelar") {
    if (travado.current) return;
    if (acao === "propor" && (!data || data < hojeLocal())) { setErro("Escolha hoje ou uma data futura."); return; }
    if (acao === "recusar" && !motivo.trim()) { setErro("Informe o motivo para a compradora escolher outro dia."); return; }
    travado.current = true; setBusy(true); setErro("");
    try {
      const novo = acao === "cancelar" ? await servicoPedidos.cancelar(order.id) : acao === "propor"
        ? await servicoPedidos.proporColeta(order.id, data, coleta.version, chave.current)
        : await servicoPedidos.decidirColeta(order.id, acao === "aprovar", motivo, coleta.version, chave.current);
      if (!ativo.current || token !== obterTokenAutenticacao()) return;
      if (!vendedora) cache.setQueryData(["payment-order", user?.id ?? "guest", novo.id], novo);
      await Promise.all([cache.invalidateQueries({ queryKey: ["coletas-vendedora", user?.id] }), cache.invalidateQueries({ queryKey: ["payment-orders", user?.id ?? "guest"] }), aoAtualizar?.()]);
      if (ativo.current) { setAlterando(false); chave.current = crypto.randomUUID(); }
    } catch (e) { if (ativo.current && token === obterTokenAutenticacao()) setErro(e instanceof Error ? e.message : "Não foi possível atualizar a coleta."); }
    finally { travado.current = false; if (ativo.current) setBusy(false); }
  }
  return <div className="space-y-4">
    <p className="font-semibold text-primary">{encerrado ? "Solicitação de coleta encerrada" : rotulos[coleta.status]}</p>
    <dl className="grid gap-3 text-sm sm:grid-cols-2"><div><dt className="text-muted-foreground">Dia proposto para a retirada</dt><dd className="font-semibold">{formatInventoryCalendarDate(coleta.date)}</dd></div><div><dt className="text-muted-foreground">Local da coleta</dt><dd>{order.item.location || "Confirme o endereço com a vendedora antes da coleta."}</dd></div></dl>
    {coleta.rejectionReason && <p className="rounded-lg bg-muted p-3 text-sm"><strong>Motivo da recusa:</strong> {coleta.rejectionReason}</p>}
    <p className="text-sm text-muted-foreground">Retirada por conta da compradora. Esta proposta trata somente do dia; o pedido não inclui frete. Combine o horário diretamente com a vendedora.</p>
    {order.status === "paid" ? <p className="text-sm">Pagamento de homologação confirmado. Dia acordado: {formatInventoryCalendarDate(coleta.date)}.</p> : encerrado ? <p className="text-sm">Pedido encerrado. O agendamento não autoriza a coleta.</p> : <>
      {order.reservationExpiresAt && <p className="text-xs text-muted-foreground">{coleta.status === "approved" ? vendedora ? "Pagamento da compradora disponível até " : "Conclua o pagamento até " : "Reserva para responder ao agendamento até "}{formatDate(order.reservationExpiresAt)}.</p>}
      {vendedora && coleta.status === "approved" && <p className="text-sm">Dia aprovado. Aguarde a confirmação do pagamento da compradora antes de liberar a retirada.</p>}
      {vendedora && vigente && coleta.status === "pending" && <fieldset disabled={busy} className="space-y-3"><div><Label htmlFor={`recusa-${order.id}`}>Motivo, caso precise recusar o dia</Label><Textarea id={`recusa-${order.id}`} maxLength={500} value={motivo} onChange={e => { setMotivo(e.target.value); chave.current = crypto.randomUUID(); }} /></div><div className="flex flex-wrap gap-3"><Button onClick={() => void executar("aprovar")}>Aprovar dia da coleta</Button><Button variant="outline" onClick={() => void executar("recusar")}>Recusar dia e pedir outra data</Button></div></fieldset>}
      {!vendedora && <>
        {coleta.status === "approved" && (vigente || order.status === "failed" || (order.status === "expired" && reservaVigente)) && coleta.date >= hojeLocal() && <Button asChild className="h-auto min-h-10 whitespace-normal"><Link to={`/checkout/payment/${order.id}`}>Data aprovada · continuar para pagamento</Link></Button>}
        {order.status === "pending" && order.method === "pix" && order.pix && <Button asChild variant="outline"><Link to={`/checkout/pix/${order.id}`}>Acompanhar Pix deste pedido</Link></Button>}
        {order.status === "pending" && pixAsaas && <Button asChild variant="outline"><Link to={pixAsaas}>Acompanhar Pix do material</Link></Button>}
        {order.status === "pending" && !pixAsaas && order.method !== "pix" && <p className="text-sm">O pagamento está sendo processado. Aguarde a confirmação.</p>}
        {coleta.status !== "approved" && <p className="text-sm">O pagamento fica disponível depois que a vendedora aprovar o dia.</p>}
        {vigente && !alterando && <Button variant="outline" disabled={busy} onClick={() => setAlterando(true)}>{coleta.status === "rejected" ? "Propor outra data" : "Alterar dia proposto"}</Button>}
        {vigente && alterando && <fieldset disabled={busy} className="space-y-3 rounded-xl border p-4"><Label htmlFor="nova-data-coleta">Nova data proposta para a coleta</Label><Input id="nova-data-coleta" type="date" min={hojeLocal()} value={data} onChange={e => { setData(e.target.value); chave.current = crypto.randomUUID(); }} /><p className="text-xs text-muted-foreground">A nova data precisa de aprovação. O prazo total para negociar a data é de até 24 horas desde o pedido, limitado ao fim do dia proposto.</p><div className="flex flex-wrap gap-2"><Button onClick={() => void executar("propor")}>Enviar nova data à vendedora</Button><Button variant="outline" onClick={() => setAlterando(false)}>Manter proposta atual</Button></div></fieldset>}
        {["awaiting_payment", "failed", "pending"].includes(order.status) && <Button variant="outline" disabled={busy} onClick={() => { if (window.confirm("Cancelar este pedido e liberar a reserva?")) void executar("cancelar"); }}>Cancelar pedido</Button>}
      </>}
    </>}
    {erro && <p role="alert" className="rounded-xl bg-destructive/10 p-3 text-sm text-destructive">{erro}</p>}
  </div>;
}

export function CompraComRetirada({ order }: { order: PaymentOrder }) {
  return <CheckoutShell step={order.status === "paid" ? 3 : 1} title="Sua retirada, com o dia combinado." description={order.status === "paid" ? "Pagamento confirmado. Confira o dia acordado e combine a retirada com a vendedora." : "Acompanhe a proposta de data e a resposta da vendedora antes de pagar."} backTo="/orders" backLabel="Minhas compras"><div className="mb-6"><DemoNotice /></div><div className="grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_360px]"><PaymentPanel title={`Retirada própria · pedido ${order.number}`}><AgendamentoColeta order={order} /></PaymentPanel><OrderSummary item={order.item} quantity={order.quantity} totalCents={order.totalCents} /></div></CheckoutShell>;
}

export function SolicitacoesColetaVendedora({ aoAtualizar }: { aoAtualizar?: () => Promise<void> }) {
  const { user } = useAuth();
  const q = useQuery({ queryKey: ["coletas-vendedora", user?.id], queryFn: servicoPedidos.listarColetasVendedora, enabled: Boolean(user), refetchInterval: 15000, retry: false });
  return <section aria-label="Solicitações de retirada própria" className="space-y-4 rounded-2xl border border-primary/20 bg-card p-5"><div><h2 className="text-xl font-semibold">Datas de coleta propostas pelas compradoras</h2><p className="mt-2 text-sm text-muted-foreground">Aprove ou recuse somente o dia da retirada por conta própria. A aprovação libera o pagamento do material.</p></div>{q.isPending ? <p role="status">Carregando solicitações…</p> : q.error ? <div role="alert"><p>{q.error.message}</p><Button variant="outline" onClick={() => void q.refetch()}>Tentar novamente</Button></div> : !q.data?.length ? <p className="text-sm text-muted-foreground">Nenhuma proposta de retirada própria recebida.</p> : q.data.map(order => <article key={order.id} className="space-y-4 rounded-xl border p-4"><div><h3 className="font-semibold">{order.item.name} · {order.number}</h3><p className="mt-1 text-sm text-muted-foreground">{order.buyer.name} · {formatQuantity(order.quantity)} {order.item.unit}</p></div><AgendamentoColeta order={order} vendedora aoAtualizar={aoAtualizar} /></article>)}</section>;
}
