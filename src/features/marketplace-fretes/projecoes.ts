import * as d from "./dtos";
import { contratosMarketplace, type ContratoId, type ComandoMktId, comandosMkt } from "./catalogo";
import type { Resposta } from "./contratos";
import { falhar, registro, type Regra } from "./validacao";

/** Política local reduz exposição acidental. A autorização real pertence ao backend. */
export interface ContextoProjecao {
  audiencia: "parte" | "transportadora";
  empresaId: string;
  freteId?: string;
  pedidoId?: string;
  oportunidadeId?: string;
  propostaId?: string;
  versaoPropostaId?: string;
  selecaoId?: string;
  disponibilidadeId?: string;
  transporteConfirmado?: boolean;
}
const recursos = {
  A02: d.acordo, A04: d.acordo, A08: d.versaoAcordo,
  O03: d.oportunidadeParte, O04: d.oportunidadeParte, O05: d.oportunidadeParte, O06: d.oportunidadeParte, O07: d.oportunidadeParte,
  I02: d.convitesCriados, I03: d.convite, P03: d.proposta, P07: d.proposta, P08: d.proposta, P09: d.proposta,
  S01: d.selecao, S04: d.selecao, S05: d.selecao, S06: d.disponibilidade,
} satisfies Record<ComandoMktId, Regra<unknown>>;
const apenasPartes: ContratoId[] = ["A01", "A02", "A03", "A04", "A05", "A06", "A07", "A08", "A09", "A10", "O03", "O04", "O05", "O06", "O07", "I01", "I02", "I03", "P02", "S01", "L01"];
const carrierCommands: ComandoMktId[] = ["P03", "P07", "P08", "P09", "S04", "S05", "S06"];
export function exigirAudiencia(id: ContratoId, c: ContextoProjecao) {
  if (c.audiencia === "transportadora" && apenasPartes.includes(id)) return falhar();
  if (c.audiencia === "parte" && carrierCommands.includes(id as ComandoMktId)) return falhar();
  if (id === "P01" && c.audiencia !== "transportadora") return falhar();
  if (id === "R01" && !c.transporteConfirmado) return falhar();
}
function revisarAcoes(v: unknown, c: ContextoProjecao): void {
  if (!v || typeof v !== "object") return;
  if (Array.isArray(v)) { v.forEach(i => revisarAcoes(i, c)); return; }
  const obj = registro(v);
  if ("partes" in obj) {
    const p = d.partes.ler(obj.partes);
    if (![p.vendedora.id, p.compradora.id].includes(Number(c.empresaId))) return falhar();
  }
  for (const [k, valor] of Object.entries(obj)) {
    if (k === "acoes") {
      for (const [id, dado] of Object.entries(registro(valor))) {
        const a = d.acao.ler(dado);
        const permitidos = c.audiencia === "transportadora" ? carrierCommands : comandosMkt.filter(i => !carrierCommands.includes(i));
        if (a.permitida && !permitidos.includes(id as ComandoMktId)) return falhar();
      }
    } else revisarAcoes(valor, c);
  }
}
function revisarPropriedade(v: unknown, c: ContextoProjecao): void {
  if (!v || typeof v !== "object") return;
  if (Array.isArray(v)) { v.forEach(i => revisarPropriedade(i, c)); return; }
  const obj = registro(v);
  if (c.audiencia === "transportadora") {
    if ("transportadora" in obj && d.empresa.ler(obj.transportadora).id !== Number(c.empresaId)) return falhar();
    if ("empresa_autora_id" in obj && obj.empresa_autora_id !== Number(c.empresaId)) return falhar();
    if ("sequencia" in obj) return falhar();
    if ("autoria" in obj && obj.autoria !== "sistema" && registro(obj.autoria).id !== Number(c.empresaId)) return falhar();
    if ("referencias" in obj) {
      const conhecidos = [c.oportunidadeId, c.propostaId, c.versaoPropostaId, c.selecaoId, c.disponibilidadeId].filter(Boolean);
      for (const ref of obj.referencias as { id: string }[]) if (!conhecidos.includes(ref.id)) return falhar();
    }
    if (obj.projecao === "historico_proprio_restrito") {
      const p = obj as d.PropostaHistoricaRestrita;
      if (c.propostaId && p.id !== c.propostaId) return falhar();
      const raiz = "/api/fretes/marketplace/";
      if (p.links_historico.versoes !== `${raiz}propostas/${p.id}/versoes/`) return falhar();
      if (p.links_historico.eventos.some(url => url !== `${raiz}oportunidades/${p.oportunidade_id}/historico/`)) return falhar();
      if (p.links_historico.tentativas.some(url => !c.selecaoId || url !== `${raiz}selecoes/${c.selecaoId}/`)) return falhar();
    }
  }
  for (const [k, valor] of Object.entries(obj)) if (k !== "acoes") revisarPropriedade(valor, c);
}
export function validarRecurso(id: ComandoMktId, valor: unknown, c: ContextoProjecao): unknown {
  const r = recursos[id].ler(valor);
  revisarAcoes(r, c); revisarPropriedade(r, c);
  const obj = registro(r);
  if (["O04", "O05", "O06", "O07"].includes(id) && c.oportunidadeId && obj.id !== c.oportunidadeId) return falhar();
  if (["P07", "P08", "P09"].includes(id) && c.propostaId && obj.id !== c.propostaId) return falhar();
  if (["S04", "S05"].includes(id) && c.selecaoId && obj.id !== c.selecaoId) return falhar();
  return r;
}
export function validarResposta<K extends ContratoId>(id: K, valor: unknown, c: ContextoProjecao): Resposta<K> {
  exigirAudiencia(id, c);
  if (id === "L01") return falhar(); // O adaptador legado já valida FreteDetalheDTO; nunca convertê-lo em DTO marketplace.
  const oportunidade = c.audiencia === "parte" ? d.oportunidadeParte : d.oportunidadeTransportadora;
  const prop = c.audiencia === "parte" ? d.proposta : d.uniaoProposta;
  const consultas: Partial<Record<ContratoId, Regra<unknown>>> = {
    A01: d.responsabilidadePedido, A03: d.responsabilidadeFrete, A05: d.acordo, A06: d.pagina(d.versaoAcordo), A07: d.versaoAcordo,
    A09: d.pagina(d.evento), A10: d.pagina(d.vinculoResponsabilidade), O01: d.pagina<unknown>(oportunidade), O02: oportunidade,
    O08: d.pagina(d.evento), I01: d.pagina(d.convite), P01: d.pagina(d.uniaoProposta), P02: d.pagina(d.proposta),
    P04: prop, P05: d.pagina(d.versaoProposta), P06: d.versaoProposta, S02: d.selecao, S03: d.pagina(d.selecao), S07: d.disponibilidade,
    X01: d.operacaoConfirmada, M01: d.pagina(d.municipio), R01: d.operacaoTransporte,
  };
  let resultado: unknown;
  if (contratosMarketplace[id].method === "POST") resultado = d.comando<unknown>(recursos[id as ComandoMktId]).ler(valor);
  else resultado = consultas[id]?.ler(valor) ?? falhar();
  revisarAcoes(resultado, c); revisarPropriedade(resultado, c);
  const raiz = registro(resultado);
  // DP02: histórico próprio não concede detalhes correntes da oportunidade.
  // O marcador documental não é autorização para converter P04 restrita em O02 público.
  if (c.audiencia === "transportadora" && ["O01", "O02"].includes(id)) {
    const oportunidades = id === "O01" ? raiz.resultados as unknown[] : [raiz];
    if (oportunidades.some(o => registro(o).acesso === "historico_proprio")) return falhar();
  }
  if (["O02", "O03", "O04", "O05", "O06", "O07"].includes(id)) {
    const o = contratosMarketplace[id].method === "POST" ? raiz.recurso : raiz;
    if (o && c.oportunidadeId && registro(o).id !== c.oportunidadeId) return falhar();
  }
  if (id === "P04" && c.propostaId && raiz.id !== c.propostaId) return falhar();
  if (id === "P06" && c.versaoPropostaId && raiz.id !== c.versaoPropostaId) return falhar();
  if (id === "S02" && c.selecaoId && raiz.id !== c.selecaoId) return falhar();
  if (id === "R01" && c.oportunidadeId && raiz.oportunidade_id !== c.oportunidadeId) return falhar();
  if (c.audiencia === "transportadora" && ["P05", "P06", "S02", "S03"].includes(id)) {
    if (!c.propostaId) return falhar();
    const verificar = (v: unknown) => {
      const obj = registro(v);
      const versao = "versao_proposta" in obj ? d.versaoProposta.ler(obj.versao_proposta) : d.versaoProposta.ler(obj);
      if (versao.proposta_id !== c.propostaId) return falhar();
    };
    if (["P05", "S03"].includes(id)) (registro(resultado).resultados as unknown[]).forEach(verificar);
    else verificar(resultado);
  }
  return resultado as Resposta<K>;
}

