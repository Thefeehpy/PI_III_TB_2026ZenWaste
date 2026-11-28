import {
  Tipo, Regra, objeto, texto, literal, booleano, inteiro, idEmpresa, uuid, hash,
  instante, nulo, opcional, lista, mapa, uniao, padrao, decimalResposta,
} from "./validacao";
import { comandosMkt } from "./catalogo";

export const ufs = ["AC", "AL", "AP", "AM", "BA", "CE", "DF", "ES", "GO", "MA", "MT", "MS", "MG", "PA", "PB", "PR", "PE", "PI", "RJ", "RN", "RS", "RO", "RR", "SC", "SP", "SE", "TO"] as const;
export const estadosOportunidade = ["rascunho", "aberta", "aguardando_confirmacao", "aguardando_decisao", "contratada", "encerrada", "cancelada"] as const;
export const acao = objeto({
  permitida: booleano, codigo_bloqueio: nulo(texto(100)), mensagem: nulo(texto()), precondicao: nulo(texto(256, 1)),
}, a => a.permitida ? a.precondicao !== null : a.precondicao === null);
export const acoes = mapa(acao, comandosMkt);
export const meta = objeto({ hora_servidor: instante, contrato: literal("r3.1-marketplace.v1") });
export const paginacao = objeto({ pagina: inteiro(1), tamanho_pagina: inteiro(1, 100), total: inteiro(), total_paginas: inteiro(1) },
  p => p.total_paginas === Math.max(1, Math.ceil(p.total / p.tamanho_pagina)) && p.pagina <= p.total_paginas);
export const empresa = objeto({ id: idEmpresa, razao_social: texto(256, 1) });
export const partes = objeto({ vendedora: empresa, compradora: empresa }, p => p.vendedora.id !== p.compradora.id);
export const contexto = objeto({ tipo: literal("pedido", "frete"), id: uuid });
export const ratificacao = objeto({ id: uuid, versao_acordo_id: uuid, ratificada_em: instante, regra_satisfeita: literal("bilateral", "designacao_inicial_vendedora") });
export const versaoAcordo = objeto({
  id: uuid, numero: inteiro(1), papel_responsavel: literal("vendedora", "compradora"), empresa_responsavel: empresa,
  proposta_por: empresa, proposta_em: instante,
  manifestacoes: lista(objeto({ empresa_id: idEmpresa, decisao: literal("aceite", "recusa"), registrada_em: instante }), 0, 2),
  ratificacao: nulo(ratificacao), situacao: literal("candidata", "recusada", "ratificada", "superada"), acoes,
}, v => new Set(v.manifestacoes.map(m => m.empresa_id)).size === v.manifestacoes.length &&
  (!v.ratificacao || v.ratificacao.versao_acordo_id === v.id));
export const acordo = objeto({ id: uuid, contexto, partes, versao_candidata: nulo(versaoAcordo), ratificacao_vigente: nulo(ratificacao), acoes });
export const vinculoResponsabilidade = objeto({ id: uuid, numero: inteiro(1), ratificacao, vinculado_em: instante, origem: literal("heranca_pedido", "designacao_avulsa", "revisao_explicita") });
const responsabilidadeBase = { contexto, partes, acordo: nulo(acordo), pode_criar_frete_marketplace: booleano, acoes, meta };
export const responsabilidadePedido = objeto(responsabilidadeBase, r => r.contexto.tipo === "pedido");
export const responsabilidadeFrete = objeto({ ...responsabilidadeBase, vinculo_atual: nulo(vinculoResponsabilidade), heranca_criacao: nulo(vinculoResponsabilidade), fluxo_cotacao: literal("interno", "marketplace") }, r => r.contexto.tipo === "frete");
export const carga = objeto({ material: texto(256, 1), quantidade: decimalResposta(3), unidade: texto(12, 1), peso_toneladas: nulo(decimalResposta(3)), cubagem_m3: nulo(decimalResposta(3)), quantidade_volumes: nulo(inteiro()) });
export const municipio = objeto({ codigo_ibge: padrao(/^[0-9]{7}$/), nome: texto(160, 1), uf: literal(...ufs), versao_catalogo: hash });
export const rotaPublica = objeto({ origem: municipio, destino: municipio, versao_catalogo: hash }, r =>
  r.origem.versao_catalogo === r.versao_catalogo && r.destino.versao_catalogo === r.versao_catalogo);
