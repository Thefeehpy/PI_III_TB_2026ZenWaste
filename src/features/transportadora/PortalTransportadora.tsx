import { useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowLeft, ClipboardList, FileText, History, Info, Menu, Truck } from "lucide-react";
import { ThemeToggle } from "@/components/theme-toggle";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog";
import { Sheet, SheetContent, SheetDescription, SheetTitle } from "@/components/ui/sheet";
import { useIsMobile } from "@/hooks/use-mobile";
import { cn } from "@/lib/utils";
import logo from "@/assets/logo-zenwaste.png";
import { COTACOES_INICIAIS, FRETES_CONTRATADOS, FRETES_COTADOS, HISTORICO, OPORTUNIDADES } from "./dados-demonstrativos";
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
  return <div className="carrier-navigation-content">
    <div className="carrier-brand"><Link to="/" aria-label="ZenWaste — página inicial"><img src={logo} alt="ZenWaste" /></Link><p>Portal da transportadora</p></div>
    <nav className="carrier-nav" aria-label="Navegação da transportadora">{NAVEGACAO.map(({ id, titulo, icone: Icone }) => <button key={id} type="button"
      className={cn("carrier-nav-item", secao === id && "carrier-nav-item-active")} aria-current={secao === id ? "page" : undefined} onClick={() => navegar(id)}>
      <Icone size={20} aria-hidden="true" /><span>{titulo}</span>
    </button>)}</nav>
    <div className="carrier-nav-footer"><div className="carrier-company"><span className="carrier-company-initials" aria-hidden="true">RV</span><div><strong>Rota Verde Transportes</strong><p>Empresa fictícia</p></div></div>
      <Link className="carrier-back-link" to="/"><ArrowLeft size={18} aria-hidden="true" />Voltar ao site</Link>
    </div>
  </div>;
}

