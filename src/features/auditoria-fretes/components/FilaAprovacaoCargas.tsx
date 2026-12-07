import { ChevronDown } from "lucide-react";
import { Button } from "@/components/ui/button";
import { CargaCompra } from "./CargaCompra";
import { apresentarMedida, apresentarTitulo } from "../apresentacao-api";
import { prazoCarga } from "../aprovacao-cargas";
import type { usePainelAuditoriaIntegrada } from "../use-painel-auditoria-integrada";
import type { FreteDTO } from "../tipos-api";
import type { ServicoHttpAuditoriaFretes } from "../servico-http-auditoria-fretes";

export type ConfirmarCarga = (id: string, carga: Parameters<ServicoHttpAuditoriaFretes["confirmarCarga"]>[1]) => void;
export type RecusarCarga = (id: string, motivo: string) => void;
const grade = "grid grid-cols-2 items-center gap-3 lg:grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)_minmax(0,0.65fr)_minmax(0,1.6fr)_minmax(0,0.9fr)_20px]";

export function FilaAprovacaoCargas({ painel, registros, agora, confirmar, recusar }: {
  painel: ReturnType<typeof usePainelAuditoriaIntegrada>; registros: FreteDTO[]; agora: number; confirmar: ConfirmarCarga; recusar: RecusarCarga;
}) {
  const { dados } = painel;
  return <div className="space-y-1">
    <div aria-hidden="true" className={`${grade} hidden rounded-xl bg-muted px-3 py-3 text-xs text-muted-foreground lg:grid`}><span>Pedido / material</span><span>Compradora</span><span>Quantidade</span><span>Origem → Destino</span><span>Prazo</span><span /></div>
    {registros.map(registro => {
      const aberta = painel.detalhesAbertos && dados.idSelecionado === registro.id;
      const detalhe = aberta && dados.detalhe?.id === registro.id ? dados.detalhe : null;
      const prazo = prazoCarga(registro.contratacao_compra?.expira_em, agora);
      return <article key={registro.id} className={`rounded-xl border-b ${aberta ? "bg-primary/5" : ""}`}>
        <button type="button" aria-label={`Revisar carga do ${apresentarTitulo(registro)}`} aria-expanded={aberta} aria-controls={`carga-${registro.id}`} disabled={dados.executando || dados.carregando || Boolean(dados.erro)} onClick={() => { if (aberta) painel.definirDetalhesAbertos(false); else void painel.abrirDetalhes(registro.id); }} className={`${grade} w-full rounded-xl px-3 py-3 text-left text-sm transition-colors hover:bg-primary/5 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:opacity-60 motion-reduce:transition-none`}>
          <span className="min-w-0"><strong className="block break-words font-semibold">{apresentarTitulo(registro)}</strong><span className="mt-1 block break-words text-xs text-muted-foreground">{registro.material}</span></span>
          <span className="break-words">{registro.cliente}</span><span>{apresentarMedida(registro.quantidade, registro.unidade)}</span>
          <span className="break-words text-xs text-muted-foreground">{registro.origem} → {registro.destino}</span>
          <span className={`w-fit rounded-full px-2.5 py-1 text-xs ${prazo.urgente ? "bg-warning/10 text-warning" : "bg-muted text-muted-foreground"}`}>{prazo.texto}</span>
          <ChevronDown aria-hidden="true" className={`ml-auto size-4 text-primary transition-transform duration-200 motion-reduce:transition-none ${aberta ? "rotate-180" : ""}`} />
        </button>
        {aberta && <div id={`carga-${registro.id}`} className="min-w-0 px-2 pb-3 sm:px-3">
          {dados.carregandoDetalhe ? <p role="status" className="p-4 text-sm text-muted-foreground">Carregando dados da carga…</p> : dados.erroDetalhe ? <div role="alert" className="rounded-xl border border-destructive/30 p-4 text-sm"><p>{dados.erroDetalhe}</p><Button variant="outline" className="mt-2" onClick={() => void dados.abrirDetalhe(registro.id)}>Tentar novamente</Button></div> : detalhe && <>
            {dados.erroComando && <p role="alert" className="mb-3 rounded-xl border border-destructive/30 p-3 text-sm text-destructive">{dados.erroComando}</p>}
            <CargaCompra key={detalhe.id} frete={detalhe} busy={dados.executando} salvar={carga => confirmar(detalhe.id, carga)} recusar={motivo => recusar(detalhe.id, motivo)} />
          </>}
        </div>}
      </article>;
    })}
  </div>;
}
