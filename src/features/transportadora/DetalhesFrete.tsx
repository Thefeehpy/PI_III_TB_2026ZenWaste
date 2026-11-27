import { useRef, useState, type FormEvent } from "react";
import { ArrowRight, Check, CheckCircle2, ClipboardCheck, Clock3, Info, Package, Send, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { formatarData, formatarMoeda, formatarQuantidade, lerValorCentavos, situacaoFrete, type CotacaoTransportadora, type FreteTransportadora, type RascunhoCotacao, type SecaoTransportadora } from "./modelo";

interface Props {
  frete: FreteTransportadora | null;
  secao: SecaoTransportadora;
  cotacao?: CotacaoTransportadora;
  rascunho: RascunhoCotacao;
  alterarRascunho: (rascunho: RascunhoCotacao) => void;
  simular: (cotacao: CotacaoTransportadora) => void;
  verCotacoes: () => void;
  fechar: () => void;
  mobile?: boolean;
}

export function DetalhesFrete({ frete, secao, cotacao, rascunho, alterarRascunho, simular, verCotacoes, fechar, mobile }: Props) {
  const [erros, setErros] = useState<Partial<Record<keyof RascunhoCotacao, string>>>({});
  const bloqueado = useRef(false);
  if (!frete) return <div className="carrier-panel-empty"><ClipboardCheck size={36} aria-hidden="true" /><h2>Selecione um frete</h2><p>Veja os detalhes da carga e as condições de transporte aqui.</p></div>;
  const operacional = secao === "contratados" || secao === "historico";
  const prefixo = `carrier-${frete.id}`;

  function alterar(campo: keyof RascunhoCotacao, valor: string) {
    alterarRascunho({ ...rascunho, [campo]: valor });
    setErros(atuais => ({ ...atuais, [campo]: undefined }));
  }

  function enviar(event: FormEvent) {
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
    simular({ freteId: frete.id, valorCentavos: valor!, prazoDias: prazo, observacoes: rascunho.observacoes.trim() });
  }

  return <div className="carrier-detail-content">
    <div className="carrier-panel-heading"><h2>{operacional ? "Detalhes do frete" : cotacao ? "Sua cotação" : "Preparar cotação"}</h2>
      {!mobile && <button type="button" className="carrier-icon-button" aria-label="Fechar detalhes" onClick={fechar}><X size={20} /></button>}
    </div>
    <div className="carrier-detail-summary">
      <div className="carrier-detail-id"><strong>{frete.id}</strong><span className="carrier-status">{operacional ? situacaoFrete(frete, secao) : cotacao ? "Aguardando decisão" : "Aguardando sua proposta"}</span></div>
      <div className="carrier-detail-route"><span>{frete.origem}</span><ArrowRight size={16} aria-hidden="true" /><span>{frete.destino}</span></div>
      <p className="carrier-secondary">Solicitante: <span className="carrier-requester">{frete.solicitante}</span></p>
      <p className="carrier-load-summary"><Package size={16} aria-hidden="true" />{frete.material} · {formatarQuantidade(frete.pesoKg)} kg · {frete.cubagemM3} m³</p>
      <p className="carrier-secondary">{frete.volumes} volumes · Entrega em {formatarData(frete.entregaPrevista)}</p>
    </div>
    {operacional ? <div className="carrier-operational">
      <h3>Acompanhamento físico</h3>
      <dl className="carrier-progress">
        <div><dt><CheckCircle2 size={18} aria-hidden="true" />Retirada</dt><dd>{frete.situacao === "cancelado" ? "Não realizada" : frete.situacao === "aguardando_coleta" ? "Aguardando registro da vendedora" : "Registrada pela vendedora"}</dd></div>
        <div><dt><ClipboardCheck size={18} aria-hidden="true" />Recebimento</dt><dd>{frete.situacao === "cancelado" ? "Não realizado" : frete.situacao === "recebido" ? "Confirmado pela compradora" : "Aguardando confirmação da compradora"}</dd></div>
      </dl>
      <div className={`carrier-audit ${frete.auditoria === "divergencia" ? "carrier-audit-warning" : ""}`}><Info size={19} aria-hidden="true" /><div><h3>Auditoria do frete</h3><p>{frete.auditoria === "divergencia" ? "Divergência no CT-e em análise" : frete.auditoria === "concluida" ? "Auditoria concluída" : "Sem divergências registradas"}</p></div></div>
      <p className="carrier-panel-help">O recebimento físico e a análise do frete são acompanhados separadamente.</p>
    </div> : cotacao ? <div className="carrier-quotation-summary">
      <div role="status" className="carrier-proposal-confirmation"><CheckCircle2 size={23} aria-hidden="true" /><div><h3>Proposta simulada</h3><p>Nenhuma cotação foi enviada a empresas.</p></div></div>
      <dl><div><dt>Valor total proposto</dt><dd className="carrier-proposal-total">{formatarMoeda(cotacao.valorCentavos)}</dd></div><div><dt>Prazo de entrega</dt><dd>{cotacao.prazoDias} {cotacao.prazoDias === 1 ? "dia" : "dias"}</dd></div><div><dt>Observações</dt><dd>{cotacao.observacoes || "Nenhuma observação informada."}</dd></div></dl>
      <p className="carrier-panel-help"><Clock3 size={17} aria-hidden="true" />A contratação depende da aprovação da vendedora.</p>
      <Button className="carrier-submit" disabled><Check aria-hidden="true" />Proposta simulada</Button>
      {secao !== "cotacoes" && <Button variant="outline" className="carrier-summary-link" onClick={verCotacoes}>Ver minhas cotações</Button>}
    </div> : <form noValidate className="carrier-quotation-form" onSubmit={enviar}>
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
      <div className="carrier-form-footer"><Button type="submit" className="carrier-submit"><Send aria-hidden="true" />Simular proposta</Button>
        <p className="carrier-panel-help carrier-centered">A contratação depende da aprovação da vendedora.</p></div>
    </form>}
  </div>;
}