/** Complemento FR02 aprovado: null de resposta não é comando para apagar município. */
export const rotaRascunho = objeto({ origem: nulo(municipio), destino: nulo(municipio), versao_catalogo: nulo(hash) }, r =>
  r.origem === null && r.destino === null ? r.versao_catalogo === null :
    r.versao_catalogo !== null && [r.origem, r.destino].every(m => m === null || m.versao_catalogo === r.versao_catalogo));
export const logistica = objeto({ janela_coleta: texto(120, 1), tipo_veiculo: texto(120, 1), observacoes: texto(1000) });
export const versaoProposta = objeto({
  id: uuid, proposta_id: uuid, numero: inteiro(1), valor: decimalResposta(2), prazo_dias: inteiro(1), observacao: texto(1000),
  criada_em: instante, vigente: booleano, elegivel_para_selecao: booleano, acoes,
}, v => v.vigente || !v.elegivel_para_selecao);
export const disponibilidade = objeto({ id: uuid, selecao_recusada_id: uuid, versao_proposta_id: uuid, empresa_autora_id: idEmpresa, manifestada_em: instante, efeito: literal("disponibilidade_reafirmada") });
export const selecao = objeto({
  id: uuid, versao_proposta: versaoProposta, situacao: literal("pendente", "confirmada", "recusada", "expirada", "cancelada_frete"),
  selecionada_em: instante, limite_confirmacao_em: instante, finalizada_em: nulo(instante), disponibilidade: nulo(disponibilidade), acoes, meta,
  operacao_transporte_url: opcional(padrao(/^\/api\/fretes\/marketplace\/oportunidades\/[a-f0-9-]{36}\/operacao-transporte\/$/)),
}, s => Date.parse(s.limite_confirmacao_em) - Date.parse(s.selecionada_em) === 86400000 &&
  (s.operacao_transporte_url === undefined || s.situacao === "confirmada") &&
  (!s.disponibilidade || s.disponibilidade.versao_proposta_id === s.versao_proposta.id));
const oportunidadeBase = { id: uuid, alcance: literal("aberta", "convite"), carga, logistica, responsabilidade: vinculoResponsabilidade, demanda_origem_id: nulo(uuid), publicada_em: nulo(instante), selecao_atual: nulo(selecao), acoes, meta, frete_id: uuid, projecao: literal("oportunidade_partes") };
export const oportunidadeParte = objeto({ ...oportunidadeBase, situacao: literal(...estadosOportunidade), rota: rotaRascunho }, o =>
  o.situacao === "rascunho" || (o.rota.origem !== null && o.rota.destino !== null && o.rota.versao_catalogo !== null));
export const oportunidadeTransportadora = objeto({
  id: uuid, situacao: literal("aberta", "fechada", "encerrada", "cancelada"), carga, rota: rotaPublica, logistica,
  acesso: literal("aberta", "convite", "historico_proprio"), publicada_em: instante, minha_proposta_id: nulo(uuid), acoes, meta,
  projecao: literal("oportunidade_publica"),
});
export const convite = objeto({ id: uuid, transportadora: empresa, convidada_em: instante, revogado_em: nulo(instante), acoes });
export const convitesCriados = objeto({ resultados: lista(convite, 1, 100), quantidade: inteiro(1, 100) }, c => c.quantidade === c.resultados.length);
export const proposta = objeto({
  id: uuid, oportunidade: objeto({ id: uuid, carga, rota: rotaPublica }), transportadora: empresa,
  situacao: literal("ativa", "retirada"), versao_vigente: versaoProposta, selecao_da_familia: nulo(selecao), acoes, meta, projecao: literal("proposta_autorizada"),
}, p => p.versao_vigente.proposta_id === p.id && p.versao_vigente.vigente &&
  (p.situacao !== "retirada" || !p.versao_vigente.elegivel_para_selecao) &&
  (!p.selecao_da_familia || p.selecao_da_familia.versao_proposta.proposta_id === p.id));