export function PortalTransportadora() {
  const [secao, setSecao] = useState<SecaoTransportadora>("oportunidades");
  const [selecionado, setSelecionado] = useState<FreteTransportadora | null>(OPORTUNIDADES[0]);
  const [cotacoes, setCotacoes] = useState<CotacaoTransportadora[]>(() => [...COTACOES_INICIAIS]);
  const [rascunhos, setRascunhos] = useState<Record<string, RascunhoCotacao>>({});
  const [menuAberto, setMenuAberto] = useState(false);
  const [detalhesAbertos, setDetalhesAbertos] = useState(false);
  const titulo = useRef<HTMLHeadingElement>(null);
  const painel = useRef<HTMLElement>(null);
  const mobile = useIsMobile();

  const porSecao = useMemo<Record<SecaoTransportadora, readonly FreteTransportadora[]>>(() => ({
    oportunidades: OPORTUNIDADES.filter(frete => !cotacoes.some(cotacao => cotacao.freteId === frete.id)),
    cotacoes: [...OPORTUNIDADES, ...FRETES_COTADOS].filter(frete => cotacoes.some(cotacao => cotacao.freteId === frete.id)),
    contratados: FRETES_CONTRATADOS,
    historico: HISTORICO,
  }), [cotacoes]);

  function navegar(destino: SecaoTransportadora) {
    setSecao(destino);
    setSelecionado(porSecao[destino][0] ?? null);
    setMenuAberto(false);
    setDetalhesAbertos(false);
    requestAnimationFrame(() => titulo.current?.focus({ preventScroll: true }));
  }

  function selecionar(frete: FreteTransportadora) {
    setSelecionado(frete);
    setDetalhesAbertos(true);
    if (!mobile && window.innerWidth < 1100) requestAnimationFrame(() => painel.current?.scrollIntoView?.({ behavior: "smooth", block: "start" }));
  }

  function simular(cotacao: CotacaoTransportadora) {
    // Atualiza exclusivamente o cenário da tela. Não utiliza credenciais ou APIs.
    setCotacoes(atuais => atuais.some(item => item.freteId === cotacao.freteId) ? atuais : [cotacao, ...atuais]);
  }

  const propsDetalhes = {
    frete: selecionado, secao,
    cotacao: cotacoes.find(cotacao => cotacao.freteId === selecionado?.id),
    rascunho: (selecionado && rascunhos[selecionado.id]) || RASCUNHO_VAZIO,
    alterarRascunho: (rascunho: RascunhoCotacao) => { if (selecionado) setRascunhos(atuais => ({ ...atuais, [selecionado.id]: rascunho })); },
    simular,
    verCotacoes: () => navegar("cotacoes"),
    fechar: () => { setSelecionado(null); setDetalhesAbertos(false); },
  };
  const metricas = [
    { quantidade: porSecao.oportunidades.length, rotulo: "Aguardando cotação" },
    { quantidade: cotacoes.length, rotulo: "Propostas em análise" },
    { quantidade: FRETES_CONTRATADOS.length, rotulo: "Fretes contratados" },
    { quantidade: FRETES_CONTRATADOS.filter(frete => frete.situacao === "retirada_registrada").length, rotulo: "Recebimentos pendentes" },
  ];

  return <div className="carrier-portal carrier-layout">
    <a href="#carrier-content" className="carrier-skip-link">Ir para o conteúdo</a>
    <aside className="carrier-sidebar"><Navegacao secao={secao} navegar={navegar} /></aside>
    <div className="carrier-main-area">
      <header className="carrier-topbar">
        <Button variant="ghost" size="icon" className="carrier-mobile-menu-button" aria-label="Abrir menu da transportadora" onClick={() => setMenuAberto(true)}><Menu /></Button>
        <div className="carrier-topbar-title"><span>Central de fretes</span><span className="carrier-demo-badge">Demonstração</span></div>
        <div className="carrier-topbar-actions"><ThemeToggle className="carrier-theme-toggle" /><div className="carrier-header-company"><span className="carrier-company-initials" aria-hidden="true">RV</span><span>Rota Verde Transportes</span></div></div>
      </header>
      <main id="carrier-content" className="carrier-main" tabIndex={-1}>
        <div className="carrier-page-heading"><div><h1 ref={titulo} tabIndex={-1}>{SECOES[secao].titulo}</h1><p>{SECOES[secao].descricao}</p></div></div>
        <aside aria-label="Aviso de demonstração" className="carrier-demo-notice"><Info size={17} aria-hidden="true" /><p>Dados fictícios. As ações desta tela são simuladas e não alteram pedidos, fretes ou entregas reais.</p></aside>
        <dl className="carrier-metrics" aria-label="Resumo demonstrativo de fretes">{metricas.map(metrica => <div key={metrica.rotulo}><dt>{metrica.rotulo}</dt><dd>{metrica.quantidade}</dd></div>)}</dl>
        <div className={cn("carrier-workspace", !selecionado && "carrier-workspace-without-detail")}>
          <ListaFretes key={secao} secao={secao} fretes={porSecao[secao]} cotacoes={cotacoes} selecionado={selecionado?.id} selecionar={selecionar} />
          {!mobile && <aside ref={painel} className="carrier-detail-panel" aria-label="Painel de detalhes do frete"><DetalhesFrete key={`${secao}:${selecionado?.id}`} {...propsDetalhes} /></aside>}
        </div>
        <p className="carrier-page-footer">Explore o fluxo com dados fictícios. As simulações são reiniciadas ao recarregar esta página.</p>
      </main>
    </div>
    <Sheet open={menuAberto} onOpenChange={setMenuAberto}><SheetContent side="left" className="carrier-portal carrier-mobile-navigation">
      <SheetTitle className="sr-only">Menu da transportadora</SheetTitle><SheetDescription className="sr-only">Escolha uma área do portal demonstrativo.</SheetDescription><Navegacao secao={secao} navegar={navegar} />
    </SheetContent></Sheet>
    {mobile && <Dialog open={detalhesAbertos} onOpenChange={setDetalhesAbertos}><DialogContent className="carrier-portal carrier-mobile-detail" closeLabel="Fechar detalhes"
      onCloseAutoFocus={event => { if (selecionado && !porSecao[secao].some(frete => frete.id === selecionado.id)) { event.preventDefault(); document.getElementById("carrier-content")?.focus(); } }}>
      <DialogTitle className="sr-only">Frete {selecionado?.id}</DialogTitle><DialogDescription className="sr-only">Consulte a carga e prepare sua proposta demonstrativa.</DialogDescription>
      <DetalhesFrete key={`${secao}:${selecionado?.id}`} {...propsDetalhes} mobile />
    </DialogContent></Dialog>}
  </div>;
}
