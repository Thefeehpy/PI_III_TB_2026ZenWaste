import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

export function PreferenciasFrete({ valor, alterarValor }: { valor: string; alterarValor: (valor: string) => void }) {
  return <section className="space-y-2 rounded-xl border border-primary/20 bg-primary/5 p-4">
    <Label htmlFor="freight-budget">Valor sugerido do frete (R$)</Label>
    <Input id="freight-budget" inputMode="decimal" maxLength={18} placeholder="Ex.: 150,00" value={valor} onChange={e => alterarValor(e.target.value)} aria-describedby="freight-budget-help" />
    <p id="freight-budget-help" className="text-xs text-muted-foreground">Todas as transportadoras ativas poderão enviar propostas após a confirmação da carga.</p>
  </section>;
}
