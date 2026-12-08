import { useEffect, useState } from "react";
import { CheckCircle2, Circle, Loader2, AlertCircle } from "lucide-react";
import { conexaoSIGOR, type EstadoConexaoSIGOR } from "./conexao-api";

/** Indica a credencial verificada cadastrada, não uma sessão permanente no SIGOR. */
export function StatusConexaoSIGOR({ unidade }: { unidade?: number }) {
  const [estado, setEstado] = useState<EstadoConexaoSIGOR | null>(null);
  const [carregando, setCarregando] = useState(true);
  const [falhou, setFalhou] = useState(false);
  useEffect(() => {
    let ativo = true;
    let consulta: AbortController | undefined;
    async function atualizar() {
      if (document.visibilityState === "hidden") return;
      consulta?.abort();
      const c = new AbortController(); consulta = c;
      setCarregando(true);
      try {
        const v = await conexaoSIGOR.consultar(c.signal);
        if (ativo && !c.signal.aborted) { setEstado(v); setFalhou(false); }
      } catch {
        if (ativo && !c.signal.aborted) { setEstado(null); setFalhou(true); }
      } finally {
        if (ativo && !c.signal.aborted) setCarregando(false);
      }
    }
    const foco = () => { void atualizar(); };
    void atualizar();
    const timer = window.setInterval(foco, 60000);
    window.addEventListener("focus", foco);
    document.addEventListener("visibilitychange", foco);
    return () => {
      ativo = false; consulta?.abort(); window.clearInterval(timer);
      window.removeEventListener("focus", foco); document.removeEventListener("visibilitychange", foco);
    };
  }, []);
  const conexoes = estado?.conexoes.filter(c => c.estado === "VERIFICADA"
    && Number.isFinite(Date.parse(c.verificada_em))
    && (unidade === undefined || c.unidade === unidade)) || [];
  const ultima = conexoes.reduce<string | null>((atual, c) => !atual || Date.parse(c.verificada_em) > Date.parse(atual) ? c.verificada_em : atual, null);
  const conectado = !carregando && !falhou && !!estado?.disponivel && !!ultima;
  const unidadePendente = unidade !== undefined && (!Number.isSafeInteger(unidade) || unidade < 1);
  const texto = carregando ? "Verificando SIGOR…" : falhou ? "Status SIGOR indisponível"
    : !estado?.disponivel ? "Conexão SIGOR indisponível" : unidadePendente ? "Unidade SIGOR pendente"
    : conectado ? "SIGOR conectado" : "SIGOR não conectado";
  const descricao = conectado && ultima
    ? `Credencial cadastrada em homologação${unidade ? ` · Unidade ${unidade}` : ""}. Última verificação: ${new Date(ultima).toLocaleString("pt-BR")}. Não representa sessão permanente nem autorização de emissão.`
    : falhou ? "Não foi possível consultar o status. A conexão cadastrada não foi revogada por esta falha."
    : unidadePendente ? "Informe e salve a unidade geradora para conferir sua conexão."
    : "Confira a conexão SIGOR da empresa e da unidade geradora antes do envio.";
  const Icone = carregando ? Loader2 : conectado ? CheckCircle2 : falhou ? AlertCircle : Circle;
  return <div className="flex flex-col gap-1" role="status" aria-live="polite" aria-atomic="true">
    <span title={descricao} className={`inline-flex items-center gap-2 rounded-full border px-3 py-1.5 text-xs font-medium ${conectado ? "border-primary/30 bg-primary/10 text-primary" : "border-border bg-muted/40 text-muted-foreground"}`}>
      <Icone aria-hidden="true" className={`size-3.5 shrink-0 ${carregando ? "animate-spin motion-reduce:animate-none" : ""}`} />{texto}
      {conectado && unidade !== undefined && <span>· Unidade {unidade}</span>}
    </span>
    {conectado && ultima && <span className="text-xs text-muted-foreground">Verificada em {new Date(ultima).toLocaleString("pt-BR")}</span>}
  </div>;
}
