import { useRef, useState } from "react";
import { Link } from "react-router-dom";
import { CheckCircle2, MapPin, Truck } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { DialogFooter } from "@/components/ui/dialog";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { NegociacaoCotacao } from "@/features/transportadora/NegociacaoCotacao";
import { formatInventoryCalendarDate } from "@/lib/inventory";
import { apresentarData, apresentarMedida, apresentarMoeda } from "../apresentacao-api";
import { etapaDetalhamento } from "../etapa-detalhamento";
import type { FreteDetalheDTO } from "../tipos-api";
import type { usePainelAuditoriaIntegrada } from "../use-painel-auditoria-integrada";
import { DocumentosAmbientaisCarga } from "./CargaCompra";
import { ConvitesFrete } from "./ConvitesFrete";
import { CotacoesFrete } from "./CotacoesFrete";
import { DocumentosFrete } from "./DocumentosFrete";
import { DivergenciasFrete, FinanceiroFrete } from "./FinanceiroFrete";
import { HistoricoFrete } from "./HistoricoFrete";

type Painel = ReturnType<typeof usePainelAuditoriaIntegrada>;

export function DetalhamentoCarga({ frete, painel }: { frete: FreteDetalheDTO; painel: Painel }) {
  const { dados, acoes } = painel;
  const etapa = etapaDetalhamento(frete);
  const [aba, definirAba] = useState("resumo");
  const informacoes = useRef<HTMLDetailsElement>(null);
  const propostas = useRef<HTMLDetailsElement>(null);
  const financeiro = useRef<HTMLDetailsElement>(null);
  const cotando = frete.contratacao_compra?.situacao === "cotando" || frete.situacao === "em_cotacao";
  const aprovada = frete.cotacoes.find(c => c.aprovada);
  const fatos = [
    frete.transportadora && ["Transportadora", frete.transportadora.razao_social],
    aprovada ? ["Frete aprovado", apresentarMoeda(aprovada.valor)] : frete.valor_referencia !== null && ["Referência de frete", apresentarMoeda(frete.valor_referencia)],
    frete.previsao_entrega && ["Previsão de entrega", formatInventoryCalendarDate(frete.previsao_entrega)],
  ].filter(Boolean) as string[][];
  function revelar(alvo: HTMLDetailsElement | null, dentroDasInformacoes = true) {
    if (dentroDasInformacoes && informacoes.current) informacoes.current.open = true;
    if (alvo) { alvo.open = true; alvo.scrollIntoView?.({ block: "nearest" }); }
  }
  const rotulos = { classificar: "Classificar frete", cotacoes: "Consultar propostas", pedido: "Revisar proposta e pagamento", recebimento: "Confirmar recebimento", retirada: "Registrar retirada", documento: "Registrar CT-e", divergencia: "Revisar divergência" };
  function proximaAcao() {
    if (etapa.acao === "classificar") painel.definirClassificacaoAberta(true);
    if (etapa.acao === "cotacoes") revelar(propostas.current, !cotando);
    if (etapa.acao === "recebimento") painel.definirEntregaAberta(true);
    if (etapa.acao === "retirada") painel.operacoes.abrirRetirada(true);
    if (etapa.acao === "documento") painel.definirDocumentoAberto(true);
    if (etapa.acao === "divergencia") revelar(financeiro.current);
  }
  const cotacoes = <details ref={propostas} className="rounded-xl border p-4">
    <summary className="cursor-pointer text-sm font-medium">Cotações e convites</summary>
    <div className="mt-4 space-y-4">
      <Button variant="outline" disabled={dados.executando || dados.carregandoDetalhe} onClick={() => void dados.atualizarDetalhe(frete.id)}>Atualizar cotações e convites</Button>
      {!frete.contratacao_compra?.cotacao_publica && <ConvitesFrete key={`convites:${frete.id}`} frete={frete} podeConvidar={acoes.cotacao} executando={dados.executando} consultar={dados.consultarTransportadoras} enviar={ids => dados.executar(api => api.convidarTransportadoras(frete.id, ids), undefined, "Envio de convites")} />}
      {frete.contratacao_compra?.cotacao_publica && <p className="text-sm text-muted-foreground">{frete.contratacao_compra.situacao === "aguardando_carga" ? "Confirme a carga para liberar a cotação." : "Cotação disponibilizada para todas as transportadoras ativas."}</p>}
      <CotacoesFrete key={frete.id} cotacoes={frete.cotacoes} podeGerenciar={acoes.cotacao} executando={dados.executando} erro={dados.erroComando} registrar={() => painel.definirCotacaoAberta(true)} aprovar={painel.aprovarCotacao} aoRevisar={() => dados.informarErroComando(null)} atualizar={() => void dados.abrirDetalhe(frete.id)} rodapeCotacao={frete.contratacao_compra && frete.permissoes.contratar ? c => <NegociacaoCotacao key={`${c.id}:${c.versao_negociacao}`} freteId={frete.id} cotacao={c} papel="compradora" aberta={frete.contratacao_compra?.situacao === "cotando"} atualizar={() => { void dados.atualizarDetalhe(frete.id); }} /> : undefined} />
      {frete.contratacao_compra && frete.permissoes.contratar && frete.pedido_id && ["cotando", "aguardando_pagamento"].includes(frete.contratacao_compra.situacao) && <Button asChild><Link to={`/orders/${frete.pedido_id}`}>Revisar proposta e pagamento</Link></Button>}
    </div>
  </details>;

  return <>
    <div className="flex flex-wrap items-center gap-2 text-sm"><Badge variant="secondary" className="gap-2 rounded-full bg-primary/10 px-3 py-1.5 text-primary"><Truck aria-hidden="true" className="size-4" />{etapa.rotulo}</Badge>{!frete.entrega && !frete.recebimento_confirmado && frete.contratacao_compra?.situacao === "contratado" && <span className="text-xs text-muted-foreground">Aguardando recebimento do material.</span>}</div>
    <Tabs value={aba} onValueChange={definirAba}>
      <TabsList aria-label="Detalhes da carga" className="grid h-auto w-full grid-cols-3 rounded-xl p-1 sm:w-fit"><TabsTrigger className="rounded-lg px-4 data-[state=active]:bg-primary/10 data-[state=active]:text-primary" value="resumo">Resumo</TabsTrigger><TabsTrigger className="rounded-lg px-4 data-[state=active]:bg-primary/10 data-[state=active]:text-primary" value="documentos">Documentos</TabsTrigger><TabsTrigger className="rounded-lg px-4 data-[state=active]:bg-primary/10 data-[state=active]:text-primary" value="historico">Histórico</TabsTrigger></TabsList>
      <TabsContent forceMount hidden={aba !== "resumo"} value="resumo" className="space-y-5 pt-2 data-[state=inactive]:hidden">
        <section aria-labelledby="rota-detalhe-carga" className="space-y-3 border-t pt-4"><h3 id="rota-detalhe-carga" className="font-semibold">Rota do transporte</h3><dl className="grid gap-4 text-sm sm:grid-cols-2">{[["Coleta", frete.origem], ["Entrega", frete.destino]].map(([rotulo, valor]) => <div key={rotulo} className="flex min-w-0 gap-3"><MapPin aria-hidden="true" className="mt-0.5 size-5 shrink-0 text-primary" /><div><dt className="text-xs text-muted-foreground">{rotulo}</dt><dd className="mt-1 break-words">{valor || "Endereço a confirmar"}</dd></div></div>)}</dl></section>
        {fatos.length > 0 && <dl className="grid gap-4 border-t pt-4 text-sm sm:grid-cols-3">{fatos.map(([rotulo, valor]) => <div key={rotulo} className="min-w-0"><dt className="text-xs text-muted-foreground">{rotulo}</dt><dd className="mt-1 break-words font-semibold">{valor}</dd></div>)}</dl>}
        <section aria-label="Próxima etapa" className="flex flex-col gap-3 rounded-2xl bg-primary/10 p-4 sm:flex-row sm:items-center sm:justify-between"><div className="flex min-w-0 flex-1 gap-3"><CheckCircle2 aria-hidden="true" className="mt-0.5 size-5 shrink-0 text-primary" /><div><h3 className="font-semibold">Próxima etapa</h3><p className="mt-1 text-xs leading-5 text-muted-foreground">{etapa.descricao}</p></div></div>{etapa.acao === "pedido" ? <Button asChild disabled={dados.executando}><Link aria-disabled={dados.executando} onClick={evento => { if (dados.executando) evento.preventDefault(); }} to={`/orders/${frete.pedido_id}`}>Revisar proposta e pagamento</Link></Button> : etapa.acao && <Button disabled={dados.executando} aria-label={etapa.acao === "recebimento" ? "Confirmar recebimento comercial" : undefined} onClick={proximaAcao}>{rotulos[etapa.acao]}</Button>}</section>
        {frete.divergencia_aberta && <div className="rounded-xl border border-warning/30 bg-warning/10 p-3 text-sm"><p>Há uma divergência financeira para conferir. O recebimento não encerra essa pendência.</p><Button variant="link" className="h-auto px-0 pt-2" onClick={() => revelar(financeiro.current)}>Ver divergência financeira</Button></div>}
        {frete.contratacao_compra?.motivo_recusa_carga && <p className="break-words text-sm">Recusa: {frete.contratacao_compra.motivo_recusa_carga}</p>}
        {cotando && cotacoes}
        <details ref={informacoes} className="rounded-xl border p-4"><summary className="cursor-pointer text-sm font-medium">Informações adicionais</summary><div className="mt-4 space-y-4">
          <dl className="grid gap-3 text-sm sm:grid-cols-3">{[["Peso", frete.peso_toneladas !== null ? apresentarMedida(frete.peso_toneladas, "t") : null], ["Cubagem", frete.cubagem_m3 !== null ? apresentarMedida(frete.cubagem_m3, "m³") : null], ["Volumes", frete.quantidade_volumes !== null ? String(frete.quantidade_volumes) : null]].filter(([, valor]) => valor !== null).map(([rotulo, valor]) => <div key={rotulo}><dt className="text-xs text-muted-foreground">{rotulo}</dt><dd className="mt-1 font-medium">{valor}</dd></div>)}</dl>
          {!cotando && cotacoes}
          <details ref={financeiro} className="rounded-xl border p-4"><summary className="cursor-pointer text-sm font-medium">Financeiro e divergências</summary><div className="mt-4 space-y-3">{frete.divergencias.length || frete.divergencia_aberta ? <DivergenciasFrete frete={frete} /> : <FinanceiroFrete frete={frete} />}{acoes.aceitar && <><p className="text-xs leading-5 text-muted-foreground">O aceite preserva a diferença factual. Um CT-e corrigido cria outra versão para conferência.</p><div className="flex flex-wrap gap-2"><Button disabled={dados.executando} onClick={() => painel.definirResolucaoAberta(true)}>Aceitar diferença com justificativa</Button>{acoes.documento && <Button variant="outline" disabled={dados.executando} onClick={() => painel.definirDocumentoAberto(true)}>Corrigir CT-e</Button>}</div></>}</div></details>
          <section aria-label="Retirada e recebimento comercial" className="space-y-3 rounded-xl border p-4 text-sm"><h3 className="font-semibold">Situação logística</h3>
            {frete.retirada && <><p>Retirada registrada em {apresentarData(frete.retirada.registrada_em)}</p><p>Nome da foto (metadado, sem arquivo anexado): {frete.retirada.nome_foto}</p></>}
            {frete.entrega && <><p>Recebimento comercial confirmado por {frete.entrega.nome_recebedor}, em {apresentarData(frete.entrega.confirmado_em)}</p><p>Tipo: {frete.entrega.tipo_recebimento === "com_ressalva" ? "Com ressalva" : "Completo"}</p>{frete.entrega.ressalva && <p className="break-words">Ressalva: {frete.entrega.ressalva}</p>}<p>Assinatura manuscrita {frete.entrega.assinatura_registrada ? "registrada" : "não disponibilizada"}.</p></>}
            <p className="text-xs leading-5 text-muted-foreground">A confirmação comercial é distinta do recebimento ambiental do MTR. As ações disponíveis seguem a autorização do servidor; não é exigida retirada prévia para confirmar quando permitido.</p>
            <div className="flex flex-wrap gap-2">{acoes.retirada && etapa.acao !== "retirada" && <Button variant="outline" disabled={dados.executando} onClick={() => painel.operacoes.abrirRetirada(true)}>Registrar retirada</Button>}{acoes.recebimento && etapa.acao !== "recebimento" && <Button variant="outline" disabled={dados.executando} onClick={() => painel.definirEntregaAberta(true)}>Confirmar recebimento comercial</Button>}</div>
          </section>
          {(acoes.demanda || acoes.cancelar) && <div className="flex flex-wrap gap-2">{acoes.demanda && <Button variant="outline" disabled={dados.executando} onClick={() => void painel.abrirPublicacaoTransporte(frete.id)}>Registrar demanda interna</Button>}{acoes.cancelar && <Button variant="destructive" disabled={dados.executando} onClick={() => painel.definirCancelamentoAberto(true)}>Cancelar frete</Button>}</div>}
        </div></details>
      </TabsContent>
      <TabsContent forceMount hidden={aba !== "documentos"} value="documentos" className="space-y-4 pt-2 data-[state=inactive]:hidden">
        {frete.modalidade === "retirada_cliente" && <p className="text-sm">Retirada pelo cliente: cotação e CT-e dispensados neste fluxo comercial. Isso não define obrigações ambientais.</p>}
        {acoes.documento && <Button disabled={dados.executando} onClick={() => painel.definirDocumentoAberto(true)}>{frete.documentos.length ? "Registrar correção do CT-e" : "Registrar CT-e"}</Button>}
        <DocumentosFrete documentos={frete.documentos} documento={frete.documento} historico={frete.historico} />
        <DocumentosAmbientaisCarga frete={frete} />
      </TabsContent>
      <TabsContent forceMount hidden={aba !== "historico"} value="historico" className="space-y-4 pt-2 data-[state=inactive]:hidden">{acoes.tratativa && <Button variant="outline" disabled={dados.executando} onClick={() => painel.definirTratativaAberta(true)}>Registrar tratativa interna</Button>}<HistoricoFrete eventos={frete.historico} /></TabsContent>
    </Tabs>
    <DialogFooter className="items-center gap-3 border-t pt-4 sm:justify-between"><Button variant="outline" disabled={dados.executando} onClick={() => painel.definirDetalhesAbertos(false)}>Fechar</Button><p className="text-xs text-muted-foreground">Documentos e eventos disponíveis nas abas acima.</p></DialogFooter>
  </>;
}
