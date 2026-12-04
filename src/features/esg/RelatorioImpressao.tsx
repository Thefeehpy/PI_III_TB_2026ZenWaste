import type { AnaliseESG } from "./CentralESG";

type DadosRelatorio = {
  empresa: string; inicio: string; fim: string; analise?: AnaliseESG;
  registros: { id: string; data: string; produto_nome: string; categoria: string; quantidade_kg: string; destino: string; referencia: string; fator_evitado: string | null; fonte_evitado: string; fator_transporte: string | null; fonte_transporte: string }[];
};

export default function RelatorioImpressao({ dados, material }: { dados: DadosRelatorio; material: string }) {
  return <article className="esg-impressao" aria-hidden="true">
    <header className="esg-capa"><p>ZENWASTE · SUSTENTABILIDADE</p><h1>Relatório ambiental</h1><p>Declarações de reaproveitamento e estimativas associadas</p><hr /><p><strong>Empresa:</strong> {dados.empresa}</p><p><strong>Período:</strong> {dados.inicio || "Início"} a {dados.fim || "sem data final"}</p><p><strong>Material:</strong> {material || "Todos"}</p><p><strong>Emitido em:</strong> {new Date().toLocaleString("pt-BR")}</p><p><strong>Metodologia:</strong> {dados.analise?.versao_metodologica || "relatório ambiental existente"}</p></header>
    <section><h2>Resumo executivo</h2><p>Os dados apresentados são declarações da empresa. As emissões são estimativas calculadas apenas quando os dados e as fontes estão disponíveis. Este relatório não comprova destinação final ou conformidade legal.</p>
      {dados.analise ? <table><thead><tr><th>Indicador</th><th>Resultado</th><th>Natureza</th></tr></thead><tbody>{dados.analise.indicadores.map(item => <tr key={item.id}><td>{item.nome}</td><td>{item.valor === null ? "Não calculado" : `${item.valor} ${item.unidade}`}</td><td>{item.natureza}</td></tr>)}</tbody></table> : <p>Metodologia detalhada indisponível nesta versão da API.</p>}
    </section>
    {dados.analise && <><section><h2>Cobertura dos dados</h2><p>Total de registros: {dados.analise.cobertura.registros} · Com fator de emissões evitadas: {dados.analise.cobertura.com_fator_evitado} · Com dados de transporte: {dados.analise.cobertura.com_fator_transporte}.</p><p>Possíveis duplicidades a revisar: {dados.analise.cobertura.possiveis_duplicatas}. Nenhuma declaração foi descartada automaticamente.</p></section>
      <section><h2>Evolução das declarações</h2>{dados.analise.evolucao_mensal.length ? <table><thead><tr><th>Mês</th><th>Massa declarada (kg)</th></tr></thead><tbody>{dados.analise.evolucao_mensal.map(item => <tr key={item.mes}><td>{item.mes}</td><td>{item.quantidade_kg}</td></tr>)}</tbody></table> : <p>Nenhuma declaração no período.</p>}{dados.analise.comparacao && <p>Variação em relação ao período anterior de mesma duração: {dados.analise.comparacao.variacao_kg} kg{dados.analise.comparacao.variacao_percentual === null ? "; variação percentual indisponível." : ` (${dados.analise.comparacao.variacao_percentual}%).`}</p>}</section>
      <section><h2>Metodologia e limitações</h2>{dados.analise.indicadores.map(item => <div key={item.id}><h3>{item.nome}</h3><p>{item.formula}. Fonte: {item.fonte}. {item.limite}</p></div>)}<ul>{dados.analise.limitacoes.map(item => <li key={item}>{item}</li>)}</ul></section>
      <section><h2>Indicadores indisponíveis</h2><ul>{dados.analise.indisponiveis.map(item => <li key={item.id}><strong>{item.nome}:</strong> {item.motivo}</li>)}</ul></section></>}
    <section><h2>Declarações e referências</h2>{dados.registros.length ? dados.registros.map(item => <div key={item.id} className="esg-registro-impresso"><h3>{item.produto_nome} · {item.categoria}</h3><p>Data: {item.data} · Quantidade: {item.quantidade_kg} kg · Destino: {item.destino}</p><p>Referência: {item.referencia}</p><p>Fator evitado: {item.fator_evitado === null ? "não informado" : `${item.fator_evitado} · Fonte: ${item.fonte_evitado || "sem fonte"}`}</p><p>Fator de transporte: {item.fator_transporte === null ? "não informado" : `${item.fator_transporte} · Fonte: ${item.fonte_transporte || "sem fonte"}`}</p></div>) : <p>Nenhuma declaração no período e material selecionados.</p>}</section>
    <footer>ZenWaste · Relatório informativo · Não é certificado ambiental nem documento oficial da CETESB.</footer>
  </article>;
}
