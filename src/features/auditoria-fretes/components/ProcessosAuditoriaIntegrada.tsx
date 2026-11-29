import { Search } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { apresentarContagemPropostas, apresentarMoeda, apresentarTitulo, rotulosSituacao } from "../apresentacao-api";
import { IndicadoresFretes } from "./IndicadoresFretes";
import { classeCampo, PaginacaoAuditoria, SeletorEmpresaFrete } from "./ControlesAuditoriaIntegrada";
import type { ConsultaFretes, SituacaoAuditoriaFrete } from "../tipos-api";
import type { usePainelAuditoriaIntegrada } from "../use-painel-auditoria-integrada";

type Painel = ReturnType<typeof usePainelAuditoriaIntegrada>;

export function ProcessosAuditoriaIntegrada({ painel }: { painel: Painel }) {
  const { dados } = painel;
  const secao = dados.consulta.secao ?? "acompanhamento";
  const aprovando = secao === "aguardando_aprovacao";
  function trocarSecao(valor: string) {
    painel.definirTermoBusca("");
    dados.alterarConsulta({ secao: valor as ConsultaFretes["secao"], busca: undefined, situacao: undefined, transportadora_id: undefined, data_inicio: undefined, data_fim: undefined });
  }
  return <Tabs value={secao} onValueChange={trocarSecao} className="space-y-5">
    <TabsList aria-label="Etapas dos fretes" className="grid h-auto w-full grid-cols-1 gap-1 rounded-2xl p-1 sm:w-fit sm:grid-flow-col sm:grid-cols-none">
      {painel.podeCadastrar && <TabsTrigger disabled={dados.executando} className="rounded-xl px-5 py-3" value="aguardando_aprovacao">Aguardando aprovação</TabsTrigger>}
      <TabsTrigger disabled={dados.executando} className="rounded-xl px-5 py-3" value="acompanhamento">Em acompanhamento</TabsTrigger>
    </TabsList>
    <TabsContent value={secao} className="space-y-5">
      {!aprovando && dados.fretes && <IndicadoresFretes indicadores={painel.indicadores} rotuloConcluidos="Auditorias concluídas" />}
      <Card className="rounded-[30px] border-border/70 bg-card/95">
        <CardHeader className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="space-y-1"><CardTitle>{aprovando ? "Cargas para aprovação" : "Fretes em acompanhamento"}</CardTitle>
              <CardDescription>{aprovando ? "Confirme a disponibilidade para abrir a cotação às transportadoras." : "Consulte a situação, os documentos e o histórico nos detalhes."}</CardDescription></div>
            <Button variant="outline" disabled={dados.carregando || dados.executando} onClick={() => void dados.recarregar()}>Atualizar {aprovando ? "cargas" : "fretes"}</Button>
          </div>
          <label className="block space-y-2"><span className="text-sm">Buscar fretes</span><div className="relative"><Search aria-hidden="true" className="absolute left-3 top-3 h-4 w-4 text-muted-foreground" />
            <input className={`${classeCampo} pl-9`} value={painel.termoBusca} onChange={e => painel.definirTermoBusca(e.target.value)} placeholder="Pedido, material ou compradora" />
          </div></label>
          {!aprovando && <details className="rounded-2xl border p-3"><summary className="cursor-pointer text-sm font-medium">Mais filtros</summary>
            <div className="mt-4 grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
              <label className="space-y-2"><span className="text-sm">Situação da auditoria</span><select className={classeCampo} value={dados.consulta.situacao ?? ""} onChange={e => dados.alterarConsulta({ situacao: (e.target.value || undefined) as SituacaoAuditoriaFrete | undefined })}>
                <option value="">Todas</option>{Object.entries(rotulosSituacao).map(([v, r]) => <option key={v} value={v}>{r}</option>)}</select></label>
              <label className="space-y-2"><span className="text-sm">Data inicial</span><input type="date" className={classeCampo} value={dados.consulta.data_inicio ?? ""} onChange={e => dados.alterarConsulta({ data_inicio: e.target.value || undefined })} /></label>
              <label className="space-y-2"><span className="text-sm">Data final</span><input type="date" className={classeCampo} value={dados.consulta.data_fim ?? ""} onChange={e => dados.alterarConsulta({ data_fim: e.target.value || undefined })} /></label>
              <SeletorEmpresaFrete rotulo="Transportadora" obrigatorio={false} valor={String(dados.consulta.transportadora_id ?? "")} consultar={dados.consultarTransportadoras} aoAlterar={v => dados.alterarConsulta({ transportadora_id: v ? Number(v) : undefined })} />
              <label className="space-y-2"><span className="text-sm">Registros por página</span><select className={classeCampo} value={dados.consulta.tamanho_pagina ?? 10} onChange={e => dados.alterarConsulta({ tamanho_pagina: Number(e.target.value) })}>{[5, 10, 20].map(n => <option key={n} value={n}>{n}</option>)}</select></label>
            </div>
          </details>}
        </CardHeader>
        <CardContent className="space-y-3">
          {!dados.fretes && dados.carregando && <p role="status">Carregando {aprovando ? "cargas para aprovação" : "acompanhamento"}…</p>}
          {dados.fretes?.resultados.length === 0 && <p role="status" className="rounded-2xl bg-muted/30 p-5 text-sm text-muted-foreground">{aprovando ? "Nenhuma carga aguardando sua aprovação." : "Nenhum frete encontrado para os filtros selecionados."}</p>}
          {dados.fretes?.resultados.map(registro => <article key={registro.id} className="grid gap-4 rounded-[26px] border border-border/70 bg-background/80 p-5 xl:grid-cols-[1fr_1fr_auto] xl:items-center">
            <div className="space-y-2"><p className="text-lg font-semibold">{apresentarTitulo(registro)}</p><p className="text-sm text-muted-foreground">{registro.cliente}</p>
              {!aprovando && <Badge variant="outline" className="rounded-full">{rotulosSituacao[registro.situacao]}</Badge>}
            </div>
            <div className="space-y-1 text-sm"><p className="font-medium">{registro.material} · {registro.quantidade} {registro.unidade}</p>
              {aprovando ? <p className="text-muted-foreground">{registro.origem} → {registro.destino}</p> : <>
                <p className="text-muted-foreground">{registro.transportadora?.razao_social ?? (registro.contratacao_compra?.situacao === "cotando" ? "Recebendo propostas" : "Transportadora não definida")}</p>
                {registro.contratacao_compra?.situacao === "aguardando_carga" && !registro.permissoes.gerenciar && <p className="text-muted-foreground">Aguardando confirmação da vendedora.</p>}
                {registro.recebimento_confirmado && <p className="text-primary">Recebimento confirmado</p>}
              </>}
            </div>
            <Button variant={aprovando ? "default" : "outline"} className="rounded-2xl" disabled={dados.executando} onClick={() => void painel.abrirDetalhes(registro.id)}>{aprovando ? "Confirmar ou recusar" : "Ver detalhes"}</Button>
          </article>)}
          <PaginacaoAuditoria dados={dados.fretes?.paginacao} aoMudar={pagina => dados.alterarConsulta({ pagina })} desabilitada={dados.carregando || dados.executando} />
        </CardContent>
      </Card>
      {!aprovando && <details className="rounded-[26px] border bg-card p-5"><summary className="cursor-pointer font-medium">Demandas internas de transporte</summary>
        <p className="my-3 text-sm text-muted-foreground">Registros internos de fretes avulsos.</p>
        {dados.demandas?.resultados.map(d => <article key={d.id} className="mb-3 rounded-2xl border p-4 text-sm"><p className="font-medium">{d.numero_pedido} · {d.material}</p><p>{d.origem} → {d.destino} · {d.janela_coleta} · {d.tipo_veiculo}</p><p>{apresentarMoeda(d.valor_sugerido)} · {apresentarContagemPropostas(d.propostas)}</p></article>)}
        {dados.demandas?.resultados.length === 0 && <p className="text-sm text-muted-foreground">Nenhuma demanda registrada.</p>}
        <PaginacaoAuditoria dados={dados.demandas?.paginacao} aoMudar={dados.alterarPaginaDemandas} desabilitada={dados.carregando} />
      </details>}
    </TabsContent>
  </Tabs>;
}
