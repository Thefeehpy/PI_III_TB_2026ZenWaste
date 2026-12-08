import { useState } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import {
  ArrowRight,
  Leaf,
  Loader2,
  Lock,
  Mail,
  Eye,
  EyeOff,
} from "lucide-react";

import { ThemeToggle } from "@/components/theme-toggle";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAuth } from "@/contexts/AuthContext";
import { RecuperacaoSessao } from "@/components/RecuperacaoSessao";
import { useEnvioFormulario } from "@/hooks/use-envio-formulario";
import { useToast } from "@/hooks/use-toast";
import { destinoSessao } from "@/lib/rotas-autenticacao";
import iconLogo from "@/assets/icone-logo.png";
import logo from "@/assets/logo-zenwaste.png";

export default function Login() {
  const location = useLocation();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [mostrarSenha, setMostrarSenha] = useState(false);
  const navigate = useNavigate();
  const { toast } = useToast();
  const { user, isAuthenticated, login, isLoading, sessionError, retrySession, logout } = useAuth();
  const { pendente, executar } = useEnvioFormulario("login");
  const [erroFormulario, definirErroFormulario] = useState("");

  const redirectTo = destinoSessao(user, (location.state as { from?: string } | null)?.from);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();

    definirErroFormulario("");
    const result = await executar((signal) => login(email, password, signal));
    if (!result || result.cancelled) return;
    if (!result.success) {
      definirErroFormulario(result.message || "Não foi possível entrar. Tente novamente.");
      toast({
        title: "Nao foi possivel entrar",
        description: result.message,
        variant: "destructive",
      });
      return;
    }

    toast({
      title: "Login realizado",
      description: "Sua sessao foi restaurada e continuara ativa neste navegador.",
    });
    navigate(destinoSessao(result.empresa ?? user, (location.state as { from?: string } | null)?.from), { replace: true });
  };

  if (isLoading && !pendente) {
    return <main className="flex min-h-screen items-center justify-center bg-background text-foreground"><p role="status">Restaurando sua sessão...</p></main>;
  }

  if (isAuthenticated && !pendente) {
    return <Navigate to={redirectTo} replace />;
  }

  return (
    <div className="auth-page relative min-h-screen overflow-hidden text-white">
      <div className="auth-aurora auth-aurora-one" />
      <div className="auth-aurora auth-aurora-two" />
      <div className="auth-green-glow auth-green-glow-one" />
      <div className="auth-green-glow auth-green-glow-two" />
      <div className="auth-green-glow auth-green-glow-three" />
      <div className="absolute inset-0 bg-[radial-gradient(circle_at_center,rgba(16,185,129,0.12),transparent_42%),linear-gradient(180deg,rgba(2,8,18,0.12),rgba(2,8,18,0.74))]" />
      <img
        src={iconLogo}
        alt=""
        className="auth-watermark pointer-events-none absolute left-1/2 top-1/2 z-0 w-[min(58vw,520px)] -translate-x-1/2 -translate-y-1/2 select-none"
      />

      <header className="relative z-20 flex items-center justify-between px-5 py-5 sm:px-8 lg:px-12">
        <Link to="/" className="inline-flex items-center gap-3">
          <img src={logo} alt="ZenWaste" className="h-auto w-36 drop-shadow-[0_14px_36px_rgba(52,211,153,0.24)]" />
        </Link>
        <ThemeToggle />
      </header>

      <main className="relative z-10 flex min-h-[calc(100vh-88px)] w-full items-center justify-center px-5 pb-10 sm:px-8">
        <Card className="auth-glass auth-rise w-full max-w-xl rounded-[2rem] border-white/20 text-card-foreground shadow-none">
          <CardHeader className="relative z-10 space-y-4 pb-5 text-center">
            <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl border border-primary/20 bg-primary/10 text-primary shadow-[0_16px_40px_rgba(52,211,153,0.18)]">
              <Leaf className="h-6 w-6" />
            </div>
            <div>
              <CardTitle className="font-display text-3xl">Bem-vindo de volta</CardTitle>
              <CardDescription className="mt-2 text-sm">
                Entre com o e-mail e a senha da sua empresa.
              </CardDescription>
            </div>
          </CardHeader>

          <CardContent className="relative z-10">
            {sessionError && <RecuperacaoSessao mensagem={sessionError} tentarNovamente={() => void retrySession()} sair={logout} />}
            <form onSubmit={handleSubmit} className="space-y-5">
              <fieldset disabled={pendente || isLoading} className="space-y-5" aria-busy={pendente}>
              <div className="space-y-2">
                <Label htmlFor="email">E-mail</Label>
                <div className="relative">
                  <Mail className="auth-field-icon absolute left-4 top-1/2 h-4 w-4 -translate-y-1/2" />
                  <Input
                    id="email"
                    type="email"
                    placeholder="empresa@email.com"
                    className="h-12 rounded-2xl border-border/70 bg-background/70 pl-11 shadow-inner shadow-black/5 backdrop-blur focus-visible:ring-primary/40"
                    autoComplete="username"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    required
                  />
                </div>
              </div>

              <div className="space-y-2">
                <Label htmlFor="password">Senha</Label>
                <div className="relative">
                  <Lock className="auth-field-icon absolute left-4 top-1/2 h-4 w-4 -translate-y-1/2" />
                  <Input
                    id="password"
                    type={mostrarSenha ? "text" : "password"}
                    placeholder="senha"
                    className="h-12 rounded-2xl border-border/70 bg-background/70 pl-11 shadow-inner shadow-black/5 backdrop-blur focus-visible:ring-primary/40"
                    autoComplete="current-password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    required
                  />
                  <button type="button" onClick={() => setMostrarSenha(!mostrarSenha)} aria-label={mostrarSenha ? "Ocultar senha" : "Mostrar senha"} aria-pressed={mostrarSenha} className="absolute right-4 top-1/2 -translate-y-1/2 rounded p-1 focus-visible:ring-2 focus-visible:ring-primary">{mostrarSenha ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}</button>
                </div>
              </div>

              {erroFormulario && <p role="alert" className="text-sm text-destructive">{erroFormulario}</p>}
              <Button
                type="submit"
                disabled={pendente || isLoading}
                className="auth-shimmer h-12 w-full rounded-2xl bg-gradient-to-r from-emerald-500 via-primary to-cyan-500 font-semibold text-white shadow-[0_18px_44px_rgba(16,185,129,0.26)] transition-transform hover:scale-[1.01]"
              >
                {pendente ? "Entrando…" : "Entrar"}
                {pendente ? <Loader2 className="ml-2 h-4 w-4 animate-spin" aria-hidden="true" /> : <ArrowRight className="ml-2 h-4 w-4" />}
              </Button>
              </fieldset>
            </form>

            <p className="mt-6 text-center text-sm text-muted-foreground">
              Nao tem conta?{" "}
              <Link to="/register" className="font-semibold text-primary hover:underline">
                Criar acesso
              </Link>
            </p>
          </CardContent>
        </Card>
      </main>
    </div>
  );
}
