import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { servicoMTR, type ResponsavelMTR as Identificacao } from "./servico";

export function ResponsavelMTR({ pessoa, disabled, registrar, falha }: {
  pessoa: Identificacao | null; disabled: boolean;
  registrar: (pessoa: Identificacao | null) => void; falha: (erro: unknown) => void;
}) {
  const [nome, setNome] = useState("");
  const [matricula, setMatricula] = useState("");
  const [salvando, setSalvando] = useState(false);
  if (pessoa) return <div className="flex flex-wrap items-center gap-3 rounded-xl bg-primary/5 p-3 text-sm">
    <p>Responsável: <strong>{pessoa.nome}</strong> · RE/matrícula {pessoa.matricula}</p>
    <Button type="button" variant="ghost" size="sm" disabled={disabled} onClick={() => registrar(null)}>Alterar responsável</Button>
  </div>;
  return <form onSubmit={async e => {
    e.preventDefault(); if (disabled || salvando) return;
    setSalvando(true);
    try { registrar(await servicoMTR.declararResponsavel(nome.trim(), matricula.trim())); }
    catch (e) { falha(e); } finally { setSalvando(false); }
  }} className="space-y-3">
    <p className="text-sm text-muted-foreground">Informe quem responde pela revisão em nome da empresa.</p>
    <fieldset disabled={disabled || salvando} className="grid gap-3 md:grid-cols-3">
      <label className="text-sm">Nome do responsável<Input autoComplete="name" required minLength={2} maxLength={150} value={nome} onChange={e => setNome(e.target.value)} /></label>
      <label className="text-sm">RE / matrícula<Input required maxLength={50} value={matricula} onChange={e => setMatricula(e.target.value)} /></label>
      <Button type="submit" className="self-end" disabled={!nome.trim() || !matricula.trim()}>{salvando ? "Registrando…" : "Registrar responsável"}</Button>
    </fieldset>
  </form>;
}
