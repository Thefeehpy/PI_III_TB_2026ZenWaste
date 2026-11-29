export type SecaoTransportadora = "oportunidades" | "cotacoes" | "contratados" | "historico";
export type SituacaoTransporte = "aguardando_coleta" | "retirada_registrada" | "recebido" | "cancelado";

export interface FreteTransportadora {
  cotacaoDetalhada?: import("@/features/auditoria-fretes/tipos-api").CotacaoFreteDTO | null;
  valorSugeridoCentavos?: number | null;
  negociacaoAberta?: boolean;
  compraComFrete?: boolean;
  entregaInformada?: boolean;
  mtrDisponivel?: boolean;
  condicoesCarga?: string;
  id: string;
  numero?: string;
  podeEnviar?: boolean;
  atribuida?: boolean;
  retiradaRegistrada?: boolean | null;
  recebimentoConfirmado?: boolean;
  valorContratadoCentavos?: number | null;
  situacaoCotacao?: "em_analise" | "aguardando_pagamento" | "aprovada" | "nao_selecionada" | "cancelada" | null;
  solicitante: string;
  origem: string;
  destino: string;
  material: string;
  pesoKg: number | null;
  cubagemM3: number | null;
  volumes: number | null;
  entregaPrevista: string | null;
  situacao?: SituacaoTransporte;
  auditoria?: "sem_pendencias" | "divergencia" | "concluida";
}

export interface CotacaoTransportadora {
  freteId: string;
  valorCentavos: number;
  prazoDias: number;
  observacoes: string;
}

export interface RascunhoCotacao { valor: string; prazo: string; observacoes: string }
export const RASCUNHO_VAZIO: RascunhoCotacao = { valor: "", prazo: "", observacoes: "" };

export const SECOES: Record<SecaoTransportadora, { titulo: string; descricao: string; vazio: string }> = {
  oportunidades: { titulo: "Oportunidades de frete", descricao: "Analise as solicitações e prepare sua cotação.", vazio: "Nenhuma oportunidade encontrada" },
  cotacoes: { titulo: "Minhas cotações", descricao: "Consulte suas propostas e acompanhe a decisão da contratante.", vazio: "Nenhuma cotação encontrada" },
  contratados: { titulo: "Fretes contratados", descricao: "Acompanhe a retirada, o recebimento e a auditoria de cada frete.", vazio: "Nenhum frete contratado encontrado" },
  historico: { titulo: "Histórico de fretes", descricao: "Consulte os transportes recebidos, cancelados e as propostas não selecionadas.", vazio: "Nenhum frete encontrado no histórico" },
};

export function formatarMoeda(centavos: number) {
  return (centavos / 100).toLocaleString("pt-BR", { style: "currency", currency: "BRL" });
}

export function formatarData(data: string | null) {
  if (!data) return "Não informada";
  const [ano, mes, dia] = data.split("-");
  return `${dia}/${mes}/${ano}`;
}

export function formatarQuantidade(quantidade: number | null) {
  if (quantidade === null) return "Não informado";
  return quantidade.toLocaleString("pt-BR", { maximumFractionDigits: 3 });
}

export function normalizarBusca(texto: string) {
  return texto.trim().normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLocaleLowerCase("pt-BR");
}

export function lerValorCentavos(valor: string): number | null {
  const limpo = valor.trim();
  if (!/^(?:\d+|\d{1,3}(?:\.\d{3})+)(?:,\d{1,2})?$/.test(limpo)) return null;
  const [inteiro, decimal = ""] = limpo.replace(/\./g, "").split(",");
  const centavos = Number(inteiro) * 100 + Number(decimal.padEnd(2, "0"));
  return Number.isSafeInteger(centavos) && centavos > 0 && centavos <= 999_999_999_999 ? centavos : null;
}

export function situacaoFrete(frete: FreteTransportadora, secao: SecaoTransportadora) {
  if (frete.situacaoCotacao === "nao_selecionada") return "Proposta não selecionada";
  if (frete.situacaoCotacao === "cancelada") return "Frete cancelado";
  if (frete.situacaoCotacao === "aguardando_pagamento") return "Escolhida ? aguardando pagamento";
  if (secao === "cotacoes") return "Aguardando decisão";
  switch (frete.situacao) {
    case "aguardando_coleta": return "Aguardando coleta";
    case "retirada_registrada": return "Retirada registrada";
    case "recebido": return "Recebimento confirmado";
    case "cancelado": return "Cancelado";
    default: return "A cotar";
  }
}
