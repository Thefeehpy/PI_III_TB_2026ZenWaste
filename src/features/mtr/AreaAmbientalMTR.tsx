import { useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { destinadoraAPI, type PerfisAmbientais } from "./destinadora-api";
import { PainelDestinadora } from "./PainelDestinadora";
import { ConexaoSIGOR } from "./ConexaoSIGOR";

export function AreaAmbientalMTR({ empresaId, empresaNome, children }: { empresaId: string; empresaNome: string; children: React.ReactNode }) {
  const [perfis, setPerfis] = useState<PerfisAmbientais | null>(null);
  const [papel, setPapel] = useState("GERADOR");
  const [erro, setErro] = useState(""); const [reload, setReload] = useState(0);
  const [conectar, setConectar] = useState(false);
  useEffect(() => {
    const c = new AbortController(); setPerfis(null); setErro("");
    void destinadoraAPI.perfis(c.signal).then(contexto => {
      if (c.signal.aborted) return;
      setPerfis(contexto);
      const geradora = contexto.unidades.some(u => u.papel === "GERADOR");
      const destinadora = contexto.unidades.some(u => u.papel === "DESTINADOR");
      setPapel(destinadora && (new URLSearchParams(location.search).has("recebimento") || !geradora) ? "DESTINADOR" : "GERADOR");
    }).catch(e => { if (!c.signal.aborted) setErro(e.message); });
    return () => c.abort();
  }, [reload, empresaId]);
  if (conectar) return <ConexaoSIGOR empresa={empresaNome} voltar={() => { setConectar(false); setReload(n => n + 1); }} />;
  if (erro) return <div role="alert" className="space-y-3 rounded-xl border p-6"><p>{erro}</p><Button variant="outline" onClick={() => setReload(n => n + 1)}>Tentar novamente</Button></div>;
  if (!perfis) return <p role="status" className="p-6 text-muted-foreground">Consultando perfis ambientais…</p>;
  const { unidades, preparacao_geradora_disponivel: preparacao } = perfis;
  const geradora = unidades.some(u => u.papel === "GERADOR");
  const destinadora = unidades.some(u => u.papel === "DESTINADOR");
  if (!geradora && !destinadora && !preparacao) return <div className="space-y-4 rounded-2xl border bg-card p-6"><h1 className="text-2xl font-semibold">MTR Inteligente</h1><p>Nenhum perfil ambiental habilitado para esta empresa. O vínculo de geradora ou destinadora e a unidade SIGOR precisam ser conferidos pelo responsável ambiental.</p><p className="text-sm text-muted-foreground">Conectar ao SIGOR confirma o acesso à conta, mas não concede um papel ambiental.</p><Button variant="outline" onClick={() => setConectar(true)}>Conexão SIGOR</Button><Button variant="ghost" onClick={() => setReload(n => n + 1)}>Atualizar perfis</Button></div>;
  return <div className="space-y-4">
    {destinadora && (geradora || preparacao) && <div aria-label="Área do MTR" className="flex flex-wrap items-center gap-2"><Button variant={papel === "GERADOR" ? "default" : "outline"} aria-pressed={papel === "GERADOR"} onClick={() => setPapel("GERADOR")}>{geradora ? "Geradora" : "Preparar MTR"}</Button><Button variant={papel === "DESTINADOR" ? "default" : "outline"} aria-pressed={papel === "DESTINADOR"} onClick={() => setPapel("DESTINADOR")}>Destinadora</Button></div>}
    {papel === "DESTINADOR" && destinadora ? <PainelDestinadora key={empresaId} empresaId={empresaId} empresaNome={empresaNome} unidades={unidades.filter(u => u.papel === "DESTINADOR")} /> : (geradora || preparacao) && children}
  </div>;
}
