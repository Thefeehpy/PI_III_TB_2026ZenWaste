import { useRef, useState, type FormEvent } from "react";
import { ArrowRight, Check, CheckCircle2, ClipboardCheck, Clock3, Info, Package, Send, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { baixarDocumentoMTR } from "@/features/mtr/documento";
import { NegociacaoCotacao } from "./NegociacaoCotacao";
import { formatarData, formatarMoeda, formatarQuantidade, lerValorCentavos, situacaoFrete, type CotacaoTransportadora, type FreteTransportadora, type RascunhoCotacao, type SecaoTransportadora } from "./modelo";

interface Props {
  frete: FreteTransportadora | null;
  secao: SecaoTransportadora;
  cotacao?: CotacaoTransportadora;
  rascunho: RascunhoCotacao;
  alterarRascunho: (rascunho: RascunhoCotacao) => void;
  enviarProposta: (cotacao: CotacaoTransportadora) => Promise<boolean>;
  enviando: boolean;
  erroEnvio: string | null;
  verCotacoes: () => void;
  fechar: () => void;
  mobile?: boolean;
  informarEntrega?: (id: string) => Promise<void>;
  atualizarNegociacao?: () => void;
}

export function DetalhesFrete({ frete, secao, cotacao, rascunho, alterarRascunho, enviarProposta, verCotacoes, fechar, mobile, enviando, erroEnvio, informarEntrega, atualizarNegociacao }: Props) {
  const [erros, setErros] = useState<Partial<Record<keyof RascunhoCotacao, string>>>({});
  const [erroDocumento, setErroDocumento] = useState("");
  const bloqueado = useRef(false);
  if (!frete) return <div className="carrier-panel-empty"><ClipboardCheck size={36} aria-hidden="true" /><h2>Selecione um frete</h2><p>Veja os detalhes da carga e as condições de transporte aqui.</p></div>;
  const naoSelecionada = frete.situacaoCotacao === "nao_selecionada";
  const contrapropostaRecebida = Boolean(frete.cotacaoDetalhada?.ofertada_por_id && frete.cotacaoDetalhada.ofertada_por_id !== frete.cotacaoDetalhada.transportadora.id);
  const operacional = frete.atribuida && (secao === "contratados" || secao === "historico");
  const prefixo = `carrier-${frete.id}`;

  function alterar(campo: keyof RascunhoCotacao, valor: string) {
    alterarRascunho({ ...rascunho, [campo]: valor });
    setErros(atuais => ({ ...atuais, [campo]: undefined }));
  }

  async function enviar(event: FormEvent) {
    event.preventDefault();
    if (bloqueado.current || cotacao) return;
    const valor = lerValorCentavos(rascunho.valor);
    const prazo = Number(rascunho.prazo);
    const proximos: typeof erros = {};
    if (valor === null) proximos.valor = "Informe um valor maior que zero, com até duas casas decimais.";
    if (!/^\d+$/.test(rascunho.prazo) || !Number.isSafeInteger(prazo) || prazo < 1 || prazo > 365) proximos.prazo = "Informe um prazo entre 1 e 365 dias.";
    if (rascunho.observacoes.length > 500) proximos.observacoes = "Use até 500 caracteres nas observações.";
    setErros(proximos);
    const primeiro = Object.keys(proximos)[0];
    if (primeiro) { document.getElementById(`${prefixo}-${primeiro}`)?.focus(); return; }
    bloqueado.current = true;
    try { await enviarProposta({ freteId: frete.id, valorCentavos: valor!, prazoDias: prazo, observacoes: rascunho.observacoes.trim() }); } finally { bloqueado.current = false; }
  }

  return <div className="carrier-detail-content">
    <div className="carrier-panel-heading"><h2>{operacional ? "Detalhes do frete" : contrapropostaRecebida ? "Contraproposta recebida" : cotacao ? "Sua cotação" : "Preparar cotação"}</h2>
      {!mobile && <button type="button" className="carrier-icon-button" aria-label="Fechar detalhes" onClick={fechar}><X size={20} /></button>}
    </div>
    <div className="carrier-detail-summary">
      <div className="carrier-detail-id"><strong>{frete.numero || frete.id}</strong><span className="carrier-status">{operacional ? situacaoFrete(frete, secao) : cotacao ? situacaoFrete(frete, secao) : "Aguardando sua proposta"}</span></div>
      <div className="carrier-detail-route"><span>{frete.origem}</span><ArrowRight size={16} aria-hidden="true" /><span>{frete.destino}</span></div>
      <p className="carrier-secondary">Solicitante: <span className="carrier-requester">{frete.solicitante}</span></p>
      <p className="carrier-load-summary"><Package size={16} aria-hidden="true" />{frete.material} · {formatarQuantidade(frete.pesoKg)} kg · {formatarQuantidade(frete.cubagemM3)} m³</p>
      <p className="carrier-secondary">{formatarQuantidade(frete.volumes)} volumes · Entrega em {formatarData(frete.entregaPrevista)}</p>
      {frete.condicoesCarga && <p className="carrier-secondary">Condições de carregamento: {frete.condicoesCarga}</p>}
      {frete.valorSugeridoCentavos != null && <div className="mt-4 rounded-xl border border-primary/30 bg-primary/5 p-3"><p className="font-semibold">Valor sugerido pela compradora: {formatarMoeda(frete.valorSugeridoCentavos)}</p><p className="mt-1 text-sm">{operacional ? "Referência inicial da negociação. Confira abaixo o valor contratado." : "Você pode propor esse valor ou enviar outro valor e condições."}</p>{!cotacao && !operacional && <Button type="button" className="mt-2" variant="outline" onClick={() => alterar("valor", (frete.valorSugeridoCentavos! / 100).toFixed(2).replace(".", ","))}>Usar valor sugerido</Button>}</div>}
    </div>
    {operacional ? <div className="carrier-operational">
      {frete.valorContratadoCentavos != null && <div className="carrier-quotation-summary">
        <h3>{frete.situacaoCotacao === "aprovada" ? "Proposta aprovada" : "Valor contratado"}</h3>
        <p className="carrier-proposal-total">{formatarMoeda(frete.valorContratadoCentavos)}</p>
        {cotacao && <p>Prazo proposto: {cotacao.prazoDias} dia(s)</p>}
      </div>}
      <h3>Acompanhamento físico</h3>
      {frete.compraComFrete && <div className="space-y-3">
        {frete.mtrDisponivel && <Button variant="outline" disabled={enviando} onClick={() => void baixarDocumentoMTR(frete.id).catch(e => setErroDocumento(e.message))}>Baixar MTR de homologação</Button>}
        <p className="text-sm">{frete.entregaInformada ? "Entrega informada. Aguarde a confirmação comercial da compradora e a baixa ambiental do destinador." : "Informe a entrega após concluir o transporte."}</p>
        {!frete.entregaInformada && informarEntrega && <Button disabled={enviando || !frete.retiradaRegistrada} onClick={() => { if (window.confirm("Confirmar que a carga foi entregue no destino?")) void informarEntrega(frete.id); }}>Informar entrega da carga</Button>}
        {(erroEnvio || erroDocumento) && <p role="alert">{erroEnvio || erroDocumento}</p>}
      </div>}
      <dl className="carrier-progress">
        <div><dt><CheckCircle2 size={18} aria-hidden="true" />Retirada</dt><dd>{frete.retiradaRegistrada ? "Registrada pela vendedora" : frete.situacao === "cancelado" ? "Sem registro de retirada" : "Aguardando registro da vendedora"}</dd></div>
        <div><dt><ClipboardCheck size={18} aria-hidden="true" />Recebimento</dt><dd>{frete.recebimentoConfirmado ? "Confirmado pela compradora" : frete.situacao === "cancelado" ? "Sem registro de recebimento" : "Aguardando confirmação da compradora"}</dd></div>
      </dl>
      <div className={`carrier-audit ${frete.auditoria === "divergencia" ? "carrier-audit-warning" : ""}`}><Info size={19} aria-hidden="true" /><div><h3>Auditoria do frete</h3><p>{frete.auditoria === "divergencia" ? "Divergência no CT-e em análise" : frete.auditoria === "concluida" ? "Auditoria concluída" : "Sem divergências registradas"}</p></div></div>
      <p className="carrier-panel-help">O recebimento físico e a análise do frete são acompanhados separadamente.</p>
    </div> : cotacao ? <div className="carrier-quotation-summary">
      <div role="status" className="carrier-proposal-confirmation"><CheckCircle2 size={23} aria-hidden="true" /><div><h3>{contrapropostaRecebida ? "A compradora fez uma contraproposta" : "Proposta enviada"}</h3><p>{contrapropostaRecebida ? "Analise o valor e as condições abaixo. Você pode aceitar ou enviar outra oferta." : "Sua cotação está registrada e disponível para a contratante."}</p></div></div>
      <dl><div><dt>Valor total proposto</dt><dd className="carrier-proposal-total">{formatarMoeda(cotacao.valorCentavos)}</dd></div><div><dt>Prazo de entrega</dt><dd>{cotacao.prazoDias} {cotacao.prazoDias === 1 ? "dia" : "dias"}</dd></div><div><dt>Observações</dt><dd>{cotacao.observacoes || "Nenhuma observação informada."}</dd></div></dl>
      <p className="carrier-panel-help"><Clock3 size={17} aria-hidden="true" />{naoSelecionada ? "A contratante selecionou outra proposta para este frete." : frete.situacaoCotacao === "aguardando_pagamento" ? "Sua proposta foi escolhida. Aguarde a confirmação do pagamento para a contratação." : frete.compraComFrete ? "A compradora analisa sua proposta. A contratação depende da escolha e do pagamento." : "A contratação depende da aprovação da vendedora."}</p>
      <Button className="carrier-submit" disabled><Check aria-hidden="true" />{contrapropostaRecebida ? "Aguardando sua resposta" : "Proposta enviada"}</Button>
      {frete.cotacaoDetalhada && atualizarNegociacao && <NegociacaoCotacao key={`${frete.cotacaoDetalhada.id}:${frete.cotacaoDetalhada.versao_negociacao}`} freteId={frete.id} cotacao={frete.cotacaoDetalhada} papel="transportadora" aberta={Boolean(frete.negociacaoAberta)} atualizar={atualizarNegociacao} />}
      {secao !== "cotacoes" && <Button variant="outline" className="carrier-summary-link" onClick={verCotacoes}>Ver minhas cotações</Button>}
    </div> : <form noValidate className="carrier-quotation-form" onSubmit={enviar}>
      {erroEnvio && <p role="alert" className="carrier-field-error">{erroEnvio}</p>}
      <fieldset disabled={enviando || frete.podeEnviar === false} className="space-y-4">
      <div className="carrier-field"><Label htmlFor={`${prefixo}-valor`}>Valor total do frete</Label>
        <div className="carrier-money-input"><span aria-hidden="true">R$</span><Input id={`${prefixo}-valor`} inputMode="decimal" autoComplete="off" placeholder="1.250,00" maxLength={18}
          value={rascunho.valor} onChange={event => alterar("valor", event.target.value)} aria-invalid={Boolean(erros.valor)} aria-describedby={erros.valor ? `${prefixo}-erro-valor` : `${prefixo}-ajuda-valor`} /></div>
        {erros.valor ? <p id={`${prefixo}-erro-valor`} className="carrier-field-error" role="alert">{erros.valor}</p> : <p id={`${prefixo}-ajuda-valor`} className="sr-only">Valor total em reais, incluindo as condições propostas.</p>}
      </div>
      <div className="carrier-field"><Label htmlFor={`${prefixo}-prazo`}>Prazo de entrega (dias)</Label><Input id={`${prefixo}-prazo`} inputMode="numeric" placeholder="Ex.: 2" maxLength={3}
        value={rascunho.prazo} onChange={event => alterar("prazo", event.target.value)} aria-invalid={Boolean(erros.prazo)} aria-describedby={erros.prazo ? `${prefixo}-erro-prazo` : undefined} />
        {erros.prazo && <p id={`${prefixo}-erro-prazo`} className="carrier-field-error" role="alert">{erros.prazo}</p>}
      </div>
      <div className="carrier-field"><Label htmlFor={`${prefixo}-observacoes`}>Observações <span className="carrier-optional">(opcional)</span></Label>
        <Textarea id={`${prefixo}-observacoes`} rows={3} placeholder="Ex.: coleta mediante agendamento." maxLength={500} value={rascunho.observacoes}
          onChange={event => alterar("observacoes", event.target.value)} aria-invalid={Boolean(erros.observacoes)} aria-describedby={`${prefixo}-ajuda-observacoes`} />
        <p id={`${prefixo}-ajuda-observacoes`} className="carrier-field-help carrier-character-count">{rascunho.observacoes.length}/500 caracteres</p>
      </div>
      <div className="carrier-form-footer"><Button type="submit" className="carrier-submit"><Send aria-hidden="true" />{enviando ? "Enviando proposta…" : "Enviar proposta"}</Button>
        <p className="carrier-panel-help carrier-centered">{frete.compraComFrete ? "A compradora escolhe a proposta e confirma o pagamento para contratar." : "A contratação depende da aprovação da vendedora."}</p></div>
      </fieldset>
    </form>}
  </div>;
}
