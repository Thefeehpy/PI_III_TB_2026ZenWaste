import { describe, expect, it } from "vitest";
import type { PaymentOrder } from "@/types/payment";
import { resumirColetas } from "./coletas";

const agora = new Date(2026, 11, 7, 10);
const pedido = (entrada: Partial<PaymentOrder> = {}): PaymentOrder => ({
  id: "1", number: "ZW-1", createdAt: "2026-12-01", quantity: 100, totalCents: 10000, installments: 1,
  buyer: { name: "Compradora de teste", email: "teste@example.test", document: "11222333000181", phone: "11999990000" },
  item: { id: "m1", name: "Papelão", type: "Papel", unit: "kg", quantity: 100, price: 1, location: "", company: "Vendedora", description: "", imageUrl: "" },
  status: "paid", fulfillment: "pickup", pickup: { date: "2026-12-08", status: "approved", version: 1, rejectionReason: "", respondedAt: null }, ...entrada,
});

describe("coletas na Visão geral", () => {
  it("conta somente retiradas próprias aprovadas e pagas, de hoje em diante, ordenadas por dia", () => {
    const futuro = pedido({ id: "futuro", pickup: { ...pedido().pickup!, date: "2026-12-10" } });
    const hoje = pedido({ id: "hoje", pickup: { ...pedido().pickup!, date: "2026-12-07" } });
    const lista = [futuro, pedido({ status: "awaiting_payment" }), pedido({ status: "canceled" }), pedido({ status: "expired" }), pedido({ fulfillment: "quote" }), pedido({ pickup: { ...pedido().pickup!, status: "pending" } }), pedido({ pickup: { ...pedido().pickup!, date: "2026-12-06" } }), hoje];
    expect(resumirColetas(lista, agora).agendadas.map(p => p.id)).toEqual(["hoje", "futuro"]);
  });

  it("não apresenta datas inválidas nem pedidos sem proposta como agendamentos", () => {
    const lista = [pedido({ pickup: undefined }), ...["2027-02-30", "2026-13-01", "08/12/2026", ""].map(date => pedido({ pickup: { ...pedido().pickup!, date } }))];
    expect(resumirColetas(lista, agora).agendadas).toEqual([]);
  });

  it("separa solicitações que ainda podem ser aprovadas sem contar reservas vencidas", () => {
    const pendente = pedido({ status: "awaiting_payment", pickup: { ...pedido().pickup!, status: "pending" }, reservationExpiresAt: new Date(agora.getTime() + 3600000).toISOString() });
    const resultado = resumirColetas([pendente, { ...pendente, id: "vencida", reservationExpiresAt: agora.toISOString() }, { ...pendente, id: "sem-prazo", reservationExpiresAt: undefined }, { ...pendente, id: "recusada", pickup: { ...pendente.pickup!, status: "rejected" } }], agora);
    expect(resultado.paraAprovar.map(p => p.id)).toEqual(["1"]);
    expect(resultado.agendadas).toEqual([]);
  });
});
