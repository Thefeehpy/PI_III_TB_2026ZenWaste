import { requisitar } from "@/services/cliente-http";

export interface VinculoConexaoSIGOR {
  id: string; unidade: number; estado: "VERIFICADA" | "REVOGADA";
  verificada_em: string; autoriza_emissao: false;
}
export interface EstadoConexaoSIGOR {
  disponivel: boolean; ambiente: "HOMOLOGACAO"; conexoes: VinculoConexaoSIGOR[]; autoriza_emissao: false;
}
function lerVinculo(raw: unknown): VinculoConexaoSIGOR {
  const v = raw as VinculoConexaoSIGOR;
  if (!v || typeof v.id !== "string" || !Number.isSafeInteger(v.unidade) || v.unidade < 1
    || !["VERIFICADA", "REVOGADA"].includes(v.estado) || typeof v.verificada_em !== "string" || v.autoriza_emissao !== false)
    throw new Error("Não foi possível conferir a conexão. Atualize seu estado antes de continuar.");
  return v;
}
const headers = (token?: string) => token ? { "X-MTR-Actor-Token": token } : {};
export const conexaoSIGOR = {
  async consultar(token?: string, signal?: AbortSignal): Promise<EstadoConexaoSIGOR> {
    const v = await requisitar<EstadoConexaoSIGOR>("/mtr/sigor/conexao/", { headers: headers(token), signal });
    if (!v || v.ambiente !== "HOMOLOGACAO" || v.autoriza_emissao !== false || typeof v.disponivel !== "boolean" || !Array.isArray(v.conexoes))
      throw new Error("Estado da conexão indisponível. Tente consultar novamente.");
    v.conexoes.forEach(lerVinculo);
    return v;
  },
  async conectar(cpf: string, senha: string, unidade: number, token: string) {
    return lerVinculo(await requisitar<unknown>("/mtr/sigor/conexao/", {
      method: "POST", headers: headers(token), body: JSON.stringify({ cpf, senha, unidade }),
    }));
  },
  async revogar(id: string, token: string) {
    return lerVinculo(await requisitar<unknown>(`/mtr/sigor/conexao/${encodeURIComponent(id)}/revogar/`, {
      method: "POST", headers: headers(token), body: "{}",
    }));
  },
};
