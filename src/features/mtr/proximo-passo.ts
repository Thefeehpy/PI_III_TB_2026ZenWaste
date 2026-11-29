import type { ManifestoOperacional } from "./operacional-api";

export function proximoPassoMTR(r: ManifestoOperacional): string {
  const d = r.despacho;
  if (d?.estado === "INDETERMINADA" || d?.estado === "EM_DESPACHO") return "Consulte o resultado do envio antes de fazer outra tentativa.";
  if (d?.emissao_oficial) return r.documento.disponivel ? "Baixe o PDF para acompanhar a carga e conferir a coleta." : "Recupere o PDF da CETESB para liberar a documentação da carga.";
  if (d?.estado === "REJEITADA") return "Confira o motivo da rejeição na etapa de emissão antes de preparar uma nova tentativa.";
  if (d?.simulado && d.estado === "CONFIRMADA") return "A simulação terminou. Para obter um documento da CETESB, prepare uma emissão de homologação autorizada.";
  if (d?.estado === "CONFIRMADA") return "Consulte o resultado: a confirmação ainda não comprova a emissão do documento na CETESB.";
  if (d) return d.simulado ? "Confira a simulação na etapa de emissão. Ela não gera um MTR da CETESB." : "Aguarde a autorização da integração antes de enviar à CETESB.";
  return r.revisao ? "Prepare a emissão e confira as condições de autorização na última etapa." : "Confira os dados ambientais, salve e identifique o responsável para revisar o documento.";
}
