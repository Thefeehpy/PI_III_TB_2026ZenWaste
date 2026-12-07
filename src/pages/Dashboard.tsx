import { useQuery } from "@tanstack/react-query";
import { Activity, ArrowRight, Boxes, CalendarDays, FileText, ImageOff, Tag, TriangleAlert, Truck, type LucideIcon } from "lucide-react";
import { Link } from "react-router-dom";
import { EstadoConsulta } from "@/components/EstadoConsulta";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/contexts/AuthContext";
import { useEstoque } from "@/contexts/InventoryContext";
import { useAnuncios } from "@/contexts/MarketplaceContext";
import { EstoqueResumo } from "@/features/dashboard/EstoqueResumo";
import { resumirColetas } from "@/features/dashboard/coletas";
import { formatarMassa, resumirEstoque } from "@/features/dashboard/estoque";
import { consultarPainelMTR, rotuloItemMTR, type ItemPainelMTR } from "@/features/mtr/painel-api";
import { formatInventoryCalendarDate, formatInventoryQuantity } from "@/lib/inventory";
import { formatMoney } from "@/lib/payment";
import { servicoPedidos } from "@/services/servico-pedidos";

const rotas = { estoque: "/dashboard/inventory", mtr: "/dashboard/mtr", anuncios: "/dashboard/ads", criarAnuncio: "/dashboard/create-ad", coletas: "/dashboard/coletas" };
const painel = "min-w-0 rounded-[26px] border border-border bg-card p-4 shadow-sm sm:p-5";

function Indicador({ titulo, valor, detalhe, icone: Icone, destino }: { titulo: string; valor: string | number | undefined; detalhe: string; icone: LucideIcon; destino: string }) {
  return <Link to={destino} className={`${painel} group block transition-transform duration-200 motion-safe:hover:-translate-y-0.5 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring motion-reduce:transform-none motion-reduce:transition-none`}>
    <h2 className="flex items-center gap-2.5 text-sm font-medium"><span className="flex size-9 shrink-0 items-center justify-center rounded-xl bg-primary/10 text-primary"><Icone aria-hidden="true" className="size-4" /></span>{titulo}</h2>
    <p className="mt-3 break-words text-2xl font-semibold tracking-tight tabular-nums [overflow-wrap:anywhere] sm:text-[clamp(1.15rem,2vw,1.75rem)]">{valor ?? <span aria-label="Dado indisponível">—</span>}</p>
    <div className="mt-1 flex items-center justify-between gap-2"><p className="text-xs leading-5 text-muted-foreground">{detalhe}</p><ArrowRight aria-hidden="true" className="size-4 shrink-0 text-primary" /></div>
  </Link>;
}

function TituloPainel({ id, titulo, icone: Icone }: { id: string; titulo: string; icone: LucideIcon }) {
  return <h2 id={id} className="flex items-center gap-2.5 font-display text-lg font-semibold"><span className="flex size-9 shrink-0 items-center justify-center rounded-xl bg-primary/10 text-primary"><Icone aria-hidden="true" className="size-5" /></span>{titulo}</h2>;
}

function destinoPendencia(item: ItemPainelMTR) {
  if (item.rascunho_id) return `${rotas.mtr}?rascunho=${encodeURIComponent(item.rascunho_id)}`;
  if (item.frete_id) return `/dashboard/freight-audit?frete=${encodeURIComponent(item.frete_id)}`;
  return rotas.mtr;
}

function dataDaAtividade(valor: string) {
  const dia = formatInventoryCalendarDate(valor);
  const hoje = new Date();
  const ontem = new Date(); ontem.setDate(ontem.getDate() - 1);
  const rotulo = dia === formatInventoryCalendarDate(hoje.toISOString()) ? "Hoje" : dia === formatInventoryCalendarDate(ontem.toISOString()) ? "Ontem" : dia;
  const data = new Date(valor);
  return valor.includes("T") && !Number.isNaN(data.getTime()) ? `${rotulo}, ${data.toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" })}` : rotulo;
}

