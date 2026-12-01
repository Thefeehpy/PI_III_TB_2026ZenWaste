import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useAuth } from "@/contexts/AuthContext";
import { servicoNotificacoes } from "@/services/notificacoes";

export function useNotificacoes(page = 1) {
  const { user, isAuthenticated, sessionVersion } = useAuth();
  const queryClient = useQueryClient();
  const chave = ["notificacoes", user?.id, sessionVersion];
  const lista = useQuery({
    queryKey: [...chave, page],
    queryFn: ({ signal }) => servicoNotificacoes.listar(page, signal),
    enabled: isAuthenticated && !!user,
    refetchInterval: 30000,
    refetchOnWindowFocus: true,
    retry: 1,
  });
  const atualizar = () => queryClient.invalidateQueries({ queryKey: chave });
  const marcar = useMutation({
    mutationFn: ({ id, read }: { id: string; read: boolean }) => servicoNotificacoes.marcar(id, read),
    onSuccess: atualizar,
  });
  const marcarTodas = useMutation({ mutationFn: servicoNotificacoes.marcarTodas, onSuccess: atualizar });
  return { lista, marcar, marcarTodas };
}
