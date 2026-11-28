import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { baixarDocumentoMTR } from "@/features/mtr/documento";
import { BaixaAmbiental } from "@/features/mtr/BaixaAmbiental";
import type { FreteDetalheDTO } from "../tipos-api";
import type { ServicoHttpAuditoriaFretes } from "../servico-http-auditoria-fretes";

type Carga = Parameters<ServicoHttpAuditoriaFretes["prepararCarga"]>[1];
export function CargaCompra({ frete, busy, salvar }: { frete: FreteDetalheDTO; busy: boolean; salvar: (carga: Carga) => void }) {
  const [carga, setCarga] = useState({ origem: frete.origem, peso_toneladas: "", cubagem_m3: "", quantidade_volumes: "", condicoes_carga: "" });
  const [erro, setErro] = useState("");
  const t = frete.contratacao_compra;
  if (!t) return null;
  const submit = (e: FormEvent) => { e.preventDefault(); salvar({ ...carga, quantidade_volumes: Number(carga.quantidade_volumes) }); };
  return <section className="space-y-4 rounded-2xl border border-primary/20 bg-primary/5 p-5">
    <h3 className="font-semibold">Contratação do transporte pela compradora</h3>
    <p className="text-sm font-medium">Etapa: {({ aguardando_carga: "aguardando confirmação da carga", cotando: "recebendo propostas", aguardando_pagamento: "proposta escolhida, aguardando pagamento", contratado: "contratado em homologação", cancelado: "solicitação encerrada" } as Record<string, string>)[t.situacao] || "consulte o acompanhamento"}.</p>
    <p className="text-sm">{t.contratante} convida transportadoras e escolhe a proposta. A contratação depende do pagamento de homologação. Repasse financeiro em aberto.</p>
    {frete.permissoes.gerenciar && t.situacao === "aguardando_carga" && <form onSubmit={submit}><fieldset disabled={busy} className="grid gap-4 sm:grid-cols-2">
      <legend className="mb-3 text-sm">Confirme os dados da carga para liberar os convites.</legend>
      {([ ["origem", "Endereço completo de coleta", "text"], ["peso_toneladas", "Peso (toneladas)", "number"], ["cubagem_m3", "Cubagem (m³)", "number"], ["quantidade_volumes", "Quantidade de volumes", "number"] ] as const).map(([campo, rotulo, tipo]) => <div key={campo}><Label htmlFor={`carga-${campo}`}>{rotulo}</Label><Input id={`carga-${campo}`} type={tipo} required maxLength={255} min={campo === "quantidade_volumes" ? "1" : "0.001"} step={campo === "quantidade_volumes" ? "1" : "0.001"} value={carga[campo]} onChange={e => setCarga(v => ({ ...v, [campo]: e.target.value }))} /></div>)}
      <div className="sm:col-span-2"><Label htmlFor="carga-condicoes">Condições e restrições de carregamento</Label><Textarea id="carga-condicoes" required maxLength={1000} value={carga.condicoes_carga} onChange={e => setCarga(v => ({ ...v, condicoes_carga: e.target.value }))} /></div>
      <Button type="submit">Confirmar carga para cotação</Button>
    </fieldset></form>}
    {t.condicoes_carga && <p className="text-sm">Condições: {t.condicoes_carga}</p>}
    {t.mtr.draftId && frete.permissoes.gerenciar && <Button asChild variant="outline"><Link to={`/dashboard/mtr?rascunho=${t.mtr.draftId}`}>Revisar MTR deste pedido</Link></Button>}
    {t.mtr.documentAvailable && <Button variant="outline" onClick={() => void baixarDocumentoMTR(frete.id).catch(e => setErro(e.message))}>Baixar MTR de homologação</Button>}
    {erro && <p role="alert">{erro}</p>}
    <BaixaAmbiental frete={frete} />
  </section>;
}
