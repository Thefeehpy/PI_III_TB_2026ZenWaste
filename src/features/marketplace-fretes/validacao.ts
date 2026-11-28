/** Fronteira JSON estrita. Erros nunca carregam o valor recusado. */
export class ErroContratoMarketplace extends Error {
  constructor(public readonly codigo = "RESPOSTA_INCOMPATIVEL") {
    super("Os dados não correspondem ao contrato do marketplace. Preserve a operação e atualize a consulta.");
    this.name = "ErroContratoMarketplace";
  }
}
export const possui = (objeto: object, chave: PropertyKey) => Object.prototype.hasOwnProperty.call(objeto, chave);
export const falhar = (): never => { throw new ErroContratoMarketplace(); };
export interface Regra<T, O extends boolean = false> { ler(valor: unknown): T; opcional: O }
export type Tipo<R> = R extends Regra<infer T, boolean> ? T : never;
type Campos = Record<string, Regra<unknown, boolean>>;
type Objeto<C extends Campos> =
  { [K in keyof C as C[K]["opcional"] extends true ? never : K]: Tipo<C[K]> } &
  { [K in keyof C as C[K]["opcional"] extends true ? K : never]?: Tipo<C[K]> };
export const regra = <T>(ler: (v: unknown) => T): Regra<T> => ({ ler, opcional: false });
export const opcional = <T>(r: Regra<T, boolean>): Regra<T, true> => ({ ...r, opcional: true });
export const nulo = <T>(r: Regra<T, boolean>): Regra<T | null> => regra(v => v === null ? null : r.ler(v));
export function registro(v: unknown): Record<string, unknown> {
  if (!v || typeof v !== "object" || Array.isArray(v) ||
    ![Object.prototype, null].includes(Object.getPrototypeOf(v))) return falhar();
  if (Reflect.ownKeys(v).some(k => typeof k !== "string") ||
    Object.values(Object.getOwnPropertyDescriptors(v)).some(d => !possui(d, "value") || !d.enumerable)) return falhar();
  return v as Record<string, unknown>;
}
export function objeto<C extends Campos>(campos: C, refinar?: (v: Objeto<C>) => boolean): Regra<Objeto<C>> {
  return regra(v => {
    const entrada = registro(v);
    if (Object.keys(entrada).some(k => !possui(campos, k))) return falhar();
    const saida = Object.create(null);
    for (const [k, r] of Object.entries(campos)) {
      if (!possui(entrada, k) && r.opcional) continue;
      saida[k] = r.ler(entrada[k]);
    }
    if (refinar && !refinar(saida)) return falhar();
    return saida;
  });
}
export function unicode(v: unknown): string {
  if (typeof v !== "string") return falhar();
  for (const c of v) if (c.length === 1 && c.charCodeAt(0) >= 0xd800 && c.charCodeAt(0) <= 0xdfff) return falhar();
  return v;
}
export function normalizarEmpresa(v: unknown): string {
  if (typeof v !== "string" || !/^[1-9][0-9]*$/.test(v) || !Number.isSafeInteger(Number(v))) return falhar();
  return v;
}
export const texto = (max = 1000, min = 0) => regra(v => {
  const s = unicode(v), n = [...s].length;
  return n >= min && n <= max ? s : falhar();
});
export const padrao = (re: RegExp, max = 256) => regra(v => { const s = texto(max, 1).ler(v); return re.test(s) ? s : falhar(); });
export const uuid = padrao(/^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/);
export const hash = padrao(/^[a-f0-9]{64}$/);
export const inteiro = (min = 0, max = 2147483647) => regra(v =>
  typeof v === "number" && Number.isSafeInteger(v) && v >= min && v <= max ? v : falhar());
export const idEmpresa = inteiro(1, Number.MAX_SAFE_INTEGER);
export const booleano = regra(v => typeof v === "boolean" ? v : falhar());
export const literal = <const T extends readonly (string | boolean)[]>(...valores: T) =>
  regra(v => valores.includes(v as T[number]) ? v as T[number] : falhar());
export const lista = <T>(r: Regra<T, boolean>, min = 0, max = 100) => regra(v =>
  Array.isArray(v) && v.length >= min && v.length <= max ? Array.from(v, i => r.ler(i)) : falhar());
export const mapa = <T, const K extends readonly string[]>(r: Regra<T, boolean>, chaves: K) => regra(v => {
  const entrada = registro(v), saida: Record<string, T> = Object.create(null);
  for (const [k, valor] of Object.entries(entrada)) {
    if (!chaves.includes(k)) return falhar();
    saida[k] = r.ler(valor);
  }
  return saida as Partial<Record<K[number], T>>;
});
export const uniao = <A, B>(a: Regra<A, boolean>, b: Regra<B, boolean>): Regra<A | B> => regra(v => {
  try { return a.ler(v); } catch { return b.ler(v); }
});
export const instante = regra(v => {
  const s = texto(40, 20).ler(v);
  return /^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,6})?(?:Z|[+-]\d\d:\d\d)$/.test(s) && Number.isFinite(Date.parse(s)) ? s : falhar();
});
export const decimalResposta = (escala: number) => padrao(new RegExp(`^(?:0|[1-9][0-9]{0,${11 - escala}})\\.[0-9]{${escala}}$`));

/** JSON.parse sozinho perderia chaves duplicadas e a distinção lexical de inteiros. */
export function lerJsonEstrito(textoJson: string): unknown {
  let p = 0;
  const espacos = () => { while (/[\x20\t\r\n]/.test(textoJson[p] ?? "x")) p++; };
  const string = (): string => {
    const inicio = p++;
    while (p < textoJson.length) {
      if (textoJson[p] === "\\") { p += 2; continue; }
      if (textoJson[p++] === '"') {
        try { return unicode(JSON.parse(textoJson.slice(inicio, p))); } catch { return falhar(); }
      }
    }
    return falhar();
  };
  const valor = (profundidade: number): unknown => {
    if (profundidade > 40) return falhar();
    espacos();
    if (textoJson[p] === '"') return string();
    if (textoJson[p] === "{" || textoJson[p] === "[") {
      const ehObjeto = textoJson[p++] === "{", fim = ehObjeto ? "}" : "]";
      const objeto: Record<string, unknown> = Object.create(null), itens: unknown[] = [];
      espacos();
      if (textoJson[p] === fim) { p++; return ehObjeto ? objeto : itens; }
      while (p < textoJson.length) {
        espacos();
        if (ehObjeto) {
          if (textoJson[p] !== '"') return falhar();
          const k = string(); espacos();
          if (possui(objeto, k) || textoJson[p++] !== ":") return falhar();
          objeto[k] = valor(profundidade + 1);
        } else itens.push(valor(profundidade + 1));
        espacos();
        if (textoJson[p] === fim) { p++; return ehObjeto ? objeto : itens; }
        if (textoJson[p++] !== ",") return falhar();
      }
      return falhar();
    }
    for (const [lexema, v] of [["true", true], ["false", false], ["null", null]] as const)
      if (textoJson.startsWith(lexema, p)) { p += lexema.length; return v; }
    const numero = /^-?(?:0|[1-9][0-9]*)/.exec(textoJson.slice(p));
    if (!numero) return falhar();
    p += numero[0].length;
    const n = Number(numero[0]);
    return Number.isSafeInteger(n) ? n : falhar();
  };
  const resultado = valor(0); espacos();
  return p === textoJson.length ? resultado : falhar();
}
