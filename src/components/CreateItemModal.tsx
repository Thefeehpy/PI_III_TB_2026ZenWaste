import { useRef, useState } from "react";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useToast } from "@/hooks/use-toast";
import { useEstoque } from "@/contexts/InventoryContext";
import { tiposResiduos } from "@/constants/catalogos";

interface CreateItemModalProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

const classeSeletor = "h-10 w-full rounded-md border border-input bg-background px-3 text-sm ring-offset-background focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 disabled:opacity-50";

const initialForm = {
  name: "",
  type: "",
  quantity: "",
  unit: "kg",
};

export function CreateItemModal({ open, onOpenChange }: CreateItemModalProps) {
  const [form, setForm] = useState(initialForm);
  const [salvando, definirSalvando] = useState(false);
  const [erroCadastro, definirErroCadastro] = useState<string | null>(null);
  const cadastroEmAndamento = useRef(false);
  const seletorTipo = useRef<HTMLSelectElement>(null);
  const { cadastrarItem } = useEstoque();
  const { toast } = useToast();

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (cadastroEmAndamento.current) return;
    if (!form.type) {
      definirErroCadastro("Selecione o tipo de material antes de cadastrar o estoque.");
      seletorTipo.current?.focus();
      return;
    }

    definirErroCadastro(null);
    cadastroEmAndamento.current = true;
    definirSalvando(true);
    try {
      const resultado = await cadastrarItem({
        name: form.name,
        type: form.type,
        quantity: Number(form.quantity),
        unit: form.unit,
      });

      if (!resultado.sucesso) {
        definirErroCadastro(resultado.mensagem);
        return;
      }

      toast({ title: "Item cadastrado", description: resultado.mensagem });
      setForm(initialForm);
      onOpenChange(false);
    } catch {
      definirErroCadastro("Não foi possível cadastrar o item. Tente novamente.");
    } finally {
      cadastroEmAndamento.current = false;
      definirSalvando(false);
    }
  };

  return (
    <Dialog open={open} onOpenChange={(aberto) => { if (!salvando) onOpenChange(aberto); }}>
      <DialogContent
        translate="no"
        className="max-h-[calc(100dvh_-_2rem)] w-[calc(100%_-_2rem)] gap-0 overflow-y-auto overscroll-contain rounded-lg p-0 sm:max-w-2xl"
        overlayClassName="bg-black/40"
        closeLabel="Fechar cadastro"
      >
        <div className="border-b border-border bg-muted/40 px-6 py-6">
          <DialogHeader className="text-left">
            <DialogTitle className="text-2xl">Cadastrar estoque</DialogTitle>
            <DialogDescription className="max-w-xl leading-6">
              Crie um novo item para começar a controlar saldo e movimentações operacionais.
            </DialogDescription>
          </DialogHeader>
        </div>

        <form onSubmit={handleSubmit} className="space-y-6 p-6">
          <div className="grid gap-4 md:grid-cols-[1.2fr_0.8fr]">
            <div className="space-y-2">
              <Label htmlFor="name">Nome do material</Label>
              <Input id="name" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} required />
            </div>
            <div className="space-y-2">
              <Label htmlFor="tipo-residuo-cadastro">Tipo de material</Label>
              <select
                id="tipo-residuo-cadastro"
                ref={seletorTipo}
                className={classeSeletor}
                value={form.type}
                aria-required="true"
                disabled={salvando}
                onChange={(event) => {
                  setForm({ ...form, type: event.target.value });
                  definirErroCadastro(null);
                }}
              >
                <option value="" disabled>Selecione o tipo</option>
                {tiposResiduos.map((tipo) => <option key={tipo} value={tipo}>{tipo}</option>)}
              </select>
            </div>
          </div>

          <div className="grid gap-4 md:grid-cols-[1fr_12rem]">
            <div className="space-y-2">
              <Label htmlFor="qty">Saldo inicial</Label>
              <Input
                id="qty"
                type="number"
                min="0"
                step="0.001"
                max="999999999.999"
                value={form.quantity}
                onChange={(e) => setForm({ ...form, quantity: e.target.value })}
                required
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="unidade-item-cadastro">Unidade</Label>
              <select
                id="unidade-item-cadastro"
                className={classeSeletor}
                value={form.unit}
                disabled={salvando}
                onChange={(event) => setForm({ ...form, unit: event.target.value })}
              >
                <option value="kg">kg</option>
                <option value="ton">ton</option>
                <option value="L">Litros</option>
                <option value="un">Unidades</option>
              </select>
            </div>
          </div>

          <div className="rounded-2xl border border-border/70 bg-muted/30 px-4 py-3 text-sm text-muted-foreground">
            O saldo inicial será registrado automaticamente como a primeira entrada do item. Reservas de clientes e seus
            prazos podem ser cadastrados depois, nos detalhes do produto.
          </div>

          {erroCadastro && <p role="alert" className="rounded-md border border-destructive/25 bg-destructive/5 px-3 py-2 text-sm">{erroCadastro}</p>}

          <DialogFooter className="gap-3 border-t border-border pt-5 sm:justify-between sm:space-x-0">
            <Button type="button" variant="outline" disabled={salvando} onClick={() => onOpenChange(false)}>
              Cancelar
            </Button>
            <Button type="submit" disabled={salvando}>
              <span>{salvando ? "Cadastrando..." : "Cadastrar estoque"}</span>
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
