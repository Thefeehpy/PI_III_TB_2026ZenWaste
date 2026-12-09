import { useState } from "react";
import { Building2, Copy, Mail, RefreshCw } from "lucide-react";
import { Link } from "react-router-dom";
import { useAuth } from "@/contexts/AuthContext";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";

const papeis: Record<string, string> = { vendedora: "Vendedora", compradora: "Compradora", transportadora: "Transportadora" };
function formatarCNPJ(v: string) {
  const n = v.replace(/\D/g, "");
  return n.length === 14 ? n.replace(/^(\d{2})(\d{3})(\d{3})(\d{4})(\d{2})$/, "$1.$2.$3/$4-$5") : v;
}

export default function MinhaEmpresa() {
  const { user, retrySession, isLoading } = useAuth();
  const [aviso, setAviso] = useState("");
  const [erroCopia, setErroCopia] = useState(false);
  async function copiar(valor: string, rotulo: string) {
    try {
      await navigator.clipboard.writeText(valor);
      setErroCopia(false); setAviso(`${rotulo} copiado.`);
    } catch {
      setErroCopia(true); setAviso("Não foi possível copiar. Selecione o texto e copie manualmente.");
    }
  }
  if (!user) return <p role="status">Aguardando confirmação dos dados da empresa.</p>;
  const campos = [
    { nome: "Razão social", valor: user.razaoSocial },
    { nome: "CNPJ", valor: formatarCNPJ(user.cnpj), copia: user.cnpj.replace(/\D/g, "") },
    { nome: "E-mail de acesso ao ZenWaste", valor: user.email, copia: user.email },
    { nome: "Telefone / WhatsApp", valor: user.telefone },
    { nome: "Segmento", valor: user.segmento },
  ];
  return <div className="mx-auto max-w-5xl space-y-6">
    <header className="flex flex-wrap items-start justify-between gap-4">
      <div className="flex min-w-0 items-start gap-3"><div className="rounded-xl bg-primary/10 p-3 text-primary"><Building2 aria-hidden="true" className="size-6" /></div>
        <div><h1 className="font-display text-2xl font-semibold md:text-3xl">Minha empresa</h1><p className="mt-1 text-sm text-muted-foreground">Consulte os dados da empresa conectada ao ZenWaste.</p></div>
      </div>
      <Button variant="outline" disabled={isLoading} onClick={() => { setAviso(""); void retrySession(); }}><RefreshCw aria-hidden="true" className="mr-2 size-4" />Atualizar dados</Button>
    </header>
    <Card className="overflow-hidden rounded-2xl">
      <CardHeader className="flex flex-row flex-wrap items-start justify-between gap-3 border-b bg-muted/20">
        <div className="min-w-0"><p className="text-xs font-medium uppercase tracking-wider text-muted-foreground">Empresa ativa</p><CardTitle className="mt-2 break-words text-xl">{user.razaoSocial}</CardTitle></div>
        <Badge variant="secondary">Conta ativa</Badge>
      </CardHeader>
      <CardContent className="p-5 md:p-6"><dl className="grid gap-x-8 gap-y-6 sm:grid-cols-2">
        {campos.map(c => <div key={c.nome} className="min-w-0 space-y-2"><dt className="text-sm text-muted-foreground">{c.nome}</dt>
          <dd className="flex items-start gap-2"><span className="min-w-0 break-words font-medium [overflow-wrap:anywhere]">{c.valor || "Não informado"}</span>
            {c.copia && <Button type="button" size="icon" variant="ghost" className="-mt-2 size-9 shrink-0" aria-label={`Copiar ${c.nome}`} onClick={() => void copiar(c.copia!, c.nome === "CNPJ" ? "CNPJ" : "E-mail")}><Copy aria-hidden="true" className="size-4" /></Button>}
          </dd></div>)}
        <div className="min-w-0 space-y-2"><dt className="text-sm text-muted-foreground">Perfis da empresa</dt><dd className="flex flex-wrap gap-2">{user.roles.length ? user.roles.map(p => <Badge key={p} variant="outline">{papeis[p] || p}</Badge>) : "Não informado"}</dd></div>
      </dl></CardContent>
    </Card>
    {aviso && <p role={erroCopia ? "alert" : "status"} className={`text-sm ${erroCopia ? "text-destructive" : "text-primary"}`}>{aviso}</p>}
    <div className="flex items-start gap-3 rounded-xl border bg-muted/20 p-4 text-sm"><Mail aria-hidden="true" className="mt-0.5 size-5 shrink-0 text-primary" /><div className="space-y-2">
      <p>O e-mail acima é o utilizado para entrar no ZenWaste. O acesso ao SIGOR utiliza o cadastro próprio do portal.</p>
      <p className="text-muted-foreground">Para o MTR, confira se o CNPJ da geradora e a unidade SIGOR correspondem à empresa desta operação.</p>
      <Link className="inline-flex font-medium text-primary underline underline-offset-4" to="/dashboard/mtr">Acessar MTR Inteligente</Link>
    </div></div>
  </div>;
}
