const etapas = [
  { titulo: "1. Pedido pago", texto: "O pagamento confirmado cria o rascunho da carga." },
  { titulo: "2. Conferência da geradora", texto: "Confira os dados ambientais e registre o responsável pela revisão." },
  { titulo: "3. Emissão e transporte", texto: "Com a integração autorizada, emita e imprima o PDF antes da coleta." },
];

export function OrientacaoMTR() {
  return <section aria-label="Como funciona o MTR" className="space-y-3">
    <details className="rounded-xl border p-3"><summary className="cursor-pointer text-sm font-medium">Como funciona</summary>
      <ol className="mt-3 grid gap-3 text-sm md:grid-cols-3">{etapas.map(({ titulo, texto }) => <li key={titulo}><strong className="block">{titulo}</strong><span className="mt-1 block text-muted-foreground">{texto}</span></li>)}</ol>
      <p className="mt-3 text-sm text-muted-foreground">Os MTRs desta tela são preparados para envio ao SIGOR de homologação. Revise e confirme o envio para obter o número do órgão. O recebimento comercial e a baixa ambiental são registrados separadamente.</p>
    </details>
  </section>;
}
