import { ArrowRight, ClipboardCheck, FileText, Leaf, Package, TriangleAlert } from "lucide-react";
import { Button } from "@/components/ui/button";
import type { Relatorio, Registro } from "@/pages/RelatorioESG";

const numero = (valor: string) => {
  const [inteiro, decimal = ""] = valor.split(".");
  const fracao = decimal.replace(/0+$/, "");
  return inteiro.replace(/\B(?=(\d{3})+(?!\d))/g, ".") + (fracao ? `,${fracao}` : "");
};
const painel = "min-w-0 rounded-[26px] border border-border bg-card p-5 shadow-sm sm:p-6";

export default function ResumoAmbiental({
  dados, resumo, editar,
}: { dados: Relatorio; resumo: Relatorio["resumo"]; editar: (registro: Registro) => void }) {
  const comReferencia = dados.registros.filter(registro => registro.referencia.trim());
  const semReferencia = dados.registros.filter(registro => !registro.referencia.trim());
  const semFonte = dados.registros.filter(registro => registro.fator_evitado === null || !registro.fonte_evitado.trim());
  const categorias = dados.analise?.categorias ?? dados.categorias;
  const maior = Math.max(0, ...categorias.map(categoria => Number(categoria.quantidade_kg)));
  const duplicatas = dados.analise?.cobertura.possiveis_duplicatas ?? 0;
  const indicadores = [
    { titulo: "Reaproveitamento declarado", valor: `${numero(resumo.quantidade_kg)} kg`, detalhe: `${resumo.registros} registros no período`, Icone: Package },
    { titulo: "CO₂e evitado · estimativa", valor: resumo.co2_evitado_kg === null ? "Não calculado" : `${numero(resumo.co2_evitado_kg)} kg CO₂e`, detalhe: `${resumo.registros_com_fator_evitado} registros com fator e fonte`, Icone: Leaf },
    { titulo: "Referências informadas", valor: `${comReferencia.length} de ${dados.registros.length}`, detalhe: "Registros com referência para consulta", Icone: ClipboardCheck },
  ];
  return <section aria-label="Resumo ambiental da empresa" className="space-y-5">
    <div className="grid gap-3 sm:grid-cols-3">
      {indicadores.map(({ titulo, valor, detalhe, Icone }) => <article key={titulo} className={`${painel} animate-fade-in motion-reduce:animate-none`}>
        <div className="flex items-start gap-2.5">
          <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-primary/10 text-primary"><Icone className="h-4 w-4" aria-hidden="true" /></span>
          <h2 className="pt-1 text-sm font-medium text-muted-foreground">{titulo}</h2>
        </div>
        <p className="mt-3 break-words text-2xl font-semibold tracking-tight [overflow-wrap:anywhere] sm:text-[clamp(1.1rem,2vw,1.6rem)]">{valor}</p>
        <p className="mt-1.5 text-xs leading-5 text-muted-foreground">{detalhe}</p>
      </article>)}
    </div>
    <div className="grid gap-4 lg:grid-cols-[1.2fr_1fr]">
      <article className={painel}>
        <h2 className="text-lg font-semibold tracking-tight">Reaproveitamento por material</h2>
        {categorias.length ? <ul className="mt-5 max-h-64 space-y-4 overflow-y-auto pr-1">
          {categorias.map(categoria => <li key={categoria.nome}>
            <div className="mb-2 flex justify-between gap-3 text-sm"><span>{categoria.nome}</span><span className="shrink-0 font-medium">{numero(categoria.quantidade_kg)} kg</span></div>
            <div aria-hidden="true" className="h-2 rounded-full bg-primary/10"><div className="h-full rounded-full bg-primary transition-[width] duration-300 motion-reduce:transition-none" style={{ width: `${maior > 0 ? Math.max(0, Math.min(100, Number(categoria.quantidade_kg) / maior * 100)) : 0}%` }} /></div>
          </li>)}
        </ul> : <p className="mt-6 text-sm leading-6 text-muted-foreground">Nenhum reaproveitamento declarado neste período. Comece em “Novo registro”.</p>}
      </article>
      <article className={painel}>
        <h2 className="text-lg font-semibold tracking-tight">Pendências para revisão</h2>
        <div className="mt-4 space-y-2.5">
          {semReferencia.length > 0 && <Pendencia texto={`${semReferencia.length} ${semReferencia.length === 1 ? "registro" : "registros"} sem referência`} abrir={() => editar(semReferencia[0])} />}
          {semFonte.length > 0 && <Pendencia texto={`${semFonte.length} ${semFonte.length === 1 ? "registro" : "registros"} sem fator ou fonte de emissões`} abrir={() => editar(semFonte[0])} />}
          {duplicatas > 0 && <p className="rounded-xl border border-warning/30 bg-warning/10 p-3 text-sm">{duplicatas} possíveis duplicidades para conferir nos registros.</p>}
          {!dados.registros.length && <p className="text-sm leading-6 text-muted-foreground">Cadastre declarações e suas referências para acompanhar a documentação.</p>}
          {dados.registros.length > 0 && !semReferencia.length && !semFonte.length && !duplicatas && <p className="text-sm leading-6 text-muted-foreground">Os registros possuem referência, fator e fonte informados. Confira os documentos de origem.</p>}
          <a href="#documentos-esg" className="flex min-h-11 items-center justify-between gap-3 rounded-xl border px-3 py-2.5 text-sm transition-colors hover:bg-muted focus-visible:outline focus-visible:outline-2 focus-visible:outline-ring">
            <span className="flex items-center gap-2"><FileText className="h-4 w-4 text-primary" aria-hidden="true" />Conferir documentos ambientais</span><ArrowRight className="h-4 w-4" aria-hidden="true" />
          </a>
        </div>
      </article>
    </div>
    <article id="documentos-esg" className={`${painel} scroll-mt-4`}>
      <h2 className="text-lg font-semibold tracking-tight">Documentos e rastreabilidade</h2>
      <p className="mt-1 text-xs leading-5 text-muted-foreground">Referências declaradas pela empresa, disponíveis para conferência.</p>
      <div className="mt-4 divide-y rounded-xl border">
        <div className="flex flex-wrap items-center justify-between gap-2 px-4 py-3 text-sm"><span>Licença ambiental</span><span className="text-xs text-muted-foreground">Conferência externa ao ZenWaste</span></div>
        <a href="/dashboard/mtr" className="flex items-center justify-between gap-3 px-4 py-3 text-sm transition-colors hover:bg-muted focus-visible:outline focus-visible:outline-2 focus-visible:outline-ring"><span>MTR</span><span className="flex items-center gap-2 text-primary">Consultar manifestos<ArrowRight className="h-4 w-4" aria-hidden="true" /></span></a>
        <a href="#registros-esg" onClick={() => document.getElementById("registros-esg")?.setAttribute("open", "")} className="flex flex-wrap items-center justify-between gap-2 px-4 py-3 text-sm transition-colors hover:bg-muted focus-visible:outline focus-visible:outline-2 focus-visible:outline-ring"><span>Comprovantes de destinação</span><span className="flex items-center gap-2 text-primary">{comReferencia.length} {comReferencia.length === 1 ? "referência informada" : "referências informadas"}<ArrowRight className="h-4 w-4" aria-hidden="true" /></span></a>
      </div>
    </article>
  </section>;
}

function Pendencia({ texto, abrir }: { texto: string; abrir: () => void }) {
  return <Button variant="ghost" onClick={abrir} className="h-auto min-h-11 w-full justify-between gap-3 whitespace-normal rounded-xl border border-warning/20 bg-warning/10 px-3 py-3 text-left transition-transform duration-200 hover:-translate-y-0.5 hover:bg-warning/15 motion-reduce:transform-none">
    <span className="flex items-center gap-2 text-sm font-normal"><TriangleAlert className="h-4 w-4 shrink-0 text-warning" aria-hidden="true" />{texto}</span>
    <ArrowRight className="h-4 w-4 shrink-0" aria-hidden="true" />
  </Button>;
}