export default function Dashboard() {
  const { user, sessionVersion } = useAuth();
  const estoque = useEstoque();
  const anuncios = useAnuncios();
  const podeAnunciar = Boolean(user?.roles.includes("vendedora"));
  const cargas = useQuery({ queryKey: ["dashboard", "mtr", user?.id, sessionVersion, "cargas"], queryFn: ({ signal }) => consultarPainelMTR({ secao: "cargas", pagina: 1, busca: "" }, signal), enabled: Boolean(user?.id), retry: false });
  const contagens = cargas.isError ? undefined : cargas.data?.contagens;
  const temRascunhos = (contagens?.rascunhos ?? 0) > 0;
  const rascunhos = useQuery({ queryKey: ["dashboard", "mtr", user?.id, sessionVersion, "rascunhos"], queryFn: ({ signal }) => consultarPainelMTR({ secao: "rascunhos", pagina: 1, busca: "" }, signal), enabled: Boolean(user?.id) && temRascunhos, retry: false });
  const coletas = useQuery({ queryKey: ["coletas-vendedora", user?.id, sessionVersion], queryFn: servicoPedidos.listarColetasVendedora, enabled: Boolean(user?.id) && podeAnunciar, staleTime: 30_000, refetchInterval: 60_000, retry: false });
  const coletasDisponiveis = podeAnunciar && coletas.isSuccess && !coletas.isError;
  const { agendadas, paraAprovar } = resumirColetas(coletasDisponiveis ? coletas.data : []);
  const proxima = agendadas[0];
  const estoqueDisponivel = !estoque.carregando && !estoque.erro;
  const anunciosDisponiveis = !anuncios.carregandoEmpresa && !anuncios.erroEmpresa;
  const historicoDisponivel = !estoque.carregando && !estoque.erroMovimentacoes;
  const { materiais, produtosComSaldo, massaDisponivelKg } = resumirEstoque(estoqueDisponivel ? estoque.itens : []);
  const temMateriaisEstimados = materiais.some(m => m.estimativa !== null);
  const totalEstimado = materiais.reduce((total, m) => total + (m.estimativa ?? 0), 0);
  const anunciosPorData = anunciosDisponiveis ? [...anuncios.anunciosEmpresa].sort((a, b) => Date.parse(b.createdAt) - Date.parse(a.createdAt)) : [];
  const anunciosAtivos = anunciosPorData.filter(a => a.status === "ativo");
  const inicioSemana = Date.now() - 7 * 24 * 60 * 60 * 1000;
  const anunciosNovos = anunciosAtivos.filter(a => Date.parse(a.createdAt) >= inicioSemana && Date.parse(a.createdAt) <= Date.now()).length;
  const semImagem = anunciosAtivos.filter(a => !a.imageUrl?.trim() && !a.images?.length);
  const pendencias = new Map<string, ItemPainelMTR>();
  for (const item of [...(!cargas.isError ? cargas.data?.resultados ?? [] : []), ...(!rascunhos.isError && temRascunhos ? rascunhos.data?.resultados ?? [] : [])]) {
    if (!["aguardando_emissao", "aguardando_pagamento", "rascunho"].includes(item.situacao)) continue;
    const chave = item.rascunho_id ? `mtr:${item.rascunho_id}` : `frete:${item.frete_id ?? item.id}`;
    if (!pendencias.has(chave)) pendencias.set(chave, item);
  }
  const pendenciasVisiveis = Array.from(pendencias.entries()).slice(0, 2);
  const carregandoPendencias = cargas.isLoading || (temRascunhos && rascunhos.isLoading) || anuncios.carregandoEmpresa || (podeAnunciar && coletas.isLoading);
  const erroMtr = cargas.isError || (temRascunhos && rascunhos.isError);
  const erroPendencias = erroMtr || anuncios.erroEmpresa || (podeAnunciar && coletas.isError);
  const atividades = [
    ...anunciosPorData.slice(0, 3).map(a => ({ chave: `anuncio:${a.id}`, titulo: a.name, descricao: "Anúncio publicado", data: a.createdAt, destino: rotas.anuncios })),
    ...(historicoDisponivel ? estoque.movimentacoes : []).map(m => ({ chave: `movimento:${m.id}`, titulo: m.itemName, descricao: m.type === "entrada" ? "Entrada no estoque" : "Saída do estoque", data: m.createdAt, destino: rotas.estoque })),
  ].sort((a, b) => Date.parse(b.data) - Date.parse(a.data)).slice(0, 3);
  const erroAtividades = estoque.erroMovimentacoes || anuncios.erroEmpresa;
  const atualizarPendencias = () => {
    if (cargas.isError) void cargas.refetch();
    if (rascunhos.isError) void rascunhos.refetch();
    if (anuncios.erroEmpresa) void anuncios.atualizarAnunciosEmpresa();
    if (coletas.isError) void coletas.refetch();
  };

  return <div className="mx-auto max-w-[1600px] space-y-5">
    <header className="flex flex-wrap items-center justify-between gap-4 rounded-[26px] border border-emerald-300/20 bg-[linear-gradient(125deg,#0c3d30_0%,#167653_60%,#2b8a60_100%)] px-5 py-6 text-white shadow-sm sm:px-7">
      <div className="min-w-0"><h1 className="font-display text-2xl font-semibold tracking-tight sm:text-3xl">Visão geral</h1><p className="mt-1 text-sm text-white/85">Sua operação em um só lugar.</p>{user?.razaoSocial && <p className="mt-2 break-words text-xs text-white/75">{user.razaoSocial}</p>}</div>
      <div className="flex flex-wrap gap-2"><Button asChild variant="outline" className="rounded-xl border-white/30 bg-white/10 text-white hover:bg-white/20 hover:text-white"><Link to={rotas.estoque}>Ver estoque</Link></Button>{podeAnunciar && <Button asChild className="rounded-xl bg-white text-[#0c3d30] hover:bg-white/90"><Link to={rotas.criarAnuncio}>Criar anúncio</Link></Button>}</div>
    </header>
    <section aria-label="Resumo da operação" className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
      <Indicador titulo="Estoque disponível" icone={Boxes} destino={rotas.estoque} valor={estoqueDisponivel ? formatarMassa(massaDisponivelKg) : undefined} detalhe={estoqueDisponivel ? `${produtosComSaldo} ${produtosComSaldo === 1 ? "material" : "materiais"} com saldo · massa em kg/t` : estoque.carregando ? "Carregando estoque…" : "Estoque indisponível"} />
      <Indicador titulo="Valor estimado" icone={Tag} destino={rotas.estoque} valor={estoqueDisponivel ? temMateriaisEstimados ? formatMoney(totalEstimado) : "Sem estimativa" : undefined} detalhe="Referência demonstrativa de venda" />
      <Indicador titulo="Anúncios ativos" icone={Tag} destino={rotas.anuncios} valor={anunciosDisponiveis ? anunciosAtivos.length : undefined} detalhe={anunciosDisponiveis ? `${anunciosNovos} ${anunciosNovos === 1 ? "publicado" : "publicados"} nos últimos 7 dias` : anuncios.carregandoEmpresa ? "Carregando anúncios…" : "Anúncios indisponíveis"} />
      <Indicador titulo="Coletas agendadas" icone={Truck} destino={rotas.coletas} valor={coletasDisponiveis ? agendadas.length : undefined} detalhe={!podeAnunciar ? "Disponível para vendedoras" : coletas.isLoading ? "Carregando coletas…" : coletas.isError ? "Coletas indisponíveis" : proxima ? `Próxima: ${formatInventoryCalendarDate(proxima.pickup!.date)}` : "Nenhuma retirada própria confirmada"} />
    </section>
    <div className="grid items-start gap-4 xl:grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)]">
      <EstoqueResumo key={`${user?.id}:${sessionVersion}`} materiais={materiais} carregando={estoque.carregando} erro={estoque.erro} atualizar={() => void estoque.atualizarEstoque()} />
      <div className="space-y-4">
        <section className={painel} aria-labelledby="mtr-resumo">
          <TituloPainel id="mtr-resumo" titulo="MTR Inteligente" icone={FileText} />
          <dl className="my-4 flex flex-wrap gap-x-5 gap-y-3"><div className="flex items-center gap-2"><dd className="text-2xl font-semibold">{contagens?.aguardando_emissao ?? "—"}</dd><dt className="rounded-full bg-warning/10 px-2.5 py-1 text-xs">Aguardando emissão</dt></div><div className="flex items-center gap-2"><dd className="text-2xl font-semibold">{contagens?.rascunhos ?? "—"}</dd><dt className="rounded-full bg-muted px-2.5 py-1 text-xs">Rascunhos</dt></div></dl>
          <p className="text-xs text-muted-foreground">{contagens ? `${contagens.aguardando_pagamento} aguardando pagamento` : cargas.isLoading ? "Carregando fila de MTR…" : "Contagens indisponíveis"}</p>
          {cargas.isError && <Button variant="outline" size="sm" className="mt-3" onClick={() => void cargas.refetch()}>Atualizar fila de MTR</Button>}
          <Button asChild variant="link" className="mt-3 h-auto w-full justify-between border-t px-0 pt-3"><Link to={rotas.mtr}>Abrir fila de MTR<ArrowRight aria-hidden="true" className="size-4" /></Link></Button>
        </section>
        <section className={painel} aria-labelledby="proximas-coletas">
          <TituloPainel id="proximas-coletas" titulo="Próximas coletas" icone={CalendarDays} />
          <p className="mt-2 text-xs leading-5 text-muted-foreground">Retirada própria: dia aprovado e pagamento confirmado.</p>
          <EstadoConsulta carregando={coletas.isLoading} erro={coletas.isError ? "Não foi possível carregar as coletas." : null} tentarNovamente={() => void coletas.refetch()} />
          {!podeAnunciar ? <p className="py-4 text-sm text-muted-foreground">Disponível para empresas vendedoras.</p> : coletasDisponiveis && <ul className="mt-3 divide-y">{agendadas.slice(0, 2).map(p => {
            const dia = new Date(`${p.pickup!.date}T12:00:00`);
            return <li key={p.id}><Link to={rotas.coletas} className="flex items-center gap-3 rounded-xl py-3 text-sm hover:bg-muted/40 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"><time dateTime={p.pickup!.date} className="flex w-12 shrink-0 flex-col items-center rounded-xl bg-primary/10 py-2 text-primary"><strong className="text-lg leading-5">{dia.getDate().toString().padStart(2, "0")}</strong><span className="mt-0.5 text-[10px] uppercase">{dia.toLocaleDateString("pt-BR", { month: "short" }).replace(".", "")}</span></time><span className="min-w-0"><strong className="block break-words font-medium">{p.buyer.name}</strong><span className="mt-0.5 block break-words text-xs text-muted-foreground">{p.item.name} · {formatInventoryQuantity(p.quantity, p.item.unit)}</span></span></Link></li>;
          })}{!agendadas.length && <li className="py-4 text-sm text-muted-foreground">Nenhuma coleta confirmada para hoje ou os próximos dias.</li>}</ul>}
          <Button asChild variant="link" className="mt-2 h-auto w-full justify-between border-t px-0 pt-3"><Link to={rotas.coletas}>Ver agenda<ArrowRight aria-hidden="true" className="size-4" /></Link></Button>
        </section>
      </div>
    </div>
    <div className="grid gap-4 lg:grid-cols-2">
      <section className={painel} aria-labelledby="precisa-atencao">
        <TituloPainel id="precisa-atencao" titulo="Precisa de atenção" icone={TriangleAlert} />
        <div className="mt-3"><EstadoConsulta carregando={carregandoPendencias} erro={erroPendencias ? "Não foi possível carregar todas as pendências." : null} tentarNovamente={atualizarPendencias} /></div>
        <ul className="divide-y">{pendenciasVisiveis.map(([chave, item]) => <li key={chave}><Link to={destinoPendencia(item)} className="flex min-h-12 flex-wrap items-center gap-2 rounded-lg py-2 text-sm hover:bg-muted/40 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"><FileText aria-hidden="true" className="size-4 shrink-0 text-primary" /><span className="min-w-0 flex-1 break-words">{item.referencia}</span><Badge variant="outline" className="max-w-full whitespace-normal text-xs">{rotuloItemMTR(item)}</Badge><ArrowRight aria-hidden="true" className="size-4 shrink-0 text-primary" /></Link></li>)}
          {semImagem.length > 0 && <li><Link to={rotas.anuncios} className="flex min-h-12 items-center gap-2 rounded-lg py-2 text-sm hover:bg-muted/40 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"><ImageOff aria-hidden="true" className="size-4 shrink-0 text-primary" /><span className="flex-1">{semImagem.length} {semImagem.length === 1 ? "anúncio ativo sem imagem" : "anúncios ativos sem imagem"}</span><ArrowRight aria-hidden="true" className="size-4 shrink-0 text-primary" /></Link></li>}
          {paraAprovar.length > 0 && <li><Link to={rotas.coletas} className="flex min-h-12 items-center gap-2 rounded-lg py-2 text-sm hover:bg-muted/40 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"><CalendarDays aria-hidden="true" className="size-4 shrink-0 text-primary" /><span className="flex-1">{paraAprovar.length} {paraAprovar.length === 1 ? "data de coleta para aprovar" : "datas de coleta para aprovar"}</span><ArrowRight aria-hidden="true" className="size-4 shrink-0 text-primary" /></Link></li>}
        </ul>
        {!carregandoPendencias && !erroPendencias && !pendenciasVisiveis.length && !semImagem.length && !paraAprovar.length && <p className="py-4 text-sm text-muted-foreground">Nenhuma pendência no momento.</p>}
      </section>
      <section className={painel} aria-labelledby="atividade-recente">
        <TituloPainel id="atividade-recente" titulo="Atividade recente" icone={Activity} />
        <div className="mt-3"><EstadoConsulta carregando={estoque.carregando || anuncios.carregandoEmpresa} erro={erroAtividades ? "Não foi possível carregar toda a atividade recente." : null} tentarNovamente={() => { if (estoque.erroMovimentacoes) void estoque.atualizarEstoque(); if (anuncios.erroEmpresa) void anuncios.atualizarAnunciosEmpresa(); }} /></div>
        <ul className="divide-y">{atividades.map(a => <li key={a.chave}><Link to={a.destino} className="flex min-h-14 items-center gap-3 rounded-lg py-3 text-sm hover:bg-muted/40 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"><span aria-hidden="true" className="size-2 shrink-0 rounded-full bg-primary ring-4 ring-primary/10" /><span className="min-w-0 flex-1"><span className="block break-words font-medium">{a.titulo}</span><span className="mt-0.5 block text-xs text-muted-foreground">{a.descricao}</span></span><time dateTime={a.data} className="shrink-0 text-xs text-muted-foreground">{dataDaAtividade(a.data)}</time></Link></li>)}</ul>
        {!estoque.carregando && !anuncios.carregandoEmpresa && !erroAtividades && !atividades.length && <p className="py-4 text-sm text-muted-foreground">Nenhuma movimentação ou publicação recente.</p>}
      </section>
    </div>
  </div>;
}
