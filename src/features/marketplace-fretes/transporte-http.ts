import { obterTokenAutenticacao } from "@/services/cliente-http";
import { errosMarketplace, contratosMarketplace, type CodigoErro } from "./catalogo";
import { lerJsonEstrito, ErroContratoMarketplace } from "./validacao";
import { codigoErroSeguro } from "./erros";

export class ErroHttpMarketplace extends Error {
  readonly exigeReconsulta = true;
  constructor(public readonly status: number, public readonly codigo: CodigoErro | "RESPOSTA_INCOMPATIVEL" | "SESSAO_ALTERADA" | "REDE", public readonly rejeicaoComprovada = false) {
    super(codigo in errosMarketplace ? errosMarketplace[codigo as CodigoErro].message :
      "Não foi possível confirmar o resultado. Preserve a operação antes de tentar novamente.");
    this.name = "ErroHttpMarketplace";
  }
}
export interface SessaoMarketplace { empresaId: string; token: string }
export interface TransporteMarketplace {
  enviar(caminho: string, metodo: "GET" | "POST", corpo?: string, chave?: string): Promise<{ status: number; dados: unknown }>;
}
/** Nenhuma chamada é feita ao construir este transporte. O cliente possui gate adicional. */
export function criarTransporteMarketplace(opcoes: {
  sessao: () => SessaoMarketplace;
  fetch?: typeof fetch;
  token?: () => string | null;
}): TransporteMarketplace {
  const requisicao = opcoes.fetch ?? globalThis.fetch;
  const tokenAtual = opcoes.token ?? obterTokenAutenticacao;
  const base = (import.meta.env.VITE_API_URL || "http://127.0.0.1:8000/api").replace(/\/$/, "");
  return {
    async enviar(caminho, metodo, corpo, chave) {
      const [rota, query, extra] = caminho.split("?");
      if (!/^\/api\/fretes\/marketplace\/[a-z0-9/-]+\/$/.test(rota) || extra !== undefined || caminho.includes("#")) throw new ErroContratoMarketplace();
      const contrato = Object.values(contratosMarketplace).find(c => c.method === metodo &&
        new RegExp(`^${c.path.replace(/\{[a-z_]+\}/g, "[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}")}$`).test(rota));
      if (!contrato || (metodo === "POST" && (query !== undefined || !chave || corpo === undefined))) throw new ErroContratoMarketplace();
      const parametros = new URLSearchParams(query);
      const vistos = new Set<string>();
      parametros.forEach((_valor, k) => {
        if (vistos.has(k) || !Object.prototype.hasOwnProperty.call(contrato.query, k)) throw new ErroContratoMarketplace();
        vistos.add(k);
      });
      const sessao = { ...opcoes.sessao() };
      const conferirSessao = () => {
        const atual = opcoes.sessao();
        if (!sessao.token || atual.empresaId !== sessao.empresaId || atual.token !== sessao.token || tokenAtual() !== sessao.token)
          throw new ErroHttpMarketplace(0, "SESSAO_ALTERADA");
      };
      conferirSessao();
      const headers = new Headers({ Accept: "application/json", Authorization: `Bearer ${sessao.token}` });
      if (corpo !== undefined) headers.set("Content-Type", "application/json");
      if (chave) headers.set("Idempotency-Key", chave);
      let resposta: Response, dados: unknown;
      try {
        resposta = await requisicao(`${base}${caminho.slice(4)}`, { method: metodo, headers, body: corpo, cache: "no-store", redirect: "error", credentials: "omit" });
        conferirSessao();
        if (!/^application\/json(?:\s*;|$)/i.test(resposta.headers.get("Content-Type") ?? "")) throw new ErroContratoMarketplace();
        const bytes = await resposta.arrayBuffer();
        if (bytes.byteLength > 2_000_000) throw new ErroContratoMarketplace();
        dados = lerJsonEstrito(new TextDecoder("utf-8", { fatal: true }).decode(bytes));
        conferirSessao();
      } catch (erro) {
        if (erro instanceof ErroHttpMarketplace) throw erro;
        throw new ErroHttpMarketplace(0, erro instanceof ErroContratoMarketplace ? "RESPOSTA_INCOMPATIVEL" : "REDE");
      }
      if (!resposta.ok) {
        // Nunca propagar message/errors/contexto brutos: podem conter dados privados ou HTML.
        const codigo = codigoErroSeguro(dados, resposta.status);
        throw new ErroHttpMarketplace(resposta.status, codigo,
          codigo !== "RESPOSTA_INCOMPATIVEL" && codigo !== "CHAVE_REUTILIZADA" && resposta.status >= 400 && resposta.status < 500);
      }
      return { status: resposta.status, dados };
    },
  };
}
