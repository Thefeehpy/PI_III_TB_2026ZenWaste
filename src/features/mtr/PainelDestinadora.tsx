import { useCallback, useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { ConexaoSIGOR } from "./ConexaoSIGOR";
import { StatusConexaoSIGOR } from "./StatusConexaoSIGOR";
import { ResponsavelMTR } from "./ResponsavelMTR";
import { novaChaveMTR, resultadoIncerto, servicoMTR, type ResponsavelMTR as Pessoa } from "./servico";
import { destinadoraAPI as api, type UnidadeAmbiental, type Recebimento, type ConferenciaRecebimento, type ListaDestinadora } from "./destinadora-api";

const estadosRecebimento: Record<string, string> = { AGUARDANDO_CONFERENCIA: "Aguardando conferência", EM_CONFERENCIA: "Em conferência", VALIDADO: "Revisão registrada", AGUARDANDO_AUTORIZACAO: "Aguardando autorização", ENVIANDO: "Envio registrado · consulte antes de repetir", CONFIRMADO: "Recebimento confirmado no SIGOR", SIMULADO: "Recebimento confirmado somente em MOCK", INDETERMINADO: "Resultado indeterminado", EM_CONCILIACAO: "Em conciliação", FALHA_VALIDACAO: "Conferência com pendências" };
function iniciar(r: Recebimento): ConferenciaRecebimento {
  return { data: r.dados.data || new Date().toISOString(), motorista: r.dados.motorista || r.original.motorista,
    placa: r.dados.placa || r.original.placa, observacoes: r.dados.observacoes || "",
    itens: r.dados.itens || r.original.residuos.map(i => ({ indice: i.indice, quantidade: i.marQuantidadeRecebida ?? i.marQuantidade, tratamento: i.traCodigo, justificativa: "" })) };
}
function decimalCanonico(v: string) { const [inteiro, casas = ""] = v.split("."); return (inteiro.replace(/^0+(?=\d)/, "") || "0") + "." + casas.replace(/0+$/, ""); }
function dataLocal(iso: string) { const d = new Date(iso); return Number.isNaN(d.getTime()) ? "" : new Date(d.getTime() - d.getTimezoneOffset()*60000).toISOString().slice(0, 16); }

export function PainelDestinadora({ empresaId, empresaNome, unidades }: { empresaId: string; empresaNome: string; unidades: UnidadeAmbiental[] }) {
  const [unidade, setUnidade] = useState(unidades[0].vinculo_id);
  const [conectar, setConectar] = useState(false);
  if (conectar) return <ConexaoSIGOR empresa={empresaNome} voltar={() => setConectar(false)} />;
  const selecionada = unidades.find(u => u.vinculo_id === unidade)!;
  return <div className="space-y-5">
    <header className="flex flex-wrap items-center justify-between gap-4 rounded-[28px] border border-primary/20 bg-primary/10 p-6">
      <div><h1 className="font-display text-2xl font-semibold md:text-3xl">MTR Inteligente · Destinadora</h1><p className="mt-2 text-sm text-muted-foreground">Confira os resíduos recebidos e acompanhe a confirmação ambiental.</p></div>
      <div className="flex flex-wrap items-center gap-3"><StatusConexaoSIGOR key={selecionada.unidade} unidade={selecionada.unidade} /><Button variant="outline" onClick={() => setConectar(true)}>Conexão SIGOR</Button><span className="rounded-lg border border-warning/50 bg-warning/10 px-3 py-2 text-sm">Homologação · ambiente de teste</span></div>
    </header>
    <label className="block text-sm">Unidade destinadora<select className="ml-3 min-h-10 max-w-full rounded-lg border bg-background p-2" value={unidade} onChange={e => setUnidade(e.target.value)}>{unidades.map(u => <option key={u.vinculo_id} value={u.vinculo_id}>Unidade SIGOR {u.unidade}</option>)}</select></label>
    <AreaRecebimento key={`${empresaId}:${unidade}`} empresaId={empresaId} unidade={selecionada} />
  </div>;
}

function AreaRecebimento({ empresaId, unidade }: { empresaId: string; unidade: UnidadeAmbiental }) {
  const [lista, setLista] = useState<ListaDestinadora | null>(null);
  const [r, setR] = useState<Recebimento | null>(null);
  const [form, setForm] = useState<ConferenciaRecebimento | null>(null);
  const [tratamentos, setTratamentos] = useState<{ codigo: number; descricao: string }[]>([]);
  const [busca, setBusca] = useState(""); const [busy, setBusy] = useState(false);
  const [erro, setErro] = useState(""); const [aviso, setAviso] = useState("");
  const [reload, setReload] = useState(0); const [pessoa, setPessoa] = useState<Pessoa | null>(null);
  const [revisando, setRevisando] = useState(false); const [confirmou, setConfirmou] = useState(false);
  const bucket = `zenwaste.mtr.dest.pendente.${empresaId}.${unidade.unidade}`;
  const [pendente, setPendente] = useState<{ chave: string; id: string } | null>(() => { try { const p = JSON.parse(sessionStorage.getItem(bucket) || "null"); return p && typeof p.chave === "string" && typeof p.id === "string" ? p : null; } catch { return null; } });
  const bloqueado = busy || !!pendente;
  const falha = (e: unknown) => setErro(e instanceof Error ? e.message : "Não foi possível concluir a operação.");
  const receber = useCallback((v: Recebimento) => { if (v.unidade !== unidade.unidade) throw new Error("Selecione a unidade destinatária deste MTR."); setR(v); setForm(iniciar(v)); setConfirmou(false); setRevisando(false); setReload(n => n + 1); }, [unidade.unidade]);
  useEffect(() => {
    const c = new AbortController();
    void api.listar(unidade.vinculo_id, busca, c.signal).then(v => { if (!c.signal.aborted) setLista(v); }).catch(e => { if (!c.signal.aborted) falha(e); });
    return () => c.abort();
  }, [unidade.vinculo_id, busca, reload]);
  useEffect(() => {
    const c = new AbortController(); const id = new URLSearchParams(location.search).get("recebimento");
    if (id) void api.obter(id, c.signal).then(v => { if (!c.signal.aborted) receber(v); }).catch(e => { if (!c.signal.aborted) falha(e); });
    void api.tratamentos(unidade.vinculo_id, c.signal).then(v => { if (!c.signal.aborted) setTratamentos(v); }).catch(() => { /* O tratamento original continua disponível; revisão valida no servidor. */ });
    return () => c.abort();
  }, [unidade.vinculo_id, receber]);
  async function consultar(numero: string) {
    if (bloqueado || !numero) return; setBusy(true); setErro(""); setAviso(""); setPessoa(null);
    try { receber(await api.consultar(unidade.vinculo_id, numero)); }
    catch (e) { falha(e); } finally { setBusy(false); }
  }
  async function executar(acao: "salvar" | "revisar" | "preparar" | "enviar" | "conciliar") {
    if (!r || !pessoa || bloqueado || !form) return;
    if (acao === "enviar" && !window.confirm(`Confirmar um único recebimento do MTR ${r.numero} no SIGOR de homologação?`)) return;
    setBusy(true); setErro(""); setAviso("");
    const p = { chave: novaChaveMTR(), id: r.id };
    if (acao !== "conciliar") { sessionStorage.setItem(bucket, JSON.stringify(p)); setPendente(p); }
    try {
      receber(await api.comando(r, acao, pessoa.token, p.chave, form));
      sessionStorage.removeItem(bucket); setPendente(null);
      setAviso(acao === "salvar" ? "Conferência salva. Revise os dados antes de registrar a intenção." : acao === "revisar" ? "Revisão registrada. A preparação da intenção ainda não envia ao SIGOR." : acao === "preparar" ? "Intenção registrada. O envio depende da autorização específica do projeto." : "Resultado atualizado. Confira a origem e a situação no histórico.");
    } catch (e) {
      if (resultadoIncerto(e) && acao !== "conciliar") setErro("Resposta não confirmada. Consulte o comando original antes de repetir qualquer operação.");
      else { sessionStorage.removeItem(bucket); setPendente(null); falha(e); }
    } finally { setBusy(false); }
  }
  async function recuperar() {
    if (!pendente || busy) return; setBusy(true); setErro("");
    try {
      const recibo = await servicoMTR.recibo(pendente.chave) as { id?: string };
      if (recibo.id !== pendente.id) throw new Error("O recibo não corresponde a este recebimento.");
      receber(await api.obter(pendente.id)); sessionStorage.removeItem(bucket); setPendente(null);
      setAviso("Comando recuperado sem repetir o envio.");
    } catch { setErro("Comando ainda não confirmado. Nenhuma nova tentativa foi liberada."); }
    finally { setBusy(false); }
  }
  function campo(k: "motorista" | "placa" | "observacoes", label: string, max: number) {
    return <label className="block text-sm">{label}<Input required={k !== "observacoes"} maxLength={max} value={form![k]} onChange={e => setForm(f => f && ({ ...f, [k]: k === "placa" ? e.target.value.toUpperCase().replace(/[^A-Z0-9]/g, "") : e.target.value }))} /></label>;
  }
  function alterarItem(indice: number, valor: Partial<ConferenciaRecebimento["itens"][number]>) { setForm(f => f && ({ ...f, itens: f.itens.map(i => i.indice === indice ? { ...i, ...valor } : i) })); }
  const sujo = !!r && !!form && JSON.stringify(form) !== JSON.stringify(iniciar(r));
  const incerto = !!r && ["ENVIANDO", "INDETERMINADO", "EM_CONCILIACAO"].includes(r.estado);
  const linha = (x: Recebimento) => <article key={x.id} className="flex flex-wrap items-center justify-between gap-3 rounded-xl border p-4">
    <div className="min-w-0 text-sm"><p className="font-semibold">MTR {x.numero}</p><p className="break-words text-muted-foreground">{x.original.geradora.nome} · {x.original.transportadora.nome}</p><p className="text-muted-foreground">Unidade {x.unidade} · {x.original.residuos.length} resíduo(s){x.original.data_emissao ? ` · ${new Date(x.original.data_emissao).toLocaleDateString("pt-BR")}` : ""}</p><p className="mt-1">{estadosRecebimento[x.estado] || x.estado}</p></div>
    <Button variant="outline" disabled={bloqueado} onClick={() => { setPessoa(null); receber(x); }}>Conferir recebimento</Button>
  </article>;
  return <div className="space-y-5">
    {erro && <p role="alert" className="rounded-xl border border-destructive/40 p-4 text-sm">{erro}</p>}
    {aviso && <p role="status" className="rounded-xl border border-primary/30 bg-primary/5 p-4 text-sm">{aviso}</p>}
    {pendente && <div className="space-y-2 rounded-xl border p-4"><p>Há um comando aguardando confirmação.</p><Button disabled={busy} onClick={() => void recuperar()}>Consultar comando original</Button></div>}
    {!r ? <>
      <Card><CardHeader><CardTitle>MTRs a receber</CardTitle></CardHeader><CardContent className="space-y-4">
        <form className="flex flex-wrap items-end gap-3" onSubmit={e => { e.preventDefault(); void consultar(busca); }}><label className="min-w-0 flex-1 text-sm">Número do MTR<Input inputMode="numeric" pattern="[0-9]+" maxLength={32} value={busca} onChange={e => setBusca(e.target.value.replace(/\D/g, ""))} /></label><Button disabled={bloqueado || !busca}>Consultar no SIGOR</Button></form>
        <p className="text-sm text-muted-foreground">A lista mostra os manifestos conhecidos pelo ZenWaste nesta unidade. Para outro MTR, consulte o número.</p>
        {!lista && <p role="status">Carregando manifestos…</p>}
        {lista && !lista.resultados.length && !lista.conhecidos.length && <p>Nenhum manifesto conhecido para esta pesquisa.</p>}
        {lista?.resultados.filter(x => !["CONFIRMADO", "SIMULADO"].includes(x.estado)).map(linha)}
        {lista?.conhecidos.map(x => <article key={x.numero} className="flex flex-wrap items-center justify-between gap-3 rounded-xl border p-4"><div><p>MTR {x.numero}</p><p className="text-sm text-muted-foreground">{x.geradora} · {x.situacao}</p></div><Button variant="outline" disabled={bloqueado} onClick={() => void consultar(x.numero)}>Conferir recebimento</Button></article>)}
      </CardContent></Card>
      <Card><CardHeader><CardTitle>Histórico de recebimentos</CardTitle></CardHeader><CardContent className="space-y-3">{lista?.resultados.filter(x => ["CONFIRMADO", "SIMULADO"].includes(x.estado)).map(linha)}{lista && !lista.resultados.some(x => ["CONFIRMADO", "SIMULADO"].includes(x.estado)) && <p className="text-sm text-muted-foreground">Nenhum recebimento concluído nesta unidade.</p>}</CardContent></Card>
    </> : form && <>
      <Button variant="ghost" disabled={bloqueado} onClick={() => { setR(null); setForm(null); setPessoa(null); }}>Voltar aos MTRs a receber</Button>
      <div className="grid items-start gap-5 lg:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]">
        <Card className="min-w-0"><CardHeader><CardTitle>Conferir recebimento · MTR {r.numero}</CardTitle><p className="text-sm text-muted-foreground">{estadosRecebimento[r.estado] || r.estado}</p></CardHeader><CardContent className="space-y-5">
          {!pessoa && <p className="text-sm text-muted-foreground">Use o responsável com representação SIGOR verificada. A grafia do nome deve corresponder ao cadastro oficial.</p>}
          <ResponsavelMTR individual pessoa={pessoa} disabled={bloqueado} registrar={setPessoa} falha={falha} />
          <form onSubmit={e => { e.preventDefault(); void executar("salvar"); }} className="space-y-5">
            <fieldset disabled={bloqueado || !r.editavel} className="space-y-4">
              <div className="grid gap-4 sm:grid-cols-2"><label className="text-sm">Data e hora do recebimento<Input required type="datetime-local" value={dataLocal(form.data)} onChange={e => setForm(f => f && ({ ...f, data: e.target.value ? new Date(e.target.value).toISOString() : "" }))} /></label>{campo("motorista", "Motorista", 120)}{campo("placa", "Placa do veículo", 7)}</div>
              {r.original.residuos.map(item => {
                const recebido = form.itens.find(i => i.indice === item.indice)!;
                const divergente = decimalCanonico(recebido.quantidade) !== decimalCanonico(item.marQuantidade);
                return <section key={item.indice} className="space-y-3 rounded-xl border p-4" aria-label={`Resíduo ${item.resCodigoIbama}`}>
                  <p className="font-medium">{item.descricao || item.resCodigoIbama}</p><p className="text-sm text-muted-foreground">Expedido: {item.marQuantidade} {item.uniDescricao || `unidade ${item.uniCodigo}`} · código {item.resCodigoIbama}</p>
                  <div className="grid gap-3 sm:grid-cols-2"><label className="text-sm">Quantidade recebida · {item.uniDescricao}<Input required inputMode="decimal" type="number" step="0.000001" min="0" value={recebido.quantidade} onChange={e => alterarItem(item.indice, { quantidade: e.target.value })} /></label>
                    <label className="text-sm">Tratamento no recebimento<select className="mt-1 min-h-10 w-full rounded-lg border bg-background p-2" value={recebido.tratamento} onChange={e => alterarItem(item.indice, { tratamento: Number(e.target.value) })}><option value={item.traCodigo}>{item.traDescricao || `Tratamento ${item.traCodigo}`} · original</option>{tratamentos.filter(t => t.codigo !== item.traCodigo).map(t => <option key={t.codigo} value={t.codigo}>{t.descricao}</option>)}</select></label></div>
                  <label className="block text-sm">Justificativa {divergente ? "· obrigatória para a divergência" : "· opcional"}<Input required={divergente} maxLength={1000} value={recebido.justificativa} onChange={e => alterarItem(item.indice, { justificativa: e.target.value })} /></label>
                  <details className="text-sm text-muted-foreground"><summary className="cursor-pointer">Classificação original da geradora</summary><p className="mt-2">Classe: {item.claDescricao} · Estado físico: {item.tieDescricao} · Acondicionamento: {item.tiaDescricao} · Tratamento: {item.traDescricao}</p></details>
                </section>;
              })}
              {campo("observacoes", "Observações", 1000)}
            </fieldset>
            {r.editavel && <div className="flex flex-wrap gap-3"><Button type="submit" variant="outline" disabled={bloqueado || !pessoa}>Salvar conferência</Button><Button type="button" disabled={bloqueado || !pessoa || sujo || !r.dados.itens} onClick={() => { setRevisando(true); setConfirmou(false); }}>Revisar recebimento</Button></div>}
          </form>
          {revisando && <section aria-label="Revisão do recebimento" className="space-y-3 rounded-xl border border-primary/30 bg-primary/5 p-4"><h2 className="font-semibold">Revise antes de confirmar</h2><p className="text-sm">{new Date(form.data).toLocaleString("pt-BR")} · {form.motorista} · {form.placa}</p>{form.itens.map((i, n) => <p className="text-sm" key={i.indice}>{r.original.residuos[n].resCodigoIbama}: expedido {r.original.residuos[n].marQuantidade} → recebido {i.quantidade} · tratamento {i.tratamento}{i.justificativa && ` · ${i.justificativa}`}</p>)}<p className="text-sm">Responsável: {pessoa?.nome}</p><label className="flex items-start gap-2 text-sm"><input type="checkbox" checked={confirmou} onChange={e => setConfirmou(e.target.checked)} />Conferi os resíduos, as quantidades, o tratamento e a unidade destinadora.</label><Button disabled={bloqueado || !confirmou || sujo} onClick={() => void executar("revisar")}>Registrar revisão</Button></section>}
          {r.estado === "VALIDADO" && <Button disabled={bloqueado || !pessoa || sujo} onClick={() => void executar("preparar")}>Registrar intenção · sem enviar</Button>}
          {r.estado === "AGUARDANDO_AUTORIZACAO" && <section className="space-y-3 rounded-xl border p-4"><h2 className="font-semibold">Confirmar no SIGOR de homologação</h2><p className="text-sm text-muted-foreground">{r.autorizado_projeto ? "A revisão está autorizada para uma única tentativa." : "A intenção está pronta. O responsável pelo projeto precisa autorizar este manifesto e esta revisão antes do envio."}</p><label className="flex gap-2 text-sm"><input type="checkbox" checked={confirmou} disabled={bloqueado || !r.autorizado_projeto || sujo} onChange={e => setConfirmou(e.target.checked)} />Autorizo um único envio do recebimento ao SIGOR de homologação.</label><Button disabled={bloqueado || !pessoa || !confirmou || !r.autorizado_projeto || sujo} onClick={() => void executar("enviar")}>Confirmar recebimento no SIGOR</Button></section>}
          {incerto && <div className="space-y-3 rounded-xl border border-warning/40 p-4"><p>O recebimento não foi confirmado. A conciliação consulta o manifesto sem reenviar a API de recebimento.</p><Button disabled={bloqueado || !pessoa} onClick={() => void executar("conciliar")}>Conciliar no SIGOR · sem reenviar</Button></div>}
        </CardContent></Card>
        <aside className="space-y-5"><Card><CardHeader><CardTitle>Declaração da geradora</CardTitle></CardHeader><CardContent className="space-y-4 text-sm">{([ ["Geradora", r.original.geradora], ["Transportadora", r.original.transportadora], ["Destinadora", r.original.destinadora] ] as const).map(([titulo, p]) => <div key={titulo}><p className="font-semibold">{titulo}</p><p className="break-words">{p.nome}</p><p className="text-muted-foreground">{p.documento} · unidade {p.unidade}</p></div>)}<p>Estado no SIGOR na consulta: {r.original.situacao}</p><p className="text-muted-foreground">Recebimento ambiental, entrega da carga, pagamento e CDF são etapas independentes.</p></CardContent></Card>
          <Card><CardHeader><CardTitle>Situação da integração</CardTitle></CardHeader><CardContent className="space-y-3 text-sm"><p>{estadosRecebimento[r.estado]}</p><p>Tentativas de envio: {r.tentativas} / 1</p>{r.resultado.origem && <p>Origem: {r.resultado.origem === "MOCK" ? "Simulação MOCK · sem confirmação governamental" : "SIGOR de homologação"}</p>}{r.resultado.verificado_em && <p>Última verificação: {new Date(r.resultado.verificado_em).toLocaleString("pt-BR")}</p>}<Button variant="outline" disabled={bloqueado} onClick={async () => { setBusy(true); try { receber(await api.obter(r.id)); } catch(e) { falha(e); } finally { setBusy(false); } }}>Atualizar resultado</Button><details><summary className="cursor-pointer">Identificadores da revisão</summary><p className="mt-2 break-all font-mono text-xs">{r.id}<br />{r.revisao_sha256}</p></details></CardContent></Card>
        </aside>
      </div>
      <details className="rounded-xl border p-4"><summary className="cursor-pointer font-medium">Histórico do recebimento</summary><ol className="mt-3 space-y-3 text-sm">{r.historico.map(e => <li key={e.id}><time>{new Date(e.criado_em).toLocaleString("pt-BR")}</time> · {e.acao.replace(/_/g, " ").toLowerCase()}{typeof e.detalhes.codigo === "string" && <p className="text-muted-foreground">{e.detalhes.codigo}</p>}</li>)}</ol></details>
    </>}
  </div>;
}
