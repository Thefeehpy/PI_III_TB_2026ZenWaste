import { useEffect, useState } from "react";
import { ArrowLeft, Building2, Eye, EyeOff, Link2, LockKeyhole, ShieldCheck, UserRound } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { ResponsavelMTR } from "./ResponsavelMTR";
import type { ResponsavelMTR as Pessoa } from "./servico";
import { conexaoSIGOR, type EstadoConexaoSIGOR } from "./conexao-api";

export function ConexaoSIGOR({ empresa, pessoa, registrar, voltar }: {
  empresa: string; pessoa: Pessoa | null; registrar: (pessoa: Pessoa | null) => void; voltar: () => void;
}) {
  const [estado, setEstado] = useState<EstadoConexaoSIGOR | null>(null);
  const [cpf, setCpf] = useState("");
  const [senha, setSenha] = useState("");
  const [unidade, setUnidade] = useState("");
  const [mostrar, setMostrar] = useState(false);
  const [busy, setBusy] = useState(false);
  const [carregando, setCarregando] = useState(true);
  const [erro, setErro] = useState("");
  const [aviso, setAviso] = useState("");
  const [retry, setRetry] = useState(0);
  const individual = pessoa && !pessoa.matricula ? pessoa : null;
  useEffect(() => {
    setCpf(""); setSenha(""); setUnidade(""); setMostrar(false); setAviso("");
  }, [individual?.token]);
  useEffect(() => {
    const c = new AbortController(); setCarregando(true); setEstado(null); setErro("");
    void conexaoSIGOR.consultar(individual?.token, c.signal).then(v => { if (!c.signal.aborted) setEstado(v); })
      .catch(() => { if (!c.signal.aborted) setErro("Não foi possível consultar a conexão SIGOR. Tente novamente."); })
      .finally(() => { if (!c.signal.aborted) setCarregando(false); });
    return () => c.abort();
  }, [individual?.token, retry]);
  async function conectar(e: React.FormEvent) {
    e.preventDefault(); if (busy || !individual || !estado?.disponivel) return;
    setBusy(true); setErro(""); setAviso("");
    try {
      const v = await conexaoSIGOR.conectar(cpf.replace(/\D/g, ""), senha, Number(unidade), individual.token);
      setEstado(s => s && { ...s, conexoes: [...s.conexoes.filter(c => c.unidade !== v.unidade), v] });
      setAviso("Acesso ao SIGOR verificado. O perfil ambiental e a autorização de emissão continuam separados.");
    } catch (e) { setErro(e instanceof Error ? e.message : "Não foi possível confirmar o acesso. Consulte a conexão antes de tentar novamente."); }
    finally { setSenha(""); setMostrar(false); setBusy(false); }
  }
  async function revogar(id: string) {
    if (!individual || busy) return;
    setBusy(true); setErro(""); setAviso("");
    try { await conexaoSIGOR.revogar(id, individual.token); setEstado(s => s && { ...s, conexoes: s.conexoes.filter(c => c.id !== id) }); setAviso("Conexão revogada. As credenciais armazenadas foram removidas."); }
    catch { setErro("Não foi possível confirmar a revogação. Atualize a conexão para conferir."); }
    finally { setBusy(false); }
  }
  return <div className="mx-auto max-w-7xl space-y-6 p-4 md:p-8 md:pt-0">
    <div className="flex flex-wrap items-center justify-between gap-3 text-sm"><p className="text-muted-foreground">MTR Inteligente <span className="mx-2">/</span> <span className="text-foreground">Conexão SIGOR</span></p><Button variant="ghost" className="sm:h-auto sm:py-0" disabled={busy} onClick={voltar}><ArrowLeft className="mr-2 size-4" />Voltar ao MTR</Button></div>
    <header className="flex flex-wrap items-center justify-between gap-4 rounded-[28px] border border-primary/20 bg-primary/10 p-6"><div><h1 className="font-display text-2xl font-semibold md:text-3xl">Conexão SIGOR</h1><p className="mt-2 text-sm text-muted-foreground">Conecte sua conta e retome a preparação do MTR.</p></div><span className="rounded-lg border border-warning/50 bg-warning/10 px-3 py-2 text-sm text-foreground">Homologação · SIGOR HML</span></header>
    {erro && <div role="alert" className="rounded-xl border border-destructive/40 p-4 text-sm">{erro}<Button variant="link" disabled={busy || carregando} onClick={() => setRetry(v => v + 1)}>Atualizar conexão</Button></div>}
    {aviso && <p role="status" className="rounded-xl bg-primary/10 p-4 text-sm">{aviso}</p>}
    <div className="grid items-start gap-5 lg:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]">
      <section className="min-w-0 space-y-5 rounded-2xl border bg-card p-5 md:p-6" aria-labelledby="sigor-acesso">
        <div className="flex flex-wrap items-center justify-between gap-3"><h2 id="sigor-acesso" className="text-2xl font-semibold">Dados de acesso</h2><span className="rounded-full bg-muted px-3 py-1 text-xs">{carregando ? "Consultando…" : estado?.conexoes.length ? "Acesso verificado" : "Não conectado"}</span></div>
        <div className="flex items-center gap-3 rounded-xl border bg-muted/30 p-4"><Building2 className="size-6 shrink-0 text-primary" /><div><p className="font-semibold">{empresa}</p><p className="text-xs text-muted-foreground">Empresa da sessão atual</p></div></div>
        {!carregando && estado && !estado.disponivel && <p role="status" className="rounded-xl border border-warning/40 bg-warning/10 p-3 text-sm">A conexão pela interface precisa ser habilitada pelo responsável do servidor neste ambiente.</p>}
        <div className="space-y-3 border-t pt-4"><h3 className="text-sm font-semibold">Identifique o responsável</h3><ResponsavelMTR individual pessoa={individual} disabled={busy || carregando} registrar={registrar} falha={() => setErro("Não foi possível identificar o responsável. Confira seu acesso pessoal ao ZenWaste.")} /></div>
        <form onSubmit={e => void conectar(e)} className="space-y-5">
          <fieldset disabled={busy || carregando || !estado?.disponivel || !individual} className="space-y-4">
            <label className="block space-y-2 text-sm"><span>CPF do responsável SIGOR</span><Input inputMode="numeric" autoComplete="off" required pattern="[0-9]{11}" maxLength={11} value={cpf} onChange={e => setCpf(e.target.value.replace(/\D/g, ""))} placeholder="Informe o CPF do responsável" className="h-11" /></label>
            <div className="space-y-2"><label htmlFor="senha-conexao-sigor" className="text-sm">Senha do SIGOR</label><div className="relative"><Input id="senha-conexao-sigor" type={mostrar ? "text" : "password"} autoComplete="off" required maxLength={1024} value={senha} onChange={e => setSenha(e.target.value)} placeholder="Digite sua senha" className="h-11 pr-12" /><Button type="button" variant="ghost" className="absolute right-0 top-0 h-11 w-11 px-0" aria-label={mostrar ? "Ocultar senha SIGOR" : "Mostrar senha SIGOR"} onClick={() => setMostrar(v => !v)}>{mostrar ? <EyeOff className="size-4" /> : <Eye className="size-4" />}</Button></div></div>
            <label className="block space-y-2 text-sm"><span>Código da unidade</span><Input aria-label="Código da unidade" inputMode="numeric" required pattern="[0-9]+" maxLength={10} value={unidade} onChange={e => setUnidade(e.target.value.replace(/\D/g, ""))} placeholder="Informe o código da unidade" className="h-11" /><span className="block text-xs text-muted-foreground">Use o código da unidade vinculada à empresa no SIGOR.</span></label>
            <p className="flex gap-2 text-xs leading-5 text-muted-foreground"><LockKeyhole className="size-4 shrink-0" />Use os dados do responsável autorizado por esta empresa.</p>
          </fieldset>
          <div className="flex flex-col gap-3 border-t pt-5 sm:flex-row sm:justify-between"><Button type="button" variant="outline" disabled={busy} onClick={voltar}>Voltar ao MTR</Button><Button type="submit" disabled={busy || carregando || !individual || !estado?.disponivel}>{busy ? "Verificando…" : "Verificar e conectar"}</Button></div>
        </form>
        {!!estado?.conexoes.length && <section className="space-y-3 border-t pt-4" aria-label="Conexões deste responsável">{estado.conexoes.map(c => <div key={c.id} className="flex flex-wrap items-center justify-between gap-3 rounded-xl bg-primary/5 p-3 text-sm"><div><p className="font-medium">Unidade {c.unidade}</p><p className="text-xs text-muted-foreground">Acesso verificado em {new Date(c.verificada_em).toLocaleString("pt-BR")}</p></div><Button variant="outline" size="sm" disabled={busy} onClick={() => void revogar(c.id)}>Revogar conexão</Button></div>)}</section>}
      </section>
      <aside className="space-y-5 rounded-2xl border bg-card p-5 md:p-6"><h2 className="text-2xl font-semibold">Como funciona</h2>{[[UserRound, "Informe o acesso", "CPF, senha e código da unidade."], [Link2, "Confira o vínculo", "Verifique se a unidade corresponde à empresa."], [ShieldCheck, "Continue o MTR", "Retome a preparação do manifesto."]].map(([Icone, titulo, descricao], i) => { const Icon = Icone as typeof UserRound; return <div key={String(titulo)} className="flex gap-4 border-b pb-5"><Icon className="mt-1 size-5 shrink-0 text-primary" /><div><h3 className="font-semibold">{i + 1}. {String(titulo)}</h3><p className="mt-1 text-sm leading-6 text-muted-foreground">{String(descricao)}</p></div></div>; })}<div className="rounded-xl border border-warning/40 bg-warning/10 p-4"><h3 className="font-semibold">Conexão não é autorização</h3><p className="mt-2 text-sm leading-6">O perfil ambiental e a autorização individual para emitir serão conferidos separadamente.</p></div></aside>
    </div>
  </div>;
}
