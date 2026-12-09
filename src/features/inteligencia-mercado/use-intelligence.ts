import { useCallback, useEffect, useRef, useState } from "react";
import { ErroApi, obterTokenAutenticacao } from "@/services/cliente-http";
import type { Cenario, Historico, Indicadores, Modo, Perspectiva } from "./contratos";
import { servicoIntelligence } from "./servico";

export const demonstracaoConfigurada = () => import.meta.env.VITE_INTELLIGENCE_DEMO === "true";
export const permiteDemonstracao = () => import.meta.env.DEV || import.meta.env.MODE === "test" || demonstracaoConfigurada();
export function mensagemErro(erro: unknown) {
  if (erro instanceof ErroApi && erro.status === 401) return "Sua sessão expirou. Entre novamente para consultar os indicadores.";
  if (erro instanceof ErroApi && erro.status === 409) return "A base mudou durante a consulta. Atualize para consultar os dados novamente.";
  if (erro instanceof ErroApi && erro.status === 404) return "Esta consulta ainda não está disponível no sistema conectado.";
  return "Não foi possível consultar os indicadores. Tente novamente. A demonstração não é ativada automaticamente.";
}
interface Estado<T> { chave: string; dados: T | null; carregando: boolean; erro: string | null }
const vazio = <T,>(chave: string): Estado<T> => ({ chave, dados:null, carregando:false, erro:null });

export function useIndicadores({ identidade, ativo, perspectiva, modo, cenario }: {
  identidade: string; ativo: boolean; perspectiva: Perspectiva; modo: Modo; cenario: Cenario;
}) {
  const chave = `${identidade}|${perspectiva}|${modo}|${cenario}`;
  const [estado, definir] = useState<Estado<Indicadores>>(() => vazio(chave));
  const [versao, atualizarVersao] = useState(0);
  const controle = useRef<AbortController | null>(null);
  const atual = useRef(chave);
  atual.current = chave;
  const executar = useCallback(async (cursor: string | null, anterior: Indicadores | null) => {
    controle.current?.abort();
    const abort = new AbortController(); controle.current = abort;
    const token = obterTokenAutenticacao();
    const aceita = () => !abort.signal.aborted && atual.current === chave && controle.current === abort && obterTokenAutenticacao() === token;
    definir({ chave, dados:anterior, carregando:true, erro:null });
    try {
      let resposta: Indicadores;
      if (modo === "demonstracao") {
        if (permiteDemonstracao()) {
          if (cenario === "carregando") return;
          if (cenario === "erro") throw new Error("ERRO_SINTETICO");
          resposta = (await import("./demonstracao")).indicadoresDemo(perspectiva, cenario);
        } else throw new Error("DEMONSTRACAO_DESABILITADA");
      } else resposta = await servicoIntelligence.listar(perspectiva, cursor, abort.signal);
      if (!aceita()) return;
      if (anterior && anterior.snapshot_digest !== resposta.snapshot_digest) throw new ErroApi("Snapshot alterado.", 409);
      const resultados = anterior && resposta.situacao !== "aguardando_evidencia_financeira"
        ? Array.from(new Map([...anterior.resultados, ...resposta.resultados].map(s => [s.serie_id,s])).values()) : resposta.resultados;
      definir({ chave, dados:{ ...resposta, resultados }, carregando:false, erro:null });
    } catch (erro) {
      if (aceita()) definir({ chave, dados:null, carregando:false, erro:mensagemErro(erro) });
    }
  }, [chave, modo, cenario, perspectiva]);
  useEffect(() => {
    if (ativo || modo === "demonstracao") void executar(null,null);
    else { controle.current?.abort(); definir(vazio(chave)); }
    return () => controle.current?.abort();
  }, [chave, ativo, modo, versao, executar]);
  const visivel = estado.chave === chave ? estado : vazio<Indicadores>(chave);
  return { ...visivel, atualizar:() => atualizarVersao(v => v+1),
    carregarMais:() => { if (visivel.dados?.proximo_cursor && !visivel.carregando) void executar(visivel.dados.proximo_cursor, visivel.dados); } };
}

export function useHistorico({ identidade, perspectiva, modo, cenario, id, digest }: {
  identidade: string; perspectiva: Perspectiva; modo: Modo; cenario: Cenario; id: string; digest: string;
}) {
  const chave = `${identidade}|${perspectiva}|${modo}|${cenario}|${id}|${digest}`;
  const atual = useRef(chave); atual.current = chave;
  const [estado, definir] = useState<Estado<Historico>>(() => vazio(chave));
  const [versao, atualizar] = useState(0);
  useEffect(() => {
    const abort = new AbortController();
    const token = obterTokenAutenticacao();
    if (!id) { definir(vazio(chave)); return; }
    definir({ chave, dados:null, carregando:true, erro:null });
    const buscar = async () => {
      try {
        let dados: Historico;
        if (modo === "demonstracao") {
          if (permiteDemonstracao()) dados = (await import("./demonstracao")).historicoDemo(perspectiva, cenario, id);
          else throw new Error("DEMONSTRACAO_DESABILITADA");
        } else dados = await servicoIntelligence.historico(perspectiva,id,abort.signal);
        if (abort.signal.aborted || atual.current !== chave || obterTokenAutenticacao() !== token) return;
        if (dados.snapshot_digest !== digest) throw new ErroApi("Snapshot alterado.",409);
        definir({ chave, dados, carregando:false, erro:null });
      } catch (erro) {
        if (!abort.signal.aborted && atual.current === chave && obterTokenAutenticacao() === token)
          definir({ chave, dados:null, carregando:false, erro:mensagemErro(erro) });
      }
    };
    void buscar(); return () => abort.abort();
  }, [chave, cenario, modo, perspectiva, id, digest, versao]);
  return { ...(estado.chave === chave ? estado : vazio<Historico>(chave)), atualizar:() => atualizar(v => v+1) };
}
