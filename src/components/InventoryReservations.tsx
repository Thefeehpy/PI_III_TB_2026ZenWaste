import { useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { ChevronDown, Plus, Search } from "lucide-react";
import { Link, useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { AlertDialog, AlertDialogContent, AlertDialogDescription, AlertDialogFooter, AlertDialogHeader, AlertDialogTitle } from "@/components/ui/alert-dialog";
import { useAuth } from "@/contexts/AuthContext";
import { useEstoque } from "@/contexts/InventoryContext";
import { useReservas } from "@/hooks/use-reservas";
import { apresentarReserva } from "@/lib/reservas";
import { formatInventoryCalendarDate, formatInventoryQuantity } from "@/lib/inventory";
import { servicoReservas } from "@/services/servico-reservas";
import type { Reserva } from "@/types/reserva";
import type { ItemEstoque } from "@/types/estoque";

const campo = "h-10 rounded-xl border border-input bg-background px-3 text-sm text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring";
const rotulos = { coberta: "Coberta", pendente: "Em captação", atencao: "Prazo próximo", finalizada: "Concluída", cancelada: "Cancelada", expirada: "Expirada" };

export function InventoryReservations() {
  const { user } = useAuth();
  return <Reservas key={user?.id} empresaId={user?.id ?? null} />;
}

function Reservas({ empresaId }: { empresaId: string | null }) {
  const { itens, atualizarEstoque, erro: erroEstoque, carregando: carregandoEstoque } = useEstoque();
  const { reservas, carregando, erro, atualizarReservas } = useReservas(empresaId);
  const [params, setParams] = useSearchParams();
  const [busca, setBusca] = useState("");
  const [filtro, setFiltro] = useState("ativas");
  const [expandida, setExpandida] = useState<string | null>(null);
  const [editor, setEditor] = useState<Reserva | "nova" | null>(null);
  const [confirmacao, setConfirmacao] = useState<{ reserva: Reserva; cancelar: boolean } | null>(null);
  const [salvando, setSalvando] = useState(false);
  const [erroAcao, setErroAcao] = useState("");
  const lock = useRef(false);
  const montado = useRef(true);
  useEffect(() => { montado.current = true; return () => { montado.current = false; }; }, []);
  const material = params.get("material");
  const projecoes = useMemo(() => reservas.map(r => ({ registro: r, ...apresentarReserva(r) })), [reservas]);
  const ativas = projecoes.filter(r => r.ativa);
  const cobertas = ativas.filter(r => r.quantidadeFaltante <= 0);
  const proximas = ativas.filter(r => r.diasRestantes !== null && r.diasRestantes <= 7);
  const visiveis = projecoes.filter(r => {
    const texto = `${r.nomeProduto} ${r.comprador}`.toLocaleLowerCase("pt-BR");
    return (!material || r.registro.itemId === material) && texto.includes(busca.trim().toLocaleLowerCase("pt-BR")) &&
      (filtro === "todas" || (filtro === "ativas" ? r.ativa : filtro === "cobertas" ? r.ativa && r.quantidadeFaltante <= 0 : filtro === "historico" ? !r.ativa : r.ativa && r.diasRestantes !== null && r.diasRestantes <= 7));
  });
  const indisponivel = carregando || Boolean(erro) || carregandoEstoque || Boolean(erroEstoque) || salvando;
  const recarregar = async () => { await Promise.all([atualizarReservas(), atualizarEstoque()]); };

  async function confirmar() {
    if (!confirmacao || lock.current) return;
    lock.current = true;
    setSalvando(true);
    setErroAcao("");
    try {
      await servicoReservas.atualizarSituacao(confirmacao.reserva.id, confirmacao.cancelar ? "cancelada" : "finalizada");
      if (!montado.current) return;
      setConfirmacao(null);
      toast.success(confirmacao.cancelar ? "Reserva cancelada" : "Reserva concluída");
      await recarregar();
    } catch (e) {
      if (montado.current) setErroAcao(e instanceof Error ? e.message : "Não foi possível atualizar a reserva.");
    } finally {
      lock.current = false;
      if (montado.current) setSalvando(false);
    }
  }

  return <div className="space-y-5">
    <div className="flex flex-wrap justify-around gap-3 rounded-[24px] border bg-card px-5 py-4 text-sm" aria-label="Resumo das reservas">
      <span><strong>{ativas.length}</strong> ativas</span><span><strong>{cobertas.length}</strong> cobertas</span><span><strong>{proximas.length}</strong> próximas do prazo ou em atraso</span>
    </div>
    <section className="min-w-0 rounded-[28px] border bg-card p-4 shadow-sm sm:p-6" aria-busy={carregando} aria-labelledby="titulo-reservas">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div><h2 id="titulo-reservas" className="font-display text-xl font-semibold">Reservas</h2><p className="mt-1 text-sm text-muted-foreground">Acompanhe os compromissos e as metas de captação.</p></div>
        <Button className="rounded-xl" disabled={indisponivel || !itens.length} onClick={() => setEditor("nova")}><Plus className="h-4 w-4" />Nova reserva</Button>
      </div>
      <div className="my-5 flex flex-wrap items-center gap-3">
        <label className="relative min-w-0 flex-1 sm:max-w-sm"><Search aria-hidden="true" className="absolute left-3 top-3 h-4 w-4 text-muted-foreground" /><Input aria-label="Buscar material ou comprador" className="rounded-xl pl-9" placeholder="Buscar material ou comprador" value={busca} onChange={e => setBusca(e.target.value)} /></label>
        <select aria-label="Filtrar reservas" className={campo} value={filtro} onChange={e => setFiltro(e.target.value)}><option value="ativas">Ativas</option><option value="cobertas">Cobertas</option><option value="atencao">Prazo próximo</option><option value="historico">Histórico</option><option value="todas">Todas</option></select>
        {material && <Button variant="outline" onClick={() => setParams(p => { p.delete("material"); return p; }, { replace: true })}>Limpar filtro de material</Button>}
      </div>
      {(erro || erroEstoque) && <div role="alert" className="mb-4 rounded-xl border border-destructive/30 p-4 text-sm"><p>{erro || erroEstoque}</p><p className="mt-1 text-muted-foreground">As ações ficam indisponíveis até atualizar a consulta.</p><Button variant="outline" className="mt-2" onClick={() => void recarregar()}>Tentar novamente</Button></div>}
      {carregando && <p role="status" className="py-4 text-sm text-muted-foreground">Atualizando reservas…</p>}
      <div className="hidden grid-cols-[2fr_1.1fr_1fr_1fr_1fr_24px] gap-3 px-3 pb-3 text-xs text-muted-foreground lg:grid" aria-hidden="true"><span>Material / comprador</span><span>Tipo</span><span>Quantidade</span><span>Prazo</span><span>Situação</span><span /></div>
      <ul className="divide-y">
        {visiveis.map(r => {
          const item = itens.find(i => i.id === r.registro.itemId);
          const aberta = expandida === r.id;
          const coberta = r.quantidadeFaltante <= 0;
          return <li key={r.id} className={`rounded-xl ${aberta ? "bg-primary/5" : ""}`}>
            <button type="button" aria-expanded={aberta} aria-controls={`reserva-${r.id}`} aria-label={`Detalhes da reserva de ${r.nomeProduto} para ${r.comprador}`} onClick={() => setExpandida(aberta ? null : r.id)} className="grid w-full grid-cols-2 items-center gap-3 rounded-xl p-3 text-left text-sm transition-colors hover:bg-muted/50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring lg:grid-cols-[2fr_1.1fr_1fr_1fr_1fr_24px]">
              <span className="min-w-0"><strong className="block break-words">{r.nomeProduto}</strong><span className="mt-1 block break-words text-xs text-muted-foreground">{r.comprador}</span></span>
              <span className="text-xs text-muted-foreground">{r.pedidoId ? "Pedido vinculado" : r.modalidade === "captacao" ? "Captação" : "Compromisso"}</span>
              <span className="font-medium">{formatInventoryQuantity(r.quantidadeReservada, r.unidade)}</span>
              <span className="text-xs">{r.prazo ? formatInventoryCalendarDate(r.prazo) : "Sem prazo"}</span>
              <span className={`w-fit rounded-full px-2.5 py-1 text-xs ${r.situacao === "coberta" ? "bg-primary/10 text-primary" : r.situacao === "atencao" ? "bg-warning/10 text-warning" : "bg-muted text-muted-foreground"}`}>{rotulos[r.situacao]}</span>
              <ChevronDown aria-hidden="true" className={`ml-auto h-4 w-4 transition-transform duration-200 motion-reduce:transition-none ${aberta ? "rotate-180" : ""}`} />
            </button>
            {aberta && <div id={`reserva-${r.id}`} className="m-2 mt-0 space-y-4 rounded-xl border bg-card p-4">
              <dl className="grid gap-3 text-sm sm:grid-cols-3">
                <div><dt className="text-xs text-muted-foreground">Saldo físico atual</dt><dd className="mt-1 font-semibold">{formatInventoryQuantity(item?.quantity ?? r.saldoFisico, r.unidade)}</dd></div>
                <div><dt className="text-xs text-muted-foreground">Comprometido no material</dt><dd className="mt-1 font-semibold">{item ? formatInventoryQuantity(item.committedQuantity, r.unidade) : "Indisponível"}</dd></div>
                <div><dt className="text-xs text-muted-foreground">Disponível no material</dt><dd className="mt-1 font-semibold">{item ? formatInventoryQuantity(item.availableQuantity, r.unidade) : "Indisponível"}</dd></div>
              </dl>
              {r.ativa && <div className="space-y-2"><p className="text-xs text-muted-foreground">{r.progresso}% de cobertura{!coberta && ` · Faltam ${formatInventoryQuantity(r.quantidadeFaltante, r.unidade)}`}</p><div role="progressbar" aria-label={`Cobertura de ${r.nomeProduto}`} aria-valuenow={r.progresso} aria-valuemin={0} aria-valuemax={100} className="h-1.5 overflow-hidden rounded-full bg-muted"><div className="h-full bg-primary" style={{ width: `${r.progresso}%` }} /></div></div>}
              {r.observacao && <p className="break-words text-sm text-muted-foreground">{r.observacao}</p>}
              <div className="flex flex-wrap items-center gap-2">
                {r.pedidoId ? <><p className="w-full text-xs text-muted-foreground">Esta reserva é acompanhada e concluída pelo pedido.</p><Button asChild variant="outline"><Link to={`/orders/${encodeURIComponent(r.pedidoId)}`}>Abrir pedido</Link></Button></> : r.ativa ? <>
                  <p className="w-full text-xs text-muted-foreground">{r.modalidade === "captacao" ? "Concluir a meta não registra saída nem altera o saldo físico." : "Confirme a saída somente quando o material for retirado."}</p>
                  <Button disabled={indisponivel || !coberta || !item} onClick={() => { setErroAcao(""); setConfirmacao({ reserva: r.registro, cancelar: false }); }}>{r.modalidade === "captacao" ? "Concluir meta de captação" : "Registrar saída e concluir"}</Button>
                  {r.modalidade === "captacao" && <Button variant="outline" disabled={indisponivel} onClick={() => setEditor(r.registro)}>Editar</Button>}
                  <Button variant="ghost" disabled={indisponivel} onClick={() => { setErroAcao(""); setConfirmacao({ reserva: r.registro, cancelar: true }); }}>Cancelar reserva</Button>
                </> : <p className="text-xs text-muted-foreground">Registro encerrado{r.registro.finalizedAt ? ` em ${formatInventoryCalendarDate(r.registro.finalizedAt)}` : ""}. O histórico foi preservado.</p>}
              </div>
            </div>}
          </li>;
        })}
      </ul>
      {!carregando && !erro && !visiveis.length && <p className="rounded-xl border border-dashed p-8 text-center text-sm text-muted-foreground">{reservas.length ? "Nenhuma reserva corresponde aos filtros." : "Nenhuma reserva cadastrada. Comece em Nova reserva."}</p>}
      <Button variant="link" className="mt-3 px-0" onClick={() => setFiltro(filtro === "historico" ? "ativas" : "historico")}>{filtro === "historico" ? "Voltar às reservas ativas" : "Ver histórico de reservas concluídas e canceladas"}</Button>
    </section>
    <p className="text-xs leading-5 text-muted-foreground">Reservas de pedidos são concluídas pelo pedido. Metas de captação não comprometem o saldo e sua conclusão não registra saída.</p>
    {editor && <EditorReserva key={editor === "nova" ? "nova" : editor.id} reserva={editor === "nova" ? null : editor} itens={itens} materialInicial={material ?? ""} fechar={() => setEditor(null)} atualizar={recarregar} />}
    <AlertDialog open={Boolean(confirmacao)} onOpenChange={open => { if (!open && !lock.current) setConfirmacao(null); }}>
      <AlertDialogContent><AlertDialogHeader><AlertDialogTitle>{confirmacao?.cancelar ? "Cancelar reserva?" : confirmacao?.reserva.modality === "captacao" ? "Concluir meta de captação?" : "Registrar saída e concluir?"}</AlertDialogTitle><AlertDialogDescription>
        {confirmacao && <>{confirmacao.reserva.itemName} · {formatInventoryQuantity(confirmacao.reserva.quantity, confirmacao.reserva.unit)}. {confirmacao.cancelar ? "A reserva será encerrada sem registrar saída de material." : confirmacao.reserva.modality === "captacao" ? "A meta será encerrada sem descontar o estoque." : `Esta quantidade será descontada do saldo físico. Saldo após a saída: ${formatInventoryQuantity((itens.find(i => i.id === confirmacao.reserva.itemId)?.quantity ?? confirmacao.reserva.currentQuantity) - confirmacao.reserva.quantity, confirmacao.reserva.unit)}. Confirme apenas se o material já foi retirado.`}</>}
      </AlertDialogDescription></AlertDialogHeader>{erroAcao && <p role="alert" className="text-sm text-destructive">{erroAcao}</p>}<AlertDialogFooter><Button variant="outline" disabled={salvando} onClick={() => setConfirmacao(null)}>Voltar</Button><Button disabled={salvando} onClick={() => void confirmar()}>{salvando ? "Salvando…" : "Confirmar"}</Button></AlertDialogFooter></AlertDialogContent>
    </AlertDialog>
  </div>;
}

function EditorReserva({ reserva, itens, materialInicial, fechar, atualizar }: { reserva: Reserva | null; itens: ItemEstoque[]; materialInicial: string; fechar: () => void; atualizar: () => Promise<void> }) {
  const [produto, setProduto] = useState(reserva?.itemId ?? materialInicial);
  const [quantidade, setQuantidade] = useState(String(reserva?.quantity ?? ""));
  const [prazo, setPrazo] = useState(reserva?.deadline ?? "");
  const [comprador, setComprador] = useState("");
  const [telefone, setTelefone] = useState("");
  const [erro, setErro] = useState("");
  const [salvando, setSalvando] = useState(false);
  const lock = useRef(false);
  const montado = useRef(true);
  useEffect(() => { montado.current = true; return () => { montado.current = false; }; }, []);
  async function salvar(e: FormEvent) {
    e.preventDefault();
    if (lock.current) return;
    lock.current = true; setSalvando(true); setErro("");
    try {
      if (reserva) await servicoReservas.atualizarReserva(reserva.id, { quantity: Number(quantidade), deadline: prazo });
      else await servicoReservas.cadastrarReserva(produto, { quantity: Number(quantidade), unitPrice: 0, buyerName: comprador.trim(), buyerPhone: telefone.trim(), deadline: prazo || null });
      if (!montado.current) return;
      toast.success(reserva ? "Reserva atualizada" : "Meta de captação criada");
      await atualizar();
      if (montado.current) fechar();
    } catch (e) { if (montado.current) setErro(e instanceof Error ? e.message : "Não foi possível salvar a reserva."); }
    finally { lock.current = false; if (montado.current) setSalvando(false); }
  }
  return <Dialog open onOpenChange={open => { if (!open && !lock.current) fechar(); }}><DialogContent className="max-h-[90dvh] overflow-y-auto rounded-[28px] sm:max-w-lg" onEscapeKeyDown={e => { if (lock.current) e.preventDefault(); }} onPointerDownOutside={e => { if (lock.current) e.preventDefault(); }}><DialogHeader><DialogTitle>{reserva ? "Editar meta de captação" : "Nova reserva"}</DialogTitle><DialogDescription>Defina uma meta de captação. Ela não compromete o estoque. Compromissos vinculados a pedidos aparecem automaticamente nesta lista.</DialogDescription></DialogHeader>
    <form className="space-y-4" onSubmit={e => void salvar(e)}>
      <label className="block space-y-1 text-sm">Material<select aria-label="Material" required disabled={Boolean(reserva) || salvando} className={`${campo} w-full`} value={produto} onChange={e => setProduto(e.target.value)}><option value="">Selecione o material</option>{itens.map(i => <option key={i.id} value={i.id}>{i.name} · {i.unit}</option>)}</select></label>
      <div className="grid gap-3 sm:grid-cols-2"><label className="block space-y-1 text-sm">Quantidade ({itens.find(i => i.id === produto)?.unit ?? "unidade do material"})<Input required type="number" min="0.001" max="999999999.999" step="0.001" value={quantidade} onChange={e => setQuantidade(e.target.value)} disabled={salvando} /></label><label className="block space-y-1 text-sm">Prazo<Input required type="date" value={prazo} onChange={e => setPrazo(e.target.value)} disabled={salvando} /></label></div>
      {!reserva && <><label className="block space-y-1 text-sm">Nome do contato<Input required maxLength={120} value={comprador} onChange={e => setComprador(e.target.value)} disabled={salvando} /></label><label className="block space-y-1 text-sm">Telefone do contato<Input required type="tel" maxLength={20} value={telefone} onChange={e => setTelefone(e.target.value)} disabled={salvando} /></label></>}
      {erro && <p role="alert" className="text-sm text-destructive">{erro}</p>}
      <DialogFooter><Button type="button" variant="outline" disabled={salvando} onClick={fechar}>Cancelar</Button><Button type="submit" disabled={salvando || !produto}>{salvando ? "Salvando…" : "Salvar reserva"}</Button></DialogFooter>
    </form>
  </DialogContent></Dialog>;
}
