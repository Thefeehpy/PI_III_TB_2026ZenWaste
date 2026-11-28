import { errosMarketplace, type CodigoErro } from "./catalogo";
import { registro, possui } from "./validacao";

/** Tipagem da superfície Erro B2/B3. Referências/efeitos só têm utilidade após homologação IM01. */
export interface ContextoErroMarketplace {
  oportunidade_id?: string; proposta_id?: string; versao_proposta_id?: string; selecao_id?: string;
  situacao?: string;
}
export interface EfeitoSistemaMarketplace {
  tipo: "selecao_expirada";
  persistida: true;
  selecao_id: string;
}
export interface ErroMarketplaceDTO {
  message: string;
  code: CodigoErro;
  errors: Partial<Record<"precondicao" | "papel_responsavel" | "aceite_da_propria_empresa" | "decisao" |
    "alcance" | "janela_coleta" | "tipo_veiculo" | "observacoes" | "demanda_origem_id" |
    "transportadoras_convidadas" | "municipio_origem_codigo" | "municipio_destino_codigo" |
    "transportadoras" | "valor" | "prazo_dias" | "observacao" | "versao_proposta_id", string[]>>;
  contexto: ContextoErroMarketplace;
  efeitos_sistema: EfeitoSistemaMarketplace[];
}
/** Somente código/status/mensagem curada atravessam a fronteira neste bloco.
 * Contexto/efeitos não são usados como comprovante nem retransmitidos sem correlação autorizada.
 */
export function codigoErroSeguro(dados: unknown, status: number): CodigoErro | "RESPOSTA_INCOMPATIVEL" {
  try {
    const obj = registro(dados);
    if (typeof obj.code === "string" && possui(errosMarketplace, obj.code) && errosMarketplace[obj.code as CodigoErro].http === status)
      return obj.code as CodigoErro;
  } catch { /* Não incluir dados do erro na exceção local. */ }
  return "RESPOSTA_INCOMPATIVEL";
}
