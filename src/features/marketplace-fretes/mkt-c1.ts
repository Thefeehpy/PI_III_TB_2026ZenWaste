import { contratosMarketplace, comandosMkt, type ComandoMktId, type ContratoId, type ConsultaId } from "./catalogo";
import { entradas, queries, type Entradas, type Parametros, type Queries } from "./contratos";
import { falhar, registro, texto, unicode, uuid, normalizarEmpresa } from "./validacao";
export { normalizarEmpresa } from "./validacao";

export function normalizarTexto(v: unknown, max: number, min = 0): string {
  const s = unicode(v).normalize("NFC").replace(/\r\n?/g, "\n");
  const ehEspaco = (n: number) => n === 32 || (n >= 9 && n <= 13);
  let inicio = 0, fim = s.length;
  while (inicio < fim && ehEspaco(s.charCodeAt(inicio))) inicio++;
  while (fim > inicio && ehEspaco(s.charCodeAt(fim - 1))) fim--;
  return texto(max, min).ler(s.slice(inicio, fim));
}
export function normalizarDecimal(v: unknown, escala = 2): string {
  const s = unicode(v);
  if (!new RegExp(`^[0-9]+(?:\\.[0-9]{1,${escala}})?$`).test(s)) return falhar();
  const [bruto, fracao = ""] = s.split("."), inteiro = bruto.replace(/^0+(?=[0-9])/, "");
  if (inteiro.length > 12 - escala) return falhar();
  return `${inteiro}.${fracao.padEnd(escala, "0")}`;
}
export function normalizarChave(v: unknown): string {
  const s = unicode(v).replace(/^[ \t]+|[ \t]+$/g, "");
  return /^[\x21-\x7e]{1,128}$/.test(s) ? s : falhar();
}
function conjunto(v: number[]): number[] {
  if (new Set(v).size !== v.length) return falhar();
  return [...v].sort((a, b) => a - b);
}
export function normalizarCorpo<K extends ComandoMktId>(id: K, entrada: Entradas[K]): Record<string, unknown> {
  if (!comandosMkt.includes(id)) return falhar();
  const corpo = entradas[id].ler(entrada) as Record<string, unknown>;
  // Token original intacto: não aplicar trim/NFC nem inventar assinatura HMAC no cliente.
  const saida = { ...corpo };
  if (["P03", "P07", "P09"].includes(id)) {
    saida.valor = normalizarDecimal(corpo.valor);
    saida.observacao = normalizarTexto(corpo.observacao ?? "", 1000);
  }
  if (["O03", "O04"].includes(id)) {
    saida.janela_coleta = normalizarTexto(corpo.janela_coleta, 120, 1);
    saida.tipo_veiculo = normalizarTexto(corpo.tipo_veiculo, 120, 1);
    saida.observacoes = normalizarTexto(corpo.observacoes ?? "", 1000);
    saida.demanda_origem_id = corpo.demanda_origem_id == null ? null : uuid.ler(unicode(corpo.demanda_origem_id).toLowerCase());
    if (corpo.transportadoras_convidadas !== undefined) {
      if (corpo.alcance !== "convite") return falhar();
      const ids = conjunto(corpo.transportadoras_convidadas as number[]);
      if (ids.length) saida.transportadoras_convidadas = ids;
      else delete saida.transportadoras_convidadas;
    }
    // Municípios omitidos permanecem omitidos; null é recusado pelo schema de comando.
  }
  if (id === "I02") saida.transportadoras = conjunto(corpo.transportadoras as number[]);
  if (id === "S01") saida.versao_proposta_id = uuid.ler(unicode(corpo.versao_proposta_id).toLowerCase());
  return saida;
}
export function caminhoContrato<K extends ContratoId>(id: K, parametros: Parametros[K]): string {
  const contrato = contratosMarketplace[id];
  if (!contrato) return falhar();
  const valores = registro(parametros), nomes = Object.keys(contrato.path_parameters);
  if (Object.keys(valores).length !== nomes.length || Object.keys(valores).some(k => !nomes.includes(k))) return falhar();
  return contrato.path.replace(/\{([a-z_]+)\}/g, (_, nome: string) => uuid.ler(unicode(valores[nome]).toLowerCase()));
}
export function queryContrato<K extends ConsultaId>(id: K, entrada: Queries[K]): string {
  const q = queries[id].ler(entrada) as Record<string, unknown>;
  if (id === "X01" && !comandosMkt.includes(q.acao as ComandoMktId)) return falhar();
  const busca = new URLSearchParams();
  for (const k of Object.keys(q).sort()) busca.set(k, String(q[k]));
  const serializada = busca.toString();
  return serializada ? `?${serializada}` : "";
}
export function jsonCanonico(v: unknown): string {
  if (v === null || typeof v === "boolean") return JSON.stringify(v);
  if (typeof v === "string") return JSON.stringify(unicode(v));
  if (typeof v === "number") return Number.isSafeInteger(v) ? JSON.stringify(v) : falhar();
  if (Array.isArray(v)) return `[${Array.from(v, jsonCanonico).join(",")}]`;
  const obj = registro(v);
  const comparar = (a: string, b: string) => {
    const aa = [...a].map(c => c.codePointAt(0)!), bb = [...b].map(c => c.codePointAt(0)!);
    for (let i = 0; i < Math.min(aa.length, bb.length); i++) if (aa[i] !== bb[i]) return aa[i] - bb[i];
    return aa.length - bb.length;
  };
  return `{${Object.keys(obj).sort(comparar).map(k => `${JSON.stringify(unicode(k))}:${jsonCanonico(obj[k])}`).join(",")}}`;
}
export async function sha256(textoUtf8: string): Promise<string> {
  if (globalThis.isSecureContext === false || !globalThis.crypto?.subtle) return falhar();
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(textoUtf8));
  return [...new Uint8Array(digest)].map(n => n.toString(16).padStart(2, "0")).join("");
}
export async function canonicalizarMkt<K extends ComandoMktId>(id: K, empresaId: string, parametros: Parametros[K], entrada: Entradas[K]) {
  const documento = {
    acao: `mkt.${id}.v1` as const, autora: normalizarEmpresa(empresaId), caminho: caminhoContrato(id, parametros),
    corpo: normalizarCorpo(id, entrada), metodo: "POST" as const, versao: "mkt-c1" as const,
  };
  const canonico = jsonCanonico(documento);
  return { documento, canonico, resumo: await sha256(canonico) };
}
