import { useEffect, useMemo, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { obterTokenAutenticacao } from "@/services/cliente-http";
import { criarServicoHttpAuditoriaFretes } from "@/features/auditoria-fretes/servico-http-auditoria-fretes";
import type { CotacaoFreteDTO } from "@/features/auditoria-fretes/tipos-api";
import { formatarMoeda, lerValorCentavos } from "./modelo";

export function NegociacaoCotacao({ freteId, cotacao, papel, aberta, atualizar }: {
  freteId: string; cotacao: CotacaoFreteDTO; papel: "compradora" | "transportadora";
  aberta: boolean; atualizar: () => void;
}) {
  const api = useMemo(() => criarServicoHttpAuditoriaFretes(), []);
  const token = useRef(obterTokenAutenticacao()).current;
  const ativo = useRef(true);
  const lock = useRef(false);
  const [busy, setBusy] = useState(false);
  const [erro, setErro] = useState("");
  const [valor, setValor] = useState("");
  const [prazo, setPrazo] = useState(String(cotacao.prazo_dias));
  const [nota, setNota] = useState("");
  const [editando, setEditando] = useState(false);
  useEffect(() => { ativo.current = true; return () => { ativo.current = false; }; }, []);
  const ofertaDaCompradora = Boolean(cotacao.ofertada_por_id && cotacao.ofertada_por_id !== cotacao.transportadora.id);
  const podeResponder = aberta && (papel === "transportadora" ? ofertaDaCompradora : !ofertaDaCompradora);
  async function enviar(aceitar: boolean) {
    if (lock.current || !podeResponder) return;
    const centavos = lerValorCentavos(valor);
    if (!aceitar && (centavos === null || !/^\d+$/.test(prazo) || Number(prazo) < 1 || Number(prazo) > 365)) {
      setErro("Informe um valor positivo em reais e um prazo entre 1 e 365 dias."); return;
    }
    lock.current = true; setBusy(true); setErro("");
    try {
      if (aceitar) await api.aceitarContraproposta(freteId, cotacao.id, cotacao.versao_negociacao ?? 0);
      else await api.negociarCotacao(freteId, { cotacao_id: cotacao.id, versao: cotacao.versao_negociacao ?? 0, valor: (centavos! / 100).toFixed(2), prazo_dias: Number(prazo), observacao: nota.trim() });
      if (!ativo.current || obterTokenAutenticacao() !== token) return;
      setEditando(false); setValor(""); setNota(""); atualizar();
    } catch (e) { if (ativo.current && obterTokenAutenticacao() === token) setErro(e instanceof Error ? e.message : "Não foi possível enviar a resposta."); }
    finally { lock.current = false; if (ativo.current) setBusy(false); }
  }
  return <section aria-label={`Negociação com ${cotacao.transportadora.razao_social}`} className="mt-4 space-y-3 rounded-xl border border-border bg-muted/30 p-4 text-sm">
    <h4 className="font-semibold">Negociação do frete</h4>
    <p>{!aberta ? "Negociação encerrada para este pedido. Consulte o histórico de ofertas." : ofertaDaCompradora ? "Contraproposta da compradora — aguardando resposta da transportadora." : "Oferta da transportadora — a compradora pode confirmar ou contrapropor."}</p>
    {cotacao.negociacao?.length ? <details><summary className="cursor-pointer font-medium">Histórico de ofertas ({cotacao.negociacao.length})</summary><ol className="mt-3 space-y-3">{cotacao.negociacao.map(e => <li key={e.versao} className="border-l-2 border-primary/30 pl-3"><strong>{e.autora.razao_social}</strong><p>{e.tipo === "aceite" ? "Aceitou" : "Propôs"} {formatarMoeda(Math.round(Number(e.valor) * 100))} · {e.prazo_dias} dia(s)</p>{e.observacao && <p className="break-words text-muted-foreground">{e.observacao}</p>}</li>)}</ol></details> : null}
    {podeResponder && <div className="flex flex-wrap gap-2">
      {papel === "transportadora" && <Button type="button" disabled={busy} onClick={() => void enviar(true)}>Aceitar contraproposta de {formatarMoeda(Math.round(Number(cotacao.valor) * 100))}</Button>}
      <Button type="button" variant="outline" disabled={busy} onClick={() => setEditando(v => !v)}>{editando ? "Fechar contraproposta" : "Fazer contraproposta"}</Button>
    </div>}
    {podeResponder && editando && <form onSubmit={e => { e.preventDefault(); void enviar(false); }}><fieldset disabled={busy} className="space-y-3">
      <div><Label htmlFor={`negociacao-valor-${cotacao.id}`}>Novo valor total do frete (R$)</Label><Input id={`negociacao-valor-${cotacao.id}`} inputMode="decimal" value={valor} onChange={e => setValor(e.target.value)} maxLength={18} placeholder="Ex.: 120,00" /></div>
      <div><Label htmlFor={`negociacao-prazo-${cotacao.id}`}>Prazo proposto (dias)</Label><Input id={`negociacao-prazo-${cotacao.id}`} inputMode="numeric" value={prazo} onChange={e => setPrazo(e.target.value)} maxLength={3} /></div>
      <div><Label htmlFor={`negociacao-nota-${cotacao.id}`}>Mensagem para a outra empresa</Label><Textarea id={`negociacao-nota-${cotacao.id}`} value={nota} onChange={e => setNota(e.target.value)} maxLength={500} /></div>
      <Button type="submit">{busy ? "Enviando…" : "Enviar contraproposta"}</Button>
    </fieldset></form>}
    {erro && <p role="alert" className="text-destructive">{erro}</p>}
  </section>;
}
