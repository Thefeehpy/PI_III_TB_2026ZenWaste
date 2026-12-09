import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogFooter } from "@/components/ui/dialog";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { operacionalMTR as api } from "./operacional-api";
import { rotuloItemMTR } from "./painel-api";
import type { ConsultaPainelMTR, ItemPainelMTR, PainelMTR, SecaoMTR } from "./painel-api";

export function FilaMTR({ reload, bloqueado, abrir, excluir, prepararRetirada }: {
  reload: number; bloqueado: boolean; abrir: (id: string) => void; excluir: (item: ItemPainelMTR) => void;
  prepararRetirada?: (pedidoId: string) => void;
}) {
  const [consulta, setConsulta] = useState<ConsultaPainelMTR>({ secao: "cargas", pagina: 1, busca: "" });
  const [termo, setTermo] = useState("");
  const [filtros, setFiltros] = useState({ operacao: "", situacao: "", de: "", ate: "" });
  const [lista, setLista] = useState<PainelMTR | null>(null);
  const [carregando, setCarregando] = useState(true);
  const [erro, setErro] = useState("");
  const [retry, setRetry] = useState(0);
  const [remover, setRemover] = useState<ItemPainelMTR | null>(null);
  useEffect(() => { setConsulta(c => c.pagina === 1 ? c : { ...c, pagina: 1 }); }, [reload]);
  useEffect(() => {
    const c = new AbortController(); setCarregando(true); setLista(null); setErro("");
    void api.painel(consulta, c.signal).then(v => { if (!c.signal.aborted) setLista(v); })
      .catch(e => { if (!c.signal.aborted) setErro(e instanceof Error ? e.message : "Não foi possível consultar os MTRs."); })
      .finally(() => { if (!c.signal.aborted) setCarregando(false); });
    return () => c.abort();
  }, [consulta, reload, retry]);
  const contagens = lista?.contagens;
  function trocar(valor: string) { setTermo(""); setFiltros({ operacao: "", situacao: "", de: "", ate: "" }); setLista(null); setConsulta({ secao: valor as SecaoMTR, pagina: 1, busca: "" }); }
  return <>
    <Tabs value={consulta.secao} onValueChange={trocar} className="space-y-4">
      <TabsList aria-label="Organização dos MTRs" className="grid h-auto w-full grid-cols-3 gap-1 rounded-xl p-1">
        {([["cargas", "Cargas pendentes", contagens ? contagens.aguardando_emissao + contagens.aguardando_pagamento : null], ["rascunhos", "A enviar", contagens?.rascunhos], ["historico", "Histórico", contagens?.historico]] as const).map(([id, nome, total]) =>
          <TabsTrigger key={id} disabled={bloqueado} value={id} className="h-auto min-h-11 whitespace-normal rounded-lg px-2 py-2">{nome}{total != null && <span aria-label={`${total} registros`} className="ml-2 text-xs opacity-70">{total}</span>}</TabsTrigger>)}
      </TabsList>
      <TabsContent value={consulta.secao}>
        <Card className="rounded-2xl"><CardHeader className="gap-3"><div className="flex flex-wrap items-center justify-between gap-3">
          <CardTitle className="text-xl">{consulta.secao === "cargas" ? "Cargas para preparar o MTR" : consulta.secao === "rascunhos" ? "MTRs a enviar à homologação" : "Histórico de MTRs"}</CardTitle>
          <Button variant="outline" disabled={carregando || bloqueado} onClick={() => setRetry(v => v + 1)}>Atualizar lista</Button>
        </div>
        {consulta.secao === "cargas" && contagens && <p className="text-sm text-muted-foreground">{contagens.aguardando_pagamento} aguardando pagamento · {contagens.aguardando_emissao} aguardando emissão</p>}
        <form onSubmit={e => { e.preventDefault(); setConsulta(c => ({ ...c, ...filtros, pagina: 1, busca: termo.trim() })); }} className="grid grid-cols-2 gap-2 sm:grid-cols-4">
          <label className="col-span-2 min-w-0 sm:col-span-3"><span className="sr-only">Buscar MTR ou pedido</span><Input value={termo} onChange={e => setTermo(e.target.value)} maxLength={100} placeholder="Pedido ou resíduo" /></label>
          <Button type="submit" variant="outline" disabled={bloqueado}>Buscar</Button>
          <label className="text-sm">Operação<select value={filtros.operacao} onChange={e => setFiltros(f => ({ ...f, operacao: e.target.value }))} className="h-10 w-full rounded-md border bg-background px-2">
            <option value="">Todas</option><option value="independente">Independente</option><option value="frete">Com frete</option>
          </select></label>
          <label className="text-sm">Situação<select value={filtros.situacao} onChange={e => setFiltros(f => ({ ...f, situacao: e.target.value }))} className="h-10 w-full rounded-md border bg-background px-2">
            <option value="">Todas</option>
            {consulta.secao === "cargas" ? <><option value="pagamento">Pagamento pendente</option><option value="emissao">Emissão pendente</option></> :
              consulta.secao === "rascunhos" ? <option value="rascunho">Rascunho</option> : <>
              <option value="confirmada">Emissão confirmada</option><option value="indeterminada">Emissão inconclusiva</option>
              <option value="rejeitada">Emissão rejeitada</option><option value="preparada">Preparada</option></>}
          </select></label>
          <label className="min-w-0 text-sm">Atualizado de<Input type="date" value={filtros.de} max={filtros.ate || undefined} onChange={e => setFiltros(f => ({ ...f, de: e.target.value }))} /></label>
          <label className="min-w-0 text-sm">Atualizado até<Input type="date" value={filtros.ate} min={filtros.de || undefined} onChange={e => setFiltros(f => ({ ...f, ate: e.target.value }))} /></label>
        </form></CardHeader><CardContent className="space-y-3">
          {carregando && <p role="status" className="text-sm text-muted-foreground">Carregando manifestos…</p>}
          {erro && <p role="alert" className="text-sm text-destructive">{erro} <Button variant="outline" onClick={() => { setConsulta(c => c.pagina > 1 ? { ...c, pagina: 1 } : c); setRetry(v => v + 1); }}>Tentar novamente</Button></p>}
          {lista?.resultados.length === 0 && <div className="space-y-3 rounded-xl bg-muted/40 p-5"><p className="font-medium">{(consulta.busca || consulta.operacao || consulta.situacao || consulta.de || consulta.ate) ? "Nenhum MTR encontrado pelos filtros." : consulta.secao === "cargas" ? "Nenhuma carga aguardando MTR." : consulta.secao === "rascunhos" ? "Nenhum MTR aguardando preparação para envio." : "Nenhum MTR no histórico."}</p>
            {consulta.secao === "cargas" && !consulta.busca && <><p className="text-sm text-muted-foreground">Os pedidos aparecem após a escolha do frete pela compradora.</p><a href="/dashboard/freight-audit" className="inline-flex text-sm font-medium text-primary underline underline-offset-4">Acompanhar pedidos e fretes</a></>}
          </div>}
          {lista?.resultados.map(item => <article key={item.id} className="flex flex-col gap-4 rounded-xl border p-4 sm:flex-row sm:flex-wrap sm:items-center sm:justify-between">
            <div className="min-w-0 flex-1 space-y-1"><div className="flex flex-wrap items-center gap-2"><h3 className="break-words font-semibold">{item.referencia}</h3>
              <Badge variant="outline">{rotuloItemMTR(item)}</Badge><Badge variant="secondary">{item.retirada_propria ? "Retirada pela compradora" : item.frete_id ? "Com frete" : "Independente"}</Badge></div>
              <p className="break-words text-sm">{item.material}{item.quantidade && ` · ${item.quantidade} ${item.unidade}`}</p>
              {(item.compradora || item.transportadora) && <p className="text-sm text-muted-foreground">{[item.compradora, item.transportadora].filter(Boolean).join(" · ")}</p>}
              {item.processamento === "INDETERMINADA" && <p className="text-sm text-destructive">Resultado incerto. Consulte o envio original.</p>}
              {item.processamento === "REJEITADA" && <p className="text-sm text-destructive">{item.simulado ? "Simulação rejeitada" : "Emissão rejeitada"}</p>}
              {item.simulado && item.processamento === "CONFIRMADA" && item.situacao === "aguardando_emissao" && <p className="text-sm text-muted-foreground">Simulação concluída. Emissão oficial pendente.</p>}
            </div>
            <div className="flex flex-wrap gap-2">
              {item.rascunho_id ? <Button variant={item.situacao === "aguardando_emissao" ? "default" : "outline"} disabled={bloqueado} onClick={() => abrir(item.rascunho_id!)}>{item.situacao === "aguardando_emissao" ? "Conferir MTR" : "Abrir MTR"}</Button>
                : item.pedido_id && prepararRetirada ? <Button disabled={bloqueado} onClick={() => prepararRetirada(item.pedido_id!)}>Preparar MTR da retirada</Button> : item.frete_id && <Button asChild variant="outline"><Link to={`/dashboard/freight-audit?frete=${item.frete_id}`}>Ver frete</Link></Button>}
              {item.pode_excluir && <Button variant="outline" disabled={bloqueado} aria-label={`Excluir rascunho ${item.referencia}`} onClick={() => setRemover(item)}><Trash2 aria-hidden="true" className="h-4 w-4" /></Button>}
            </div>
          </article>)}
          {lista && <nav aria-label="Paginação dos MTRs" className="flex flex-wrap items-center justify-between gap-3 pt-3"><Button variant="outline" disabled={carregando || bloqueado || lista.paginacao.pagina <= 1} onClick={() => setConsulta(c => ({ ...c, pagina: c.pagina - 1 }))}>Anterior</Button><span className="text-sm text-muted-foreground">Página {lista.paginacao.pagina} de {lista.paginacao.total_paginas} · {lista.paginacao.total} registro(s)</span><Button variant="outline" disabled={carregando || bloqueado || lista.paginacao.pagina >= lista.paginacao.total_paginas} onClick={() => setConsulta(c => ({ ...c, pagina: c.pagina + 1 }))}>Próxima</Button></nav>}
        </CardContent></Card>
      </TabsContent>
    </Tabs>
    <Dialog open={!!remover} onOpenChange={v => { if (!v && !bloqueado) setRemover(null); }}><DialogContent className="sm:max-w-md"><DialogHeader><DialogTitle>Excluir rascunho de teste?</DialogTitle><DialogDescription>O rascunho {remover?.referencia} sairá da lista. O histórico ficará preservado.</DialogDescription></DialogHeader><DialogFooter><Button variant="outline" disabled={bloqueado} onClick={() => setRemover(null)}>Voltar</Button><Button variant="destructive" disabled={bloqueado} onClick={() => { if (remover) { excluir(remover); setRemover(null); } }}>Excluir rascunho</Button></DialogFooter></DialogContent></Dialog>
  </>;
}
