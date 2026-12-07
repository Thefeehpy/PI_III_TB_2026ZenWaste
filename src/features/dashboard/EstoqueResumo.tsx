import { useMemo, useState } from "react";
import { Boxes, Search } from "lucide-react";
import { Link } from "react-router-dom";
import { EstadoConsulta } from "@/components/EstadoConsulta";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { formatInventoryQuantity } from "@/lib/inventory";
import { formatMoney } from "@/lib/payment";
import { formatarMassa, type resumirEstoque } from "./estoque";

const normalizar = (valor: string) => valor.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLocaleLowerCase("pt-BR");

export function EstoqueResumo({ materiais, carregando, erro, atualizar }: {
  materiais: ReturnType<typeof resumirEstoque>["materiais"];
  carregando: boolean; erro: string | null; atualizar: () => void;
}) {
  const [busca, setBusca] = useState("");
  const visiveis = useMemo(() => materiais.filter(m => normalizar(`${m.nome} ${m.tipo}`).includes(normalizar(busca.trim()))), [materiais, busca]);
  const estimados = visiveis.filter(m => m.estimativa !== null);
  const total = estimados.reduce((soma, m) => soma + m.estimativa!, 0);
  const massa = estimados.reduce((soma, m) => soma + (m.massa ? m.quantidade : 0), 0);
  return <section aria-labelledby="estoque-material" className="min-w-0 rounded-[26px] border bg-card p-4 shadow-sm sm:p-5">
    <header className="mb-4 flex flex-wrap items-start justify-between gap-3">
      <div><h2 id="estoque-material" className="flex items-center gap-2.5 font-display text-lg font-semibold"><span className="flex size-9 items-center justify-center rounded-xl bg-primary/10 text-primary"><Boxes aria-hidden="true" className="size-5" /></span>Estoque por material</h2><p className="mt-1 text-xs leading-5 text-muted-foreground">Volume disponível e estimativa de venda.</p></div>
      <label className="relative min-w-0 flex-1 basis-full sm:basis-auto sm:max-w-56"><Search aria-hidden="true" className="absolute left-3 top-3 size-4 text-muted-foreground" /><Input aria-label="Buscar material no estoque" placeholder="Buscar material" className="rounded-xl pl-9" value={busca} onChange={e => setBusca(e.target.value)} /></label>
    </header>
    <EstadoConsulta carregando={carregando} erro={erro} tentarNovamente={atualizar} />
    {!carregando && !erro && <>
      <div role="region" aria-label="Materiais disponíveis em estoque" tabIndex={0} className="max-h-[22rem] overflow-auto overscroll-contain rounded-xl focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-ring">
        <table className="w-full table-fixed break-words text-sm" aria-describedby="estimativa-material"><colgroup><col className="w-[40%]" /><col className="w-[23%]" /><col className="w-[37%]" /></colgroup>
          <thead className="sticky top-0 z-10 bg-muted text-xs text-muted-foreground"><tr><th scope="col" className="px-2 py-3 text-left font-medium sm:px-3">Material</th><th scope="col" className="px-2 py-3 text-right font-medium sm:px-3">Disponível</th><th scope="col" className="px-2 py-3 text-right font-medium sm:px-3">Valor estimado</th></tr></thead>
          <tbody className="divide-y">{visiveis.map(m => <tr key={m.chave} className="transition-colors hover:bg-muted/40 motion-reduce:transition-none"><th scope="row" className="px-2 py-3 text-left font-medium sm:px-3">{m.nome}<span className="mt-0.5 block text-xs font-normal text-muted-foreground">{m.tipo}</span></th><td className="px-2 py-3 text-right tabular-nums sm:px-3">{m.massa ? formatarMassa(m.quantidade) : formatInventoryQuantity(m.quantidade, m.unidade)}</td><td className="px-2 py-3 text-right tabular-nums sm:px-3">{m.estimativa === null ? "Sem estimativa" : formatMoney(m.estimativa)}</td></tr>)}</tbody>
          {estimados.length > 0 && <tfoot className="sticky bottom-0 border-t bg-accent text-accent-foreground"><tr><th scope="row" className="px-2 py-3 text-left font-semibold sm:px-3">{busca.trim() ? "Subtotal da busca" : "Total estimado"}</th><td className="px-2 py-3 text-right font-semibold tabular-nums sm:px-3">{formatarMassa(massa)}</td><td className="px-2 py-3 text-right font-semibold tabular-nums sm:px-3">{formatMoney(total)}</td></tr></tfoot>}
        </table>
        {!visiveis.length && <p className="py-8 text-center text-sm text-muted-foreground">{materiais.length ? "Nenhum material corresponde à busca." : "Nenhum material cadastrado no estoque."}</p>}
      </div>
    </>}
    <footer className="mt-3 flex flex-wrap items-center justify-between gap-2"><p id="estimativa-material" className="text-xs leading-5 text-muted-foreground">Estimativa demonstrativa; não representa uma oferta.{materiais.some(m => m.estimativa === null) && " Itens sem estimativa não entram no total."}</p><Button asChild variant="link" className="h-auto px-0"><Link to="/dashboard/inventory">Ver estoque completo</Link></Button></footer>
  </section>;
}
