import { requisitar } from "@/services/cliente-http";

export interface Notificacao {
  id: string;
  type: "pedido_criado" | "pedido_pago" | "atualizacao";
  title: string;
  description: string;
  target: string;
  simulated: boolean;
  createdAt: string;
  readAt: string | null;
  order?: {
    id: string; number: string; status: string; statusLabel: string;
    material: string; category: string; description: string;
    quantity: string; unit: string; unitPrice: string; total: string;
    buyerCompany: string; buyerName: string; buyerEmail: string;
    buyerDocument: string; buyerPhone: string; delivery: string;
    pickupDate: string | null; pickupStatus: string; paidAt: string | null;
  };
}

export interface ListaNotificacoes {
  pendingCounts: Record<string, number>;
  items: Notificacao[]; unreadCount: number; total: number; page: number; hasNext: boolean;
}

let operadorSessao = "";

export function definirOperadorNotificacoes(token: string) {
  operadorSessao = token;
}

export const servicoNotificacoes = {
  listar: (page: number, signal?: AbortSignal) => requisitar<ListaNotificacoes>(`/notifications/?page=${page}`, {
    signal, headers: operadorSessao ? { "X-MTR-Actor-Token": operadorSessao } : {},
  }),
  marcar: (id: string, read: boolean) => requisitar(`/notifications/${id}/`, { method: "PATCH", body: JSON.stringify({ read }) }),
  marcarTodas: () => requisitar("/notifications/read-all/", { method: "POST" }),
};
