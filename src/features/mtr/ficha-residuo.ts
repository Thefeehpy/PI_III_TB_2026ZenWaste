import type { DadosAmbientais } from "./servico";
import type { ContextoOperacional } from "./operacional-api";

export interface FichaAmbiental {
  id: number; nome: string; dados: DadosAmbientais; descricoes: Record<string, string>;
  fonte_catalogo: string; evidencia_classificacao: string;
}
const normalizarUnidade = (v: string) => {
  const n = v.trim().toLowerCase();
  return ["kg", "quilograma", "quilogramas"].includes(n) ? "kg" : ["t", "ton", "tonelada", "toneladas"].includes(n) ? "t" : n;
};
export function aplicarFicha(ficha: FichaAmbiental, dados: DadosAmbientais, contexto: ContextoOperacional, unidadeOriginal?: string | null) {
  const anterior = dados.uniCodigo ? contexto.descricoes.uniCodigo : unidadeOriginal;
  const mesmaUnidade = anterior && normalizarUnidade(anterior) === normalizarUnidade(ficha.descricoes.uniCodigo || "");
  return { dados: { ...dados, ...ficha.dados, marQuantidade: mesmaUnidade ? dados.marQuantidade || "" : "" },
    contexto: { ...contexto, descricoes: { ...ficha.descricoes }, fonte_catalogo: ficha.fonte_catalogo,
      evidencia_classificacao: ficha.evidencia_classificacao } };
}
