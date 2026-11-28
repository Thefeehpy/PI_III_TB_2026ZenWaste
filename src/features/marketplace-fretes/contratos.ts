import type { CadastroFreteDTO, FreteDetalheDTO } from "@/features/auditoria-fretes/tipos-api";
import type {
  Acordo, VersaoAcordo, ResponsabilidadePedido, ResponsabilidadeFrete, VinculoResponsabilidade,
  OportunidadeParte, OportunidadeTransportadora, Convite, Proposta, PropostaHistoricaRestrita,
  VersaoProposta, Selecao, Disponibilidade, OperacaoConfirmada, Municipio, OperacaoTransporte,
  EventoMarketplace, Comando, Pagina,
} from "./dtos";
import type { Tipo, Regra } from "./validacao";
import { objeto, texto, literal, inteiro, idEmpresa, opcional, nulo, lista, padrao, regra, unicode } from "./validacao";
import type { ComandoMktId, ContratoId, ConsultaId } from "./catalogo";
import { ufs, estadosOportunidade } from "./dtos";

export interface Controle { precondicao: string }
export interface ProporAcordo extends Controle { papel_responsavel: "vendedora" | "compradora"; aceite_da_propria_empresa: true }
export interface ManifestarAcordo extends Controle { decisao: "aceite" | "recusa" }
export interface PrepararOportunidade extends Controle {
  alcance: "aberta" | "convite"; janela_coleta: string; tipo_veiculo: string; observacoes?: string;
  demanda_origem_id?: string | null; transportadoras_convidadas?: number[];
  municipio_origem_codigo?: string; municipio_destino_codigo?: string;
}
export interface Convidar extends Controle { transportadoras: number[] }
export interface CondicoesProposta extends Controle { valor: string; prazo_dias: number; observacao?: string }
export interface Selecionar extends Controle { versao_proposta_id: string }
/** L01 continua no protocolo legado; não recebe mkt-c1 nem envelope Comando. */
export type CriarFreteCompat = Omit<CadastroFreteDTO, "previsao_entrega"> & { fluxo_cotacao?: "interno" | "marketplace"; previsao_entrega?: string | null };
export interface Entradas {
  A02: ProporAcordo; A04: ProporAcordo; A08: ManifestarAcordo;
  O03: PrepararOportunidade; O04: PrepararOportunidade; O05: Controle; O06: Controle; O07: Controle;
  I02: Convidar; I03: Controle; P03: CondicoesProposta; P07: CondicoesProposta; P08: Controle; P09: CondicoesProposta;
  S01: Selecionar; S04: Controle; S05: Controle; S06: Controle; L01: CriarFreteCompat;
}
export interface RecursosComando {
  A02: Acordo; A04: Acordo; A08: VersaoAcordo;
  O03: OportunidadeParte; O04: OportunidadeParte; O05: OportunidadeParte; O06: OportunidadeParte; O07: OportunidadeParte;
  I02: { resultados: Convite[]; quantidade: number }; I03: Convite;
  P03: Proposta; P07: Proposta; P08: Proposta; P09: Proposta;
  S01: Selecao; S04: Selecao; S05: Selecao; S06: Disponibilidade;
}
export interface RespostasConsulta {
  A01: ResponsabilidadePedido; A03: ResponsabilidadeFrete; A05: Acordo; A06: Pagina<VersaoAcordo>; A07: VersaoAcordo;
  A09: Pagina<EventoMarketplace>; A10: Pagina<VinculoResponsabilidade>;
  O01: Pagina<OportunidadeParte | OportunidadeTransportadora>; O02: OportunidadeParte | OportunidadeTransportadora;
  O08: Pagina<EventoMarketplace>; I01: Pagina<Convite>;
  P01: Pagina<Proposta | PropostaHistoricaRestrita>; P02: Pagina<Proposta>; P04: Proposta | PropostaHistoricaRestrita;
  P05: Pagina<VersaoProposta>; P06: VersaoProposta; S02: Selecao; S03: Pagina<Selecao>; S07: Disponibilidade;
  X01: OperacaoConfirmada; M01: Pagina<Municipio>; R01: OperacaoTransporte;
}
export type Resposta<K extends ContratoId> = K extends ConsultaId ? RespostasConsulta[K] :
  K extends ComandoMktId ? Comando<RecursosComando[K]> : K extends "L01" ? FreteDetalheDTO : never;