export interface ProvaEsperada {
  acao: ComandoMktId; resumo: string; alvo?: { tipo: "acordo" | "oportunidade"; id: string };
}
const tiposCriados: Record<ComandoMktId, readonly string[]> = {
  A02: ["acordo", "versao_acordo", "ratificacao", "evento"], A04: ["acordo", "versao_acordo", "ratificacao", "vinculo_responsabilidade", "evento"], A08: ["ratificacao", "vinculo_responsabilidade", "evento"],
  O03: ["oportunidade", "convite", "evento"], O04: ["convite", "evento"], O05: ["evento"], O06: ["evento"], O07: ["evento"], I02: ["convite", "evento"], I03: ["evento"],
  P03: ["proposta", "versao_proposta", "evento"], P07: ["versao_proposta", "evento"], P08: ["evento"], P09: ["versao_proposta", "evento"],
  S01: ["selecao", "evento"], S04: ["evento"], S05: ["evento"], S06: ["disponibilidade", "evento"],
};
export function conferirRecibo(v: unknown, esperado: ProvaEsperada, post: boolean): d.ReciboPost | d.OperacaoConfirmada {
  const r = post ? d.reciboPost.ler(v) : d.operacaoConfirmada.ler(v);
  if (r.acao !== `mkt.${esperado.acao}.v1` || r.resumo_requisicao !== esperado.resumo) return falhar();
  const tipo = esperado.acao.startsWith("A") ? "acordo" : "oportunidade";
  if (r.alvo.tipo !== tipo || (esperado.alvo && (r.alvo.tipo !== esperado.alvo.tipo || r.alvo.id !== esperado.alvo.id))) return falhar();
  if (r.recursos_criados.some(ref => !tiposCriados[esperado.acao].includes(ref.tipo)) ||
    new Set(r.recursos_criados.map(ref => `${ref.tipo}:${ref.id}`)).size !== r.recursos_criados.length) return falhar();
  return r;
}
