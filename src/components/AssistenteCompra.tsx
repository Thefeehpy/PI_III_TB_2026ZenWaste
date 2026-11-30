import { useEffect, useRef, useState } from "react";
import { Sparkles, Loader2 } from "lucide-react";
import { EVENTO_SESSAO_ALTERADA, requisitar } from "@/services/cliente-http";
import type { Anuncio } from "@/types/anuncio";
import { WasteCard } from "@/components/WasteCard";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";

interface Resultado {
  intent: { materials: string[]; quantity: string | null; unit: string; budget: string | null; requirements: string[] };
  message: string;
  questions: string[];
  recommendations: { item: Anuncio; requestedQuantity: string | null; materialCost: string | null; reason: string; pending: string[] }[];
}

const reais = (valor: string) => Number(valor).toLocaleString("pt-BR", { style: "currency", currency: "BRL" });

export function AssistenteCompra() {
  const [mensagem, definirMensagem] = useState("");
  const [resultado, definirResultado] = useState<Resultado | null>(null);
  const [erro, definirErro] = useState("");
  const [pendente, definirPendente] = useState(false);
  const controle = useRef<AbortController | null>(null);
  useEffect(() => {
    const limpar = () => {
      controle.current?.abort();
      definirResultado(null);
      definirErro("");
      definirPendente(false);
    };
    window.addEventListener(EVENTO_SESSAO_ALTERADA, limpar);
    return () => {
      controle.current?.abort();
      window.removeEventListener(EVENTO_SESSAO_ALTERADA, limpar);
    };
  }, []);

  async function buscar(evento: React.FormEvent) {
    evento.preventDefault();
    controle.current?.abort();
    const atual = new AbortController();
    controle.current = atual;
    definirPendente(true);
    definirErro("");
    definirResultado(null);
    try {
      const resposta = await requisitar<Resultado>("/marketplace/assistant/", {
        method: "POST", body: JSON.stringify({ message: mensagem }), signal: atual.signal,
      });
      if (!atual.signal.aborted) definirResultado(resposta);
    } catch (falha) {
      if (!atual.signal.aborted) definirErro(falha instanceof Error ? falha.message : "Não foi possível consultar o assistente.");
    } finally {
      if (!atual.signal.aborted) definirPendente(false);
    }
  }

  return <section aria-labelledby="titulo-assistente" className="mb-8 rounded-2xl border border-primary/25 bg-primary/5 p-5">
    <h2 id="titulo-assistente" className="flex items-center gap-2 text-xl font-semibold"><Sparkles className="h-5 w-5 text-primary" />Descreva o que você precisa</h2>
    <p className="mt-2 text-sm text-muted-foreground">Compare até três anúncios por material, quantidade e orçamento do material. Informe também a finalidade e os requisitos técnicos.</p>
    <form onSubmit={buscar} className="mt-4 space-y-3">
      <Textarea aria-label="Pedido para o assistente de compra" placeholder="Preciso de 500 kg de plástico para fabricar vasos. Orçamento de até R$ 2.000 para o material."
        value={mensagem} onChange={e => { definirMensagem(e.target.value); definirResultado(null); definirErro(""); }} minLength={10} maxLength={1500} required disabled={pendente} />
      <Button type="submit" disabled={pendente || mensagem.trim().length < 10}>
        {pendente && <Loader2 className="mr-2 h-4 w-4 animate-spin" />}{pendente ? "Analisando pedido…" : "Encontrar opções com IA"}
      </Button>
    </form>
    {erro && <p role="alert" className="mt-3 text-sm text-destructive">{erro}</p>}
    <div aria-live="polite" aria-busy={pendente}>
      {resultado && <div className="mt-5 space-y-4">
        <p className="text-sm">{resultado.message}</p>
        <p className="text-sm text-muted-foreground">Pedido interpretado: {resultado.intent.materials.join(", ") || "material não informado"} · {resultado.intent.quantity ?? "quantidade não informada"} {resultado.intent.unit} · Orçamento do material: {resultado.intent.budget !== null ? reais(resultado.intent.budget) : "não informado"}</p>
        {resultado.questions.length > 0 && <div className="rounded-lg border bg-background p-3"><p className="font-medium">Complete seu pedido e faça uma nova busca:</p><ul className="mt-2 list-disc pl-5 text-sm">{resultado.questions.map(p => <li key={p}>{p}</li>)}</ul></div>}
        <div className="grid gap-5 md:grid-cols-2 xl:grid-cols-3">{resultado.recommendations.map(opcao => <div key={opcao.item.id} className="space-y-3">
          <WasteCard item={opcao.item} />
          <div className="rounded-lg border bg-background p-3 text-sm">
            <p>{opcao.reason}</p>
            {opcao.materialCost !== null && <p className="mt-2 font-medium">Material: {reais(opcao.materialCost)} para {Number(opcao.requestedQuantity).toLocaleString("pt-BR")} {opcao.item.unit}</p>}
            {opcao.pending.length > 0 && <ul className="mt-2 list-disc space-y-1 pl-4 text-muted-foreground">{opcao.pending.map(p => <li key={p}>{p}</li>)}</ul>}
          </div>
        </div>)}</div>
      </div>}
    </div>
  </section>;
}
