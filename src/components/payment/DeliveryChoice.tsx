import { MapPin, Truck } from "lucide-react";
import { PaymentPanel } from "./CheckoutUI";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { EnderecoEntregaForm } from "./EnderecoEntregaForm";
import type { useEnderecoEntrega } from "@/hooks/use-endereco-entrega";
import { hojeLocal } from "@/lib/endereco-entrega";

export function DeliveryChoice({ value, location, onChange, consulta, mudouEndereco, pickupDate, onPickupDate }: {
  value: "pickup" | "quote" | null; location: string;
  onChange: (value: "pickup" | "quote") => void;
  consulta: ReturnType<typeof useEnderecoEntrega>; mudouEndereco: () => void;
  pickupDate: string; onPickupDate: (value: string) => void;
}) {
  return <PaymentPanel title="Como você quer receber o material?" icon={<Truck className="h-5 w-5" />}>
    <fieldset className="space-y-4">
      <legend className="sr-only">Modalidade de entrega</legend>
      <div className="grid gap-3 sm:grid-cols-2">{([
        ["pickup", "Retirada no local", "Você retira na data aprovada pela vendedora.", MapPin],
        ["quote", "Cotar transporte antes de pagar", "Sugira um valor e receba propostas.", Truck],
      ] as const).map(([id, title, description, Icon]) => <label key={id} className={`flex cursor-pointer gap-3 rounded-2xl border p-4 transition-colors ${value === id ? "border-primary bg-primary/10 ring-1 ring-primary" : "border-border hover:border-primary/50"}`}>
        <input id={`delivery-${id}`} type="radio" name="delivery" value={id} aria-label={title} checked={value === id} onChange={() => onChange(id)} className="mt-1 h-4 w-4 shrink-0 accent-[hsl(var(--primary))]" />
        <span><Icon className="mb-2 h-5 w-5 text-primary" aria-hidden="true" /><strong className="block text-sm">{title}</strong><span className="mt-2 block text-xs leading-relaxed text-muted-foreground">{description}</span></span>
      </label>)}</div>
      {value === "pickup" && <div className="space-y-3 rounded-xl bg-muted/60 p-4"><p className="text-sm">Retirada: <strong>{location}</strong>.</p><div><Label htmlFor="pickup-date">Dia proposto para a coleta</Label><Input id="pickup-date" type="date" min={hojeLocal()} value={pickupDate} onChange={e => onPickupDate(e.target.value)} required /></div><p className="text-xs text-muted-foreground">O pagamento é liberado após a aprovação da data.</p></div>}
      {value === "quote" && <EnderecoEntregaForm consulta={consulta} mudou={mudouEndereco} />}
      {!value && <p className="text-sm font-medium text-primary">Retirada ou cotação de frete? Selecione acima para continuar.</p>}
    </fieldset>
  </PaymentPanel>;
}
