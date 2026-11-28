import type { ContratoId, ComandoMktId } from "../catalogo";
import type { ContextoProjecao } from "../projecoes";

export const ids = {
  oportunidade: "11111111-1111-4111-8111-111111111111", outro: "22222222-2222-4222-8222-222222222222",
  frete: "33333333-3333-4333-8333-333333333333", acordo: "44444444-4444-4444-8444-444444444444",
  proposta: "55555555-5555-4555-8555-555555555555", versao: "66666666-6666-4666-8666-666666666666",
  selecao: "77777777-7777-4777-8777-777777777777", pedido: "88888888-8888-4888-8888-888888888888",
};
export const meta = { contrato: "r3.1-marketplace.v1", hora_servidor: "2026-11-14T12:00:00Z" };
export const hashCatalogo = "a".repeat(64);
export const municipio = { codigo_ibge: "3550308", nome: "São Paulo", uf: "SP", versao_catalogo: hashCatalogo };
export const rota = { origem: municipio, destino: municipio, versao_catalogo: hashCatalogo };
export const carga = { material: "Material fictício", quantidade: "10.000", unidade: "t", peso_toneladas: "10.000", cubagem_m3: null, quantidade_volumes: null };
export const logistica = { janela_coleta: "Manhã", tipo_veiculo: "A informar", observacoes: "Dados fictícios" };
export const partes = { vendedora: { id: 1, razao_social: "Vendedora fictícia" }, compradora: { id: 2, razao_social: "Compradora fictícia" } };
export const ratificacao = { id: ids.acordo, versao_acordo_id: ids.versao, ratificada_em: meta.hora_servidor, regra_satisfeita: "bilateral" };
export const vinculo = { id: ids.acordo, numero: 1, ratificacao, vinculado_em: meta.hora_servidor, origem: "heranca_pedido" };
export const versaoAcordo = { id: ids.versao, numero: 1, papel_responsavel: "vendedora", empresa_responsavel: partes.vendedora, proposta_por: partes.vendedora, proposta_em: meta.hora_servidor, manifestacoes: [], ratificacao: null, situacao: "candidata", acoes: {} };
export const acordo = { id: ids.acordo, contexto: { tipo: "pedido", id: ids.pedido }, partes, versao_candidata: versaoAcordo, ratificacao_vigente: ratificacao, acoes: {} };
export const versao = { id: ids.versao, proposta_id: ids.proposta, numero: 1, valor: "1200.00", prazo_dias: 2, observacao: "Fictícia", criada_em: meta.hora_servidor, vigente: true, elegivel_para_selecao: true, acoes: {} };
export const selecao = { id: ids.selecao, versao_proposta: versao, situacao: "pendente", selecionada_em: meta.hora_servidor, limite_confirmacao_em: "2026-11-15T12:00:00Z", finalizada_em: null, disponibilidade: null, acoes: {}, meta };
export const disponibilidade = { id: ids.outro, selecao_recusada_id: ids.selecao, versao_proposta_id: ids.versao, empresa_autora_id: 17, manifestada_em: meta.hora_servidor, efeito: "disponibilidade_reafirmada" };
export const oportunidadeParte = { id: ids.oportunidade, frete_id: ids.frete, situacao: "rascunho", alcance: "aberta", carga, rota, logistica, responsabilidade: vinculo, demanda_origem_id: null, publicada_em: null, selecao_atual: null, acoes: {}, meta, projecao: "oportunidade_partes" };
export const oportunidadePublica = { id: ids.oportunidade, situacao: "aberta", carga, rota, logistica, acesso: "aberta", publicada_em: meta.hora_servidor, minha_proposta_id: null, acoes: {}, meta, projecao: "oportunidade_publica" };
export const convite = { id: ids.outro, transportadora: { id: 17, razao_social: "Transportadora fictícia" }, convidada_em: meta.hora_servidor, revogado_em: null, acoes: {} };
export const proposta = { id: ids.proposta, oportunidade: { id: ids.oportunidade, carga, rota }, transportadora: convite.transportadora, situacao: "ativa", versao_vigente: versao, selecao_da_familia: null, acoes: {}, meta, projecao: "proposta_autorizada" };
export const historica = {
  id: ids.proposta, oportunidade_id: ids.oportunidade, situacao: "retirada", versao_vigente: { ...versao, elegivel_para_selecao: false },
  links_historico: { versoes: `/api/fretes/marketplace/propostas/${ids.proposta}/versoes/`, eventos: [], tentativas: [] }, acoes: {}, meta, projecao: "historico_proprio_restrito",
};
export const evento = { id: ids.outro, tipo: "proposta_enviada", ocorrido_em: meta.hora_servidor, registrado_em: meta.hora_servidor, autoria: "sistema", referencias: [], mensagem: "Evento fictício" };
export const operacaoTransporte = { oportunidade_id: ids.oportunidade, frete_id: ids.frete, origem_operacional: { local: "Endereço fictício A", empresa: partes.vendedora }, destino_operacional: { local: "Endereço fictício B", empresa: partes.compradora }, carga, logistica, contratacao: { selecao_id: ids.selecao, versao_proposta_id: ids.versao, prazo_dias: 2, observacao: "Fictícia" }, acoes: {}, meta, projecao: "operacao_transporte" };
export const pagina = (item: unknown) => ({ resultados: [item], paginacao: { pagina: 1, tamanho_pagina: 10, total: 1, total_paginas: 1 }, meta });
export const contextoParte: ContextoProjecao = { audiencia: "parte", empresaId: "1", oportunidadeId: ids.oportunidade, freteId: ids.frete };
export const contextoCarrier: ContextoProjecao = { audiencia: "transportadora", empresaId: "17", oportunidadeId: ids.oportunidade, propostaId: ids.proposta, selecaoId: ids.selecao, versaoPropostaId: ids.versao };
export const entradaControle = { precondicao: "pc1.teste.valor-opaco" };
export const entradaProposta = { ...entradaControle, valor: "1200", prazo_dias: 2 };
export const preparar = { ...entradaControle, alcance: "aberta" as const, janela_coleta: "Manhã", tipo_veiculo: "A informar" };
export const recibo = (acao: ComandoMktId, resumo = "b".repeat(64)) => ({ id: ids.outro, acao: `mkt.${acao}.v1`, confirmada_em: meta.hora_servidor, repetida: false, recursos_criados: [], alvo: { tipo: acao.startsWith("A") ? "acordo" : "oportunidade", id: acao.startsWith("A") ? ids.acordo : ids.oportunidade }, resumo_requisicao: resumo });
export const recursos: Record<ComandoMktId, unknown> = {
  A02: acordo, A04: acordo, A08: versaoAcordo, O03: oportunidadeParte, O04: oportunidadeParte, O05: { ...oportunidadeParte, situacao: "aberta" }, O06: oportunidadeParte, O07: oportunidadeParte,
  I02: { resultados: [convite], quantidade: 1 }, I03: convite, P03: proposta, P07: proposta, P08: proposta, P09: proposta, S01: selecao, S04: selecao, S05: selecao, S06: disponibilidade,
};
export const respostas: Partial<Record<ContratoId, unknown>> = {
  A01: { contexto: { tipo: "pedido", id: ids.pedido }, partes, acordo, pode_criar_frete_marketplace: true, acoes: {}, meta },
  A03: { contexto: { tipo: "frete", id: ids.frete }, partes, acordo, pode_criar_frete_marketplace: false, vinculo_atual: vinculo, heranca_criacao: vinculo, fluxo_cotacao: "marketplace", acoes: {}, meta },
  A05: acordo, A06: pagina(versaoAcordo), A07: versaoAcordo, A09: pagina(evento), A10: pagina(vinculo),
  O01: pagina(oportunidadeParte), O02: oportunidadeParte, O08: pagina(evento), I01: pagina(convite),
  P01: pagina(proposta), P02: pagina(proposta), P04: proposta, P05: pagina(versao), P06: versao,
  S02: selecao, S03: pagina(selecao), S07: disponibilidade, M01: pagina(municipio), R01: operacaoTransporte,
};

export function locksFicticios(): LockManager {
  const ativos = new Set<string>();
  const filas = new Map<string, Promise<unknown>>();
  return {
    request: async (nome: string, opcoes: LockOptions, callback: LockGrantedCallback<unknown>) => {
      if (opcoes.ifAvailable && ativos.has(nome)) return callback(null);
      const anterior = filas.get(nome) ?? Promise.resolve();
      let liberar: () => void;
      const proxima = new Promise<void>(r => { liberar = r; });
      filas.set(nome, anterior.then(() => proxima));
      ativos.add(nome);
      await anterior;
      try { return await callback({ name: nome, mode: "exclusive" }); }
      finally { ativos.delete(nome); liberar!(); }
    },
    query: async () => ({ held: [], pending: [] }),
  } as LockManager;
}
export function storageFicticio(): Storage {
  const itens = new Map<string, string>();
  return {
    get length() { return itens.size; }, clear: () => itens.clear(), key: i => [...itens.keys()][i] ?? null,
    getItem: k => itens.get(k) ?? null, setItem: (k, v) => { itens.set(k, v); }, removeItem: k => { itens.delete(k); },
  };
}
