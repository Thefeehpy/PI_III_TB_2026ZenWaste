import { useEffect, useId, useState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { requisitar } from "@/services/cliente-http";
import { novaChaveMTR, type DadosAmbientais } from "./servico";
import type { ContextoOperacional, ManifestoOperacional } from "./operacional-api";

import { aplicarFicha, type FichaAmbiental } from "./ficha-residuo";
export function FichaResiduo({ manifesto, dados, contexto, aplicar, bloqueado }: {
  manifesto: ManifestoOperacional; dados: DadosAmbientais; contexto: ContextoOperacional;
  aplicar: (v: ReturnType<typeof aplicarFicha>) => void; bloqueado: boolean;
}) {
  const id = useId();
  const [fichas, setFichas] = useState<FichaAmbiental[]>([]);
  const [nome, setNome] = useState(""); const [aviso, setAviso] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    const c = new AbortController();
    void requisitar<{ resultados: FichaAmbiental[] }>("/mtr/fichas-residuos/", { signal: c.signal })
      .then(v => { if (!c.signal.aborted) setFichas(v.resultados); })
      .catch(() => { if (!c.signal.aborted) setAviso("Não foi possível carregar as fichas. O preenchimento manual continua disponível."); });
    return () => c.abort();
  }, [manifesto.empresa.id]);
  async function salvar() {
    if (!nome.trim() || busy) return;
    setBusy(true); setAviso("");
    try {
      const v = await requisitar<FichaAmbiental>("/mtr/fichas-residuos/", { method: "POST", headers: { "Idempotency-Key": novaChaveMTR() },
        body: JSON.stringify({ rascunho_id: manifesto.id, versao: manifesto.versao, nome: nome.trim() }) });
      setFichas(fs => [...fs.filter(f => f.id !== v.id), v]);
      setAviso("Ficha salva a partir dos últimos dados salvos do MTR. Disponível nas próximas emissões.");
    } catch (e) { setAviso(e instanceof Error ? e.message : "Não foi possível salvar a ficha."); }
    finally { setBusy(false); }
  }
  return <section className="space-y-3 rounded-xl border bg-muted/20 p-4" aria-label="Ficha ambiental do resíduo">
    <label htmlFor={id} className="block text-sm font-medium">Tipo de resíduo · ficha da empresa</label>
    <select id={id} className="h-11 w-full rounded-lg border bg-background px-3 text-sm" disabled={bloqueado || busy} value="" onChange={e => {
      const f = fichas.find(x => String(x.id) === e.target.value); if (!f) return;
      if (dados.resCodigoIbama && !window.confirm("Substituir os códigos ambientais pela ficha selecionada? Participantes serão preservados. Confira acondicionamento e tratamento desta carga.")) return;
      const v = aplicarFicha(f, dados, contexto, manifesto.unidade_negociada); aplicar(v); setNome(f.nome);
      setAviso(v.dados.marQuantidade ? "Ficha preenchida. Confira os dados desta carga e salve o MTR." : "Ficha preenchida. Informe a quantidade na unidade selecionada; não foi feita conversão automática.");
    }}><option value="">{fichas.length ? "Selecione para preencher os códigos" : "Nenhuma ficha salva · preencha a primeira abaixo"}</option>
      {fichas.map(f => <option key={f.id} value={f.id}>{f.nome} · {f.dados.resCodigoIbama}</option>)}
    </select>
    <p className="text-xs text-muted-foreground">Reutiliza códigos, descrições e referência da classificação. Unidades dos participantes, autorizações e quantidade pertencem a cada operação.</p>
    <details><summary className="cursor-pointer text-sm">Salvar ficha para próximas emissões</summary><div className="mt-3 space-y-2">
      <label htmlFor={`${id}-nome`} className="text-sm">Nome da ficha</label><Input id={`${id}-nome`} maxLength={120} value={nome} onChange={e => setNome(e.target.value)} disabled={bloqueado || busy} placeholder="Ex.: madeira sem tratamento · origem confirmada" />
      <p className="text-xs text-muted-foreground">Primeiro use Salvar dados no formulário. Salvar com o mesmo nome atualiza a ficha, preservando os MTRs anteriores.</p>
      <Button type="button" variant="outline" disabled={bloqueado || busy || !nome.trim()} onClick={() => void salvar()}>Salvar ficha do resíduo</Button>
    </div></details>{aviso && <p role="status" className="text-sm">{aviso}</p>}
  </section>;
}
