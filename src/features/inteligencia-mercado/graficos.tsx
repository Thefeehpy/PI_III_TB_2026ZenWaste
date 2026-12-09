import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { useChartTheme } from "@/hooks/use-chart-theme";
import type { Cenario, Modo, Perspectiva, Serie } from "./contratos";
import { useHistorico } from "./use-intelligence";

const formatar = (v:string | null, moeda:string) => v === null ? "—" : new Intl.NumberFormat("pt-BR",{style:"currency",currency:moeda}).format(Number(v));
const dia = (v:string) => v.split("-").reverse().join("/");
export function GraficoHistorico({ identidade, perspectiva, modo, cenario, serie, digest, dias, definirDias }: {
  identidade:string; perspectiva:Perspectiva; modo:Modo; cenario:Cenario; serie:Serie; digest:string; dias:string; definirDias:(v:string) => void;
}) {
  const tema = useChartTheme();
  const consulta = useHistorico({ identidade, perspectiva, modo, cenario, id:serie.serie_id, digest });
  const fim = consulta.dados ? Date.parse(consulta.dados.janela_historico.fim) : 0;
  const pontos = (consulta.dados?.historico ?? []).filter(p => Date.parse(p.dia+"T12:00:00Z") >= fim-Number(dias)*86400000).map(p => ({ ...p, valor:p.media === null ? null : Number(p.media) }));
  const comparavel = serie.situacao_dados !== "nao_comparavel";
  return <Card><CardHeader className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between"><div><CardTitle className="text-lg">Histórico de {serie.material}</CardTitle><p className="mt-2 text-sm text-muted-foreground">Média diária · {serie.moeda}/{serie.unidade}. Lacunas preservadas, sem interpolação.</p></div><label className="text-sm font-medium">Recorte do gráfico<select aria-label="Recorte do gráfico" value={dias} onChange={e => definirDias(e.target.value)} className="mt-1 block h-10 w-full rounded-md border border-input bg-background px-3 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"><option value="30">Últimos 30 dias</option><option value="60">Últimos 60 dias</option><option value="90">Últimos 90 dias</option></select></label></CardHeader>
    <CardContent className="space-y-4"><p className="text-xs text-muted-foreground">O recorte modifica somente o gráfico e a tabela. Não recalcula as médias dos períodos acima.</p>
      {consulta.carregando && <p role="status" className="py-10 text-sm text-muted-foreground">Carregando histórico…</p>}
      {consulta.erro && <div role="alert" className="rounded-lg border border-destructive/30 p-4 text-sm"><p>{consulta.erro}</p><Button variant="outline" className="mt-3" onClick={consulta.atualizar}>Tentar histórico novamente</Button></div>}
      {!consulta.carregando && !consulta.erro && (!comparavel || !pontos.some(p => p.valor !== null)) && <p role="status" className="rounded-lg bg-muted/50 p-5 text-sm text-muted-foreground">{!comparavel ? "Dados não comparáveis: faltam dimensões para apresentar valores monetários." : "Sem observações para desenhar o gráfico neste recorte."}</p>}
      {!consulta.carregando && !consulta.erro && comparavel && pontos.some(p => p.valor !== null) && <div role="img" aria-label={`Histórico de ${serie.material} em ${serie.moeda} por ${serie.unidade}. Valores também disponíveis na tabela.`} className="h-64 min-w-0 sm:h-80"><ResponsiveContainer width="100%" height="100%"><LineChart data={pontos} margin={{top:10,right:12,bottom:10,left:0}} accessibilityLayer={false}>
        <CartesianGrid stroke={tema.grid} strokeDasharray="3 3" /><XAxis dataKey="dia" stroke={tema.axis} minTickGap={30} tickFormatter={v => dia(String(v)).slice(0,5)} fontSize={11} /><YAxis stroke={tema.axis} width={65} fontSize={11} tickFormatter={v => Number(v).toLocaleString("pt-BR",{maximumFractionDigits:2})} />
        <Tooltip labelFormatter={v => dia(String(v))} formatter={(v:number) => [formatar(String(v),serie.moeda)+" / "+serie.unidade,"Média diária"]} contentStyle={{backgroundColor:tema.tooltipBackground,borderColor:tema.tooltipBorder,color:tema.tooltipText,borderRadius:8}} /><Line name="Média diária" type="linear" dataKey="valor" stroke={tema.primary} strokeWidth={2.5} dot={{r:2.5,fill:tema.primary,strokeWidth:0}} connectNulls={false} isAnimationActive={false} />
      </LineChart></ResponsiveContainer></div>}
      {!consulta.carregando && !consulta.erro && pontos.length > 0 && <details className="rounded-lg border p-4"><summary className="cursor-pointer text-sm font-medium focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">Ver dados do gráfico em tabela</summary><div role="region" aria-label="Dados históricos em tabela" tabIndex={0} className="mt-3 max-h-72 overflow-auto focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"><table className="w-full text-left text-sm"><caption className="pb-3 text-left text-xs text-muted-foreground">{pontos.length} dias no recorte. Média em {serie.moeda}/{serie.unidade}; ausências não representam preço zero.</caption><thead><tr className="border-b"><th scope="col" className="p-2">Dia</th><th scope="col" className="p-2">Média</th><th scope="col" className="p-2">Operações</th></tr></thead><tbody>{pontos.map(p => <tr key={p.dia} className="border-b last:border-0"><th scope="row" className="p-2 font-normal">{dia(p.dia)}</th><td className="p-2">{!comparavel ? "Não comparável" : p.media === null ? "Sem observações" : formatar(p.media,serie.moeda)}</td><td className="p-2">{p.operacoes}</td></tr>)}</tbody></table></div></details>}
    </CardContent></Card>;
}
