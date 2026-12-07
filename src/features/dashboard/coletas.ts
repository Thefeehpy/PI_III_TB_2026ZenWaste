import type { PaymentOrder } from "@/types/payment";

/** Retiradas próprias: o contrato informa somente o dia, sem horário ou baixa de coleta. */
export function resumirColetas(pedidos: PaymentOrder[], agora = new Date()) {
  const hoje = agora.toLocaleDateString("sv-SE");
  const dataValida = (valor: string) => /^\d{4}-\d{2}-\d{2}$/.test(valor) &&
    !Number.isNaN(Date.parse(valor)) && new Date(`${valor}T12:00:00Z`).toISOString().slice(0, 10) === valor;
  const retiradas = pedidos.filter(pedido => pedido.fulfillment === "pickup" && pedido.pickup && dataValida(pedido.pickup.date));
  const agendadas = retiradas.filter(pedido => pedido.status === "paid" && pedido.pickup!.status === "approved" && pedido.pickup!.date >= hoje)
    .sort((a, b) => a.pickup!.date.localeCompare(b.pickup!.date) || a.number.localeCompare(b.number));
  const paraAprovar = retiradas.filter(pedido => pedido.status === "awaiting_payment" && pedido.pickup!.status === "pending" && pedido.pickup!.date >= hoje &&
    Boolean(pedido.reservationExpiresAt && Date.parse(pedido.reservationExpiresAt) > agora.getTime()));
  return { agendadas, paraAprovar };
}
