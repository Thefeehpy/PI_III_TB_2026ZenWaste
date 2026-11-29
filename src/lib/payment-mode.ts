/** O uso normal conecta à API. A demonstração offline exige escolha explícita. */
export function pagamentoIntegrado(): boolean {
  return import.meta.env.VITE_PAYMENT_MODE !== "demo";
}
