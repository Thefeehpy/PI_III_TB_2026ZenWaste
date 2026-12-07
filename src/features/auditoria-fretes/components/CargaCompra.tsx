import { useState } from "react";
import { Link } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { baixarDocumentoMTR } from "@/features/mtr/documento";
import { BaixaAmbiental } from "@/features/mtr/BaixaAmbiental";
import type { FreteDetalheDTO } from "../tipos-api";
import type { ServicoHttpAuditoriaFretes } from "../servico-http-auditoria-fretes";

type Carga = Parameters<ServicoHttpAuditoriaFretes["confirmarCarga"]>[1];
export function CargaCompra({ frete, busy, salvar, recusar }: {
  frete: FreteDetalheDTO; busy: boolean; salvar: (carga: Carga) => void; recusar: (motivo: string) => void;
}) {
  const [origem, setOrigem] = useState("");
  const [peso, setPeso] = useState("");
  const [recusando, setRecusando] = useState(false);
  const [motivo, setMotivo] = useState("");
  const t = frete.contratacao_compra;
  if (!t) return null;
  const faltaOrigem = !frete.origem.trim() || frete.origem === "A confirmar pela vendedora";
  const faltaPeso = !(Number(frete.peso_toneladas) > 0) && !["kg", "t"].includes(frete.unidade.trim().toLowerCase());
  const aguardando = t.situacao === "aguardando_carga" && new Date(t.expira_em).getTime() > Date.now();
  return <section aria-label="Confirmação da carga" className="space-y-4 rounded-2xl border border-primary/20 bg-primary/5 p-5">
    <h3 className="font-semibold">{aguardando ? "Confira os dados da carga" : "Acompanhamento do transporte"}</h3>
    {aguardando ? <dl className="grid gap-3 text-sm sm:grid-cols-2">
      {[["Material solicitado", `${frete.material} · ${frete.quantidade.replace(".", ",")} ${frete.unidade}`], ["Compradora", frete.cliente], ["Endereço de coleta", frete.origem], ["Destino", frete.destino]].map(([rotulo, valor]) => <div key={rotulo} className="min-w-0 rounded-xl border bg-card/60 px-3 py-2.5"><dt className="text-xs text-muted-foreground">{rotulo}</dt><dd className="mt-1 break-words font-medium">{valor || "A confirmar"}</dd></div>)}
    </dl> : <p className="text-sm">{frete.material} · {frete.quantidade} {frete.unidade}</p>}
    {aguardando && <p className="text-xs leading-5 text-muted-foreground">A aprovação abre a cotação às transportadoras. O transporte será contratado após as próximas etapas.</p>}
    {frete.permissoes.gerenciar && aguardando && <>
      {!recusando ? <form onSubmit={e => { e.preventDefault(); salvar({ ...(faltaOrigem ? { origem } : {}), ...(faltaPeso ? { peso_toneladas: peso } : {}) }); }}>
        <fieldset disabled={busy} className="space-y-3">
          {faltaOrigem && <div><Label htmlFor="carga-origem">Endereço de coleta</Label><Input id="carga-origem" required maxLength={255} value={origem} onChange={e => setOrigem(e.target.value)} /></div>}
          {faltaPeso && <div><Label htmlFor="carga-peso">Peso total (toneladas)</Label><Input id="carga-peso" type="number" min="0.001" step="0.001" required value={peso} onChange={e => setPeso(e.target.value)} /></div>}
          <div className="flex flex-wrap justify-end gap-2"><Button type="button" variant="outline" onClick={() => setRecusando(true)}>Recusar carga</Button><Button type="submit">{busy ? "Aprovando…" : "Aprovar e abrir cotação"}</Button></div>
        </fieldset>
      </form> : <form onSubmit={e => { e.preventDefault(); if (motivo.trim()) recusar(motivo.trim()); }}><fieldset disabled={busy} className="space-y-3">
        <Label htmlFor="recusa-carga">Motivo da recusa</Label><Textarea id="recusa-carga" required maxLength={500} value={motivo} onChange={e => setMotivo(e.target.value)} />
        <div className="flex flex-wrap gap-2"><Button type="submit" variant="destructive">Confirmar recusa</Button><Button type="button" variant="outline" onClick={() => setRecusando(false)}>Voltar</Button></div>
      </fieldset></form>}
    </>}
    {!aguardando && <p className="text-sm text-muted-foreground">{({ aguardando_carga: "Prazo da reserva encerrado.", cotando: "Recebendo propostas das transportadoras.", aguardando_pagamento: "Aguardando pagamento da compradora.", contratado: "Transporte contratado.", cancelado: "Solicitação encerrada." } as Record<string, string>)[t.situacao]}</p>}
    {t.motivo_recusa_carga && <p className="text-sm">Recusa: {t.motivo_recusa_carga}</p>}
    <DocumentosAmbientaisCarga frete={frete} />
  </section>;
}

export function DocumentosAmbientaisCarga({ frete }: { frete: FreteDetalheDTO }) {
  const [erro, setErro] = useState("");
  const mtr = frete.contratacao_compra?.mtr;
  if (!mtr) return null;
  return <div className="space-y-3">
    <div className="flex flex-wrap gap-2">
      {mtr.draftId && frete.permissoes.gerenciar && <Button asChild variant="outline"><Link to={`/dashboard/mtr?rascunho=${mtr.draftId}`}>Revisar MTR</Link></Button>}
      {mtr.documentAvailable && <Button variant="outline" onClick={() => void baixarDocumentoMTR(frete.id).catch(e => setErro(e.message))}>Baixar MTR</Button>}
    </div>
    {erro && <p role="alert">{erro}</p>}
    <BaixaAmbiental frete={frete} />
  </div>;
}
