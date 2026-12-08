import { useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { destinadoraAPI, type UnidadeAmbiental } from "./destinadora-api";
import { PainelDestinadora } from "./PainelDestinadora";
import { ConexaoSIGOR } from "./ConexaoSIGOR";

export function AreaAmbientalMTR({ empresaId, empresaNome, children }: { empresaId: string; empresaNome: string; children: React.ReactNode }) {
  const [unidades, setUnidades] = useState<UnidadeAmbiental[] | null>(null);
  const [papel, setPapel] = useState("GERADOR");
  const [erro, setErro] = useState(""); const [reload, setReload] = useState(0);
  const [conectar, setConectar] = useState(false);
  useEffect(() => {
    const c = new AbortController();
    void destinadoraAPI.perfis(c.signal).then(us => {
      if (c.signal.aborted) return;
      setUnidades(us); setErro("");
      setPapel(new URLSearchParams(location.search).has("recebimento") && us.some(u => u.papel === "DESTINADOR") ? "DESTINADOR" : us.some(u => u.papel === "GERADOR") ? "GERADOR" : "DESTINADOR");
    }).catch(e => { if (!c.signal.aborted) setErro(e.message); });
    return () => c.abort();
  }, [reload, empresaId]);
  if (erro) return <div role="alert" className="space-y-3 rounded-xl border p-6"><p>{erro}</p><Button variant="outline" onClick={() => setReload(n => n + 1)}>Tentar novamente</Button></div>;
  if (!unidades) return <p role="status" className="p-6 text-muted-foreground">Consultando perfis ambientais…</p>;
  if (conectar) return <ConexaoSIGOR empresa={empresaNome} voltar={() => setConectar(false)} />;
  if (!unidades.length) return <div className="space-y-4 rounded-2xl border bg-card p-6"><h1 className="text-2xl font-semibold">MTR Inteligente</h1><p>Nenhum perfil ambiental habilitado para esta empresa. O vínculo de geradora ou destinadora e a unidade SIGOR precisam ser conferidos pelo responsável ambiental.</p><p className="text-sm text-muted-foreground">Conectar ao SIGOR confirma o acesso à conta, mas não concede um papel ambiental.</p><Button variant="outline" onClick={() => setConectar(true)}>Conexão SIGOR</Button><Button variant="ghost" onClick={() => setReload(n => n + 1)}>Atualizar perfis</Button></div>;
  const papeis = [...new Set(unidades.map(u => u.papel))];
  return <div className="space-y-4">
    <div aria-label="Perfil ambiental" className="flex flex-wrap items-center gap-2">{papeis.map(p => <Button key={p} variant={p === papel ? "default" : "outline"} aria-pressed={p === papel} onClick={() => setPapel(p)}>{p === "GERADOR" ? "Geradora" : "Destinadora"}</Button>)}</div>
    {papel === "GERADOR" ? children : <PainelDestinadora key={empresaId} empresaId={empresaId} empresaNome={empresaNome} unidades={unidades.filter(u => u.papel === "DESTINADOR")} />}
  </div>;
}
