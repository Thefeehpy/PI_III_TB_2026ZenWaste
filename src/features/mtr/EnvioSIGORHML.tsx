import { useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { envioHML, type EstadoEnvioHML } from "./envio-hml-api";
import type { ManifestoOperacional } from "./operacional-api";
import type { ResponsavelMTR } from "./servico";

export function EnvioSIGORHML({ r, pessoa, bloqueado, executar, atualizar, falha, conectar, iniciarHomologacao }: {
  r: ManifestoOperacional; pessoa: ResponsavelMTR | null; bloqueado: boolean;
  executar: (tipo: string, acao: (chave: string) => Promise<ManifestoOperacional>) => Promise<unknown>;
  atualizar: (r: ManifestoOperacional) => void; falha: (e: unknown) => void; conectar: () => void;
  iniciarHomologacao?: () => void;
}) {
  const [estado, setEstado] = useState<EstadoEnvioHML | null>(null);
  const [erro, setErro] = useState("");
  const [refresh, setRefresh] = useState(0);
  const [confirmado, setConfirmado] = useState(false);
  const [consultando, setConsultando] = useState(false);
  const historicoLocal = r.contexto.dados_simulados || !!r.despacho?.simulado;
  useEffect(() => {
    const c = new AbortController(); setEstado(null); setErro(""); setConfirmado(false);
    if (historicoLocal) return () => c.abort();
    void envioHML.estado(r.id, c.signal).then(v => { if (!c.signal.aborted) setEstado(v); })
      .catch(() => { if (!c.signal.aborted) setErro("Não foi possível consultar as pendências do envio. Atualize antes de continuar."); });
    return () => c.abort();
  }, [r.id, r.versao, r.despacho?.estado, r.despacho?.id, pessoa?.token, refresh, historicoLocal]);
  const ocupado = bloqueado || consultando;
  if (historicoLocal) return <div className="space-y-3 rounded-xl border border-primary/25 bg-primary/5 p-4">
    <p className="text-sm">O envio local foi descontinuado nesta tela. Prepare um MTR de homologação com dados conferidos para transmitir ao SIGOR.</p>
    {!r.frete_id && iniciarHomologacao ? <Button disabled={ocupado} onClick={iniciarHomologacao}>Preparar MTR para homologação</Button> : <p className="text-sm">Confira a operação vinculada ao frete para preparar o MTR correspondente, sem criar uma operação independente.</p>}
  </div>;
  const concluido = r.despacho && !r.despacho.simulado && ["CONFIRMADA", "REJEITADA"].includes(r.despacho.estado);
  return <section aria-labelledby="envio-sigor-hml" className="space-y-4 border-t pt-5">
    <div><h3 id="envio-sigor-hml" className="text-lg font-semibold">Enviar ao SIGOR de homologação</h3>
      <p className="mt-1 text-sm text-muted-foreground">Utiliza a conexão SIGOR da geradora. O envio só acontece após sua confirmação e não emite em produção.</p></div>
    {erro && <p role="alert" className="text-sm text-destructive">{erro}</p>}
    {!estado && !erro && <p className="text-sm text-muted-foreground">Conferindo conexão e pendências…</p>}
    {!concluido && !!estado?.pendencias.length && <ul className="list-disc space-y-1 pl-5 text-sm">{estado.pendencias.map(p => <li key={p}>{p}</li>)}</ul>}
    {estado?.habilitado && <div className="rounded-xl border border-primary/25 bg-primary/5 p-4 text-sm">
      <p>Resíduo: <strong>{String(r.dados.resCodigoIbama || "")}</strong> · Quantidade: <strong>{String(r.dados.marQuantidade || "")}</strong></p>
      <p>Unidades: geradora {String(r.dados.gerador_unidade || "")} · transportadora {String(r.dados.transportador_unidade || "")} · destinadora {String(r.dados.destinador_unidade || "")}</p>
      {estado.referencia && <p className="mt-1 break-all font-mono">Referência: {estado.referencia}</p>}
    </div>}
    {estado?.habilitado && !r.despacho && <Button disabled={ocupado || !pessoa} onClick={() => pessoa && void executar("preparar-hml", k => envioHML.preparar(r, estado, pessoa.token, k))}>Preparar envio ao SIGOR · sem transmitir</Button>}
    {!concluido && <>
      <label className="flex items-start gap-2 text-sm"><input type="checkbox" checked={confirmado} disabled={ocupado || !estado?.habilitado || !r.despacho} onChange={e => setConfirmado(e.target.checked)} />Conferi os dados e autorizo um único envio deste manifesto ao SIGOR de homologação.</label>
      <Button disabled={ocupado || !pessoa || !estado?.habilitado || !r.despacho || !confirmado}
        onClick={() => pessoa && estado && window.confirm("Enviar este manifesto ao SIGOR de homologação? Uma tentativa será registrada. Em caso de dúvida no resultado, consulte antes de qualquer novo envio.") && void executar("emitir-conectado", k => envioHML.enviar(r, estado, pessoa.token, k))}>Enviar ao SIGOR de homologação</Button>
    </>}
    {estado?.consulta_disponivel && <Button variant="outline" disabled={ocupado || !pessoa} onClick={async () => {
      if (!pessoa) return; setConsultando(true);
      try { atualizar(await envioHML.consultar(r.id, pessoa.token)); setRefresh(x => x + 1); }
      catch (e) { falha(e); } finally { setConsultando(false); }
    }}>Consultar resultado no SIGOR · sem reenviar</Button>}
    <div className="flex flex-wrap gap-3"><Button variant="link" disabled={ocupado} onClick={() => setRefresh(x => x + 1)}>Atualizar pendências do envio</Button><Button variant="link" disabled={ocupado} onClick={conectar}>Conferir conexão SIGOR</Button></div>
  </section>;
}
