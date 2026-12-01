import { useState } from "react";
import { Bell, CheckCheck, CheckCircle2, ChevronLeft, ChevronRight, Clock3, PackageCheck } from "lucide-react";
import { Link } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { useNotificacoes } from "@/hooks/use-notificacoes";
import type { Notificacao } from "@/services/notificacoes";

const moeda = (valor: string) => Number(valor).toLocaleString("pt-BR", { style: "currency", currency: "BRL" });
const numero = (valor: string) => Number(valor).toLocaleString("pt-BR", { maximumFractionDigits: 3 });
const dataHora = (valor: string) => new Date(valor).toLocaleString("pt-BR", { dateStyle: "short", timeStyle: "short" });
const data = (valor: string) => new Date(`${valor}T12:00:00`).toLocaleDateString("pt-BR");

function Detalhe({ nome, valor }: { nome: string; valor: string }) {
  return <div className="min-w-0"><dt className="text-xs text-muted-foreground">{nome}</dt><dd className="mt-1 break-words text-sm font-medium">{valor || "Não informado"}</dd></div>;
}

function ItemNotificacao({ item, aoMarcar, ocupada }: { item: Notificacao; aoMarcar: () => void; ocupada: boolean }) {
  const { order } = item;
  const pagamento = item.type === "pedido_pago";
  const lida = !!item.readAt;
  return (
    <article className={`overflow-hidden rounded-2xl border bg-card shadow-sm ${lida ? "border-border" : "border-primary/40"}`}>
      <div className="flex flex-wrap items-start gap-3 border-b border-border/60 p-5">
        <div className={`rounded-xl p-2.5 ${pagamento ? "bg-emerald-500/10 text-emerald-600" : "bg-primary/10 text-primary"}`}>
          {pagamento ? <CheckCircle2 className="h-5 w-5" /> : <PackageCheck className="h-5 w-5" />}
        </div>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="font-semibold">{pagamento ? "Pagamento confirmado" : "Novo pedido recebido"}</h2>
            {!lida && <span className="rounded-full bg-primary/10 px-2 py-0.5 text-xs font-medium text-primary">Nova</span>}
            {item.simulated && <span className="rounded-full bg-amber-500/10 px-2 py-0.5 text-xs font-medium text-amber-700 dark:text-amber-300">Pagamento de teste</span>}
          </div>
          <p className="mt-1 text-sm text-muted-foreground">{pagamento ? "O pagamento deste pedido foi confirmado." : "Uma empresa criou um pedido para o seu anúncio. No momento da criação, o pagamento ainda não estava confirmado."}</p>
          <p className="mt-2 flex items-center gap-1.5 text-xs text-muted-foreground"><Clock3 className="h-3.5 w-3.5" /> {dataHora(item.createdAt)}</p>
        </div>
        <Button variant="outline" size="sm" disabled={ocupada} onClick={aoMarcar}>{lida ? "Marcar como não lida" : "Marcar como lida"}</Button>
      </div>
      <div className="space-y-5 p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div><p className="text-xs text-muted-foreground">Pedido {order.number}</p><h3 className="mt-1 text-lg font-semibold">{order.material}</h3></div>
          <span className="rounded-full bg-muted px-3 py-1 text-xs font-medium">Situação atual: {order.statusLabel}</span>
        </div>
        <dl className="grid gap-x-5 gap-y-4 sm:grid-cols-2 lg:grid-cols-4">
          <Detalhe nome="Quantidade" valor={`${numero(order.quantity)} ${order.unit}`} />
          <Detalhe nome="Preço por unidade" valor={moeda(order.unitPrice)} />
          <Detalhe nome="Valor total dos materiais" valor={moeda(order.total)} />
          <Detalhe nome="Categoria" valor={order.category} />
          <Detalhe nome="Empresa compradora" valor={order.buyerCompany} />
          <Detalhe nome="Responsável pela compra" valor={order.buyerName} />
          <Detalhe nome="E-mail" valor={order.buyerEmail} />
          <Detalhe nome="Telefone" valor={order.buyerPhone} />
          <Detalhe nome="CNPJ" valor={order.buyerDocument} />
          <Detalhe nome="Entrega" valor={order.delivery === "pickup" ? "Coleta própria" : "Cotação de frete"} />
          {order.pickupDate && <Detalhe nome="Data de coleta" valor={data(order.pickupDate)} />}
          {order.paidAt && <Detalhe nome="Pago em" valor={dataHora(order.paidAt)} />}
        </dl>
        {order.description && <div><p className="text-xs text-muted-foreground">Descrição do material</p><p className="mt-1 text-sm">{order.description}</p></div>}
        {order.delivery === "pickup" && order.pickupStatus === "pending" && (
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl bg-amber-500/10 px-4 py-3 text-sm text-amber-900 dark:text-amber-200">
            <span>A solicitação de coleta precisa da sua resposta.</span>
            <Button variant="outline" size="sm" asChild><Link to="/dashboard/reservations">Ver solicitações de coleta</Link></Button>
          </div>
        )}
      </div>
    </article>
  );
}

