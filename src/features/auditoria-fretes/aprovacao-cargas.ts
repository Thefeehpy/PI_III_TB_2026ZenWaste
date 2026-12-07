import type { FreteDTO } from "./tipos-api";

export function prazoCarga(expiraEm: string | undefined, agora = Date.now()) {
  const fim = Date.parse(expiraEm ?? "");
  if (!Number.isFinite(fim)) return { texto: "Prazo não informado", encerrado: false, urgente: false };
  const minutos = Math.floor((fim - agora) / 60_000);
  if (fim <= agora) return { texto: "Prazo encerrado", encerrado: true, urgente: true };
  const horas = Math.floor(minutos / 60);
  const texto = minutos < 1 ? "Expira em menos de 1 min" : horas >= 24 ? `Expira em ${Math.floor(horas / 24)}d` : horas > 0 ? `Expira em ${horas}h${minutos % 60 ? ` ${minutos % 60}min` : ""}` : `Expira em ${minutos}min`;
  return { texto, encerrado: false, urgente: fim - agora <= 3 * 60 * 60_000 };
}

/** Ordena somente a página carregada, sem presumir acesso às demais páginas. */
export function ordenarCargas(registros: FreteDTO[], ordem: "prazo" | "recentes") {
  const prazo = (r: FreteDTO) => {
    const valor = Date.parse(r.contratacao_compra?.expira_em ?? "");
    return Number.isFinite(valor) ? valor : Infinity;
  };
  const data = (r: FreteDTO) => Date.parse(r.data_pedido) || 0;
  return [...registros].sort((a, b) => ordem === "prazo" ? prazo(a) - prazo(b) || data(b) - data(a) : data(b) - data(a));
}
