/** Contrato público INT-03 (#38/cc661cf), separado dos DTOs legados de mercado. */
export type Perspectiva = "comprador" | "vendedor";
export type Modo = "conectado" | "demonstracao";
export type Cenario = "disponivel" | "insuficiente" | "nao_comparavel" | "financeiro" | "vazio" | "erro" | "carregando";
export interface Metricas { operacoes: number; media: string | null; mediana: string | null; volume: string | null; operacoes_atipicas: number }
export interface Serie {
  serie_id: string; material: string; categoria: string; moeda: string; unidade: string;
  qualidade: string | null; regiao: string | null; atual: Metricas; anterior: Metricas;
  variacao_percentual: string | null; tendencia: "alta" | "queda" | "estavel" | "indeterminada";
  situacao_dados: "disponivel" | "insuficiente" | "nao_comparavel" | "indisponivel";
  limitacoes: string[];
}
export interface Janela { inicio: string; fim: string }
export interface Envelope {
  origem: "interno"; perspectiva: Perspectiva; politica_elegibilidade: string;
  metodologia: { codigo: string; timezone: string; dias_janela: number; dias_historico: number; minimo_tendencia: number };
  referencia: string; referencia_temporal: string; janela_atual: Janela; janela_anterior: Janela; janela_historico: Janela;
  snapshot_digest: string; situacao: "disponivel" | "sem_negociacoes_elegiveis" | "aguardando_evidencia_financeira";
  limitacoes: string[];
}
export interface Indicadores extends Envelope { resultados: Serie[]; proximo_cursor: string | null }
export interface Historico extends Envelope { serie: Serie; historico: Array<{ dia: string } & Metricas> }
