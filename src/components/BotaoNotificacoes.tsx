import { Bell } from "lucide-react";
import { Link } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { useNotificacoes } from "@/hooks/use-notificacoes";

export function BotaoNotificacoes() {
  const { lista } = useNotificacoes();
  const quantidade = lista.data?.unreadCount ?? 0;
  const descricao = lista.isError ? "Notificações: conexão indisponível" : `Notificações: ${quantidade} não lidas`;
  return (
    <Button variant="ghost" size="icon" asChild>
      <Link to="/dashboard/notifications" className="relative" aria-label={descricao} title={descricao}>
        <Bell className="h-5 w-5" />
        {(quantidade > 0 || lista.isError) && (
          <span className="absolute right-0 top-0 flex h-5 min-w-5 items-center justify-center rounded-full bg-primary px-1 text-[10px] font-bold text-primary-foreground">
            {lista.isError ? "!" : quantidade > 99 ? "99+" : quantidade}
          </span>
        )}
      </Link>
    </Button>
  );
}
