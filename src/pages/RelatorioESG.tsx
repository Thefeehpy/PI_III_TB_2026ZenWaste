import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { ChevronDown, FileDown, Pencil, Plus, Trash2, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { useAuth } from "@/contexts/AuthContext";
import { requisitar } from "@/services/cliente-http";
import type { AnaliseESG } from "@/features/esg/CentralESG";
import ResumoAmbiental from "@/features/esg/ResumoAmbiental";
import RelatorioImpressao from "@/features/esg/RelatorioImpressao";

export type Registro = { id: string; produto: number; produto_nome: string; categoria: string; data: string; quantidade_kg: string; destino: string; referencia: string; fator_evitado: string | null; fonte_evitado: string; distancia_km: string | null; fator_transporte: string | null; fonte_transporte: string; co2_evitado_kg: string | null; co2_transporte_kg: string | null };
export type Relatorio = { empresa: string; inicio: string; fim: string; analise?: AnaliseESG; resumo: { quantidade_kg: string; registros: number; co2_evitado_kg: string | null; registros_com_fator_evitado: number; co2_transporte_kg: string | null; registros_com_transporte: number }; operacao: { entregas_completas: number; entregas_com_ressalva: number; massa_entregue_kg: string | null; entregas_sem_massa: number }; categorias: { nome: string; quantidade_kg: string }[]; registros: Registro[]; produtos: { id: number; nome: string; categoria: string }[] };
type Formulario = { produto: string; data: string; quantidade_kg: string; destino: string; referencia: string; fator_evitado: string; fonte_evitado: string; distancia_km: string; fator_transporte: string; fonte_transporte: string };
const vazio = (): Formulario => ({ produto: "", data: new Date().toLocaleDateString("sv-SE"), quantidade_kg: "", destino: "", referencia: "", fator_evitado: "", fonte_evitado: "", distancia_km: "", fator_transporte: "", fonte_transporte: "" });
const numero = (valor: string | null) => {
  if (valor === null) return "Não calculado";
  const [inteira, fracao = ""] = valor.split(".");
  const inteiraFormatada = inteira.replace(/\B(?=(\d{3})+(?!\d))/g, ".");
  const fracaoSignificativa = fracao.replace(/0+$/, "");
  return fracaoSignificativa ? `${inteiraFormatada},${fracaoSignificativa}` : inteiraFormatada;
};
const campo = "w-full rounded-md border border-input bg-background px-3 py-2 text-sm";

export default function RelatorioESG() {
  const { user, sessionVersion } = useAuth();
  return <Pagina key={`${user?.id}:${sessionVersion}`} />;
}

function Pagina() {
  const [inicio, setInicio] = useState(""); const [fim, setFim] = useState(""); const [produtoFiltro, setProdutoFiltro] = useState("");
  const [dados, setDados] = useState<Relatorio | null>(null); const [erro, setErro] = useState("");
  const [carregando, setCarregando] = useState(true); const [ocupado, setOcupado] = useState(false);
  const geracao = useRef(0);
  const [form, setForm] = useState<Formulario>(vazio); const [editando, setEditando] = useState<string | null>(null); const [aberto, setAberto] = useState(false);
  const carregar = useCallback(async (signal?: AbortSignal) => {
    const parametros = new URLSearchParams(); if (inicio) parametros.set("inicio", inicio); if (fim) parametros.set("fim", fim); if (produtoFiltro) parametros.set("produto", produtoFiltro);
    const atual = ++geracao.current;
    setCarregando(true); setDados(null); setErro("");
    try { const resposta = await requisitar<Relatorio>(`/esg/relatorio/?${parametros}`, { signal }); if (!signal?.aborted && atual === geracao.current) setDados(resposta); }
    catch (e) { if (!signal?.aborted && atual === geracao.current) { setDados(null); setErro(e instanceof Error ? e.message : "Não foi possível carregar o relatório."); } }
    finally { if (!signal?.aborted && atual === geracao.current) setCarregando(false); }
  }, [inicio, fim, produtoFiltro]);
  useEffect(() => { const controller = new AbortController(); void carregar(controller.signal); return () => controller.abort(); }, [carregar]);
  const alterar = (chave: keyof Formulario, valor: string) => setForm(atual => ({ ...atual, [chave]: valor }));
  function novo() { setForm(vazio()); setEditando(null); setAberto(true); setErro(""); }
  function editar(r: Registro) { setForm({ produto: String(r.produto), data: r.data, quantidade_kg: r.quantidade_kg, destino: r.destino, referencia: r.referencia, fator_evitado: r.fator_evitado ?? "", fonte_evitado: r.fonte_evitado, distancia_km: r.distancia_km ?? "", fator_transporte: r.fator_transporte ?? "", fonte_transporte: r.fonte_transporte }); setEditando(r.id); setAberto(true); window.scrollTo({ top: 0, behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" }); }
  async function salvar(e: FormEvent) {
    e.preventDefault(); if (ocupado) return; setOcupado(true); setErro("");
    const payload = { ...form, produto: Number(form.produto), fator_evitado: form.fator_evitado || null, distancia_km: form.distancia_km || null, fator_transporte: form.fator_transporte || null };
    try { await requisitar(editando ? `/esg/registros/${editando}/` : "/esg/registros/", { method: editando ? "PATCH" : "POST", body: JSON.stringify(payload) }); setAberto(false); setForm(vazio()); setEditando(null); await carregar(); }
    catch (e) { setErro(e instanceof Error ? e.message : "Não foi possível salvar."); } finally { setOcupado(false); }
  }
  async function excluir(r: Registro) {
    if (ocupado || !window.confirm(`Excluir o registro de ${r.produto_nome} de ${r.data}?`)) return;
    setOcupado(true); setErro("");
    try { await requisitar(`/esg/registros/${r.id}/`, { method: "DELETE" }); await carregar(); }
    catch (e) { setErro(e instanceof Error ? e.message : "Não foi possível excluir."); } finally { setOcupado(false); }
  }
  function exportarCSV() {
    if (!dados) return;
    const linhas = [["Data", "Produto", "Categoria", "Quantidade (kg)", "Destino", "Referência", "Fator evitado (kg CO2e/kg)", "Fonte evitado", "CO2e evitado (kg)", "Distância (km)", "Fator transporte (kg CO2e/t.km)", "Fonte transporte", "CO2e transporte (kg)"], ...dados.registros.map(r => [r.data, r.produto_nome, r.categoria, r.quantidade_kg, r.destino, r.referencia, r.fator_evitado ?? "", r.fonte_evitado, r.co2_evitado_kg ?? "", r.distancia_km ?? "", r.fator_transporte ?? "", r.fonte_transporte, r.co2_transporte_kg ?? ""])];
    const csv = linhas.map(l => l.map(v => `"${String(v).replace(/^[\s]*[=+@\-\t\r]/, match => "'" + match).replace(/"/g, '""')}"`).join(";")).join("\r\n");
    const url = URL.createObjectURL(new Blob(["\ufeff", csv], { type: "text/csv;charset=utf-8" })); const link = document.createElement("a"); link.href = url; link.download = "zenwaste-relatorio-ambiental.csv"; link.click(); URL.revokeObjectURL(url);
  }
  const resumo = dados?.resumo && dados.analise ? {
    ...dados.resumo,
    quantidade_kg: dados.analise.indicadores.find(i => i.id === "massa_declarada")?.valor ?? dados.resumo.quantidade_kg,
    co2_evitado_kg: dados.analise.indicadores.find(i => i.id === "emissao_evitada")?.valor ?? null,
    co2_transporte_kg: dados.analise.indicadores.find(i => i.id === "emissao_transporte")?.valor ?? null,
    registros_com_fator_evitado: dados.analise.cobertura.com_fator_evitado,
    registros_com_transporte: dados.analise.cobertura.com_fator_transporte,
  } : dados?.resumo;
  return <div className="esg-relatorio mx-auto max-w-7xl space-y-6">
    <style>{`.esg-impressao { display: none; } .esg-relatorio details[open] > div { animation: esg-details 200ms ease-out; } @keyframes esg-details { from { opacity: 0; transform: translateY(-4px); } to { opacity: 1; transform: translateY(0); } } @media (prefers-reduced-motion: reduce) { .esg-relatorio details[open] > div { animation: none; } } @media print { @page { margin: 16mm; } body * { visibility: hidden !important; } main { overflow: visible !important; } .esg-relatorio, .esg-relatorio * { visibility: visible !important; color: #111 !important; background-color: white !important; } .esg-relatorio { position: absolute; left: 0; top: 0; width: 100%; } .esg-tela { display: none !important; } .esg-impressao { display: block; font: 10pt/1.5 Arial, sans-serif; } .esg-impressao h1 { font-size: 28pt; margin: 12mm 0 2mm; } .esg-impressao h2 { font-size: 15pt; margin: 8mm 0 3mm; } .esg-impressao h3 { font-size: 11pt; margin: 4mm 0 1mm; } .esg-impressao p { margin: 2mm 0; overflow-wrap: anywhere; } .esg-impressao table { width: 100%; border-collapse: collapse; margin: 4mm 0; } .esg-impressao th, .esg-impressao td { border: 1px solid #bbb; padding: 2mm; text-align: left; vertical-align: top; overflow-wrap: anywhere; } .esg-registro-impresso { border-top: 1px solid #bbb; padding: 2mm 0; break-inside: avoid; } .esg-impressao tr { break-inside: avoid; } .esg-impressao footer { margin-top: 10mm; border-top: 1px solid #aaa; padding-top: 3mm; font-size: 8pt; } }`}</style>
    {dados && <RelatorioImpressao dados={dados} material={dados.produtos.find(p => String(p.id) === produtoFiltro)?.nome || ""} />}
    <div className="esg-tela space-y-6">
    <header className="relative overflow-hidden rounded-[26px] border border-emerald-300/20 bg-[linear-gradient(125deg,#0c3d30_0%,#167653_60%,#2b8a60_100%)] px-5 py-5 text-white shadow-sm sm:px-7">
      <div className="relative flex flex-wrap items-center justify-between gap-4">
        <div className="min-w-0">
          <h1 className="font-display text-xl font-semibold tracking-tight sm:text-2xl">Relatório ambiental</h1>
          <p className="mt-1 text-sm text-white/80">Indicadores e evidências para análise de crédito verde.</p>
          {dados && <p className="mt-2 text-xs text-white/75">{dados.empresa} · {inicio || fim ? `${inicio || "Início"} a ${fim || "sem data final"}` : "Todo o período"}</p>}
        </div>
        <div className="esg-nao-imprimir flex shrink-0 flex-wrap gap-2">
          <Button variant="outline" className="border-white/30 bg-white/10 text-white hover:bg-white/20 hover:text-white" onClick={exportarCSV} disabled={!dados}><FileDown /> CSV</Button>
          <Button variant="outline" className="border-white/30 bg-white/10 text-white hover:bg-white/20 hover:text-white" onClick={() => window.print()} disabled={!dados}><FileDown /> Imprimir / PDF</Button>
        </div>
      </div>
    </header>
    <div className="esg-nao-imprimir grid grid-cols-2 items-end gap-3 sm:flex sm:flex-wrap">
      <label className="min-w-0 space-y-1 text-xs font-medium text-muted-foreground">De<Input className="min-w-0 bg-card text-foreground" type="date" value={inicio} onChange={e => setInicio(e.target.value)} /></label>
      <label className="min-w-0 space-y-1 text-xs font-medium text-muted-foreground">Até<Input className="min-w-0 bg-card text-foreground" type="date" value={fim} onChange={e => setFim(e.target.value)} /></label>
      <label className="col-span-2 min-w-0 flex-1 space-y-1 text-xs font-medium text-muted-foreground sm:min-w-48">Material<select className={`${campo} bg-card text-foreground`} value={produtoFiltro} onChange={e => setProdutoFiltro(e.target.value)}><option value="">Todos os materiais</option>{dados?.produtos.map(p => <option key={p.id} value={p.id}>{p.nome}</option>)}</select></label>
      <Button variant="ghost" onClick={() => { setInicio(""); setFim(""); setProdutoFiltro(""); }}>Limpar filtros</Button>
      <Button className="sm:ml-auto" onClick={novo} disabled={!dados || !dados.produtos.length}><Plus /> Novo registro</Button>
    </div>
    {erro && <p role="alert" className="rounded-lg border border-destructive/30 bg-destructive/10 p-4 text-sm text-destructive">{erro}</p>}
    {dados && !dados.produtos.length && <p className="esg-nao-imprimir rounded-lg border bg-muted/40 p-4 text-sm">Para criar um registro, primeiro cadastre um produto ativo na tela de estoque.</p>}
    {aberto && <Card className="esg-nao-imprimir"><CardHeader><div className="flex items-center justify-between"><CardTitle>{editando ? "Editar registro" : "Declarar reaproveitamento"}</CardTitle><Button variant="ghost" size="icon" aria-label="Fechar formulário" onClick={() => setAberto(false)}><X /></Button></div><p className="text-sm text-muted-foreground">Registre apenas reaproveitamentos conhecidos. Informe uma referência para consulta; os fatores são opcionais.</p></CardHeader><CardContent><form onSubmit={salvar} className="grid gap-4 md:grid-cols-2">
      <label className="space-y-1 text-sm font-medium">Produto do estoque<select required className={campo} value={form.produto} onChange={e => alterar("produto", e.target.value)}><option value="">Selecione um produto</option>{dados?.produtos.map(p => <option value={p.id} key={p.id}>{p.nome} · {p.categoria}</option>)}{editando && !dados?.produtos.some(p => String(p.id) === form.produto) && <option value={form.produto}>Produto inativo do registro</option>}</select></label>
      <label className="space-y-1 text-sm font-medium">Data do reaproveitamento<Input required type="date" value={form.data} onChange={e => alterar("data", e.target.value)} /></label>
      <label className="space-y-1 text-sm font-medium">Quantidade reaproveitada (kg)<Input required type="number" min="0.001" step="0.001" value={form.quantidade_kg} onChange={e => alterar("quantidade_kg", e.target.value)} /></label>
      <label className="space-y-1 text-sm font-medium">Destino<Input required maxLength={200} value={form.destino} onChange={e => alterar("destino", e.target.value)} placeholder="Empresa ou local de destino" /></label>
      <label className="space-y-1 text-sm font-medium md:col-span-2">Referência do comprovante<Input required maxLength={200} value={form.referencia} onChange={e => alterar("referencia", e.target.value)} placeholder="Número do documento ou outra referência" /></label>
      <div className="md:col-span-2 mt-2 border-t pt-4"><h3 className="font-semibold">Estimativa de emissões evitadas <span className="font-normal text-muted-foreground">· opcional</span></h3><p className="mt-1 text-sm text-muted-foreground">Quantidade em kg × fator (kg CO₂e por kg de material).</p></div>
      <label className="space-y-1 text-sm font-medium">Fator de emissão evitada<Input type="number" min="0" step="0.000001" value={form.fator_evitado} onChange={e => alterar("fator_evitado", e.target.value)} /></label><label className="space-y-1 text-sm font-medium">Fonte do fator<Input maxLength={500} value={form.fonte_evitado} onChange={e => alterar("fonte_evitado", e.target.value)} placeholder="Fonte, ano e referência" /></label>
      <div className="md:col-span-2 mt-2 border-t pt-4"><h3 className="font-semibold">Estimativa do transporte <span className="font-normal text-muted-foreground">· opcional</span></h3><p className="mt-1 text-sm text-muted-foreground">Quantidade em toneladas × distância em km × fator (kg CO₂e por tonelada-km).</p></div>
      <label className="space-y-1 text-sm font-medium">Distância percorrida (km)<Input type="number" min="0" step="0.001" value={form.distancia_km} onChange={e => alterar("distancia_km", e.target.value)} /></label><label className="space-y-1 text-sm font-medium">Fator de transporte<Input type="number" min="0" step="0.000001" value={form.fator_transporte} onChange={e => alterar("fator_transporte", e.target.value)} /></label><label className="space-y-1 text-sm font-medium md:col-span-2">Fonte do fator de transporte<Input maxLength={500} value={form.fonte_transporte} onChange={e => alterar("fonte_transporte", e.target.value)} placeholder="Fonte, ano, tipo de veículo e referência" /></label>
      <div className="md:col-span-2 flex gap-2"><Button type="submit" disabled={ocupado}>{ocupado ? "Salvando..." : "Salvar registro"}</Button><Button type="button" variant="outline" onClick={() => setAberto(false)}>Cancelar</Button></div>
    </form></CardContent></Card>}
    {carregando && <p role="status">Carregando relatório...</p>}
    {dados && resumo && <><ResumoAmbiental dados={dados} resumo={resumo} editar={editar} />
      <details className="group rounded-[26px] border bg-card p-5"><summary className="flex cursor-pointer list-none items-center justify-between gap-3 font-semibold">Fontes e metodologia<ChevronDown className="h-4 w-4 transition-transform duration-200 group-open:rotate-180 motion-reduce:transition-none" /></summary><div className="mt-4 space-y-4 text-sm">
      <div className="rounded-xl border p-4">
        <h2 className="font-semibold">Emissões do transporte · estimativa</h2>
        <p className="mt-2">{resumo.co2_transporte_kg === null ? "Não calculado" : `${numero(resumo.co2_transporte_kg)} kg CO₂e`}</p>
        <p className="mt-1 text-xs text-muted-foreground">{resumo.registros_com_transporte} de {resumo.registros} registros com dados para cálculo.</p>
      </div>
      {dados.analise && <div className="space-y-3">
        {dados.analise.indicadores.map(indicador => <div key={indicador.id} className="rounded-xl border p-4">
          <h3 className="font-semibold">{indicador.nome}</h3>
          <p className="mt-1 text-muted-foreground">{indicador.formula} · Fonte: {indicador.fonte}</p>
          <p className="mt-1 text-xs text-muted-foreground">{indicador.limite}</p>
        </div>)}
        {dados.analise.limitacoes.length > 0 && <ul className="list-disc space-y-2 pl-5 text-muted-foreground">{dados.analise.limitacoes.map(limite => <li key={limite}>{limite}</li>)}</ul>}
      </div>}
      <div className="rounded-xl border bg-muted/40 p-4 text-sm text-muted-foreground"><strong className="text-foreground">Como interpretar:</strong> resultados são declarações da empresa e estimativas calculadas apenas para registros com dados suficientes. Evitado e transporte são indicadores separados. A existência de um produto em estoque ou de um MTR simulado não comprova reaproveitamento. Este relatório aborda o componente ambiental, não certifica desempenho ESG completo.</div>
      <Card><CardHeader><CardTitle>Entregas registradas no ZenWaste</CardTitle></CardHeader><CardContent>{produtoFiltro ? <p className="text-sm text-muted-foreground">As entregas não possuem vínculo validado com este filtro de material. Limpe o filtro para consultar os dados gerais.</p> : <><p className="text-sm">{dados.operacao.entregas_completas} entrega(s) confirmada(s) integralmente · {dados.operacao.entregas_com_ressalva} com ressalva</p><p className="mt-2 text-sm text-muted-foreground">Massa conhecida nas entregas completas: {dados.operacao.massa_entregue_kg === null ? "não informada" : `${numero(dados.operacao.massa_entregue_kg)} kg`}. {dados.operacao.entregas_sem_massa} entrega(s) sem massa conversível. A entrega não comprova reaproveitamento e não é somada às declarações.</p></>}</CardContent></Card>
      </div></details>
      <details id="registros-esg" className="group scroll-mt-4 rounded-[26px] border bg-card p-5"><summary className="flex cursor-pointer list-none items-center justify-between gap-3 font-semibold">Registros e referências<ChevronDown className="h-4 w-4 transition-transform duration-200 group-open:rotate-180 motion-reduce:transition-none" /></summary><div className="mt-4 space-y-3">{dados.registros.map(r => <article key={r.id} className="rounded-xl border bg-card p-5"><div className="flex flex-wrap justify-between gap-3"><div><h3 className="font-semibold">{r.produto_nome} <span className="font-normal text-muted-foreground">· {r.categoria}</span></h3><p className="mt-1 text-sm text-muted-foreground">{r.data.split("-").reverse().join("/")} · {numero(r.quantidade_kg)} kg · Destino: {r.destino}</p><p className="mt-1 text-sm">Referência: {r.referencia}</p></div><div className="esg-nao-imprimir flex gap-1"><Button variant="ghost" size="icon" aria-label={`Editar ${r.produto_nome}`} onClick={() => editar(r)}><Pencil /></Button><Button variant="ghost" size="icon" aria-label={`Excluir ${r.produto_nome}`} disabled={ocupado} onClick={() => void excluir(r)}><Trash2 /></Button></div></div><div className="mt-4 grid gap-3 border-t pt-4 text-sm md:grid-cols-2"><div><strong>Emissões evitadas:</strong> {r.co2_evitado_kg === null ? "não calculadas" : `${numero(r.co2_evitado_kg)} kg CO₂e`} {r.fator_evitado !== null && <p className="mt-1 text-muted-foreground">{numero(r.quantidade_kg)} kg × {numero(r.fator_evitado)} kg CO₂e/kg. Fonte: {r.fonte_evitado}</p>}</div><div><strong>Transporte:</strong> {r.co2_transporte_kg === null ? "não calculado" : `${numero(r.co2_transporte_kg)} kg CO₂e`} {r.fator_transporte !== null && <p className="mt-1 text-muted-foreground">{numero(r.quantidade_kg)} kg ÷ 1.000 × {numero(r.distancia_km)} km × {numero(r.fator_transporte)} kg CO₂e/t.km. Fonte: {r.fonte_transporte}</p>}</div></div></article>)}{!dados.registros.length && <p className="rounded-xl border border-dashed p-6 text-sm text-muted-foreground">Nenhum registro para o período selecionado. Use “Novo registro” para começar.</p>}</div></details></>}
    </div>
  </div>;
}
