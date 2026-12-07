import { acoesFrete } from "./permissoes-interface";
import { rotulosSituacao } from "./apresentacao-api";
import type { FreteDetalheDTO } from "./tipos-api";

export type AcaoEtapaCarga = "classificar" | "cotacoes" | "pedido" | "recebimento" | "retirada" | "documento" | "divergencia" | null;

/** Prioriza a apresentação; as ações continuam dependentes das permissões recebidas. */
export function etapaDetalhamento(frete: FreteDetalheDTO) {
  const acoes = acoesFrete(frete);
  const t = frete.contratacao_compra;
  let rotulo = ({ aguardando_carga: "Aguardando aprovação", cotando: "Em cotação", aguardando_pagamento: "Aguardando pagamento", contratado: "Transporte contratado", cancelado: "Solicitação encerrada" } as Record<string, string>)[t?.situacao ?? ""] ?? rotulosSituacao[frete.situacao];
  const resultado = (descricao: string, acao: AcaoEtapaCarga = null) => ({ rotulo, descricao, acao });
  if (frete.situacao === "cancelado" || t?.situacao === "cancelado") return resultado("Solicitação encerrada. Consulte os documentos e o histórico quando necessário.");
  if (frete.entrega || frete.recebimento_confirmado) {
    rotulo = "Recebimento confirmado";
    return resultado("O recebimento comercial está registrado.");
  }
  if (frete.situacao === "concluido") { rotulo = "Processo concluído"; return resultado("Consulte os documentos e os eventos deste processo."); }
  if (t?.situacao === "aguardando_carga") {
    if (new Date(t.expira_em).getTime() <= Date.now()) {
      rotulo = "Prazo encerrado";
      return resultado("Prazo da reserva encerrado. Consulte o histórico do pedido.");
    }
    return resultado("Aguardando a confirmação de disponibilidade pela vendedora.");
  }
  if (acoes.classificar) return resultado("Complete a classificação para continuar o transporte.", "classificar");
  if (acoes.recebimento) return resultado("Confirme o recebimento somente após a chegada e a conferência do material.", "recebimento");
  if (acoes.retirada) return resultado("Registre a retirada quando o material sair para transporte.", "retirada");
  if (t?.situacao === "cotando" || frete.situacao === "em_cotacao") return resultado("Acompanhe as propostas disponibilizadas para este pedido.", "cotacoes");
  if (t?.situacao === "aguardando_pagamento") return resultado("Aguardando a confirmação do pagamento da compradora.", frete.permissoes.contratar && frete.pedido_id ? "pedido" : null);
  if (acoes.documento && !frete.documentos.length) return resultado("Registre o CT-e para continuar a conferência do transporte.", "documento");
  if (acoes.aceitar) return resultado("Há uma divergência financeira para revisar.", "divergencia");
  return resultado(t?.situacao === "contratado" ? "Acompanhe a chegada do material e a confirmação do recebimento." : "Acompanhe a situação e consulte os documentos conforme a etapa.");
}
