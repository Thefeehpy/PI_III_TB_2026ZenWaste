import { lerIntencoesFrete, exigirCriptografiaFrete } from "@/features/auditoria-fretes/intencoes-frete";
import { ErroHttpMarketplace } from "./transporte-http";
import { ErroContratoMarketplace } from "./validacao";
import {
  lerIntencoesMarketplace, gravarIntencoesMarketplace, validarEscopo,
  type RegistroIntencaoMkt,
} from "./registro-intencoes";

export class ErroIntencaoMarketplace extends Error {
  constructor() { super("Há uma operação pendente ou a proteção local está indisponível. Preserve os dados e confira o resultado antes de iniciar outra operação."); this.name = "ErroIntencaoMarketplace"; }
}
export interface IdentidadeIntencao {
  empresaId: string; escopo: string; caminho: string; resumo: string; chave: string; instancia: string;
}
const identidade = (i: IdentidadeIntencao) => JSON.stringify([i.empresaId, i.escopo, i.caminho, i.resumo, i.chave, i.instancia]);

export function criarCoordenadorMarketplace(empresaId: string, opcoes: { storage?: Storage; locks?: LockManager } = {}) {
  const ambiente = () => {
    exigirCriptografiaFrete();
    const storage = opcoes.storage ?? globalThis.localStorage, locks = opcoes.locks ?? globalThis.navigator?.locks;
    if (!storage || typeof locks?.request !== "function") throw new ErroIntencaoMarketplace();
    return { storage, locks };
  };
  const terminal = new Set<string>();
  return {
    verificar() { ambiente(); },
    async executar<T>(i: IdentidadeIntencao, sessao: () => void, enviar: () => Promise<T>): Promise<T> {
      if (i.empresaId !== empresaId || terminal.has(identidade(i))) throw new ErroIntencaoMarketplace();
      validarEscopo(i.escopo);
      const { storage, locks } = ambiente();
      const registro = <R>(fn: (dados: RegistroIntencaoMkt[]) => R) => locks.request(`zenwaste-fretes-${empresaId}`, {}, () => {
        sessao();
        return fn(lerIntencoesMarketplace(empresaId, storage));
      });
      return locks.request(`zenwaste-fretes-${empresaId}:operacao:${i.escopo}`, { ifAvailable: true }, async lock => {
        if (!lock) throw new ErroIntencaoMarketplace();
        let repeticao = false;
        try {
          await registro(dados => {
            if (lerIntencoesFrete(empresaId, storage).some(p => p.escopo === i.escopo && p.estado !== "confirmada_localmente")) throw new ErroIntencaoMarketplace();
            const anterior = dados.find(p => p.escopo === i.escopo || p.chave === i.chave);
            if (anterior && identidade(anterior) !== identidade(i)) throw new ErroIntencaoMarketplace();
            repeticao = Boolean(anterior);
            const atual: RegistroIntencaoMkt = anterior ?? { ...i, iniciadaEm: new Date().toISOString(), estado: "em_andamento" };
            gravarIntencoesMarketplace(empresaId, [...dados.filter(p => p.escopo !== i.escopo), { ...atual, estado: "em_andamento" }], storage);
          });
        } catch { throw new ErroIntencaoMarketplace(); }
        const atualizar = (remover: boolean) => registro(dados => {
          const atual = dados.find(p => p.escopo === i.escopo);
          if (!atual || identidade(atual) !== identidade(i)) throw new ErroIntencaoMarketplace();
          gravarIntencoesMarketplace(empresaId, remover ? dados.filter(p => p.escopo !== i.escopo) : dados.map(p => p.escopo === i.escopo ? { ...p, estado: "incerta" } : p), storage);
        });
        try {
          sessao();
          // O callback só retorna após validar recibo positivo compatível com esta intenção.
          const resultado = await enviar();
          terminal.add(identidade(i));
          try { await atualizar(true); } catch { /* efeito confirmado não vira falha de escrita; registro conservado bloqueia novas intenções */ }
          return resultado;
        } catch (erro) {
          const rejeitada = !repeticao && erro instanceof ErroHttpMarketplace && erro.rejeicaoComprovada;
          if (rejeitada) terminal.add(identidade(i));
          try { await atualizar(rejeitada); } catch { /* nunca apagar evidência de resultado incerto */ }
          throw erro;
        }
      });
    },
    /** Só chamar DEPOIS de validar X01 positivo (autora, namespace, digest e alvo). */
    async reconciliar(i: IdentidadeIntencao, sessao: () => void): Promise<boolean> {
      if (i.empresaId !== empresaId) throw new ErroContratoMarketplace();
      const { storage, locks } = ambiente();
      return locks.request(`zenwaste-fretes-${empresaId}:operacao:${i.escopo}`, { ifAvailable: true }, async lock => {
        if (!lock) return false;
        return locks.request(`zenwaste-fretes-${empresaId}`, {}, () => {
          sessao();
          const dados = lerIntencoesMarketplace(empresaId, storage), anterior = dados.find(p => p.escopo === i.escopo);
          if (!anterior || identidade(anterior) !== identidade(i)) return false;
          terminal.add(identidade(i));
          try { gravarIntencoesMarketplace(empresaId, dados.filter(p => p.escopo !== i.escopo), storage); return true; }
          catch { return false; }
        });
      });
    },
  };
}
