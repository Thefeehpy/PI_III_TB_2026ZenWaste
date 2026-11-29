import { formatarCep, normalizarCep } from "@/utils/cep";

export interface EnderecoEntrega {
  cep: string; street: string; neighborhood: string; city: string; state: string;
  number: string; complement: string; semNumero: boolean;
}
export const enderecoEntregaVazio: EnderecoEntrega = { cep: "", street: "", neighborhood: "", city: "", state: "", number: "", complement: "", semNumero: false };
export function formatarEnderecoEntrega(e: EnderecoEntrega): string {
  if (normalizarCep(e.cep).length !== 8 || !e.street.trim() || !e.city.trim() || !/^[A-Z]{2}$/.test(e.state) || (!e.semNumero && !e.number.trim())) return "";
  return [e.street.trim(), e.semNumero ? "s/n" : e.number.trim(), e.complement.trim(), e.neighborhood.trim(), `${e.city.trim()}/${e.state}`, `CEP ${formatarCep(e.cep)}`].filter(Boolean).join(", ");
}
export function hojeLocal(): string {
  const partes = new Intl.DateTimeFormat("pt-BR", { timeZone: "America/Sao_Paulo", year: "numeric", month: "2-digit", day: "2-digit" }).formatToParts(new Date());
  const valor = (tipo: "year" | "month" | "day") => partes.find(p => p.type === tipo)!.value;
  return `${valor("year")}-${valor("month")}-${valor("day")}`;
}
