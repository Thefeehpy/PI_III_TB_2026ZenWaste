import { useMemo, useState } from "react";
import { ArrowRight, ChevronLeft, ChevronRight, Search, SlidersHorizontal, Truck, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { cn } from "@/lib/utils";
import { formatarData, formatarMoeda, formatarQuantidade, normalizarBusca, SECOES, situacaoFrete, type CotacaoTransportadora, type FreteTransportadora, type SecaoTransportadora } from "./modelo";

interface Props {
  fretes: readonly FreteTransportadora[];
  cotacoes: readonly CotacaoTransportadora[];
  secao: SecaoTransportadora;
  selecionado: string | undefined;
  selecionar: (frete: FreteTransportadora) => void;
}

const POR_PAGINA = 3;

export function ListaFretes({ fretes, cotacoes, secao, selecionado, selecionar }: Props) {
  const [busca, setBusca] = useState("");
  const [material, setMaterial] = useState("");
  const [ate, setAte] = useState("");
  const [filtrosAbertos, setFiltrosAbertos] = useState(false);
  const [pagina, setPagina] = useState(1);
  const materiais = [...new Set(fretes.map(frete => frete.material))].sort();
  const filtrados = useMemo(() => fretes.filter(frete => {
    const texto = normalizarBusca([frete.id, frete.solicitante, frete.origem, frete.destino, frete.material].join(" "));
    return texto.includes(normalizarBusca(busca)) && (!material || frete.material === material) && (!ate || frete.entregaPrevista <= ate);
  }), [fretes, busca, material, ate]);
  const paginas = Math.max(1, Math.ceil(filtrados.length / POR_PAGINA));
  const atual = Math.min(pagina, paginas);
  const inicio = (atual - 1) * POR_PAGINA;
  const visiveis = filtrados.slice(inicio, inicio + POR_PAGINA);
  const filtrosAtivos = Number(Boolean(material)) + Number(Boolean(ate));

  function limpar() { setBusca(""); setMaterial(""); setAte(""); setPagina(1); }

  return <section className="carrier-list" aria-label={SECOES[secao].titulo}>
    <div className="carrier-search-bar">
      <div className="carrier-search">
        <Search aria-hidden="true" size={19} />
        <Input aria-label="Buscar frete, origem ou destino" placeholder="Buscar frete, origem ou destino" value={busca}
          onChange={event => { setBusca(event.target.value); setPagina(1); }} />
        {busca && <button type="button" className="carrier-icon-button" aria-label="Limpar busca" onClick={() => { setBusca(""); setPagina(1); }}><X size={16} /></button>}
      </div>
      <Button variant="outline" className="carrier-filter-button" aria-expanded={filtrosAbertos} aria-controls="carrier-filters"
        onClick={() => setFiltrosAbertos(valor => !valor)}><SlidersHorizontal aria-hidden="true" />Filtros{filtrosAtivos ? ` (${filtrosAtivos})` : ""}</Button>
    </div>
    {filtrosAbertos && <div id="carrier-filters" className="carrier-filters">
      <label>Material<select value={material} onChange={event => { setMaterial(event.target.value); setPagina(1); }}>
        <option value="">Todos os materiais</option>{materiais.map(item => <option key={item}>{item}</option>)}
      </select></label>
      <label>Entrega prevista até<Input type="date" value={ate} onChange={event => { setAte(event.target.value); setPagina(1); }} /></label>
      <Button variant="ghost" onClick={limpar}>Limpar filtros</Button>
    </div>}
    <div className="carrier-table-container">
      {visiveis.length ? <table className="carrier-table">
        <caption className="sr-only">{SECOES[secao].titulo}. Selecione um frete para consultar os detalhes.</caption>
        <thead><tr><th scope="col">Frete / Rota</th><th scope="col">Carga</th><th scope="col">Entrega prevista</th><th scope="col">Situação</th></tr></thead>
        <tbody>{visiveis.map(frete => {
          const cotacao = cotacoes.find(item => item.freteId === frete.id);
          return <tr key={frete.id} data-selected={selecionado === frete.id}>
            <td className="carrier-route-cell"><button type="button" className="carrier-route-button" aria-label={`Ver detalhes do frete ${frete.id}`}
              aria-pressed={selecionado === frete.id} onClick={() => selecionar(frete)}>
              <strong>{frete.id}</strong><span className="carrier-route-line"><span>{frete.origem}</span><ArrowRight size={14} aria-hidden="true" /><span>{frete.destino}</span></span>
              <span className="carrier-secondary">{frete.solicitante}</span>
            </button></td>
            <td data-label="Carga"><strong className="carrier-material">{frete.material}</strong><span className="carrier-secondary">{formatarQuantidade(frete.pesoKg)} kg · {frete.cubagemM3} m³</span></td>
            <td data-label="Entrega prevista"><time dateTime={frete.entregaPrevista}>{formatarData(frete.entregaPrevista)}</time></td>
            <td data-label="Situação"><span className={cn("carrier-status", (secao === "cotacoes" || frete.situacao === "aguardando_coleta") && "carrier-status-pending", frete.situacao === "cancelado" && "carrier-status-muted")}>{situacaoFrete(frete, secao)}</span>
              {secao === "cotacoes" && cotacao && <span className="carrier-quote-value">{formatarMoeda(cotacao.valorCentavos)}</span>}
            </td>
          </tr>;
        })}</tbody>
      </table> : <div className="carrier-empty" role="status">
        <Truck size={32} aria-hidden="true" /><h3>{SECOES[secao].vazio}</h3>
        <p>{busca || filtrosAtivos ? "Tente outro termo ou remova os filtros para ver mais resultados." : "As próximas solicitações aparecerão aqui."}</p>
        {(busca || filtrosAtivos > 0) && <Button variant="outline" onClick={limpar}>Limpar busca e filtros</Button>}
      </div>}
    </div>
    <footer className="carrier-pagination">
      <p aria-live="polite">{filtrados.length ? `${inicio + 1}–${Math.min(inicio + POR_PAGINA, filtrados.length)} de ${filtrados.length}` : "0 resultados"}<span className="carrier-pagination-kind"> {secao === "oportunidades" ? "oportunidades" : secao === "cotacoes" ? "cotações" : "fretes"}</span></p>
      <nav aria-label="Páginas de fretes">
        <Button variant="outline" size="icon" aria-label="Página anterior" disabled={atual === 1} onClick={() => setPagina(atual - 1)}><ChevronLeft /></Button>
        {Array.from({ length: paginas }, (_, indice) => indice + 1).map(numero => <Button key={numero} size="icon" variant={atual === numero ? "default" : "outline"}
          aria-label={`Página ${numero}`} aria-current={atual === numero ? "page" : undefined} onClick={() => setPagina(numero)}>{numero}</Button>)}
        <Button variant="outline" size="icon" aria-label="Próxima página" disabled={atual === paginas} onClick={() => setPagina(atual + 1)}><ChevronRight /></Button>
      </nav>
    </footer>
  </section>;
}