export interface Parametros {
  A01: { pedido_id: string }; A02: { pedido_id: string }; A03: { frete_id: string }; A04: { frete_id: string };
  A05: { acordo_id: string }; A06: { acordo_id: string }; A07: { versao_acordo_id: string }; A08: { versao_acordo_id: string }; A09: { acordo_id: string }; A10: { frete_id: string };
  O01: Record<string, never>; O02: { oportunidade_id: string }; O03: { frete_id: string }; O04: { oportunidade_id: string }; O05: { oportunidade_id: string }; O06: { oportunidade_id: string }; O07: { oportunidade_id: string }; O08: { oportunidade_id: string };
  I01: { oportunidade_id: string }; I02: { oportunidade_id: string }; I03: { convite_id: string };
  P01: Record<string, never>; P02: { oportunidade_id: string }; P03: { oportunidade_id: string }; P04: { proposta_id: string }; P05: { proposta_id: string }; P06: { versao_proposta_id: string }; P07: { proposta_id: string }; P08: { proposta_id: string }; P09: { proposta_id: string };
  S01: { oportunidade_id: string }; S02: { selecao_id: string }; S03: { oportunidade_id: string }; S04: { selecao_id: string }; S05: { selecao_id: string }; S06: { selecao_id: string }; S07: { disponibilidade_id: string };
  X01: Record<string, never>; L01: Record<string, never>; M01: Record<string, never>; R01: { oportunidade_id: string };
}
const paginar = { pagina: opcional(inteiro(1)), tamanho_pagina: opcional(inteiro(1, 100)) };
const semQuery = objeto({});
const paginaQuery = objeto(paginar);
const propostasQuery = objeto({ ...paginar, situacao: opcional(literal("ativa", "retirada")) });
export const queries = {
  A01: semQuery, A03: semQuery, A05: semQuery, A06: paginaQuery, A07: semQuery, A09: paginaQuery, A10: paginaQuery,
  O01: objeto({ ...paginar, escopo: literal("disponiveis", "da_empresa"), busca: opcional(texto(160)), situacao: opcional(literal(...estadosOportunidade)), uf_origem: opcional(literal(...ufs)), uf_destino: opcional(literal(...ufs)), municipio_origem_codigo: opcional(padrao(/^[0-9]{7}$/)), municipio_destino_codigo: opcional(padrao(/^[0-9]{7}$/)) }, q => q.escopo !== "disponiveis" || q.situacao === undefined || q.situacao === "aberta"),
  O02: semQuery, O08: paginaQuery, I01: paginaQuery,
  P01: objeto({ ...paginar, situacao: opcional(literal("ativa", "retirada")), busca: opcional(texto(160)) }),
  P02: propostasQuery, P04: semQuery, P05: paginaQuery, P06: semQuery, S02: semQuery, S03: paginaQuery, S07: semQuery,
  X01: objeto({ acao: texto(3, 3) }),
  M01: objeto({ ...paginar, busca: opcional(texto(160)), uf: opcional(literal(...ufs)), codigo: opcional(padrao(/^[0-9]{7}$/)) }),
  R01: semQuery,
} satisfies Record<ConsultaId, Regra<unknown>>;
export type Queries = { [K in ConsultaId]: keyof Tipo<typeof queries[K]> extends never ? Record<string, never> : Tipo<typeof queries[K]> };

// Schemas de entrada bruta: os normalizadores aplicam NFC, escala e defaults depois.
const controle = { precondicao: texto(256, 1) };
const preparar = objeto({ ...controle, alcance: literal("aberta", "convite"), janela_coleta: regra(unicode), tipo_veiculo: regra(unicode), observacoes: opcional(regra(unicode)), demanda_origem_id: opcional(nulo(texto(36, 36))), transportadoras_convidadas: opcional(lista(idEmpresa)), municipio_origem_codigo: opcional(padrao(/^[0-9]{7}$/)), municipio_destino_codigo: opcional(padrao(/^[0-9]{7}$/)) });
const propor = objeto({ ...controle, papel_responsavel: literal("vendedora", "compradora"), aceite_da_propria_empresa: literal(true) });
const condicoes = objeto({ ...controle, valor: regra(unicode), prazo_dias: inteiro(1), observacao: opcional(regra(unicode)) });
const simples = objeto(controle);
export const entradas = {
  A02: propor, A04: propor, A08: objeto({ ...controle, decisao: literal("aceite", "recusa") }),
  O03: preparar, O04: preparar, O05: simples, O06: simples, O07: simples,
  I02: objeto({ ...controle, transportadoras: lista(idEmpresa, 1, 100) }), I03: simples,
  P03: condicoes, P07: condicoes, P08: simples, P09: condicoes,
  S01: objeto({ ...controle, versao_proposta_id: texto(36, 36) }), S04: simples, S05: simples, S06: simples,
} satisfies Record<ComandoMktId, Regra<unknown>>;
