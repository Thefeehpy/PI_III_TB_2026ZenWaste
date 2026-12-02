import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { servicoMTR, type ResponsavelMTR as Identificacao } from "./servico";

export function ResponsavelMTR({ pessoa, disabled, registrar, falha, individual = false }: {
  pessoa: Identificacao | null; disabled: boolean; individual?: boolean;
  registrar: (pessoa: Identificacao | null) => void; falha: (erro: unknown) => void;
}) {
  const [nome, setNome] = useState("");
  const [matricula, setMatricula] = useState("");
  const [usuario, setUsuario] = useState("");
  const [senha, setSenha] = useState("");
  const [salvando, setSalvando] = useState(false);
  if (pessoa && (!individual || !pessoa.matricula)) return <div className="flex flex-wrap items-center gap-3 rounded-xl bg-primary/5 p-3 text-sm">
    <p>Responsável: <strong>{pessoa.nome}</strong>{pessoa.matricula && " · RE/matrícula " + pessoa.matricula}</p>
    <Button type="button" variant="ghost" size="sm" disabled={disabled} onClick={() => registrar(null)}>Alterar responsável</Button>
  </div>;
  return <form onSubmit={async e => {
    e.preventDefault(); if (disabled || salvando) return;
    setSalvando(true);
    try {
      registrar(individual ? { ...await servicoMTR.sessao(usuario.trim(), senha), matricula: "" } : await servicoMTR.declararResponsavel(nome.trim(), matricula.trim()));
    }
    catch (e) { falha(e); } finally { setSenha(""); setSalvando(false); }
  }} className="space-y-3">
    <p className="text-sm text-muted-foreground">{individual ? "Entre com sua conta pessoal do ZenWaste." : "Informe quem responde pela revisão em nome da empresa."}</p>
    <fieldset disabled={disabled || salvando} className="grid gap-3 md:grid-cols-3">
      {individual ? <>
        <label className="text-sm">Usuário pessoal<Input autoComplete="username" required maxLength={150} value={usuario} onChange={e => setUsuario(e.target.value)} /></label>
        <label className="text-sm">Senha pessoal<Input type="password" autoComplete="current-password" required maxLength={1024} value={senha} onChange={e => setSenha(e.target.value)} /></label>
      </> : <><label className="text-sm">Nome do responsável<Input autoComplete="name" required minLength={2} maxLength={150} value={nome} onChange={e => setNome(e.target.value)} /></label>
      <label className="text-sm">RE / matrícula<Input required maxLength={50} value={matricula} onChange={e => setMatricula(e.target.value)} /></label></>}
      <Button type="submit" className="self-end" disabled={individual ? !usuario.trim() || !senha : !nome.trim() || !matricula.trim()}>{salvando ? "Identificando…" : individual ? "Entrar como operador" : "Registrar responsável"}</Button>
    </fieldset>
  </form>;
}
