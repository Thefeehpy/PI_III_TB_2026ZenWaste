import { SolicitacoesColetaVendedora } from "@/features/retirada/AgendamentoColeta";

export default function Coletas() {
  return (
    <div className="mx-auto max-w-[1600px] space-y-6">
      <h2 className="text-2xl font-semibold tracking-tight sm:text-3xl">Coletas</h2>
      <SolicitacoesColetaVendedora />
    </div>
  );
}
