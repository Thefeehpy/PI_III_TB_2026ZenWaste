import { useMemo, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { InventoryReservations } from "@/components/InventoryReservations";
import {
  AlertTriangle,
  ArrowRight,
  ArrowUpDown,
  Boxes,
  CheckCircle2,
  Plus,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { CreateItemModal } from "@/components/CreateItemModal";
import { InventoryItemDetailsModal } from "@/components/InventoryItemDetailsModal";
import { InventoryMovementsModal } from "@/components/InventoryMovementsModal";
import { StockTable } from "@/components/StockTable";
import { useEstoque } from "@/contexts/InventoryContext";
import type { ItemEstoque } from "@/types/estoque";

export default function Inventory() {
  const [params, setParams] = useSearchParams();
  const abaReservas = params.get("aba") === "reservas";
  const trocarAba = (reservas: boolean) => setParams(p => { if (reservas) p.set("aba", "reservas"); else { p.delete("aba"); p.delete("material"); } return p; });
  const [modalOpen, setModalOpen] = useState(false);
  const [detailsModalOpen, setDetailsModalOpen] = useState(false);
  const [movementsModalOpen, setMovementsModalOpen] = useState(false);
  const [selectedItemId, setSelectedItemId] = useState<string | null>(null);
  const movementsButton = useRef<HTMLButtonElement>(null);
  const { itens: items, movimentacoes: movements, carregando, erro, erroMovimentacoes, atualizarEstoque } = useEstoque();
  const selectedItem = useMemo(
    () => items.find((item) => item.id === selectedItemId) ?? null,
    [items, selectedItemId],
  );
  const itemsWithBalance = items.filter((item) => item.availableQuantity > 0).length;
  const pendingReservations = items.filter(
    (item) => item.quantity < item.targetQuantity,
  ).length;
  const handleViewItem = (item: ItemEstoque) => {
    setSelectedItemId(item.id);
    setDetailsModalOpen(true);
  };

  return (
    <div className="space-y-8">
      <header className="flex flex-wrap items-center justify-between gap-4 rounded-[28px] border bg-card p-6 shadow-sm">
        <div><h1 className="font-display text-2xl font-semibold tracking-tight">Controle de Estoque</h1><p className="mt-2 text-sm text-muted-foreground">Materiais, reservas e movimentações em um só lugar.</p></div>
        {!abaReservas && <Button translate="no" onClick={() => setModalOpen(true)} className="rounded-xl"><Plus className="h-4 w-4" />Cadastrar estoque</Button>}
      </header>

      <div role="tablist" aria-label="Áreas do estoque" className="flex gap-2 border-b pb-2">
        <Button id="aba-materiais" role="tab" tabIndex={abaReservas ? -1 : 0} aria-selected={!abaReservas} aria-controls="painel-estoque" variant="ghost" className={!abaReservas ? "bg-primary/10 text-primary hover:bg-primary/15" : "text-muted-foreground"} onClick={() => trocarAba(false)} onKeyDown={e => { if (e.key === "ArrowRight" || e.key === "ArrowLeft") { e.preventDefault(); trocarAba(true); document.getElementById("aba-reservas")?.focus(); } }}>Materiais</Button>
        <Button id="aba-reservas" role="tab" tabIndex={abaReservas ? 0 : -1} aria-selected={abaReservas} aria-controls="painel-estoque" variant="ghost" className={abaReservas ? "bg-primary/10 text-primary hover:bg-primary/15" : "text-muted-foreground"} onClick={() => trocarAba(true)} onKeyDown={e => { if (e.key === "ArrowRight" || e.key === "ArrowLeft") { e.preventDefault(); trocarAba(false); document.getElementById("aba-materiais")?.focus(); } }}>Reservas</Button>
      </div>
      <div id="painel-estoque" role="tabpanel" aria-labelledby={abaReservas ? "aba-reservas" : "aba-materiais"} className="space-y-6">
      {abaReservas ? <InventoryReservations /> : <>
      <div
        data-testid="inventory-summary-cards"
        className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-4"
      >
        <Card className="rounded-[28px] border-border/70 bg-card/95 shadow-sm">
          <CardContent className="p-6">
            <div className="flex items-start justify-between gap-3">
              <div>
                <p className="text-sm text-muted-foreground">
                  Itens cadastrados
                </p>
                <p className="mt-2 text-3xl font-semibold text-foreground">
                  {items.length}
                </p>
                <p className="mt-2 text-xs text-muted-foreground">
                  cadastros ativos com leitura individual
                </p>
              </div>
              <div className="rounded-2xl bg-accent p-3">
                <Boxes className="h-5 w-5 text-accent-foreground" />
              </div>
            </div>
          </CardContent>
        </Card>
        <Card className="rounded-[28px] border-border/70 bg-card/95 shadow-sm">
          <CardContent className="p-6">
            <div className="flex items-start justify-between gap-3">
              <div>
                <p className="text-sm text-muted-foreground">
                  Com saldo disponível
                </p>
                <p className="mt-2 text-3xl font-semibold text-foreground">
                  {itemsWithBalance}
                </p>
                <p className="mt-2 text-xs text-muted-foreground">
                  prontos para operação interna
                </p>
              </div>
              <div className="rounded-2xl bg-primary/10 p-3">
                <CheckCircle2 className="h-5 w-5 text-primary" />
              </div>
            </div>
          </CardContent>
        </Card>
        <Card className="rounded-[28px] border-border/70 bg-card/95 shadow-sm">
          <CardContent className="p-6">
            <div className="flex items-start justify-between gap-3">
              <div>
                <p className="text-sm text-muted-foreground">
                  Reservas pendentes
                </p>
                <p className="mt-2 text-3xl font-semibold text-foreground">
                  {pendingReservations}
                </p>
                <p className="mt-2 text-xs text-muted-foreground">
                  itens que ainda não cobrem a reserva
                </p>
              </div>
              <div className="rounded-2xl bg-warning/10 p-3">
                <AlertTriangle className="h-5 w-5 text-warning" />
              </div>
            </div>
          </CardContent>
        </Card>
        <button
          ref={movementsButton}
          type="button"
          aria-haspopup="dialog"
          aria-expanded={movementsModalOpen}
          aria-controls="inventory-movements-dialog"
          aria-label="Ver movimentações do estoque"
          onClick={() => setMovementsModalOpen(true)}
          className="group relative isolate overflow-hidden rounded-[28px] border border-emerald-300/20 bg-[linear-gradient(125deg,#0c3d30_0%,#167653_60%,#2b8a60_100%)] p-6 text-left text-white shadow-[0_12px_32px_rgba(16,120,80,0.16)] transition-transform hover:-translate-y-0.5 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-background motion-reduce:transform-none"
        >
          <span
            aria-hidden="true"
            className="pointer-events-none absolute -right-8 -top-8 -z-10 h-36 w-36 rounded-full bg-emerald-200/20 blur-2xl"
          />
          <span className="flex items-start justify-between gap-3">
            <span>
              <span className="block text-sm text-white/80">Movimentações</span>
              <span className="mt-2 block text-3xl font-semibold">
                {movements.length.toLocaleString("pt-BR")}
              </span>
            </span>
            <span className="rounded-2xl border border-white/15 bg-white/10 p-3">
              <ArrowUpDown className="h-5 w-5" />
            </span>
          </span>
          <span className="mt-3 flex items-center justify-between gap-2 text-xs font-semibold">
            Ver movimentações
            <ArrowRight className="h-4 w-4 transition-transform group-hover:translate-x-1 motion-reduce:transform-none" />
          </span>
        </button>
      </div>

      {erro || erroMovimentacoes ? (
        <div role="alert" className="rounded-2xl border border-destructive/25 bg-destructive/5 p-4 text-sm">
          {erro ? <p>{erro}</p> : null}
          {erroMovimentacoes ? <p>{erroMovimentacoes}</p> : null}
          {items.length > 0 ? <p className="mt-1 text-muted-foreground">Os dados exibidos podem estar desatualizados.</p> : null}
          <Button variant="outline" className="mt-3" disabled={carregando} onClick={() => void atualizarEstoque()}>
            Tentar novamente
          </Button>
        </div>
      ) : null}

      <Card className="rounded-[32px] border-border/70 shadow-sm" aria-busy={carregando}>
        <CardHeader className="pb-3">
          <CardTitle className="text-xl">Itens em destaque</CardTitle>
          <CardDescription>
            Consulte o saldo de cada material e abra os detalhes para gerenciar
            suas reservas.
          </CardDescription>
        </CardHeader>
        <CardContent className="p-5 pt-0">
          {carregando && items.length === 0 ? (
            <p role="status" className="py-10 text-center text-sm text-muted-foreground">Carregando estoque…</p>
          ) : erro && items.length === 0 ? (
            <p className="py-10 text-center text-sm text-muted-foreground">O estoque não pôde ser consultado. Tente novamente.</p>
          ) : <StockTable items={items} onViewItem={handleViewItem} />}
        </CardContent>
      </Card>

      </>}
      </div>
      <CreateItemModal open={modalOpen} onOpenChange={setModalOpen} />
      <InventoryItemDetailsModal
        item={selectedItem}
        open={detailsModalOpen}
        onOpenChange={setDetailsModalOpen}
        onItemDeleted={() => setSelectedItemId(null)}
      />
      <InventoryMovementsModal
        open={movementsModalOpen}
        onOpenChange={setMovementsModalOpen}
        onCloseAutoFocus={(event) => {
          event.preventDefault();
          movementsButton.current?.focus();
        }}
      />
    </div>
  );
}
