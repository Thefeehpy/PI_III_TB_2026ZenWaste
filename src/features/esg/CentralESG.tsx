import { useState, type FormEvent } from "react";
import { Activity, ArrowUpRight, CircleHelp, ClipboardCheck, Database, Leaf, ShieldCheck, Sparkles, Users } from "lucide-react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { requisitar } from "@/services/cliente-http";

export type AnaliseESG = {
  versao_metodologica: string;
  indicadores: { id: string; nome: string; valor: string | null; unidade: string; natureza: string; fonte: string; formula: string; limite: string }[];
  cobertura: { registros: number; com_fator_evitado: number; percentual_fator_evitado: string | null; com_fator_transporte: number; percentual_fator_transporte: string | null; possiveis_duplicatas: number };
  evolucao_mensal: { mes: string; quantidade_kg: string }[];
  categorias: { nome: string; quantidade_kg: string }[];
  comparacao: { inicio: string; fim: string; massa_kg: string; variacao_kg: string; variacao_percentual: string | null } | null;
  indisponiveis: { id: string; nome: string; motivo: string }[];
  limitacoes: string[];
};

function numero(valor: string | null) {
  if (valor === null) return "Indisponível";
  const [inteira, decimal = ""] = valor.split(".");
  const formatada = inteira.replace(/\B(?=(\d{3})+(?!\d))/g, ".");
  const fracao = decimal.replace(/0+$/, "");
  return fracao ? `${formatada},${fracao}` : formatada;
}

const secoes = [
  { id: "visao", nome: "Visão geral", icon: Activity },
  { id: "ambiental", nome: "Ambiental", icon: Leaf },
  { id: "social", nome: "Social", icon: Users },
  { id: "governanca", nome: "Governança", icon: ShieldCheck },
  { id: "inteligencia", nome: "Inteligência ESG", icon: Sparkles },
  { id: "metodologia", nome: "Metodologia", icon: CircleHelp },
] as const;
type Secao = typeof secoes[number]["id"];

