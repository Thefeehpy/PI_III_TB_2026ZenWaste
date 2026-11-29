import { useState } from "react";
import { Button } from "@/components/ui/button";
import { SeletorEmpresaFrete } from "./SeletorEmpresaFrete";
import type { EmpresaFreteDTO, FreteDetalheDTO, ListaEmpresasFreteDTO } from "../tipos-api";

export function ConvitesFrete({ frete, podeConvidar, executando, consultar, enviar }: {
  frete: FreteDetalheDTO; podeConvidar: boolean; executando: boolean;
  consultar: (busca?: string, sinal?: AbortSignal, pagina?: number) => Promise<ListaEmpresasFreteDTO>;
  enviar: (ids: number[]) => Promise<FreteDetalheDTO | null>;
}) {
  const [selecionadas, selecionar] = useState<EmpresaFreteDTO[]>([]);
  const [aviso, avisar] = useState("");
  const convites = frete.convites ?? [];
  const aguardandoCarga = frete.contratacao_compra?.situacao === "aguardando_carga";
  return <section aria-label="Convites de cotação" className="space-y-4 rounded-2xl border border-primary/20 bg-primary/5 p-4">
    <h3 className="font-semibold">Convites para transportadoras</h3>
    <p className="text-sm text-muted-foreground">As empresas convidadas recebem a oportunidade no portal da transportadora. A contratação depende da sua aprovação da cotação.</p>
    {aguardandoCarga && <p className="rounded-xl bg-muted/60 p-3 text-sm">Prepare os convites agora. As oportunidades serão liberadas automaticamente para as selecionadas quando a vendedora confirmar a carga.</p>}
    {convites.length ? <ul className="space-y-2 text-sm">{convites.map(c => <li key={c.id}>
      <strong>{c.transportadora.razao_social}</strong> · {frete.cotacoes.some(q => q.transportadora.id === c.transportadora.id) ? "Cotação recebida" : aguardandoCarga ? "Convite preparado · aguardando carga" : "Oportunidade disponível"}
    </li>)}</ul> : <p className="text-sm">Nenhuma transportadora convidada.</p>}
    {podeConvidar && <fieldset disabled={executando} className="space-y-3">
      <SeletorEmpresaFrete rotulo="Transportadora para convidar" placeholder="Pesquise e selecione uma transportadora" obrigatorio={false} valor="" consultar={consultar}
        aoAlterar={(id, nome) => {
          if (!id) return;
          if (convites.some(c => c.transportadora.id === Number(id)) || selecionadas.some(c => c.id === Number(id))) { avisar("Esta transportadora já foi convidada ou está selecionada."); return; }
          if (Number(id) === frete.empresa_vendedora.id || Number(id) === frete.empresa_compradora.id) { avisar("Selecione uma transportadora que não seja parte comercial deste frete."); return; }
          if (selecionadas.length >= 50) { avisar("Selecione até 50 transportadoras por envio."); return; }
          selecionar(atuais => [...atuais, { id: Number(id), razao_social: nome || id }]); avisar("");
        }} />
      {selecionadas.length > 0 && <ul className="space-y-2">{selecionadas.map(c => <li key={c.id} className="flex items-center justify-between gap-2 text-sm">
        {c.razao_social}<Button type="button" variant="ghost" onClick={() => selecionar(atuais => atuais.filter(item => item.id !== c.id))} aria-label={`Remover ${c.razao_social}`}>Remover</Button>
      </li>)}</ul>}
      <Button type="button" disabled={executando || !selecionadas.length} onClick={async () => {
        avisar("");
        if (await enviar(selecionadas.map(c => c.id))) { selecionar([]); avisar(aguardandoCarga ? "Convites preparados. A liberação será automática após a confirmação da carga." : "Convites confirmados. As oportunidades estão disponíveis no portal das transportadoras."); }
      }}>{executando ? "Enviando…" : "Enviar convites"}</Button>
    </fieldset>}
    {aviso && <p role="status" className="text-sm">{aviso}</p>}
  </section>;
}
