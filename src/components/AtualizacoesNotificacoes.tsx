import { useEffect, useRef } from "react";
import { useNavigate } from "react-router-dom";
import { toast } from "sonner";
import { useAuth } from "@/contexts/AuthContext";
import { useNotificacoes } from "@/hooks/use-notificacoes";
import { definirOperadorNotificacoes } from "@/services/notificacoes";

export function AtualizacoesNotificacoes() {
  const { user, sessionVersion } = useAuth();
  return user ? <AtualizacoesSessao key={`${user.id}:${sessionVersion}`} /> : null;
}

function AtualizacoesSessao() {
  const { lista } = useNotificacoes();
  const navegar = useNavigate();
  const vistos = useRef<Set<string> | null>(null);
  const mensagens = useRef<string[]>([]);
  const { refetch } = lista;
  useEffect(() => {
    let atualizacao: ReturnType<typeof setTimeout>;
    const atualizar = () => {
      clearTimeout(atualizacao);
      atualizacao = setTimeout(() => {
        if (document.visibilityState === "visible" && navigator.onLine) void refetch();
      }, 350);
    };
    const intervalo = setInterval(atualizar, 30000);
    const operador = (evento: Event) => {
      definirOperadorNotificacoes((evento as CustomEvent<string>).detail);
      atualizar();
    };
    definirOperadorNotificacoes("");
    window.addEventListener("zenwaste:operador-mtr", operador);
    window.addEventListener("zenwaste:operacao-concluida", atualizar);
    window.addEventListener("online", atualizar);
    document.addEventListener("visibilitychange", atualizar);
    return () => {
      clearTimeout(atualizacao);
      clearInterval(intervalo);
      definirOperadorNotificacoes("");
      window.removeEventListener("zenwaste:operador-mtr", operador);
      window.removeEventListener("zenwaste:operacao-concluida", atualizar);
      window.removeEventListener("online", atualizar);
      document.removeEventListener("visibilitychange", atualizar);
    };
  }, [refetch]);
  useEffect(() => {
    if (!lista.data) return;
    const itens = lista.data.items;
    if (!vistos.current) {
      vistos.current = new Set(itens.map(item => item.id));
      return;
    }
    for (const item of [...itens].reverse()) {
      if (vistos.current.has(item.id)) continue;
      vistos.current.add(item.id);
      if (item.readAt) continue;
      const id = `notificacao-${item.id}`;
      mensagens.current.push(id);
      toast(item.title, {
        id, description: item.description, position: "top-right", duration: 6000, closeButton: true,
        action: { label: "Abrir", onClick: () => navegar(item.target) },
      });
    }
  }, [lista.data, navegar]);
  useEffect(() => {
    const ids = mensagens.current;
    return () => { ids.forEach(id => toast.dismiss(id)); };
  }, []);
  return null;
}
