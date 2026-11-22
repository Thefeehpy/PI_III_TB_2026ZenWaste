import { useEffect, useRef, useState, type FormEvent } from "react";
import { CalendarClock, Loader2, Target } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useEstoque } from "@/contexts/InventoryContext";
import type { ItemEstoque } from "@/types/estoque";
import { toast } from "sonner";
import { formatInventoryQuantity } from "@/lib/inventory";
import { servicoReservas } from "@/services/servico-reservas";
import type { Reserva } from "@/types/reserva";

interface InventoryReservationModalProps {
  item: ItemEstoque;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onCloseAutoFocus?: (event: Event) => void;
  initialDelete?: boolean;
}

export function InventoryReservationModal({
  item,
  open,
  onOpenChange,
  onCloseAutoFocus,
  initialDelete = false,
}: InventoryReservationModalProps) {
  const [quantity, setQuantity] = useState("");
  const [deadline, setDeadline] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [reservas, setReservas] = useState<Reserva[]>([]);
  const [selecionada, setSelecionada] = useState("");
  const [carregando, setCarregando] = useState(false);
  const [confirmarExclusao, setConfirmarExclusao] = useState(false);
  const lock = useRef(false);
  const latestItem = useRef(item);
  latestItem.current = item;
  const { atualizarItem, atualizarEstoque } = useEstoque();
  const hasReservation = item.targetQuantity > 0;
  // Atualiza o rascunho ao abrir, preservando a edição durante consultas ao estoque.
  useEffect(() => {
    const current = latestItem.current;
    if (open) {
      setQuantity(
        current.targetQuantity > 0 ? String(current.targetQuantity) : "",
      );
      setDeadline(current.targetQuantity > 0 ? current.deadline : "");
      setError("");
      setReservas([]);
      setSelecionada("");
      setConfirmarExclusao(initialDelete);
    }
  }, [open, item.id, initialDelete]);
  useEffect(() => {
    if (!open || !hasReservation) return;
    let ativo = true;
    setCarregando(true);
    servicoReservas.listarReservas().then(({ items }) => {
      if (!ativo) return;
      const opcoes = items.filter((reserva) => reserva.itemId === item.id && reserva.modality === "captacao" && !reserva.orderId && (reserva.status === "em_captacao" || reserva.status === "pronta"));
      setReservas(opcoes);
      if (opcoes.length === 1) {
        setSelecionada(opcoes[0].id);
        setQuantity(String(opcoes[0].quantity));
        setDeadline(opcoes[0].deadline);
      } else {
        setQuantity("");
        setDeadline("");
      }
      if (!opcoes.length) setError("Nenhuma reserva de captação ativa foi encontrada. Atualize o estoque e tente novamente.");
    }).catch(() => {
      if (ativo) setError("Não foi possível carregar as reservas. Feche e tente novamente.");
    }).finally(() => { if (ativo) setCarregando(false); });
    return () => { ativo = false; };
  }, [open, item.id, hasReservation]);
  const numeric = Number(quantity);
  const valid =
    Number.isFinite(numeric) &&
    numeric >= 0.001 &&
    numeric <= 999999999.999 &&
    Number(numeric.toFixed(3)) === numeric;
  const changeOpen = (next: boolean) => {
    if (!lock.current) onOpenChange(next);
  };

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (lock.current || !valid || !deadline || carregando || (item.targetQuantity > 0 && !selecionada)) return;
    lock.current = true;
    setSaving(true);
    setError("");
    try {
      if (selecionada) {
        await servicoReservas.atualizarReserva(selecionada, { quantity: numeric, deadline });
        await atualizarEstoque();
      } else {
        const result = await atualizarItem({ itemId: item.id, targetQuantity: numeric, deadline });
        if (!result.sucesso) {
          setError(result.mensagem);
          return;
        }
      }
      toast.success(selecionada ? "Reserva atualizada" : "Reserva criada");
      onOpenChange(false);
    } catch (erro) {
      setError(erro instanceof Error ? erro.message : "Não foi possível salvar a reserva. Tente novamente.");
    } finally {
      lock.current = false;
      setSaving(false);
    }
  };

  const excluirReserva = async () => {
    if (lock.current || !selecionada) return;
    lock.current = true;
    setSaving(true);
    setError("");
    try {
      await servicoReservas.atualizarSituacao(selecionada, "cancelada");
      await atualizarEstoque();
      toast.success("Reserva cancelada");
      onOpenChange(false);
    } catch (erro) {
      setError(erro instanceof Error ? erro.message : "Não foi possível cancelar a reserva.");
    } finally {
      lock.current = false;
      setSaving(false);
    }
  };

  return (
    <Dialog open={open} onOpenChange={changeOpen}>
      <DialogContent
        onCloseAutoFocus={onCloseAutoFocus}
        closeLabel="Fechar reserva"
        overlayClassName="z-[60] bg-black/40 backdrop-blur-[2px]"
        className="z-[70] flex max-h-[calc(100dvh-2rem)] w-[calc(100%-2rem)] max-w-md flex-col gap-0 overflow-hidden rounded-[28px] p-0 sm:rounded-[28px]"
        onEscapeKeyDown={(event) => {
          if (saving) event.preventDefault();
        }}
      >
        <DialogHeader className="shrink-0 p-6 pb-5 text-left">
          <span className="mb-2 flex h-11 w-11 items-center justify-center rounded-2xl bg-primary/10 text-primary">
            <Target className="h-5 w-5" />
          </span>
          <DialogTitle className="text-xl">
            {item.targetQuantity > 0 ? "Editar reserva" : "Criar reserva"}
          </DialogTitle>
          <DialogDescription className="break-words">
            Defina a meta de captação e o prazo para {item.name}. Esta meta não compromete o saldo.
          </DialogDescription>
        </DialogHeader>
        <form onSubmit={submit} className="flex min-h-0 flex-1 flex-col">
          <div className="min-h-0 flex-1 overflow-y-auto px-6 pb-6">
          <fieldset disabled={saving || carregando} className="space-y-5">
            {carregando && <p role="status" className="text-sm">Carregando reservas…</p>}
            {reservas.length > 1 && (
              <div className="space-y-2">
                <Label htmlFor="reservation-choice">Selecione a reserva</Label>
                <select id="reservation-choice" value={selecionada} className="h-12 w-full rounded-xl border bg-background px-3 text-sm" onChange={(event) => {
                  const reserva = reservas.find((opcao) => opcao.id === event.target.value);
                  setSelecionada(reserva?.id ?? "");
                  setQuantity(reserva ? String(reserva.quantity) : "");
                  setDeadline(reserva?.deadline ?? "");
                  setConfirmarExclusao(initialDelete);
                }}>
                  <option value="">Selecione uma reserva</option>
                  {reservas.map((reserva) => <option key={reserva.id} value={reserva.id}>#{reserva.id} — {formatInventoryQuantity(reserva.quantity, item.unit)} — {reserva.deadline || "sem prazo"}</option>)}
                </select>
              </div>
            )}
            <p className="flex items-center justify-between gap-3 rounded-xl bg-muted/40 px-4 py-3 text-xs">
              <span className="text-muted-foreground">Saldo físico</span>
              <strong className="font-semibold">
                {formatInventoryQuantity(item.quantity, item.unit)}
              </strong>
            </p>
            <div className="space-y-2">
              <Label htmlFor="reservation-quantity">
                Quantidade reservada ({item.unit})
              </Label>
              <Input
                id="reservation-quantity"
                type="number"
                inputMode="decimal"
                min="0.001"
                max="999999999.999"
                step="0.001"
                value={quantity}
                onChange={(e) => {
                  setQuantity(e.target.value);
                  setError("");
                }}
                className="h-12 rounded-xl"
                placeholder="0,000"
                required
                aria-invalid={quantity !== "" && !valid}
                aria-describedby="reservation-quantity-help"
              />
              <p
                id="reservation-quantity-help"
                className="text-xs leading-relaxed text-muted-foreground"
              >
                {quantity !== "" && !valid
                  ? "Informe uma quantidade válida, com até três casas decimais."
                  : valid && numeric > item.quantity
                    ? "O volume que falta ficará indicado como reserva pendente."
                    : "Meta de captação; compromissos de venda são contabilizados separadamente."}
              </p>
            </div>
            <div className="space-y-2">
              <Label
                htmlFor="reservation-deadline"
                className="flex items-center gap-2"
              >
                <CalendarClock className="h-3.5 w-3.5 text-muted-foreground" />
                Prazo da reserva
              </Label>
              <Input
                id="reservation-deadline"
                type="date"
                value={deadline}
                onChange={(e) => {
                  setDeadline(e.target.value);
                  setError("");
                }}
                className="h-12 rounded-xl"
                required
              />
            </div>
            {error ? (
              <p
                role="alert"
                className="rounded-xl bg-destructive/10 p-3 text-sm text-destructive"
              >
                {error}
              </p>
            ) : null}
            {selecionada && (confirmarExclusao ? (
              <div className="space-y-3 rounded-xl border border-destructive/30 p-4" role="group" aria-label="Confirmar exclusão da reserva">
                <p className="text-sm">Cancelar esta reserva? O histórico será preservado e o saldo físico não será alterado.</p>
                <div className="flex flex-wrap gap-2">
                  <Button type="button" variant="outline" onClick={() => setConfirmarExclusao(false)}>Manter reserva</Button>
                  <Button type="button" variant="destructive" onClick={() => void excluirReserva()}>Confirmar exclusão</Button>
                </div>
              </div>
            ) : <Button type="button" variant="outline" className="w-full text-destructive" onClick={() => setConfirmarExclusao(true)}>Excluir reserva</Button>)}
          </fieldset>
          </div>
          <DialogFooter className="shrink-0 flex-row gap-2 border-t border-border/70 bg-muted/20 p-4 sm:space-x-0">
            <Button
              type="button"
              variant="outline"
              disabled={saving}
              className="h-11 flex-1 rounded-xl"
              onClick={() => changeOpen(false)}
            >
              Cancelar
            </Button>
            <Button
              type="submit"
              disabled={saving || carregando || !valid || !deadline || (item.targetQuantity > 0 && !selecionada)}
              className="h-11 flex-1 rounded-xl"
            >
              {saving ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
              {saving ? "Salvando…" : "Salvar reserva"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
