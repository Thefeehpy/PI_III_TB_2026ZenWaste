import { requisitar } from "@/services/cliente-http";
import { normalizarContextoMTR } from "./texto-contexto";
import { servicoMTR, type DadosAmbientais } from "./servico";
import { consultarPainelMTR, lerExclusaoMTR, type ItemPainelMTR } from "./painel-api";

export interface ContextoOperacional {
  dados_simulados: boolean; descricoes: Record<string, string>; fonte_catalogo: string;
  evidencia_participantes: string; evidencia_classificacao: string; licencas_ficticias_homologacao: boolean;
  vinculos_reutilizados?: Record<string,string>; capturas_catalogos?: Record<string,string>;
  justificativa_quantidade?: string;
}
export interface VinculoAmbiental {
  id: string; papel: string; cpf_cnpj: string; unidade: number; simulado: boolean;
}
export interface PreenchimentoComercial {
  campos_comerciais: { campo: string; valor: string | number | null; fonte: string | null; identificador_origem: string | null }[];
  dados_sugeridos: DadosAmbientais; vinculos_selecionados: Record<string,string>;
  vinculos_disponiveis: VinculoAmbiental[]; pendencias: Record<string,string>;
  campos_protegidos: string[]; quantidade_origem: string; quantidade_expedida_confirmada: false;
  divergencia_quantidade: boolean;
  situacao_quantidade?: string;
  habilitacao_ambiental_inferida: false;
}
export interface CatalogoLocal {
  itens: {codigo: string | number; descricao: string}[]; capturas: Record<string,string>;
  paginacao: {pagina:number; total:number; total_paginas:number};
  fonte: {origem:string; criada_em:string; resumo:string} | null;
  pendencia:string; classificacao_aprovada:false;
}
export interface DespachoOperacional {
  id: string; referencia: string; estado: string; simulado: boolean; tentativas: number;
  numero_oficial: string | null; emissao_oficial: boolean; emissao_real_habilitada: boolean;
  resultado: Record<string, unknown>; historico: { id: string; acao: string; criado_em: string; detalhes?: { estado?: string } }[];
  payload_sha256?: string;
  homologacao_ensaio?: boolean;
  envio_interface_hml?: boolean;
}
export interface PreparacaoControlada {
  estado: string; unidade_proposta: number | null; unidade_vinculada: number | null;
  dados: DadosAmbientais; descricoes: Record<string,string>; origem: string; pendencias: string[];
  pode_criar_candidato: boolean; revisao_individual_aprovada: false; referencia: null;
  snapshot_sha256: null; payload_sha256: null; responsavel: string | null; emissao_real_habilitada: false; aviso: string;
}
export function lerPreparacaoControlada(raw: unknown): PreparacaoControlada {
  const v=objeto(raw);texto(v.estado);texto(v.origem);texto(v.aviso);
  if((v.unidade_proposta!==null && (!Number.isSafeInteger(v.unidade_proposta) || Number(v.unidade_proposta)<1 || Number(v.unidade_proposta)>2147483647)) || (v.unidade_vinculada!==null && v.unidade_vinculada!==v.unidade_proposta) || v.revisao_individual_aprovada!==false || v.referencia!==null || v.snapshot_sha256!==null || v.payload_sha256!==null || v.emissao_real_habilitada!==false || typeof v.pode_criar_candidato!=="boolean" || !Array.isArray(v.pendencias)) throw contrato();
  v.pendencias.forEach(texto);Object.values(objeto(v.dados)).forEach(texto);Object.values(objeto(v.descricoes)).forEach(texto);
  if(v.responsavel!==null)texto(v.responsavel);
  if(v.pode_criar_candidato && (v.pendencias.length>0 || v.unidade_proposta===null || v.unidade_vinculada!==v.unidade_proposta || !v.responsavel))throw contrato();
  return v as unknown as PreparacaoControlada;
}
export interface ManifestoOperacional {
  unidade_negociada?: string | null;
  preenchimento?: PreenchimentoComercial | null;
  id: string; tipo: "HOMOLOGACAO_INDEPENDENTE" | "HOMOLOGACAO_PEDIDO"; ambiente: "HOMOLOGACAO"; frete_id: string | null;
  empresa: { id: number; cnpj: string; razao_social: string }; versao: number; estado: string;
  dados: DadosAmbientais; contexto: ContextoOperacional; criado_em: string;
  revisao: { id: string; resumo: string; responsavel: string; responsavel_matricula?: string; tipo_identificacao?: string } | null; despacho: DespachoOperacional | null;
  eventos: { id: string; acao: string; criado_em: string; detalhes?: { estado?: string; responsavel?: { nome: string; matricula?: string } } }[];
  documento: { disponivel: boolean; motivo: string; consulta?: "PENDENTE" | "CONFERIDA" | "INCONCLUSIVA" }; emissao_real_habilitada: boolean;
}
const contrato = () => new Error("Resposta MTR incompatível. Consulte o comando original antes de criar outra intenção.");
function objeto(v: unknown): Record<string, unknown> { if (!v || typeof v !== "object" || Array.isArray(v)) throw contrato(); return v as Record<string, unknown>; }
function texto(v: unknown) { if (typeof v !== "string") throw contrato(); return v; }
export function lerManifestoOperacional(raw: unknown): ManifestoOperacional {
  const v = objeto(raw);
  if ((v.tipo !== "HOMOLOGACAO_INDEPENDENTE" && v.tipo !== "HOMOLOGACAO_PEDIDO") || v.ambiente !== "HOMOLOGACAO" || (v.tipo === "HOMOLOGACAO_INDEPENDENTE" ? v.frete_id !== null : typeof v.frete_id !== "string") || typeof v.emissao_real_habilitada !== "boolean") throw contrato();
  texto(v.id); texto(v.estado); texto(v.criado_em);
  if (!Number.isSafeInteger(v.versao) || Number(v.versao) < 1) throw contrato();
  const empresa = objeto(v.empresa); texto(empresa.cnpj); texto(empresa.razao_social);
  if (!Number.isSafeInteger(empresa.id)) throw contrato();
  Object.values(objeto(v.dados)).forEach(x => { if (x !== null && typeof x !== "string" && typeof x !== "number") throw contrato(); });
  const c = objeto(v.contexto); if (typeof c.dados_simulados !== "boolean" || typeof c.licencas_ficticias_homologacao !== "boolean") throw contrato();
  for (const k of ["fonte_catalogo", "evidencia_participantes", "evidencia_classificacao"]) texto(c[k]);
  Object.values(objeto(c.descricoes)).forEach(texto);
  for(const nome of ["vinculos_reutilizados","capturas_catalogos"]) if(c[nome]!==undefined)Object.values(objeto(c[nome])).forEach(texto);
  if(v.preenchimento!==undefined && v.preenchimento!==null) {
    const p=objeto(v.preenchimento);
    if(v.tipo!=="HOMOLOGACAO_PEDIDO" || p.habilitacao_ambiental_inferida!==false || p.quantidade_expedida_confirmada!==false || !Array.isArray(p.campos_comerciais) || !Array.isArray(p.vinculos_disponiveis) || !Array.isArray(p.campos_protegidos))throw contrato();
    p.campos_comerciais.forEach(x=>{const item=objeto(x);texto(item.campo);if(item.fonte!==null)texto(item.fonte);if(item.identificador_origem!==null)texto(item.identificador_origem);if(item.valor!==null && typeof item.valor!=="string" && typeof item.valor!=="number")throw contrato();});
    p.vinculos_disponiveis.forEach(x=>{const v=objeto(x);texto(v.id);texto(v.cpf_cnpj);if(!["GERADOR","TRANSPORTADOR","DESTINADOR"].includes(String(v.papel)) || !Number.isSafeInteger(v.unidade) || Number(v.unidade)<1 || typeof v.simulado!=="boolean")throw contrato();});
    Object.values(objeto(p.dados_sugeridos)).forEach(x=>{if(x!==null && typeof x!=="string" && typeof x!=="number")throw contrato();});
    Object.values(objeto(p.vinculos_selecionados)).forEach(texto);Object.values(objeto(p.pendencias)).forEach(texto);p.campos_protegidos.forEach(texto);texto(p.quantidade_origem);if(typeof p.divergencia_quantidade!=="boolean")throw contrato();
  }
  if (v.revisao !== null) { const r = objeto(v.revisao); texto(r.id); texto(r.resumo); texto(r.responsavel); }
  if (v.despacho !== null) {
    const d = objeto(v.despacho); texto(d.id); texto(d.referencia); texto(d.estado); objeto(d.resultado);
    if(d.payload_sha256!==undefined && (typeof d.payload_sha256!=="string" || !/^[0-9a-f]{64}$/.test(d.payload_sha256)))throw contrato();
    if (typeof d.simulado !== "boolean" || typeof d.emissao_oficial !== "boolean" || typeof d.emissao_real_habilitada !== "boolean" || !Number.isSafeInteger(d.tentativas) || Number(d.tentativas) > 1 || Number(d.tentativas) < 0) throw contrato();
    if(d.emissao_real_habilitada && (d.simulado || d.estado!=="PREPARADA" || d.tentativas!==0))throw contrato();
    if (d.homologacao_ensaio !== undefined && typeof d.homologacao_ensaio !== "boolean") throw contrato();
    if (d.envio_interface_hml !== undefined && (d.envio_interface_hml !== true || d.simulado)) throw contrato();
    if (d.homologacao_ensaio && (d.simulado || v.frete_id !== null)) throw contrato();
    if (d.simulado && (d.numero_oficial !== null || d.emissao_oficial)) throw contrato();
    if (!d.simulado && d.emissao_oficial && (d.estado !== "CONFIRMADA" || typeof d.numero_oficial !== "string" || !/^\d{1,32}$/.test(d.numero_oficial))) throw contrato();
    if (!d.emissao_oficial && d.numero_oficial !== null) throw contrato();
    if (!Array.isArray(d.historico)) throw contrato();
  }
  if(v.emissao_real_habilitada!==Boolean(v.despacho && objeto(v.despacho).emissao_real_habilitada))throw contrato();
  if (!Array.isArray(v.eventos)) throw contrato();
  const doc = objeto(v.documento); if (typeof doc.disponivel !== "boolean" || (doc.disponivel && (!v.despacho || !objeto(v.despacho).emissao_oficial || objeto(v.despacho).simulado))) throw contrato(); texto(doc.motivo);
  if (doc.consulta !== undefined && (!v.despacho || !(v.frete_id || objeto(v.despacho).homologacao_ensaio)
    || !objeto(v.despacho).emissao_oficial || typeof doc.consulta !== "string" || !["PENDENTE", "CONFERIDA", "INCONCLUSIVA"].includes(doc.consulta))) throw contrato();
  return v as unknown as ManifestoOperacional;
}
const base = "/mtr";
function enviar(path: string, method: "POST" | "PATCH", body: unknown, key: string, token?: string) {
  return requisitar<unknown>(base + path, { method, headers: { "Idempotency-Key": key, ...(token ? { "X-MTR-Actor-Token": token } : {}) }, body: JSON.stringify(body) });
}
export const operacionalMTR = {
  async catalogoLocal(id:string, operacao:string, busca:string, pagina:number, residuo:string, estado:string, signal?:AbortSignal):Promise<CatalogoLocal> {
    const query=new URLSearchParams({operacao,busca,pagina:String(pagina),residuo,estado});
    const v=objeto(await requisitar<unknown>(base+`/rascunhos/${encodeURIComponent(id)}/catalogos/?${query}`,{signal}));
    if(!Array.isArray(v.itens) || v.classificacao_aprovada!==false)throw contrato();
    v.itens.forEach(x=>{const i=objeto(x);if(typeof i.codigo!=="string" && !Number.isSafeInteger(i.codigo))throw contrato();texto(i.descricao);});
    Object.values(objeto(v.capturas)).forEach(texto);texto(v.pendencia);
    const p=objeto(v.paginacao);for(const k of ["pagina","total","total_paginas"])if(!Number.isSafeInteger(p[k]) || Number(p[k])<(k==="total"?0:1))throw contrato();
    if(v.fonte!==null){const f=objeto(v.fonte);texto(f.origem);texto(f.criada_em);texto(f.resumo);}
    return v as unknown as CatalogoLocal;
  },
  painel: consultarPainelMTR,
  excluir(r: Pick<ItemPainelMTR, "rascunho_id" | "versao">, key: string) {
    if (!r.rascunho_id || !Number.isSafeInteger(r.versao) || r.versao < 1) throw contrato();
    return enviar(`/rascunhos/${r.rascunho_id}/excluir/`, "POST", { versao: r.versao }, key).then(v => lerExclusaoMTR(v, r.rascunho_id));
  },
  async preparacao() {
    const v=objeto(await requisitar<unknown>(base+"/sigor/contratos/"));
    return lerPreparacaoControlada(v.preparacao_controlada);
  },
  criarCandidato(key: string) { return enviar("/rascunhos/", "POST", {tipo:"HOMOLOGACAO_INDEPENDENTE",cenario:"MTR05B_HOMOLOGACAO"}, key).then(lerManifestoOperacional); },
  async listar(signal?: AbortSignal) {
    const v = objeto(await requisitar<unknown>(base + "/rascunhos/?tipo=HOMOLOGACAO_INDEPENDENTE", { signal }));
    if (!Array.isArray(v.resultados)) throw contrato(); return v.resultados.map(lerManifestoOperacional);
  },
  obter(id: string) { return requisitar<unknown>(base + `/rascunhos/${encodeURIComponent(id)}/`).then(lerManifestoOperacional); },
  criar(key: string) { return enviar("/rascunhos/", "POST", { tipo: "HOMOLOGACAO_INDEPENDENTE" }, key).then(lerManifestoOperacional); },
  criarRetirada(pedidoId: string, key: string) { return enviar(`/pedidos/${encodeURIComponent(pedidoId)}/preparar-retirada/`, "POST", {}, key).then(lerManifestoOperacional); },
  criarParaEnvio(key: string, unidade?: number) { return enviar("/rascunhos/", "POST", { tipo: "HOMOLOGACAO_INDEPENDENTE", finalidade: "ENVIO_SIGOR_HML", ...(unidade !== undefined ? { unidade_geradora: unidade } : {}) }, key).then(lerManifestoOperacional); },
  salvar(r: ManifestoOperacional, dados: DadosAmbientais, contexto: ContextoOperacional, key: string) { return enviar(`/rascunhos/${r.id}/`, "PATCH", { versao: r.versao, dados, contexto: normalizarContextoMTR(contexto) }, key).then(lerManifestoOperacional); },
  async validar(id: string) {
    const v = objeto(await requisitar<unknown>(base + `/rascunhos/${id}/validacao/`));
    if (typeof v.valido_para_preparacao !== "boolean" || v.emissao_real_habilitada !== false) throw contrato();
    const p = objeto(v.pendencias); Object.values(p).forEach(texto);
    return { valido: v.valido_para_preparacao, pendencias: p as Record<string, string> };
  },
  revisar(r: ManifestoOperacional, key: string, token: string, confirmarDivergencia = false) {
    const confirmacoes:Record<string,boolean>=Object.fromEntries(["participantes", "quantidade", "classificacao", "tratamento_destinador", "sem_condicionais", "ciencia_homologacao"].map(x => [x, true]));
    if(r.preenchimento?.divergencia_quantidade)confirmacoes.divergencia_quantidade=confirmarDivergencia;
    return enviar(`/rascunhos/${r.id}/revisoes/`, "POST", {versao:r.versao,confirmacoes},key,token).then(lerManifestoOperacional);
  },
  preparar(r: ManifestoOperacional, modo: "SIMULACAO" | "HOMOLOGACAO", key: string, token: string) { return enviar(`/rascunhos/${r.id}/intencoes/`, "POST", { versao: r.versao, modo, confirmar_preparacao: true }, key, token).then(lerManifestoOperacional); },
  reabrirQuantidade(r: ManifestoOperacional, key: string, token: string) {
    return enviar(`/rascunhos/${r.id}/regularizacao-quantidade/`, "POST", { versao: r.versao }, key, token).then(lerManifestoOperacional);
  },
  async simular(r: ManifestoOperacional, cenario: string, key: string, token: string) {
    if (!r.despacho) throw contrato();
    const ack = objeto(await enviar(`/sigor/despachos/${r.despacho.id}/executar-simulacao/`, "POST", { cenario }, key, token));
    if (ack.id !== r.despacho.id || ack.aceito !== true || ack.emissao_real_habilitada !== false) throw contrato();
    // O comando já foi aceito; falha no GET seguinte nunca autoriza uma nova iniciativa.
    try { return await this.obter(r.id); } catch { throw contrato(); }
  },
  async solicitar(r: ManifestoOperacional, key: string, token: string) {
    if (!r.despacho) throw contrato();
    const v = objeto(await enviar(`/sigor/despachos/${r.despacho.id}/solicitacoes-emissao/`, "POST", {}, key, token));
    if (v.concedida !== false || v.emissao_real_habilitada !== false || objeto(v.escopo).intencao_id !== r.despacho.id) throw contrato(); return v;
  },
  async emitir(r: ManifestoOperacional, key: string, token: string) {
    if(!r.despacho || !r.emissao_real_habilitada || !r.despacho.emissao_real_habilitada || r.despacho.simulado)throw contrato();
    const ack=objeto(await enviar(`/sigor/despachos/${r.despacho.id}/emitir/`,"POST",{},key,token));
    if(ack.id!==r.despacho.id || ack.aceito!==true || ack.emissao_real_habilitada!==false)throw contrato();
    try{return await this.obter(r.id);}catch{throw contrato();}
  },
  async conferirConsultaComercial(r: ManifestoOperacional, token: string) {
    if (!r.frete_id || !r.despacho?.emissao_oficial || !r.documento.consulta) throw contrato();
    const resultado = objeto(await requisitar<unknown>(base + `/sigor/despachos/${r.despacho.id}/conferencias-comerciais/`, {
      method: "POST", headers: { "X-MTR-Actor-Token": token }, body: JSON.stringify({ confirmar: true }),
    }));
    if (resultado.estado !== "CONFERIDA" && resultado.estado !== "INCONCLUSIVA") throw contrato();
    return this.obter(r.id);
  },
  recibo: servicoMTR.recibo,
  sessao: servicoMTR.sessao,
  declararResponsavel: servicoMTR.declararResponsavel,
  catalogos: servicoMTR.catalogos,
};
export function rotuloProcessamento(r: ManifestoOperacional): string {
  const d = r.despacho;
  if (d?.estado === "INDETERMINADA") return "Indeterminado · novo envio bloqueado";
  if (d?.estado === "EM_DESPACHO") return "Em processamento";
  if (d?.estado === "CONFIRMADA") {
    if (d.homologacao_ensaio && d.emissao_oficial) return "HOMOLOGAÇÃO — ENSAIO · confirmação SIGOR";
    return d.simulado ? "Simulação confirmada · sem emissão oficial" : d.emissao_oficial ? "Emitido e confirmado" : "Confirmação pendente de evidência";
  }
  if (d?.estado === "REJEITADA") return d.simulado ? "Rejeição simulada" : "Rejeitado";
  if (d?.envio_interface_hml) return "Preparado · aguardando sua confirmação para envio ao SIGOR de homologação";
  if (d) return d.simulado ? "Preparado para simulação" : "Aguardando autorização específica";
  return r.revisao ? "Revisão aprovada" : "Rascunho · pendente de dados/revisão";
}