export default function Notificacoes() {
  const [pagina, definirPagina] = useState(1);
  const { lista, marcar, marcarTodas } = useNotificacoes(pagina);
  const dados = lista.data;
  const erroAcao = marcar.error || marcarTodas.error;
  const ocupada = marcar.isPending || marcarTodas.isPending;
  return (
    <div className="mx-auto max-w-5xl space-y-6 pb-8">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div><div className="flex items-center gap-3"><span className="rounded-xl bg-primary/10 p-2.5 text-primary"><Bell className="h-5 w-5" /></span><h1 className="text-2xl font-bold tracking-tight">Notificações</h1></div><p className="mt-2 text-sm text-muted-foreground">Acompanhe os pedidos recebidos e as confirmações de pagamento dos seus anúncios.</p></div>
        <Button variant="outline" disabled={!dados?.unreadCount || ocupada} onClick={() => marcarTodas.mutate()}><CheckCheck className="mr-2 h-4 w-4" /> Marcar todas como lidas</Button>
      </div>
      {dados && <p className="text-sm text-muted-foreground" aria-live="polite">{dados.unreadCount} {dados.unreadCount === 1 ? "não lida" : "não lidas"} · {dados.total} no total</p>}
      {erroAcao && <div role="alert" className="rounded-xl bg-destructive/10 p-4 text-sm text-destructive">Não foi possível atualizar a notificação. Tente novamente.</div>}
      {lista.isLoading && <p className="py-12 text-center text-sm text-muted-foreground">Carregando notificações...</p>}
      {lista.isError && <div role="alert" className="rounded-xl border border-destructive/30 p-6 text-center"><p>Não foi possível carregar suas notificações.</p><Button className="mt-3" variant="outline" onClick={() => lista.refetch()}>Tentar novamente</Button></div>}
      {dados && dados.items.length === 0 && <div className="rounded-2xl border border-dashed p-12 text-center"><Bell className="mx-auto h-8 w-8 text-muted-foreground/60" /><p className="mt-3 font-medium">Nenhuma notificação nesta página</p><p className="mt-1 text-sm text-muted-foreground">Os pedidos dos seus anúncios aparecerão aqui.</p></div>}
      <div className="space-y-4">{dados?.items.map((item) => <ItemNotificacao key={item.id} item={item} ocupada={ocupada} aoMarcar={() => marcar.mutate({ id: item.id, read: !item.readAt })} />)}</div>
      {dados && (pagina > 1 || dados.hasNext) && <div className="flex items-center justify-center gap-3"><Button variant="outline" size="sm" disabled={pagina === 1} onClick={() => definirPagina(pagina - 1)}><ChevronLeft className="h-4 w-4" /> Anterior</Button><span className="text-sm text-muted-foreground">Página {pagina}</span><Button variant="outline" size="sm" disabled={!dados.hasNext} onClick={() => definirPagina(pagina + 1)}>Próxima <ChevronRight className="h-4 w-4" /></Button></div>}
    </div>
  );
}
