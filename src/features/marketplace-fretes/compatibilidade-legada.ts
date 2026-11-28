import type { CriarFreteCompat } from "./contratos";
import type { FreteDetalheDTO } from "@/features/auditoria-fretes/tipos-api";
import type { OportunidadeParte } from "./dtos";

/** L01 reutiliza o executor legado e seu próprio digest; nunca faz retry em outro contrato. */
export function criarAdaptadorL01(executarLegado: (entrada: CriarFreteCompat) => Promise<FreteDetalheDTO>,
  opcoes: { compatibilidadeMarketplaceHomologada?: boolean } = {}) {
  return async (entrada: CriarFreteCompat): Promise<FreteDetalheDTO> => {
    if (entrada.fluxo_cotacao === "marketplace" && opcoes.compatibilidadeMarketplaceHomologada !== true)
      throw new Error("A criação de fretes marketplace depende da homologação do contrato L01 no backend.");
    return executarLegado(entrada);
  };
}
/** Modelo de edição DERIVADO. Não duplica códigos na resposta HTTP nem transforma null em comando. */
export function municipiosDoRascunho(o: OportunidadeParte) {
  return {
    municipio_origem_codigo: o.rota.origem?.codigo_ibge ?? null,
    municipio_destino_codigo: o.rota.destino?.codigo_ibge ?? null,
    versao_catalogo: o.rota.versao_catalogo,
  };
}
