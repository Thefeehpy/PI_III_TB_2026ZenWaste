import { useState } from "react";
import { Bell } from "lucide-react";
import { Link, useSearchParams } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { useNotificacoes } from "@/hooks/use-notificacoes";

export function BotaoNotificacoes() {
  const [busca, definirBusca] = useSearchParams();
  const [aberto, definirAberto] = useState(false);
  const [pagina, definirPagina] = useState(1);
  const { lista, marcar, marcarTodas } = useNotificacoes(pagina);
  const quantidade = lista.data?.unreadCount ?? 0;
  return (
    <Dialog open={aberto || busca.get("notificacoes") === "1"} onOpenChange={valor => {
      definirAberto(valor);
      if (!valor) definirPagina(1);
      if (!valor && busca.has("notificacoes")) {
        const nova = new URLSearchParams(busca);
        nova.delete("notificacoes");
        definirBusca(nova, { replace: true });
      }
    }}>
      <DialogTrigger asChild>
        <Button variant="ghost" size="icon" className="relative" aria-label={`Notificações: ${quantidade} não lidas`}>
          <Bell className="h-5 w-5" />
          {quantidade > 0 && <span aria-hidden="true" className="absolute right-0 top-0 rounded-full bg-primary px-1.5 text-[10px] font-bold text-primary-foreground">{quantidade > 99 ? "99+" : quantidade}</span>}
        </Button>
      </DialogTrigger>
      <DialogContent className="left-auto right-2 top-16 max-h-[calc(100dvh-5rem)] w-[calc(100%-1rem)] max-w-sm translate-x-0 translate-y-0 overflow-y-auto sm:right-4">
        <DialogHeader>
          <DialogTitle>Notificações</DialogTitle>
          <DialogDescription>Atualizações recentes da sua empresa.</DialogDescription>
        </DialogHeader>
        <Button variant="ghost" size="sm" disabled={!quantidade || marcarTodas.isPending} onClick={() => marcarTodas.mutate()}>Marcar todas como lidas</Button>
        {lista.isPending && <p role="status" className="text-sm">Carregando notificações…</p>}
        {lista.isError && <div role="alert"><p>Não foi possível carregar as notificações.</p><Button variant="outline" onClick={() => void lista.refetch()}>Tentar novamente</Button></div>}
        {(marcar.isError || marcarTodas.isError) && <p role="alert">Não foi possível atualizar a leitura.</p>}
        {lista.data?.items.length === 0 && <p className="py-6 text-sm text-muted-foreground">Nenhuma atualização recebida.</p>}
        <ul className="space-y-2">
          {lista.data?.items.map(item => (
            <li key={item.id} className={`rounded-lg border p-3 ${item.readAt ? "border-border" : "border-primary/40 bg-primary/5"}`}>
              <Link to={item.target} onClick={() => {
                if (!item.readAt) marcar.mutate({ id: item.id, read: true });
                definirAberto(false);
              }} className="block rounded-sm focus-visible:outline focus-visible:outline-2 focus-visible:outline-ring">
                <p className="text-sm font-semibold">{item.title}{!item.readAt && <span className="sr-only">, não lida</span>}</p>
                <p className="mt-1 text-sm text-muted-foreground">{item.description}</p>
                <time dateTime={item.createdAt} className="mt-2 block text-xs text-muted-foreground">{new Date(item.createdAt).toLocaleString("pt-BR", { dateStyle: "short", timeStyle: "short" })}</time>
              </Link>
            </li>
          ))}
        </ul>
        {lista.data && (pagina > 1 || lista.data.hasNext) && (
          <div className="flex items-center justify-between gap-2">
            <Button variant="outline" size="sm" disabled={pagina === 1} onClick={() => definirPagina(pagina - 1)}>Anterior</Button>
            <span className="text-xs" aria-live="polite">Página {pagina}</span>
            <Button variant="outline" size="sm" disabled={!lista.data.hasNext} onClick={() => definirPagina(pagina + 1)}>Próxima</Button>
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
}
