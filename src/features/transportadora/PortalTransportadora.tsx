import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowLeft, ClipboardList, FileText, History, Info, Menu, Truck } from "lucide-react";
import { ThemeToggle } from "@/components/theme-toggle";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog";
import { Sheet, SheetContent, SheetDescription, SheetTitle } from "@/components/ui/sheet";
import { useIsMobile } from "@/hooks/use-mobile";
import { cn } from "@/lib/utils";
import logo from "@/assets/logo-zenwaste.png";
import { useAuth } from "@/contexts/AuthContext";
import { usePortalTransportadora } from "./use-portal-transportadora";
import type { ConsultaPortalDTO } from "@/features/auditoria-fretes/tipos-api";
import { ErroApi } from "@/services/cliente-http";
import { DetalhesFrete } from "./DetalhesFrete";
import { ListaFretes } from "./ListaFretes";
import { RASCUNHO_VAZIO, SECOES, type CotacaoTransportadora, type FreteTransportadora, type RascunhoCotacao, type SecaoTransportadora } from "./modelo";

const NAVEGACAO = [
  { id: "oportunidades", titulo: "Oportunidades", icone: ClipboardList },
  { id: "cotacoes", titulo: "Minhas cotações", icone: FileText },
  { id: "contratados", titulo: "Fretes contratados", icone: Truck },
  { id: "historico", titulo: "Histórico", icone: History },
] as const;

function Navegacao({ secao, navegar }: { secao: SecaoTransportadora; navegar: (secao: SecaoTransportadora) => void }) {
  const { user, logout } = useAuth();
  return <div className="carrier-navigation-content">
    <div className="carrier-brand"><Link to="/" aria-label="ZenWaste — página inicial"><img src={logo} alt="ZenWaste" /></Link><p>Portal da transportadora</p></div>
    <nav className="carrier-nav" aria-label="Navegação da transportadora">{NAVEGACAO.map(({ id, titulo, icone: Icone }) => <button key={id} type="button"
      className={cn("carrier-nav-item", secao === id && "carrier-nav-item-active")} aria-current={secao === id ? "page" : undefined} onClick={() => navegar(id)}>
      <Icone size={20} aria-hidden="true" /><span>{titulo}</span>
    </button>)}</nav>
    <div className="carrier-nav-footer"><div className="carrier-company"><span className="carrier-company-initials" aria-hidden="true">{user?.razaoSocial.slice(0, 2).toLocaleUpperCase()}</span><div><strong>{user?.razaoSocial}</strong><p>Transportadora</p></div></div>
      <button type="button" className="carrier-back-link" onClick={logout}>Sair da conta</button>
      <Link className="carrier-back-link" to="/"><ArrowLeft size={18} aria-hidden="true" />Voltar ao site</Link>
    </div>
  </div>;
}

