import { useEffect, useRef, useState } from "react";
import { obterTokenAutenticacao } from "@/services/cliente-http";
import { ErroCheckout, type EstadoCheckout, type RevisaoCheckout, type SessaoCheckout } from "./contrato";
import type { ClienteCheckout } from "./cliente";
import { guardarIntencao, lerIntencao, obterIntencao } from "./intencao";

export function mensagemCheckout(e: unknown) {
  if (e instanceof ErroCheckout) {
    if (e.status === 409) return "A revisão do pedido mudou ou já existe uma intenção. Atualize a revisão e acompanhe a tentativa existente.";
    if (e.status === 401) return "A sessão expirou. Entre novamente para consultar o pedido.";
    if (e.codigo === "INTENCAO_LOCAL_INDISPONIVEL") return "Não foi possível preservar a intenção neste navegador. Nenhum novo envio foi autorizado.";
    if (e.status === 404) return "Pedido ou tentativa não encontrados para esta sessão.";
    if (e.codigo === "URL_INVALIDA" || e.codigo === "REDIRECT_NAO_AUTORIZADO") return "O endereço do checkout não foi autorizado. Consulte o pagamento antes de continuar.";
  }
  return "Serviço indisponível. Consulte novamente para recuperar a mesma intenção. Nenhuma confirmação foi presumida.";
}
interface Dados { revisao: RevisaoCheckout | null; estado: EstadoCheckout | null; erro: string | null; carregando: boolean; ocupada: boolean; intencao: boolean }
const inicial = (): Dados => ({ revisao: null, estado: null, erro: null, carregando: true, ocupada: false, intencao: false });
export function useCheckoutHospedado(cliente: ClienteCheckout, empresa: string, pedido: string, identidade: string) {
  const chave = `${identidade}:${empresa}:${pedido}`;
  const [s, definir] = useState<Dados & { chave: string }>(() => ({ ...inicial(), chave }));
  const [versao, atualizar] = useState(0);
  const atual = useRef(chave); atual.current = chave;
  const montado = useRef(true), lock = useRef(false), controle = useRef<AbortController | null>(null);
  useEffect(() => { montado.current = true; return () => { montado.current = false; controle.current?.abort(); }; }, []);
  useEffect(() => {
    controle.current?.abort(); lock.current = false;
    const abort = new AbortController(); controle.current = abort;
    const token = obterTokenAutenticacao();
    const aceita = () => montado.current && atual.current === chave && !abort.signal.aborted && token === obterTokenAutenticacao();
    definir({ ...inicial(), chave });
    void (async () => {
      try {
        const r = await cliente.revisar(pedido, abort.signal);
        const e = await cliente.status(r, abort.signal);
        const i = lerIntencao(empresa, pedido);
        if (i?.tentativa_id && !e.tentativa) e.tentativa = await cliente.recuperar(r, i.tentativa_id, abort.signal);
        if (i?.tentativa_id && e.tentativa?.tentativa_id !== i.tentativa_id) throw new ErroCheckout("TENTATIVA_DIVERGENTE", 409);
        const erro = i && i.comando.snapshot_digest !== r.snapshot_digest ? mensagemCheckout(new ErroCheckout("REVISAO_ALTERADA", 409)) : null;
        if (aceita()) definir({ chave, revisao: r, estado: e, erro, carregando: false, ocupada: false, intencao: !!i });
      } catch (erro) { if (aceita()) definir({ ...inicial(), chave, carregando: false, erro: mensagemCheckout(erro) }); }
    })();
    return () => abort.abort();
  }, [chave, cliente, empresa, pedido, versao]);

  async function recuperarEstado(r: RevisaoCheckout, signal: AbortSignal): Promise<EstadoCheckout> {
    const e = await cliente.status(r, signal);
    const i = lerIntencao(empresa, pedido);
    const id = e.tentativa?.tentativa_id ?? i?.tentativa_id;
    if (id) {
      const t = await cliente.recuperar(r, id, signal);
      if (i?.tentativa_id && i.tentativa_id !== t.tentativa_id) throw new ErroCheckout("TENTATIVA_DIVERGENTE", 409);
      e.tentativa = t;
    }
    return e;
  }
  const criarOuRecuperar = async () => {
    if (lock.current || s.chave !== chave || !s.revisao || !s.estado) return;
    lock.current = true;
    let r = s.revisao;
    const abort = new AbortController(); controle.current?.abort(); controle.current = abort;
    const token = obterTokenAutenticacao();
    const aceita = () => montado.current && atual.current === chave && !abort.signal.aborted && token === obterTokenAutenticacao();
    definir(v => ({ ...v, erro: null, ocupada: true }));
    try {
      let e = await recuperarEstado(r, abort.signal);
      if (!aceita()) return;
      const antiga = lerIntencao(empresa, pedido);
      const tentativa = e.tentativa;
      const despachoPendente = tentativa && ["sessao_criada", "indeterminado"].includes(tentativa.situacao);
      if (antiga && despachoPendente) {
        const atualizada = await cliente.revisar(pedido, abort.signal);
        if (!aceita()) return;
        if (atualizada.snapshot_digest !== antiga.comando.snapshot_digest) throw new ErroCheckout("REVISAO_ALTERADA", 409);
        r = atualizada;
      }
      if (!tentativa || (antiga && despachoPendente && r.replay_permitido)) {
        if (antiga && !r.replay_permitido) throw new ErroCheckout("REPLAY_NAO_AUTORIZADO", 409);
        const i = obterIntencao(empresa, r);
        let t: SessaoCheckout | null;
        try { t = await cliente.criar(r, i.comando, i.chave, abort.signal); }
        catch (erro) {
          if (erro instanceof ErroCheckout && erro.status === 409) throw erro;
          e = await recuperarEstado(r, abort.signal);
          if (!e.tentativa) throw erro;
          t = e.tentativa;
        }
        if (!aceita()) return;
        if (t) guardarIntencao(empresa, pedido, { ...i, tentativa_id: t.tentativa_id });
        const atualizada = await cliente.revisar(pedido, abort.signal);
        if (atualizada.snapshot_digest !== i.comando.snapshot_digest) throw new ErroCheckout("REVISAO_ALTERADA", 409);
        r = atualizada;
        e = await recuperarEstado(r, abort.signal);
        if (!e.tentativa) throw new ErroCheckout("RESULTADO_INDETERMINADO");
      }
      if (aceita()) definir({ chave, revisao: r, estado: e, erro: null, carregando: false, ocupada: false, intencao: !!lerIntencao(empresa, pedido) });
    } catch (erro) {
      if (aceita()) definir(v => ({ ...v, estado: null, ocupada: false, erro: mensagemCheckout(erro), intencao: true }));
    } finally { if (atual.current === chave) lock.current = false; }
  };
  const sincronizar = async () => {
    if (lock.current || s.chave !== chave || !s.revisao || s.estado?.tentativa?.modo !== "MERCADO_PAGO_HOMOLOG") return;
    lock.current = true;
    const abort = new AbortController();
    controle.current?.abort();
    controle.current = abort;
    const token = obterTokenAutenticacao();
    const aceita = () => montado.current && atual.current === chave && !abort.signal.aborted && token === obterTokenAutenticacao();
    definir(v => ({ ...v, erro: null, ocupada: true }));
    try {
      const estado = await cliente.sincronizar(s.revisao, abort.signal);
      if (estado.tentativa?.tentativa_id !== s.estado.tentativa.tentativa_id) throw new ErroCheckout("TENTATIVA_DIVERGENTE", 409);
      if (aceita()) definir(v => ({ ...v, estado, ocupada: false }));
    } catch (erro) {
      if (aceita()) definir(v => ({ ...v, estado: null, erro: mensagemCheckout(erro), ocupada: false }));
    } finally {
      if (atual.current === chave) lock.current = false;
    }
  };

  return { ...(s.chave === chave ? s : inicial()), criarOuRecuperar, sincronizar, atualizar: () => atualizar(v => v+1) };
}
