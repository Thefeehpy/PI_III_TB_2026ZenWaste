import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Building2, FileCheck2, MapPin, Truck } from "lucide-react";
import { requisitar } from "@/services/cliente-http";
import { Button } from "@/components/ui/button";
import { apresentarMedida, apresentarTitulo } from "@/features/auditoria-fretes/apresentacao-api";
import type { FreteDetalheDTO } from "@/features/auditoria-fretes/tipos-api";
import type { ManifestoOperacional } from "./operacional-api";

export function ParticipantesAmbientaisMTR({ manifesto }: { manifesto: ManifestoOperacional }) {
  const mascara = (v: unknown) => typeof v === "string" && /^\d{14}$/.test(v) ? `${v.slice(0, 2)}.***.***/****-${v.slice(-2)}` : "Documento a conferir";
  return <aside className="min-w-0 space-y-5 rounded-2xl border bg-card p-5 md:p-6"><div><h2 className="text-2xl font-semibold">Participantes ambientais</h2><p className="mt-2 text-sm text-muted-foreground">Confira os vínculos desta operação.</p></div>
    {([["gerador", "Geradora", Building2], ["transportador", "Transportadora", Truck], ["destinador", "Destinadora", FileCheck2]] as const).map(([prefixo, nome, Icon]) => <div key={prefixo} className="flex gap-3 border-t pt-4 text-sm"><Icon className="mt-1 size-5 shrink-0 text-primary" /><div className="min-w-0"><h3 className="font-medium">{nome}</h3><p className="mt-1">{mascara(manifesto.dados[`${prefixo}_cnpj`])}</p><p className="mt-1 text-xs text-muted-foreground">{manifesto.dados[`${prefixo}_unidade`] ? `Unidade informada: ${manifesto.dados[`${prefixo}_unidade`]}` : "Unidade pendente"}</p></div></div>)}
    <div className="rounded-xl border border-warning/40 bg-warning/10 p-4 text-sm"><h3 className="font-semibold">Antes de emitir</h3><p className="mt-2 leading-6">Confira unidades, perfis ambientais e a autorização individual. Os papéis comerciais não comprovam habilitação ambiental.</p></div>
  </aside>;
}

export function ConferirOperacaoMTR({ manifesto, bloqueado, continuar }: {
  manifesto: ManifestoOperacional; bloqueado: boolean; continuar: () => void;
}) {
  const [frete, setFrete] = useState<FreteDetalheDTO | null>(null);
  const [erro, setErro] = useState("");
  const [retry, setRetry] = useState(0);
  const [carregando, setCarregando] = useState(!!manifesto.frete_id);
  useEffect(() => {
    setFrete(null); setErro("");
    if (!manifesto.frete_id) { setCarregando(false); return; }
    const c = new AbortController(); setCarregando(true);
    void requisitar<FreteDetalheDTO>(`/fretes/${encodeURIComponent(manifesto.frete_id)}/`, { signal: c.signal }).then(v => {
      if (c.signal.aborted) return;
      if (!v || v.id !== manifesto.frete_id || ![v.material, v.quantidade, v.unidade, v.origem, v.destino, v.cliente].every(x => typeof x === "string")) throw new Error();
      setFrete(v);
    }).catch(() => { if (!c.signal.aborted) setErro("Não foi possível consultar os dados comerciais da operação."); })
      .finally(() => { if (!c.signal.aborted) setCarregando(false); });
    return () => c.abort();
  }, [manifesto.frete_id, retry]);
  return <div className="grid items-start gap-5 lg:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]">
    <section aria-labelledby="conferir-operacao-titulo" className="min-w-0 space-y-5 rounded-2xl border bg-card p-5 md:p-6"><div><h2 id="conferir-operacao-titulo" className="text-2xl font-semibold">Confira os dados da operação</h2><p className="mt-2 text-sm text-muted-foreground">{manifesto.frete_id ? "Informações atuais do pedido e do transporte para conferência." : "Operação de homologação independente de uma compra."}</p></div>
      <div className="flex items-center gap-3 rounded-xl border bg-primary/5 p-4"><FileCheck2 className="size-5 shrink-0 text-primary" /><p className="min-w-0 break-words font-medium">{frete ? apresentarTitulo(frete) : manifesto.frete_id ? "Manifesto vinculado a frete" : "Manifesto de homologação independente"}</p></div>
      {carregando && <p role="status" className="text-sm text-muted-foreground">Consultando operação…</p>}
      {erro && <p role="alert" className="text-sm">{erro}<Button variant="link" disabled={bloqueado || carregando} onClick={() => setRetry(v => v + 1)}>Tentar novamente</Button></p>}
      {frete && <><dl className="divide-y text-sm">{[["Material", frete.material], ["Quantidade comercial", apresentarMedida(frete.quantidade, frete.unidade)], ["Compradora", frete.cliente], ["Transportadora", frete.transportadora?.razao_social || "A confirmar"]].map(([rotulo, valor]) => <div key={rotulo} className="grid grid-cols-2 gap-4 py-3"><dt className="text-muted-foreground">{rotulo}</dt><dd className="break-words font-semibold">{valor}</dd></div>)}</dl><section className="space-y-4 border-t pt-4"><h3 className="font-semibold">Rota do transporte</h3><dl className="grid gap-4 sm:grid-cols-2">{[["Coleta", frete.origem], ["Entrega", frete.destino]].map(([rotulo, valor]) => <div key={rotulo} className="flex gap-3"><MapPin className="size-5 shrink-0 text-primary" /><div className="min-w-0"><dt className="text-xs text-muted-foreground">{rotulo}</dt><dd className="mt-1 break-words text-sm">{valor || "Endereço a confirmar"}</dd></div></div>)}</dl></section><p className="text-xs leading-5 text-muted-foreground">Os dados comerciais são apenas para conferência. Esta consulta não altera o snapshot do manifesto.</p></>}
      {!manifesto.frete_id && <div className="space-y-2 text-sm"><p className="font-medium">{manifesto.empresa.razao_social}</p><p className="text-muted-foreground">Este cenário não possui pedido, transportadora contratada ou rota comercial. Confira separadamente os três papéis ambientais.</p></div>}
      <div className="flex flex-col gap-3 border-t pt-5 sm:flex-row sm:items-center sm:justify-between">{frete?.pedido_id ? <Button asChild variant="link" className="px-0"><Link to={`/orders/${frete.pedido_id}`}>Ver pedido</Link></Button> : <span className="text-xs text-muted-foreground">Dados ambientais serão conferidos na próxima etapa.</span>}<Button disabled={bloqueado || carregando || (!!manifesto.frete_id && !frete)} onClick={continuar}>Continuar para dados ambientais</Button></div>
    </section>
    <ParticipantesAmbientaisMTR manifesto={manifesto} />
  </div>;
}