export function PortalTransportadora() {
  const { user, logout } = useAuth();
  const [consulta, setConsulta] = useState<ConsultaPortalDTO>({ secao: "oportunidades", pagina: 1, tamanho_pagina: 3, busca: "", material: "", entrega_ate: "" });
  const secao = consulta.secao;
  const dados = usePortalTransportadora(consulta);
  useEffect(() => {
    if (dados.query.error instanceof ErroApi && dados.query.error.status === 400 && consulta.pagina > 1)
      setConsulta(atual => ({ ...atual, pagina: 1 }));
  }, [dados.query.error, consulta.pagina]);
  const { fretes, cotacoes } = dados;
  const [selecionadoId, setSelecionadoId] = useState<string | null>(null);
  const selecionado = fretes.find(f => f.id === selecionadoId) ?? null;
  const alterarConsulta = (campos: Partial<ConsultaPortalDTO>) => setConsulta(atual => ({ ...atual, pagina: 1, ...campos }));
  const [rascunhos, setRascunhos] = useState<Record<string, RascunhoCotacao>>({});
  const [menuAberto, setMenuAberto] = useState(false);
  const [detalhesAbertos, setDetalhesAbertos] = useState(false);
  const titulo = useRef<HTMLHeadingElement>(null);
  const painel = useRef<HTMLElement>(null);
  const mobile = useIsMobile();

  function navegar(destino: SecaoTransportadora) {
    if (dados.enviando) return;
    alterarConsulta({ secao: destino, busca: "", material: "", entrega_ate: "" });
    setSelecionadoId(null); dados.limparErro();
    setMenuAberto(false);
    setDetalhesAbertos(false);
    requestAnimationFrame(() => titulo.current?.focus({ preventScroll: true }));
  }

  function selecionar(frete: FreteTransportadora) {
    if (dados.enviando) return;
    setSelecionadoId(frete.id); dados.limparErro();
    setDetalhesAbertos(true);
    if (!mobile && window.innerWidth < 1100) requestAnimationFrame(() => painel.current?.scrollIntoView?.({ behavior: "smooth", block: "start" }));
  }

  async function enviar(cotacao: CotacaoTransportadora) {
    const confirmado = await dados.enviar(cotacao);
    if (confirmado) {
      alterarConsulta({ secao: "cotacoes", busca: "", material: "", entrega_ate: "" });
      setRascunhos(atuais => { const proximo = { ...atuais }; delete proximo[cotacao.freteId]; return proximo; });
    }
    return confirmado;
  }

  const propsDetalhes = {
    atualizarNegociacao: () => { void dados.query.refetch(); },
    frete: selecionado, secao,
    cotacao: cotacoes.find(cotacao => cotacao.freteId === selecionado?.id),
    rascunho: (selecionado && rascunhos[selecionado.id]) || RASCUNHO_VAZIO,
    alterarRascunho: (rascunho: RascunhoCotacao) => { if (selecionado) setRascunhos(atuais => ({ ...atuais, [selecionado.id]: rascunho })); },
    enviarProposta: enviar, enviando: dados.enviando, erroEnvio: dados.erroEnvio,
    informarEntrega: dados.informarEntrega,
    verCotacoes: () => navegar("cotacoes"),
    fechar: () => { setSelecionadoId(null); setDetalhesAbertos(false); },
  };
  const indicadores = dados.query.data?.indicadores;
  const metricas = [
    { quantidade: indicadores?.aguardando_cotacao, rotulo: "Aguardando cotação" },
    { quantidade: indicadores?.propostas_em_analise, rotulo: "Propostas em análise" },
    { quantidade: indicadores?.fretes_contratados, rotulo: "Fretes contratados" },
    { quantidade: indicadores?.recebimentos_pendentes, rotulo: "Recebimentos pendentes" },
  ];

  return <div className="carrier-portal carrier-layout">
    <a href="#carrier-content" className="carrier-skip-link">Ir para o conteúdo</a>
    <aside className="carrier-sidebar"><Navegacao secao={secao} navegar={navegar} /></aside>
    <div className="carrier-main-area">
      <header className="carrier-topbar">
        <Button variant="ghost" size="icon" className="carrier-mobile-menu-button" aria-label="Abrir menu da transportadora" onClick={() => setMenuAberto(true)}><Menu /></Button>
        <div className="carrier-topbar-title"><span>Central de fretes</span><span className="carrier-demo-badge">Empresarial</span></div>
        <div className="carrier-topbar-actions"><Button variant="ghost" onClick={logout}>Sair</Button><ThemeToggle className="carrier-theme-toggle" /><div className="carrier-header-company"><span className="carrier-company-initials" aria-hidden="true">{user?.razaoSocial.slice(0, 2).toLocaleUpperCase()}</span><span>{user?.razaoSocial}</span></div></div>
      </header>
      <main id="carrier-content" className="carrier-main" tabIndex={-1}>
        <div className="carrier-page-heading"><div><h1 ref={titulo} tabIndex={-1}>{SECOES[secao].titulo}</h1><p>{SECOES[secao].descricao}</p></div></div>
        <aside aria-label="Atualização dos fretes" className="carrier-demo-notice"><Info size={17} aria-hidden="true" /><p>Oportunidades enviadas à sua empresa. Atualização automática a cada 15 segundos.</p><Button variant="outline" disabled={dados.query.isFetching || dados.enviando} onClick={() => void dados.query.refetch()}>Atualizar fretes</Button></aside>
        {dados.query.error && <div role="alert" className="carrier-demo-notice"><p>{dados.query.error.message} Os dados podem estar desatualizados. Tente atualizar novamente.</p></div>}
        <dl className="carrier-metrics" aria-label="Resumo de fretes">{metricas.map(metrica => <div key={metrica.rotulo}><dt>{metrica.rotulo}</dt><dd>{metrica.quantidade ?? "—"}</dd></div>)}</dl>
        <div className={cn("carrier-workspace", !selecionado && "carrier-workspace-without-detail")}>
          <ListaFretes key={secao} secao={secao} fretes={fretes} cotacoes={cotacoes} selecionado={selecionado?.id} selecionar={selecionar}
            consulta={consulta} alterarConsulta={campos => { if (!dados.enviando) alterarConsulta(campos); }} materiais={dados.query.data?.materiais ?? []}
            paginacao={dados.query.data?.paginacao ?? { pagina: consulta.pagina, tamanho_pagina: 3, total: 0, total_paginas: 1 }} carregando={dados.query.isPending} falha={Boolean(dados.query.error) && !dados.query.data} />
          {!mobile && <aside ref={painel} className="carrier-detail-panel" aria-label="Painel de detalhes do frete"><DetalhesFrete key={`${secao}:${selecionado?.id}`} {...propsDetalhes} /></aside>}
        </div>
        <p className="carrier-page-footer">A proposta é enviada à empresa contratante. Retirada, recebimento e auditoria mantêm seus registros próprios.</p>
      </main>
    </div>
    <Sheet open={menuAberto} onOpenChange={setMenuAberto}><SheetContent side="left" className="carrier-portal carrier-mobile-navigation">
      <SheetTitle className="sr-only">Menu da transportadora</SheetTitle><SheetDescription className="sr-only">Escolha uma área do portal da sua empresa.</SheetDescription><Navegacao secao={secao} navegar={navegar} />
    </SheetContent></Sheet>
    {mobile && <Dialog open={detalhesAbertos} onOpenChange={setDetalhesAbertos}><DialogContent className="carrier-portal carrier-mobile-detail" closeLabel="Fechar detalhes"
      onCloseAutoFocus={event => { if (selecionado && !fretes.some(frete => frete.id === selecionado.id)) { event.preventDefault(); document.getElementById("carrier-content")?.focus(); } }}>
      <DialogTitle className="sr-only">Frete {selecionado?.id}</DialogTitle><DialogDescription className="sr-only">Consulte a carga e envie sua proposta à contratante.</DialogDescription>
      <DetalhesFrete key={`${secao}:${selecionado?.id}`} {...propsDetalhes} mobile />
    </DialogContent></Dialog>}
  </div>;
}
