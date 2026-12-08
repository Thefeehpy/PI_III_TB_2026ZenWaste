import type { ContextoOperacional } from "./operacional-api";

const normalizar = (texto: string) => texto.replace(/[\t\r\n]+/g, " ").trim();
export function normalizarContextoMTR(contexto: ContextoOperacional): ContextoOperacional {
  return { ...contexto,
    descricoes: Object.fromEntries(Object.entries(contexto.descricoes).map(([campo, texto]) => [campo, normalizar(texto)])),
    fonte_catalogo: normalizar(contexto.fonte_catalogo),
  };
}