// Estas estruturas abertas na prosa B2 têm concretização frontend estrita, a homologar com IM01.
const referencia = objeto({ tipo: literal("acordo", "versao_acordo", "ratificacao", "vinculo_responsabilidade", "oportunidade", "convite", "proposta", "versao_proposta", "selecao", "disponibilidade", "evento"), id: uuid });
export const evento = objeto({
  id: uuid, tipo: padrao(/^[a-zA-Z0-9_.-]{1,100}$/), ocorrido_em: instante, registrado_em: instante,
  autoria: uniao(objeto({ id: idEmpresa, nome: texto(256, 1) }), literal("sistema")), referencias: lista(referencia), mensagem: texto(), sequencia: opcional(inteiro(1)),
});
export const propostaHistoricaRestrita = objeto({
  id: uuid, oportunidade_id: uuid, situacao: literal("ativa", "retirada"), versao_vigente: versaoProposta,
  links_historico: objeto({ versoes: texto(256, 1), eventos: lista(texto(256, 1)), tentativas: lista(texto(256, 1)) }),
  acoes, meta, projecao: literal("historico_proprio_restrito"),
}, p => p.versao_vigente.proposta_id === p.id && !p.versao_vigente.elegivel_para_selecao &&
  Object.values(p.acoes).every(a => !a.permitida) && Object.values(p.versao_vigente.acoes).every(a => !a.permitida));
export const uniaoProposta = uniao(proposta, propostaHistoricaRestrita);
const localOperacional = objeto({ local: texto(255, 1), empresa });
export const operacaoTransporte = objeto({
  oportunidade_id: uuid, frete_id: uuid, origem_operacional: localOperacional, destino_operacional: localOperacional,
  carga, logistica, contratacao: objeto({ selecao_id: uuid, versao_proposta_id: uuid, prazo_dias: inteiro(1), observacao: texto(1000) }),
  acoes: mapa(acao, []), meta, projecao: literal("operacao_transporte"),
});
export const reciboBase = {
  id: uuid, acao: literal(...comandosMkt.map(id => `mkt.${id}.v1` as const)), confirmada_em: instante,
  recursos_criados: lista(referencia, 0, 1000), alvo: objeto({ tipo: literal("acordo", "oportunidade"), id: uuid }), resumo_requisicao: hash,
};
export const operacaoConfirmada = objeto(reciboBase);
export const reciboPost = objeto({ ...reciboBase, repetida: booleano });
export const comando = <T>(r: Regra<T>) => objeto({ operacao: reciboPost, recurso: nulo(r), meta }, c => c.recurso !== null || c.operacao.repetida);
export const pagina = <T>(r: Regra<T>) => objeto({ resultados: lista(r), paginacao, meta }, p =>
  p.resultados.length <= p.paginacao.tamanho_pagina && p.resultados.length <= p.paginacao.total);

export type AcaoMarketplace = Tipo<typeof acao>;
export type MetaMarketplace = Tipo<typeof meta>;
export type EmpresaMarketplace = Tipo<typeof empresa>;
export type Acordo = Tipo<typeof acordo>;
export type VersaoAcordo = Tipo<typeof versaoAcordo>;
export type VinculoResponsabilidade = Tipo<typeof vinculoResponsabilidade>;
export type ResponsabilidadePedido = Tipo<typeof responsabilidadePedido>;
export type ResponsabilidadeFrete = Tipo<typeof responsabilidadeFrete>;
export type OportunidadeParte = Tipo<typeof oportunidadeParte>;
export type OportunidadeTransportadora = Tipo<typeof oportunidadeTransportadora>;
export type Proposta = Tipo<typeof proposta>;
export type VersaoProposta = Tipo<typeof versaoProposta>;
export type PropostaHistoricaRestrita = Tipo<typeof propostaHistoricaRestrita>;
export type Selecao = Tipo<typeof selecao>;
export type Disponibilidade = Tipo<typeof disponibilidade>;
export type OperacaoTransporte = Tipo<typeof operacaoTransporte>;
export type OperacaoConfirmada = Tipo<typeof operacaoConfirmada>;
export type ReciboPost = Tipo<typeof reciboPost>;
export type Convite = Tipo<typeof convite>;
export type Municipio = Tipo<typeof municipio>;
export type EventoMarketplace = Tipo<typeof evento>;
export type Comando<T> = { operacao: ReciboPost; recurso: T | null; meta: MetaMarketplace };
export type Pagina<T> = { resultados: T[]; paginacao: Tipo<typeof paginacao>; meta: MetaMarketplace };
