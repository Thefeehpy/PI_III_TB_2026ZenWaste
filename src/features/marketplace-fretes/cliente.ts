import { contratosMarketplace, comandosMkt, type ComandoMktId, type ConsultaId } from "./catalogo";
import type { Entradas, Parametros, Queries, Resposta, RecursosComando } from "./contratos";
import type { ReciboPost, OperacaoConfirmada } from "./dtos";
import { meta as regraMeta, reciboPost } from "./dtos";
import { canonicalizarMkt, caminhoContrato, queryContrato, normalizarEmpresa, normalizarChave, jsonCanonico } from "./mkt-c1";
import { criarCoordenadorMarketplace } from "./intencoes";
import { validarEscopo, type RegistroIntencaoMkt } from "./registro-intencoes";
import { conferirRecibo, exigirAudiencia, validarResposta, validarRecurso, type ContextoProjecao, type ProvaEsperada } from "./projecoes";
import { criarTransporteMarketplace, ErroHttpMarketplace, type SessaoMarketplace, type TransporteMarketplace } from "./transporte-http";
import { falhar, registro, ErroContratoMarketplace, possui } from "./validacao";

declare const comandoPreparado: unique symbol;
/** A instância não expõe corpo/token/precondição; só pode ser executada pelo cliente que a preparou. */
export interface ComandoPreparado<K extends ComandoMktId> {
  readonly acao: K; readonly chave: string; readonly resumo: string; readonly [comandoPreparado]: true;
}
export interface ResultadoComando<K extends ComandoMktId> {
  estado: "confirmada";
  operacao: ReciboPost;
  recurso: RecursosComando[K] | null;
  detalhe: "disponivel" | "sem_acesso_atual" | "resposta_incompativel";
}
type ConsultaNormal = Exclude<ConsultaId, "X01">;
export function criarClienteMarketplace(opcoes: {
  habilitado?: boolean;
  sessao: () => SessaoMarketplace;
  transporte?: TransporteMarketplace;
  storage?: Storage;
  locks?: LockManager;
}) {
  const inicial = { ...opcoes.sessao() };
  const empresaId = normalizarEmpresa(inicial.empresaId);
  const exigirSessao = () => {
    const atual = opcoes.sessao();
    if (!inicial.token || atual.token !== inicial.token || atual.empresaId !== empresaId) throw new ErroHttpMarketplace(0, "SESSAO_ALTERADA");
  };
  const exigirHabilitado = () => {
    if (opcoes.habilitado !== true) throw new Error("O marketplace ainda depende da implementação e homologação dos contratos backend.");
    exigirSessao();
  };
  const transporte = opcoes.transporte ?? criarTransporteMarketplace({ sessao: opcoes.sessao });
  const coordenador = criarCoordenadorMarketplace(empresaId, opcoes);
  const preparadas = new WeakMap<object, {
    caminho: string; corpo: string; escopo: string; instancia: string; contexto: ContextoProjecao; prova: ProvaEsperada;
  }>();
  let instancia: string;
  const contextoSeguro = (c: ContextoProjecao) => {
    if (c.empresaId !== empresaId) return falhar();
    return Object.freeze({ ...c });
  };
  return {
    async consultar<K extends ConsultaNormal>(id: K, parametros: Parametros[K], query: Queries[K], contexto: ContextoProjecao): Promise<Resposta<K>> {
      exigirHabilitado();
      const c = contextoSeguro(contexto); exigirAudiencia(id, c);
      if (id === "O01" && ((query as Queries["O01"]).escopo === "disponiveis") !== (c.audiencia === "transportadora")) return falhar();
      const caminho = caminhoContrato(id, parametros) + queryContrato(id, query);
      const resposta = await transporte.enviar(caminho, "GET"); exigirSessao();
      if (!(contratosMarketplace[id].success as readonly number[]).includes(resposta.status)) return falhar();
      return validarResposta(id, resposta.dados, c);
    },
    async preparar<K extends ComandoMktId>(id: K, parametros: Parametros[K], entrada: Entradas[K], contexto: ContextoProjecao,
      protecao: { escopo: string; alvo?: ProvaEsperada["alvo"] }): Promise<ComandoPreparado<K>> {
      exigirHabilitado(); coordenador.verificar();
      const c = contextoSeguro(contexto); exigirAudiencia(id, c);
      validarEscopo(protecao.escopo);
      // Um mesmo agregado conserva seu escopo em todos os comandos. Nunca descobrir frete privado por conversão.
      if (c.audiencia === "transportadora" && (!c.oportunidadeId || protecao.escopo !== `oportunidade:${c.oportunidadeId}`)) return falhar();
      if (c.audiencia === "parte" && parametros["frete_id"] && protecao.escopo !== parametros["frete_id"].toLowerCase()) return falhar();
      if (parametros["pedido_id"] && protecao.escopo !== `pedido:${parametros["pedido_id"].toLowerCase()}`) return falhar();
      if (c.audiencia === "parte" && !parametros["pedido_id"] && !parametros["frete_id"]) {
        const escopoConhecido = c.freteId ?? (c.pedidoId ? `pedido:${c.pedidoId}` : undefined);
        if (!escopoConhecido || protecao.escopo !== escopoConhecido) return falhar();
      }
      if (parametros["oportunidade_id"] && c.oportunidadeId && parametros["oportunidade_id"].toLowerCase() !== c.oportunidadeId) return falhar();
      const resultado = await canonicalizarMkt(id, empresaId, parametros, entrada); exigirSessao();
      instancia ??= crypto.randomUUID();
      const preparada = Object.freeze({ acao: id, chave: normalizarChave(crypto.randomUUID()), resumo: resultado.resumo }) as ComandoPreparado<K>;
      const alvo = protecao.alvo ?? (c.oportunidadeId ? { tipo: "oportunidade" as const, id: c.oportunidadeId } : undefined);
      preparadas.set(preparada, { caminho: resultado.documento.caminho, corpo: jsonCanonico(resultado.documento.corpo), escopo: protecao.escopo, instancia, contexto: c,
        prova: { acao: id, resumo: preparada.resumo, ...(alvo ? { alvo: { ...alvo } } : {}) } });
      return preparada;
    },
    async executar<K extends ComandoMktId>(preparada: ComandoPreparado<K>): Promise<ResultadoComando<K>> {
      exigirHabilitado();
      const dados = preparadas.get(preparada);
      if (!dados) return falhar();
      const identidade = { empresaId, escopo: dados.escopo, caminho: dados.caminho, resumo: preparada.resumo, chave: preparada.chave, instancia: dados.instancia };
      return coordenador.executar(identidade, exigirSessao, async () => {
        const resposta = await transporte.enviar(dados.caminho, "POST", dados.corpo, preparada.chave); exigirSessao();
        if (!(contratosMarketplace[preparada.acao].success as readonly number[]).includes(resposta.status)) return falhar();
        const envelope = registro(resposta.dados);
        // Primeiro comprovar o efeito. Falha de projeção não autoriza repetir um efeito já confirmado.
        if (Object.keys(envelope).some(k => !["operacao", "recurso", "meta"].includes(k)) || !possui(envelope, "recurso")) return falhar();
        const operacao = reciboPost.ler(conferirRecibo(envelope.operacao, dados.prova, true));
        let recurso: RecursosComando[K] | null = null;
        let detalhe: ResultadoComando<K>["detalhe"] = "resposta_incompativel";
        try {
          regraMeta.ler(envelope.meta);
          if (envelope.recurso === null) {
            if (!operacao.repetida) return falhar();
            detalhe = "sem_acesso_atual";
          } else {
            recurso = validarRecurso(preparada.acao, envelope.recurso, dados.contexto) as RecursosComando[K];
            const obj = registro(recurso);
            if (["A02", "A04", "O03", "O04", "O05", "O06", "O07"].includes(preparada.acao) && obj.id !== operacao.alvo.id) return falhar();
            detalhe = "disponivel";
          }
        } catch { recurso = null; detalhe = "resposta_incompativel"; }
        return { estado: "confirmada", operacao, recurso, detalhe };
      });
    },
    async recuperar(registrada: RegistroIntencaoMkt, acao: ComandoMktId, alvo?: ProvaEsperada["alvo"]): Promise<
      { estado: "confirmada"; operacao: OperacaoConfirmada; protecaoLocalRemovida: boolean } | { estado: "incerta" }
    > {
      exigirHabilitado();
      if (registrada.empresaId !== empresaId || !comandosMkt.includes(acao)) return falhar();
      // O namespace é recuperado do caminho catalogado; nunca transformar digest/registro legado.
      const modelo = contratosMarketplace[acao].path.replace(/\{[a-z_]+\}/g, "[a-f0-9-]{36}");
      if (!new RegExp(`^${modelo}$`).test(registrada.caminho)) return falhar();
      const idOportunidade = /^\/api\/fretes\/marketplace\/oportunidades\/([a-f0-9-]{36})\//.exec(registrada.caminho)?.[1];
      const alvoEsperado = alvo ?? (idOportunidade ? { tipo: "oportunidade" as const, id: idOportunidade } :
        registrada.escopo.startsWith("oportunidade:") ? { tipo: "oportunidade" as const, id: registrada.escopo.slice(13) } : undefined);
      try {
        const resposta = await transporte.enviar(caminhoContrato("X01", {}) + queryContrato("X01", { acao }), "GET", undefined, normalizarChave(registrada.chave));
        exigirSessao();
        if (resposta.status !== 200) return { estado: "incerta" };
        const operacao = conferirRecibo(resposta.dados, { acao, resumo: registrada.resumo, alvo: alvoEsperado }, false) as OperacaoConfirmada;
        const protecaoLocalRemovida = await coordenador.reconciliar(registrada, exigirSessao);
        return { estado: "confirmada", operacao, protecaoLocalRemovida };
      } catch (erro) {
        if (erro instanceof ErroHttpMarketplace || erro instanceof ErroContratoMarketplace || erro instanceof TypeError) return { estado: "incerta" };
        throw erro;
      }
    },
  };
}
