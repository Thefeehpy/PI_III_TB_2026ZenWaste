import { useEffect, useId, useState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { requisitar } from "@/services/cliente-http";
import type { ItemCatalogo } from "./servico";

export function SeletorCodigoSIGOR({ idManifesto, unidade, operacao, parametro, nome, valor, descricao, selecionar, manual }: {
  idManifesto: string; unidade: string; operacao: string; parametro?: string; nome: string; valor: string; descricao: string;
  selecionar: (item: ItemCatalogo, fonte: string) => void; manual: React.ReactNode;
}) {
  const id = useId(); const [itens, setItens] = useState<ItemCatalogo[]>([]);
  const [fonte, setFonte] = useState(""); const [erro, setErro] = useState(""); const [busy, setBusy] = useState(false);
  const [buscar, setBuscar] = useState(""); const [retry, setRetry] = useState(0);
  const dependente = ["classes-por-residuo", "acondicionamentos-por-estado"].includes(operacao);
  useEffect(() => {
    const c = new AbortController(); setItens([]); setErro(""); setFonte("");
    if (!unidade || (dependente && !parametro)) { setBusy(false); return () => c.abort(); }
    setBusy(true);
    const q = parametro ? `?parametro=${encodeURIComponent(parametro)}` : "";
    void requisitar<{itens:ItemCatalogo[];fonte:string;ambiente:string}>(`/mtr/sigor/rascunhos/${encodeURIComponent(idManifesto)}/catalogos/${operacao}/${q}`, {signal:c.signal})
      .then(v => { if (c.signal.aborted) return;
        if (v.ambiente !== "HOMOLOGACAO" || !Array.isArray(v.itens) || typeof v.fonte !== "string" || !v.itens.every(i => Number.isSafeInteger(i.codigo) && Number(i.codigo)>0 && typeof i.descricao === "string")) throw new Error("Catálogo incompatível.");
        setItens(v.itens); setFonte(v.fonte);
      }).catch(e => { if (!c.signal.aborted) setErro(e instanceof Error ? e.message : "Catálogo indisponível."); })
      .finally(() => { if (!c.signal.aborted) setBusy(false); });
    return () => c.abort();
  }, [idManifesto, unidade, operacao, parametro, dependente, retry]);
  const visiveis = itens.filter(i => `${i.codigo} ${i.descricao}`.toLocaleLowerCase().includes(buscar.toLocaleLowerCase()));
  return <div className="min-w-0 space-y-2"><label htmlFor={id} className="text-sm font-medium">{nome}</label>
    <select id={id} disabled={busy || !itens.length} className="h-11 w-full rounded-lg border bg-background px-3 text-sm" value={valor} onChange={e => { const item=itens.find(i=>String(i.codigo)===e.target.value); if(item) selecionar(item,fonte); }}>
      <option value="">{busy ? "Consultando SIGOR…" : "Selecione código e descrição"}</option>
      {valor && !visiveis.some(i=>String(i.codigo)===valor) && <option value={valor}>{valor} — {descricao || "Referência informada"}</option>}
      {visiveis.map(i=><option key={i.codigo} value={String(i.codigo)}>{i.codigo} — {i.descricao}</option>)}
    </select>
    {itens.length>8 && <Input aria-label={`Pesquisar ${nome}`} placeholder="Pesquisar código ou descrição" value={buscar} onChange={e=>setBuscar(e.target.value)} />}
    {descricao && <p className="text-xs text-muted-foreground">Descrição: {descricao}</p>}
    {!unidade && <p className="text-xs text-muted-foreground">Informe a unidade da geradora e salve os dados para consultar o SIGOR.</p>}
    {unidade && dependente && !parametro && <p className="text-xs text-muted-foreground">{operacao==='classes-por-residuo' ? 'Selecione primeiro o resíduo.' : 'Selecione primeiro o estado físico.'}</p>}
    {erro && <p role="alert" className="text-xs text-destructive">{erro} <Button type="button" variant="link" className="h-auto p-0 text-xs" onClick={()=>setRetry(x=>x+1)}>Consultar novamente</Button></p>}
    <details className="rounded-lg border p-3"><summary className="cursor-pointer text-xs text-muted-foreground">Conferir código e fonte</summary><div className="mt-3 space-y-2">{manual}{fonte && <p className="text-xs text-muted-foreground">{fonte}</p>}</div></details>
  </div>;
}
