import { calculateTotal } from "@/lib/payment";
import { formatInventoryQuantity } from "@/lib/inventory";
import type { ItemEstoque } from "@/types/estoque";

const precosDemonstrativosPorKg: [RegExp, number][] = [
  [/metal|aco|sucata/, 8.4],
  [/eletron/, 18.5],
  [/plast/, 2.7],
  [/borracha/, 1.35],
  [/papel/, 0.62],
  [/vidro/, 0.38],
];

function normalizar(texto: string) {
  return texto.normalize("NFD").replace(/[\u0300-\u036f]/g, "").trim().toLowerCase();
}

function unidadeDeMassa(unidade: string) {
  const normalizada = normalizar(unidade);
  if (normalizada === "kg") return 1;
  if (normalizada === "ton" || normalizada === "t") return 1000;
  return null;
}

export function formatarMassa(kg: number) {
  return kg >= 1000 ? formatInventoryQuantity(kg / 1000, "t") : formatInventoryQuantity(kg, "kg");
}

interface MaterialEstoque {
  chave: string;
  nome: string;
  tipo: string;
  quantidade: number;
  unidade: string;
  massa: boolean;
  estimativa: number | null;
}

export function resumirEstoque(itens: ItemEstoque[]) {
  let produtosComSaldo = 0;
  let massaDisponivelKg = 0;

  const materiais = itens.map((item): MaterialEstoque => {
    const fator = unidadeDeMassa(item.unit);
    const quantidade = item.availableQuantity * (fator ?? 1);
    if (item.availableQuantity > 0) produtosComSaldo += 1;
    if (fator !== null) massaDisponivelKg += quantidade;

    const descricao = normalizar(item.type + " " + item.name);
    const precoPorKg = precosDemonstrativosPorKg.find(([categoria]) => categoria.test(descricao))?.[1] ?? 1.15;
    return {
      chave: item.id,
      nome: item.name,
      tipo: item.type,
      quantidade,
      unidade: fator === null ? item.unit.trim() : "kg",
      massa: fator !== null,
      estimativa: fator === null ? null : calculateTotal(precoPorKg, quantidade),
    };
  }).sort((a, b) => {
    if (a.massa && b.massa) return b.quantidade - a.quantidade;
    if (a.massa !== b.massa) return a.massa ? -1 : 1;
    return a.nome.localeCompare(b.nome, "pt-BR");
  });

  return { materiais, produtosComSaldo, massaDisponivelKg };
}
