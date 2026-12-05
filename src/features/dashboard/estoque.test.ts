import { describe, expect, it } from "vitest";
import type { ItemEstoque } from "@/types/estoque";
import { resumirEstoque } from "./estoque";

function item(entrada: Partial<ItemEstoque>): ItemEstoque {
  return {
    id: "1",
    name: "Sucata de alumínio",
    type: "Metal",
    description: "",
    quantity: 600,
    committedQuantity: 100,
    availableQuantity: 500,
    unit: "kg",
    targetQuantity: 0,
    deadline: "",
    status: "concluido",
    createdAt: "",
    updatedAt: "",
    ...entrada,
  };
}

describe("estoque por material na Visão geral", () => {
  it("inclui cada item, mesmo sem saldo, e soma somente a massa disponível", () => {
    const resumo = resumirEstoque([
      item({}),
      item({ id: "2", name: "Sucata de alumínio ", quantity: 0.8, availableQuantity: 0.7, unit: "ton" }),
      item({ id: "3", name: "Vidro", quantity: 100, availableQuantity: 0 }),
    ]);

    expect(resumo).toMatchObject({
      produtosComSaldo: 2,
      massaDisponivelKg: 1200,
      materiais: [
        { chave: "2", quantidade: 700, unidade: "kg", estimativa: 588000 },
        { chave: "1", quantidade: 500, unidade: "kg", estimativa: 420000 },
        { chave: "3", quantidade: 0, unidade: "kg", estimativa: 0 },
      ],
    });
  });

  it("preserva unidades sem conversão de massa e omite preços por kg para elas", () => {
    const resumo = resumirEstoque([
      item({}),
      item({ id: "2", availableQuantity: 12, unit: "un" }),
      item({ id: "3", availableQuantity: 5, unit: "L" }),
    ]);

    expect(resumo.massaDisponivelKg).toBe(500);
    expect(resumo.materiais).toEqual([
      expect.objectContaining({ unidade: "kg", quantidade: 500, estimativa: 420000 }),
      expect.objectContaining({ unidade: "un", quantidade: 12, estimativa: null }),
      expect.objectContaining({ unidade: "L", quantidade: 5, estimativa: null }),
    ]);
  });

  it("arredonda estimativas para centavos e separa materiais de categorias diferentes", () => {
    const { materiais } = resumirEstoque([
      item({ name: "Aparas", type: "Papelão", availableQuantity: 1.234 }),
      item({ id: "2", name: "Aparas", type: "Plástico", availableQuantity: 1 }),
    ]);

    expect(materiais.map(material => material.estimativa)).toEqual([77, 270]);
  });
});
