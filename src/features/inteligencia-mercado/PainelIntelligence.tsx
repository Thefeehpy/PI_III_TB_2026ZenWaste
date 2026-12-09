import { useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { ArrowDownRight, ArrowUpRight, BarChart3, Database, FlaskConical, Info, LockKeyhole, RefreshCw } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import type { useAuth } from "@/contexts/AuthContext";
import type { Cenario, Janela, Modo, Perspectiva, Serie } from "./contratos";
import { demonstracaoConfigurada, permiteDemonstracao, useIndicadores } from "./use-intelligence";
import { GraficoHistorico } from "./graficos";

const valor = (v: string | null, moeda = "BRL") => v === null ? "—" : new Intl.NumberFormat("pt-BR", { style:"currency", currency:moeda }).format(Number(v));
const data = (v: string | number) => new Intl.DateTimeFormat("pt-BR", { timeZone:"America/Sao_Paulo" }).format(new Date(v));
const periodo = (j: Janela) => `${data(j.inicio)} a ${data(Date.parse(j.fim)-1)}`;
const statusSerie = { disponivel:"Dados disponíveis", insuficiente:"Amostra insuficiente", nao_comparavel:"Dados não comparáveis", indisponivel:"Sem observações no período" };
const explicacoes: Record<string,string> = {
  AMOSTRA_MENOR_QUE_10_POR_JANELA:"A tendência exige pelo menos 10 operações em cada período.",
  DIMENSOES_EXIGIDAS_AUSENTES:"Faltam dimensões comparáveis, como região ou qualidade. Não há preço comparável disponível.",
  OBSERVACOES_ATIPICAS_MANTIDAS:"Observações atípicas foram mantidas na amostra.",
  SEM_OPERACOES_NAS_JANELAS:"Não há observações nestes períodos.",
  PROVENIENCIA_REAL_NAO_COMPROVADA:"A origem financeira produtiva ainda não foi comprovada.",
  DEPENDENCIA_FIN02:"A evidência financeira necessária ainda não está disponível.",
  RECEBIMENTO_COMERCIAL_AUSENTE:"O recebimento comercial ainda não foi comprovado.",
  SEM_FALLBACK_PARA_DADOS_DEMONSTRATIVOS:"Não há substituição automática por dados de demonstração.",
};
const explicar = (c: string) => explicacoes[c] ?? "Há uma limitação de elegibilidade ou comparabilidade nesta consulta.";
const cenarios: Array<[Cenario,string]> = [["disponivel","Dados disponíveis"],["insuficiente","Amostra insuficiente"],
  ["nao_comparavel","Dados não comparáveis"],["financeiro","Aguardando evidência financeira"],["vazio","Sem dados"],["erro","Erro de conexão"],["carregando","Carregamento"]];
const secoes = [["geral","Visão geral"],["compras","Minhas compras"],["vendas","Minhas vendas"],["ofertas","Ofertas"],["referencias","Referências externas"],["interpretacao","Interpretação"]];
const select = "mt-1 block h-10 w-full min-w-0 rounded-md border border-input bg-background px-3 text-sm text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:opacity-50";

function Aviso({ titulo, children, erro = false }: { titulo:string; children:ReactNode; erro?:boolean }) {
  return <div role={erro ? "alert" : "status"} className={`rounded-xl border p-5 ${erro ? "border-destructive/40" : "border-border bg-muted/30"}`}>
    <div className="flex gap-3"><Info className="mt-0.5 h-5 w-5 shrink-0 text-muted-foreground" aria-hidden="true" />
      <div className="min-w-0 space-y-2"><h2 className="font-semibold">{titulo}</h2><div className="text-sm leading-relaxed text-muted-foreground">{children}</div></div>
    </div></div>;
}
function SecaoPendente({ aba, demonstracao }: { aba:string; demonstracao:boolean }) {
  if (demonstracao && aba === "ofertas") return <Aviso titulo="Ofertas de demonstração"><p>PEAD granulado: 1.600 kg a R$ 3,15/kg · Alumínio segregado: 800 kg a R$ 6,40/kg · Papelão ondulado: 15 t a R$ 580,00/t.</p><p className="mt-2">Exemplos fictícios de preços anunciados, sem ofertas publicadas ou disponíveis para compra. Não representam negócios concluídos.</p></Aviso>;
  if (demonstracao && aba === "referencias") return <Aviso titulo="Referências externas de demonstração"><p>Índice ilustrativo de plásticos: 108 pontos (+8%) · Metais: 96 pontos (−4%) · Papel: 101 pontos (+1%). Base fictícia: 100 pontos.</p><p className="mt-2">Índices inventados para demonstrar a leitura de tendências. Não são dados de bolsas, fontes externas ou cotações reais; não houve conversão cambial.</p></Aviso>;
  if (demonstracao && aba === "interpretacao") return <Aviso titulo="Interpretação de demonstração"><p>Plásticos: a média fictícia de compra do PEAD subiu de R$ 2,92/kg para R$ 3,15/kg (+7,88%).</p><p className="mt-2">Metais: o alumínio passou de R$ 6,70/kg para R$ 6,40/kg (−4,48%). Papel: o papelão passou de R$ 575,00/t para R$ 580,00/t (+0,87%).</p><p className="mt-2">Texto demonstrativo fixo, sem consulta à IA e sem recomendação de compra ou venda.</p></Aviso>;
  if (aba === "ofertas") return <Aviso titulo="Ofertas ainda não disponíveis nesta visão"><p>Preços anunciados e valores de negócios concluídos têm significados diferentes. Os indicadores desta tela não incluem ofertas.</p><Button variant="outline" className="mt-3" asChild><Link to="/marketplace">Explorar o marketplace</Link></Button></Aviso>;
  if (aba === "referencias") return <Aviso titulo="Referências externas aguardando liberação"><p>As commodities do Pink Sheet são referências econômicas, não cotações de resíduos brasileiros. A publicação das séries depende da validação da licença.</p><p className="mt-2">A conversão mensal para reais exige cobertura cambial validada. Sem essa comprovação, a referência deve permanecer em USD. Nenhum valor externo é apresentado nesta versão.</p></Aviso>;
  return <Aviso titulo="Interpretação ainda não disponível"><p>A interpretação automatizada ainda não está habilitada. Os gráficos e comparações mostram somente as observações da seção selecionada, sem recomendações de compra ou venda.</p></Aviso>;
}
function ResumoSerie({ serie:s }: { serie:Serie }) {
  const comparavel = s.situacao_dados !== "nao_comparavel";
  const tendencia = s.situacao_dados === "disponivel" && s.variacao_percentual !== null;
  return <Card><CardContent className="space-y-5 p-5 sm:p-6">
    <div className="flex flex-wrap items-start justify-between gap-3"><div><p className="text-xs uppercase tracking-wide text-muted-foreground">Comparação de períodos</p><h2 className="mt-1 text-xl font-semibold">{s.material}</h2><p className="mt-1 text-sm text-muted-foreground">{s.categoria} · {s.regiao ?? "Região não informada"} · {s.qualidade ?? "Qualidade não informada"}</p></div><Badge variant={s.situacao_dados === "disponivel" ? "secondary" : "outline"}>{statusSerie[s.situacao_dados]}</Badge></div>
    <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
      <div className="rounded-lg bg-accent/50 p-4"><p className="text-sm text-muted-foreground">Média atual</p><p className="mt-1 text-2xl font-bold">{valor(comparavel ? s.atual.media : null,s.moeda)}<span className="ml-1 text-sm font-normal text-muted-foreground">/ {s.unidade}</span></p><p className="mt-2 text-xs text-muted-foreground">{s.atual.operacoes} operações na amostra atual</p></div>
      <div className="rounded-lg bg-muted/60 p-4"><p className="text-sm text-muted-foreground">Média anterior</p><p className="mt-1 text-2xl font-semibold">{valor(comparavel ? s.anterior.media : null,s.moeda)}<span className="ml-1 text-sm font-normal text-muted-foreground">/ {s.unidade}</span></p><p className="mt-2 text-xs text-muted-foreground">{s.anterior.operacoes} operações na amostra anterior</p></div>
      <div className="rounded-lg border p-4"><p className="text-sm text-muted-foreground">Variação entre períodos</p><p className="mt-1 flex items-center gap-1 text-2xl font-semibold">{tendencia && (s.tendencia === "alta" ? <ArrowUpRight className="h-5 w-5" aria-hidden="true" /> : s.tendencia === "queda" ? <ArrowDownRight className="h-5 w-5" aria-hidden="true" /> : null)}{tendencia ? `${Number(s.variacao_percentual).toLocaleString("pt-BR",{maximumFractionDigits:2})}%` : "—"}</p><p className="mt-2 text-xs text-muted-foreground">{tendencia ? ({alta:"Em alta",queda:"Em queda",estavel:"Estável",indeterminada:"Tendência indeterminada"}[s.tendencia]) : "Comparação de tendência indisponível"}</p></div>
    </div>
    <p className="text-xs leading-relaxed text-muted-foreground">Moeda: {s.moeda}. Unidade: {s.unidade}. Média aritmética por operação, sem ponderação por volume. Material sem frete.</p>
    {s.limitacoes.length > 0 && <ul className="space-y-1 text-sm text-muted-foreground">{s.limitacoes.map(l => <li key={l}>• {explicar(l)}</li>)}</ul>}
  </CardContent></Card>;
}

export function PainelIntelligence({ sessao }: { sessao:ReturnType<typeof useAuth> }) {
  const [aba, definirAba] = useState("geral");
  const [modo, definirModo] = useState<Modo>(() => demonstracaoConfigurada() ? "demonstracao" : "conectado");
  const [cenario, definirCenario] = useState<Cenario>("disponivel");
  const [categoria, definirCategoria] = useState("todas");
  const [unidade, definirUnidade] = useState("todas");
  const [serieId, definirSerieId] = useState("");
  const [dias, definirDias] = useState("90");
  const perspectiva: Perspectiva = aba === "vendas" ? "vendedor" : "comprador";
  const interna = ["geral","compras","vendas"].includes(aba);
  const identidade = `${sessao.user?.id ?? "anonima"}:${sessao.sessionVersion}`;
  const consulta = useIndicadores({ identidade, ativo:sessao.isAuthenticated && interna, perspectiva, modo, cenario });
  const dados = consulta.dados;
  const series = dados?.resultados ?? [];
  const filtradas = series.filter(s => (categoria === "todas" || s.categoria === categoria) && (unidade === "todas" || s.unidade === unidade));
  const selecionada = filtradas.find(s => s.serie_id === serieId) ?? filtradas[0];
  const demonstracao = modo === "demonstracao";
  const limpar = () => { definirCategoria("todas"); definirUnidade("todas"); definirSerieId(""); definirDias("90"); };
  const mudarModo = (v:Modo) => { if (v === "conectado" || permiteDemonstracao()) { definirModo(v); limpar(); } };

  let conteudo: ReactNode;
  if (!demonstracao && sessao.isLoading) conteudo = <Aviso titulo="Verificando sessão"><p>Aguarde a confirmação da sua empresa.</p></Aviso>;
  else if (!demonstracao && sessao.sessionStatus === "unavailable") conteudo = <Aviso titulo="Sessão indisponível" erro><p>Não foi possível confirmar a sessão da empresa.</p><Button variant="outline" className="mt-3" onClick={() => void sessao.retrySession()}>Verificar sessão novamente</Button></Aviso>;
  else if (!demonstracao && !sessao.isAuthenticated) conteudo = <Aviso titulo="Entre para consultar suas negociações"><p>Compras e vendas são privadas da empresa autenticada. Nenhum indicador real é exibido sem a evidência financeira necessária.</p><Button className="mt-3" asChild><Link to="/login">Entrar na minha conta</Link></Button></Aviso>;
  else if (consulta.erro) conteudo = <Aviso titulo="Consulta indisponível" erro><p>{consulta.erro}</p><Button variant="outline" className="mt-3" onClick={consulta.atualizar}>Tentar novamente</Button></Aviso>;
  else if (consulta.carregando && !dados) conteudo = <Aviso titulo="Carregando indicadores"><p>Consultando a base de {perspectiva === "comprador" ? "compras" : "vendas"} selecionada…</p></Aviso>;
  else if (dados?.situacao === "aguardando_evidencia_financeira") conteudo = <Aviso titulo="Aguardando evidência financeira"><p>Os indicadores reais permanecem bloqueados. Pagamentos MOCK, simulações ou registros sem procedência comprovada não validam preços de negociações reais.</p><p className="mt-2">Também é necessário comprovar o recebimento comercial integral. Esta tela não substitui evidências ausentes por valores estimados.</p></Aviso>;
  else if (dados && series.length === 0) conteudo = <Aviso titulo="Nenhuma negociação elegível"><p>Não há dados elegíveis nesta consulta. Isso não comprova ausência de negócios: verifique as limitações e o recebimento das negociações.</p></Aviso>;
  else if (dados) conteudo = <div className="space-y-5">
    <Card><CardContent className="grid gap-4 p-5 sm:grid-cols-2 lg:grid-cols-4">
      <label className="text-sm font-medium">Categoria<select aria-label="Categoria" className={select} value={categoria} onChange={e => definirCategoria(e.target.value)}><option value="todas">Todas as categorias</option>{[...new Set(series.map(s => s.categoria))].map(c => <option key={c}>{c}</option>)}</select></label>
      <label className="text-sm font-medium">Unidade<select aria-label="Unidade" className={select} value={unidade} onChange={e => definirUnidade(e.target.value)}><option value="todas">Todas as unidades</option>{[...new Set(series.map(s => s.unidade))].map(u => <option key={u}>{u}</option>)}</select></label>
      <label className="text-sm font-medium">Material<select aria-label="Material" className={select} value={selecionada?.serie_id ?? ""} onChange={e => definirSerieId(e.target.value)}><option value="" disabled>Selecione uma série</option>{filtradas.map(s => <option value={s.serie_id} key={s.serie_id}>{s.material}</option>)}</select></label>
      <div className="flex items-end"><Button variant="outline" onClick={limpar} className="w-full">Limpar filtros</Button></div>
      <p className="text-xs leading-relaxed text-muted-foreground sm:col-span-2 lg:col-span-4">Filtros locais sobre {series.length} séries carregadas. Não alteram os períodos ou recalculam os indicadores. {dados.proximo_cursor && "Há mais séries disponíveis para carregar."}</p>
    </CardContent></Card>
    {selecionada ? <><ResumoSerie serie={selecionada} /><GraficoHistorico identidade={identidade} perspectiva={perspectiva} modo={modo} cenario={cenario} serie={selecionada} digest={dados.snapshot_digest} dias={dias} definirDias={definirDias} /></> : <Aviso titulo="Nenhuma série neste filtro"><p>Limpe os filtros ou carregue mais séries para ampliar a seleção.</p></Aviso>}
    {dados.proximo_cursor && <Button variant="outline" disabled={consulta.carregando} onClick={consulta.carregarMais}>{consulta.carregando ? "Carregando séries…" : "Carregar mais séries"}</Button>}
  </div>;
  else conteudo = <Aviso titulo="Preparando consulta"><p>Os indicadores aparecerão quando a consulta estiver disponível.</p></Aviso>;

  return <div className="container max-w-7xl space-y-6 py-6 sm:py-8">
    <section className="rounded-2xl border border-primary/15 bg-gradient-to-br from-accent/70 via-background to-background p-5 sm:p-8"><div className="flex flex-col justify-between gap-5 lg:flex-row lg:items-center">
      <div className="max-w-2xl"><div className="mb-3 flex flex-wrap items-center gap-2"><Badge variant="secondary">ZenWaste Intelligence</Badge><span className="text-xs text-muted-foreground">Negociações em perspectiva</span></div><h1 className="text-2xl font-bold tracking-tight sm:text-3xl">ZenWaste Intelligence</h1><p className="mt-3 max-w-xl text-sm leading-relaxed text-muted-foreground sm:text-base">Acompanhe suas compras e vendas, compare períodos e entenda os limites de cada informação.</p></div>
      <label className="w-full text-sm font-medium sm:w-64">Modo de visualização<select aria-label="Modo de visualização" value={modo} className={select} onChange={e => mudarModo(e.target.value as Modo)}><option value="conectado">Conectado</option>{permiteDemonstracao() && <option value="demonstracao">Demonstração · dados fictícios</option>}</select></label>
    </div></section>
    {demonstracao && <section aria-label="Aviso de demonstração" className="rounded-xl border-2 border-amber-500/60 bg-amber-50 p-4 text-amber-950 dark:bg-amber-950/25 dark:text-amber-100"><div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
      <div><p className="flex items-center gap-2 font-semibold"><FlaskConical className="h-5 w-5" aria-hidden="true" />Demonstração: dados fictícios</p><p className="mt-1 text-sm">Empresa de demonstração. Exemplos fixos de 02/12/2026 para testar a interface, sem negociações ou cotações reais.</p></div>
      <label className="min-w-0 text-sm font-medium sm:w-64 sm:shrink-0">Cenário de demonstração<select aria-label="Cenário de demonstração" className={select} value={cenario} onChange={e => definirCenario(e.target.value as Cenario)}>{cenarios.map(([v,n]) => <option key={v} value={v}>{n}</option>)}</select></label>
    </div></section>}
    <Tabs value={aba} onValueChange={v => { definirAba(v); definirSerieId(""); }}>
      <TabsList aria-label="Seções da inteligência de mercado" className="h-auto w-full flex-wrap justify-start gap-1 p-1.5">{secoes.map(([v,n]) => <TabsTrigger key={v} value={v} className="min-h-10 grow text-xs sm:grow-0 sm:text-sm">{n}</TabsTrigger>)}</TabsList>
      {secoes.map(([v,n]) => <TabsContent key={v} value={v} className="mt-6 space-y-5"><div className="flex flex-wrap items-center justify-between gap-3"><div><h2 className="text-lg font-semibold">{n}</h2><p className="mt-1 text-sm text-muted-foreground">{demonstracao ? "Empresa de demonstração" : sessao.user?.razaoSocial ?? "Consulta privada da empresa"}{interna && ` · ${perspectiva === "comprador" ? "Compras" : "Vendas"}`}</p></div>{interna && <Button variant="outline" size="sm" disabled={consulta.carregando || (!demonstracao && !sessao.isAuthenticated)} onClick={consulta.atualizar}><RefreshCw className="h-4 w-4" aria-hidden="true" />Atualizar consulta</Button>}</div>
        {interna ? <><div className="grid gap-3 sm:grid-cols-3">
          <div className="rounded-xl border bg-card p-4"><p className="flex items-center gap-2 text-xs text-muted-foreground"><Database className="h-4 w-4" aria-hidden="true" />Fonte da seção</p><p className="mt-2 text-sm font-semibold">{demonstracao ? "Base fictícia de demonstração" : "Negociações internas da empresa"}</p></div>
          <div className="rounded-xl border bg-card p-4"><p className="flex items-center gap-2 text-xs text-muted-foreground"><BarChart3 className="h-4 w-4" aria-hidden="true" />Período atual</p><p className="mt-2 text-sm font-semibold">{dados ? periodo(dados.janela_atual) : "Aguardando consulta"}</p></div>
          <div className="rounded-xl border bg-card p-4"><p className="flex items-center gap-2 text-xs text-muted-foreground"><LockKeyhole className="h-4 w-4" aria-hidden="true" />Comparação</p><p className="mt-2 text-sm font-semibold">{dados ? periodo(dados.janela_anterior) : "Períodos definidos pela metodologia"}</p></div>
        </div>{conteudo}{dados && <div className="space-y-2 rounded-xl border p-4 text-xs leading-relaxed text-muted-foreground"><p>Referência da consulta: {data(dados.referencia)} · Janelas de {dados.metodologia.dias_janela} dias · Histórico de {dados.metodologia.dias_historico} dias · Fuso: {dados.metodologia.timezone}.</p><p>Amostra mínima para tendência: {dados.metodologia.minimo_tendencia} operações por janela. A data econômica exige pagamento e recebimento integral confirmados. Dados ausentes não são convertidos em zero.</p>{dados.limitacoes.map(l => <p key={l}>{explicar(l)}</p>)}</div>}</> : <SecaoPendente aba={v} demonstracao={demonstracao} />}
      </TabsContent>)}
    </Tabs>
  </div>;
}
