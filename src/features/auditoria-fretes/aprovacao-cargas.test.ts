import { expect, it } from "vitest";
import { freteSintetico } from "@/test/fixtures/fretes";
import { ordenarCargas, prazoCarga } from "./aprovacao-cargas";

it("calcula o prazo sem arredondar para cima nem inventar prazo ausente", () => {
  const agora = Date.parse("2026-12-07T12:00:00Z");
  expect(prazoCarga("2026-12-07T14:30:00Z", agora)).toEqual({ texto: "Expira em 2h 30min", encerrado: false, urgente: true });
  expect(prazoCarga("2026-12-07T12:00:30Z", agora).texto).toBe("Expira em menos de 1 min");
  expect(prazoCarga("2026-12-07T12:00:00Z", agora).encerrado).toBe(true);
  expect(prazoCarga(undefined, agora).texto).toBe("Prazo não informado");
  expect(prazoCarga("inválido", agora).urgente).toBe(false);
});

it("ordena só os registros recebidos e mantém intacta a página original", () => {
  const carga = (id: string, expira: string, data: string) => freteSintetico({ id, data_pedido: data, contratacao_compra: { situacao: "aguardando_carga", expira_em: expira, condicoes_carga: "", contratante: "Compradora", entrega_informada: false, mtr: { status: "pendente", number: null, documentAvailable: false } } });
  const pagina = [carga("sem", "", "2026-12-07"), carga("tarde", "2026-12-07T18:00:00Z", "2026-12-06"), carga("cedo", "2026-12-07T14:00:00Z", "2026-12-05")];
  expect(ordenarCargas(pagina, "prazo").map(r => r.id)).toEqual(["cedo", "tarde", "sem"]);
  expect(ordenarCargas(pagina, "recentes").map(r => r.id)).toEqual(["sem", "tarde", "cedo"]);
  expect(pagina.map(r => r.id)).toEqual(["sem", "tarde", "cedo"]);
});
