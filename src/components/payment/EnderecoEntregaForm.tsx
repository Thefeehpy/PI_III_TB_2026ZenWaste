import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Button } from "@/components/ui/button";
import { formatarCep } from "@/utils/cep";
import type { useEnderecoEntrega } from "@/hooks/use-endereco-entrega";

export function EnderecoEntregaForm({ consulta, mudou }: { consulta: ReturnType<typeof useEnderecoEntrega>; mudou: () => void }) {
  const { endereco: e, estado, erro, alterar } = consulta;
  return <div className="space-y-4 rounded-xl bg-muted/60 p-4">
    <div><Label htmlFor="shipping-cep">CEP de entrega</Label><Input id="shipping-cep" autoComplete="shipping postal-code" inputMode="numeric" maxLength={9} value={formatarCep(e.cep)} onChange={v => { alterar("cep",v.target.value); mudou(); }} placeholder="00000-000" /></div>
    {estado === "buscando" && <p role="status" className="text-sm text-muted-foreground">Buscando endereço pelo CEP…</p>}
    {erro && <div className="space-y-2 text-sm"><p role="status">{erro} Você pode conferir o CEP ou preencher o endereço abaixo.</p><Button type="button" size="sm" variant="outline" onClick={consulta.tentarNovamente}>Consultar CEP novamente</Button></div>}
    {e.cep.length === 8 && <>
      {e.city && <p className="text-sm"><strong>{e.street || "Informe a rua abaixo"}</strong>{e.neighborhood && ` · ${e.neighborhood}`}<span className="block text-muted-foreground">{e.city}/{e.state}</span></p>}
      <details key={`${e.cep}:${estado}`} open={estado === "parcial" || estado === "erro" ? true : undefined} className="rounded-lg border p-3"><summary className="cursor-pointer text-sm font-medium">Conferir ou corrigir endereço</summary><div className="mt-3 grid gap-3 sm:grid-cols-2">{([
        ["street", "Rua ou avenida", "address-line1", 90], ["neighborhood", "Bairro", "address-level3", 60], ["city", "Cidade", "address-level2", 60], ["state", "UF", "address-level1", 2],
      ] as const).map(([campo, rotulo, autocomplete, limite]) => <div key={campo}><Label htmlFor={`shipping-${campo}`}>{rotulo}</Label><Input id={`shipping-${campo}`} maxLength={limite} autoComplete={`shipping ${autocomplete}`} value={e[campo]} onChange={v => { alterar(campo, campo === "state" ? v.target.value.toUpperCase().replace(/[^A-Z]/g,"") : v.target.value); mudou(); }} /></div>)}</div></details>
      <div className="grid gap-3 sm:grid-cols-2"><div><Label htmlFor="shipping-number">Número</Label><Input id="shipping-number" autoComplete="shipping address-line2" maxLength={15} disabled={e.semNumero} value={e.number} onChange={v => { alterar("number",v.target.value); mudou(); }} /><label className="mt-2 flex items-center gap-2 text-xs"><input type="checkbox" checked={e.semNumero} onChange={v => { alterar("semNumero",v.target.checked); mudou(); }} />Endereço sem número</label></div><div><Label htmlFor="shipping-complement">Complemento (opcional)</Label><Input id="shipping-complement" maxLength={60} value={e.complement} onChange={v => { alterar("complement",v.target.value); mudou(); }} placeholder="Galpão, bloco, portaria…" /></div></div>
    </>}
  </div>;
}