export default function CentralESG({ analise, inicio = "", fim = "", produto = "" }: { analise: AnaliseESG; inicio?: string; fim?: string; produto?: string }) {
  const [secao, setSecao] = useState<Secao>("visao");
  const [pergunta, setPergunta] = useState("");
  const [resposta, setResposta] = useState<{ status: string; mensagem?: string; observacoes?: string[]; aviso?: string } | null>(null);
  const [consultando, setConsultando] = useState(false);
  const { cobertura, comparacao } = analise;
  const serie = analise.evolucao_mensal.map(item => ({ ...item, grafico: Number(item.quantidade_kg) }));
  const indisponiveis = secao === "social" ? ["social"] : secao === "governanca" ? ["governanca", "destinacao_comprovada"] : [];
  async function perguntar(evento: FormEvent) {
    evento.preventDefault();
    if (consultando || !pergunta.trim()) return;
    setConsultando(true); setResposta(null);
    try {
      setResposta(await requisitar("/esg/inteligencia/", { method: "POST", body: JSON.stringify({ pergunta, inicio, fim, produto }) }));
    } catch {
      setResposta({ status: "indisponivel", mensagem: "Não foi possível consultar a inteligência agora." });
    } finally { setConsultando(false); }
  }
  return <section aria-label="Central de sustentabilidade" className="space-y-5">
    <div className="relative overflow-hidden rounded-2xl bg-[#12392d] px-6 py-7 text-white shadow-lg shadow-emerald-950/10 sm:px-8">
      <div aria-hidden="true" className="absolute -right-10 -top-24 h-64 w-64 rounded-full bg-emerald-300/15 blur-3xl" />
      <div className="relative flex flex-wrap items-end justify-between gap-4">
        <div><p className="mb-2 flex items-center gap-2 text-xs font-semibold uppercase tracking-[.18em] text-emerald-200"><Sparkles className="h-4 w-4" /> ZenWaste ESG Intelligence</p>
          <h2 className="text-2xl font-semibold tracking-tight sm:text-3xl">Dados para uma operação mais circular</h2>
          <p className="mt-2 max-w-2xl text-sm leading-6 text-emerald-50/75">Acompanhe suas declarações e estimativas ambientais com transparência sobre fontes e cobertura.</p></div>
        <span className="inline-flex items-center gap-2 rounded-full border border-emerald-200/20 bg-white/10 px-3 py-1.5 text-xs text-emerald-50"><Database className="h-3.5 w-3.5" /> Dados declarados pela empresa</span>
      </div>
    </div>
    <nav aria-label="Dimensões ESG" className="esg-nao-imprimir flex gap-1 overflow-x-auto border-b pb-1">
      {secoes.map(({ id, nome, icon: Icon }) => <button key={id} type="button" onClick={() => setSecao(id)} aria-current={secao === id ? "page" : undefined} className={`inline-flex shrink-0 items-center gap-2 rounded-lg px-3 py-2.5 text-sm font-medium transition-colors ${secao === id ? "bg-primary/10 text-primary" : "text-muted-foreground hover:bg-muted hover:text-foreground"}`}><Icon className="h-4 w-4" />{nome}</button>)}
    </nav>
    {(secao === "visao" || secao === "ambiental") && <>
      <div className="grid gap-4 lg:grid-cols-[1.65fr_1fr]">
        <div className="rounded-2xl border bg-card p-5 shadow-sm sm:p-6">
          <div className="flex flex-wrap items-start justify-between gap-3"><div><p className="text-xs font-semibold uppercase tracking-wider text-primary">Evolução</p><h3 className="mt-1 text-lg font-semibold">Reaproveitamento declarado</h3><p className="mt-1 text-sm text-muted-foreground">Massa informada por mês · kg</p></div><span className="rounded-full bg-primary/10 px-3 py-1 text-xs font-medium text-primary">Declaração</span></div>
          {serie.length ? <div className="mt-5 h-52" aria-label="Gráfico de massa declarada por mês"><ResponsiveContainer width="100%" height="100%"><BarChart data={serie} margin={{ top: 8, right: 5, left: 0, bottom: 0 }}><CartesianGrid strokeDasharray="3 5" vertical={false} stroke="hsl(var(--border))" /><XAxis dataKey="mes" tickLine={false} axisLine={false} fontSize={11} /><YAxis tickLine={false} axisLine={false} fontSize={11} width={50} /><Tooltip formatter={(_valor, _nome, item) => [`${numero(item.payload.quantidade_kg)} kg`, "Declarado"]} /><Bar dataKey="grafico" fill="hsl(var(--primary))" radius={[5, 5, 0, 0]} maxBarSize={48} isAnimationActive={false} /></BarChart></ResponsiveContainer></div> : <div className="mt-5 flex h-52 items-center justify-center rounded-xl border border-dashed bg-muted/20 px-4 text-center text-sm text-muted-foreground">Ainda não há declarações para apresentar neste período.</div>}
        </div>
        <div className="rounded-2xl border bg-card p-5 shadow-sm sm:p-6"><div className="flex items-center gap-2 text-primary"><ClipboardCheck className="h-5 w-5" /><h3 className="font-semibold text-foreground">Qualidade dos dados</h3></div><p className="mt-2 text-sm text-muted-foreground">Cobertura sobre {cobertura.registros} registro(s) declarado(s).</p>
          <Cobertura nome="Fator de emissões evitadas" valor={cobertura.percentual_fator_evitado} />
          <Cobertura nome="Dados do transporte" valor={cobertura.percentual_fator_transporte} />
          <p className="mt-5 rounded-xl bg-muted/50 p-3 text-xs leading-5 text-muted-foreground">{cobertura.possiveis_duplicatas ? `${cobertura.possiveis_duplicatas} possível(is) duplicidade(s) para revisão. Nenhum registro foi removido automaticamente.` : "A ausência de alertas não comprova a qualidade ou a origem das evidências."}</p>
        </div>
      </div>
      <div className="grid gap-4 md:grid-cols-2"><div className="rounded-2xl border bg-card p-5 shadow-sm"><h3 className="font-semibold">Comparação de períodos</h3>{comparacao ? <><p className="mt-2 text-sm text-muted-foreground">Período anterior de mesma duração: {comparacao.inicio} a {comparacao.fim}.</p><p className="mt-3 flex items-center gap-2 text-lg font-semibold"><ArrowUpRight className="h-4 w-4 text-primary" /> {numero(comparacao.variacao_kg)} kg <span className="text-sm font-normal text-muted-foreground">{comparacao.variacao_percentual === null ? "· percentual indisponível: base anterior zero" : `· ${numero(comparacao.variacao_percentual)}%`}</span></p></> : <p className="mt-2 text-sm text-muted-foreground">Selecione uma data inicial e final para comparar com um período anterior de mesma duração.</p>}</div>
        <div className="rounded-2xl border bg-card p-5 shadow-sm"><h3 className="font-semibold">Próximas oportunidades</h3><p className="mt-2 text-sm leading-6 text-muted-foreground">{cobertura.registros === 0 ? "Comece cadastrando declarações de reaproveitamento para acompanhar sua evolução." : cobertura.com_fator_evitado < cobertura.registros ? "Complemente os fatores e suas fontes nos registros existentes para ampliar a cobertura das estimativas." : "Revise periodicamente as fontes e a qualidade dos dados registrados."}</p><p className="mt-2 text-xs text-muted-foreground">Orientação automática baseada nos dados disponíveis; não é uma avaliação por IA.</p></div></div>
      {secao === "ambiental" && <div className="rounded-2xl border bg-card p-5 shadow-sm"><h3 className="font-semibold">Indicadores que precisam de mais dados</h3><p className="mt-1 text-sm text-muted-foreground">A central não atribui zero a informações que não podem ser verificadas.</p><div className="mt-4 grid gap-3 md:grid-cols-3">{analise.indisponiveis.filter(item => ["destinacao_comprovada", "circularidade", "financeiro"].includes(item.id)).map(item => <div key={item.id} className="rounded-xl bg-muted/50 p-4"><span className="text-xs font-medium text-muted-foreground">Indisponível</span><p className="mt-1 text-sm font-semibold">{item.nome}</p><p className="mt-1 text-xs leading-5 text-muted-foreground">{item.motivo}</p></div>)}</div></div>}
    </>}
    {(secao === "social" || secao === "governanca") && <div className="space-y-4">{secao === "governanca" && <div className="rounded-2xl border bg-card p-6"><h3 className="text-lg font-semibold">Rastreabilidade das fontes declaradas</h3><p className="mt-2 text-sm text-muted-foreground">Proporção de registros que possuem dados e fonte para cada estimativa. Uma fonte informada não significa evidência verificada ou conformidade legal.</p><div className="grid gap-x-8 md:grid-cols-2"><Cobertura nome="Emissões evitadas" valor={cobertura.percentual_fator_evitado} /><Cobertura nome="Transporte" valor={cobertura.percentual_fator_transporte} /></div></div>}<div className="rounded-2xl border border-dashed bg-card p-6"><h3 className="text-lg font-semibold">Informações ainda indisponíveis</h3><p className="mt-2 text-sm text-muted-foreground">Esta dimensão será ampliada conforme houver dados e evidências adequadas.</p><ul className="mt-4 space-y-3">{analise.indisponiveis.filter(item => indisponiveis.includes(item.id)).map(item => <li key={item.id} className="rounded-xl bg-muted/50 p-4"><strong className="text-sm">{item.nome}</strong><p className="mt-1 text-sm text-muted-foreground">{item.motivo}</p></li>)}</ul></div></div>}
    {secao === "inteligencia" && <div className="rounded-2xl border bg-card p-6 shadow-sm"><div className="flex items-center gap-2 text-primary"><Sparkles className="h-5 w-5" /><h3 className="text-lg font-semibold text-foreground">Pergunte aos seus indicadores</h3></div><p className="mt-2 max-w-2xl text-sm leading-6 text-muted-foreground">Pergunte sobre evolução, cobertura ou qualidade dos dados. Quando habilitado, o Gemini seleciona observações previamente verificadas; ele não recebe o texto da pergunta nem dados identificáveis.</p><form onSubmit={perguntar} className="mt-4 flex flex-wrap gap-2"><label className="sr-only" htmlFor="esg-pergunta">Pergunta sobre os indicadores</label><input id="esg-pergunta" className="min-w-0 flex-1 rounded-lg border bg-background px-3 py-2 text-sm" value={pergunta} onChange={e => setPergunta(e.target.value)} maxLength={300} placeholder="Ex.: Como evoluiu o reaproveitamento?" /><button type="submit" disabled={consultando || !pergunta.trim()} className="rounded-lg bg-primary px-4 py-2 text-sm font-semibold text-primary-foreground disabled:opacity-50">{consultando ? "Consultando..." : "Perguntar"}</button></form>{resposta && <div role="status" className="mt-4 rounded-xl bg-muted/50 p-4 text-sm"><p>{resposta.mensagem}</p>{resposta.observacoes && <ul className="list-disc space-y-2 pl-5">{resposta.observacoes.map((item, indice) => <li key={indice}>{item}</li>)}</ul>}{resposta.aviso && <p className="mt-3 text-xs text-muted-foreground">{resposta.aviso}</p>}</div>}</div>}
    {secao === "metodologia" && <div className="rounded-2xl border bg-card p-6"><div className="flex flex-wrap items-center justify-between gap-2"><h3 className="text-lg font-semibold">Metodologia e limites</h3><span className="rounded-full bg-muted px-3 py-1 text-xs">{analise.versao_metodologica}</span></div><p className="mt-2 text-sm text-muted-foreground">Os cálculos usam apenas os registros do período e as fontes informadas em cada declaração.</p><div className="mt-4 space-y-3">{analise.indicadores.map(item => <div key={item.id} className="rounded-xl border p-4"><h4 className="font-semibold">{item.nome}</h4><p className="mt-1 text-sm text-muted-foreground">{item.formula}. Fonte: {item.fonte}.</p><p className="mt-1 text-xs text-muted-foreground">{item.limite}</p></div>)}</div><ul className="mt-4 list-disc space-y-2 pl-5 text-sm text-muted-foreground">{analise.limitacoes.map(item => <li key={item}>{item}</li>)}</ul></div>}
  </section>;
}

function Cobertura({ nome, valor }: { nome: string; valor: string | null }) {
  const largura = valor === null ? 0 : Math.min(100, Math.max(0, Number(valor)));
  return <div className="mt-5"><div className="flex justify-between gap-3 text-sm"><span>{nome}</span><span className="font-semibold">{valor === null ? "Sem dados" : `${numero(valor)}%`}</span></div><div className="mt-2 h-2 overflow-hidden rounded-full bg-muted"><div className="h-full rounded-full bg-primary" style={{ width: `${largura}%` }} /></div></div>;
}
