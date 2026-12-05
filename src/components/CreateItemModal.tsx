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
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { useToast } from "@/hooks/use-toast";
import { useEstoque } from "@/contexts/InventoryContext";
import { tiposResiduos } from "@/constants/catalogos";

interface CreateItemModalProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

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
  const seletorTipo = useRef<HTMLButtonElement>(null);
  const { cadastrarItem } = useEstoque();
  const { toast } = useToast();

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (cadastroEmAndamento.current) return;
    if (!form.type) {
      definirErroCadastro("Selecione o tipo de resíduo antes de cadastrar o item.");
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
      <DialogContent className="max-h-[calc(100dvh_-_2rem)] w-[calc(100%_-_2rem)] gap-0 overflow-y-auto overscroll-contain rounded-lg p-0 sm:max-w-2xl" closeLabel="Fechar cadastro">
        <div className="border-b border-border bg-muted/40 px-6 py-6">
          <DialogHeader className="text-left">
            <DialogTitle className="text-2xl">Cadastrar item de estoque</DialogTitle>
            <DialogDescription className="max-w-xl leading-6">
              Crie um novo item para começar a controlar saldo e movimentações operacionais.
            </DialogDescription>
          </DialogHeader>
        </div>

        <form onSubmit={handleSubmit} className="space-y-6 p-6">
          <div className="grid gap-4 md:grid-cols-[1.2fr_0.8fr]">
            <div className="space-y-2">
              <Label htmlFor="name">Nome do resíduo</Label>
              <Input id="name" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} required />
            </div>
            <div className="space-y-2">
              <Label htmlFor="tipo-residuo-cadastro">Tipo de resíduo</Label>
              <Select value={form.type} onValueChange={(value) => { setForm({ ...form, type: value }); definirErroCadastro(null); }}>
                <SelectTrigger id="tipo-residuo-cadastro" ref={seletorTipo} aria-required="true">
                  <SelectValue placeholder="Selecione o tipo" />
                </SelectTrigger>
                <SelectContent>
                  {tiposResiduos.map((type) => (
                    <SelectItem key={type} value={type}>
                      {type}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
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
              <Select value={form.unit} onValueChange={(value) => setForm({ ...form, unit: value })}>
                <SelectTrigger id="unidade-item-cadastro">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="kg">kg</SelectItem>
                  <SelectItem value="ton">ton</SelectItem>
                  <SelectItem value="L">Litros</SelectItem>
                  <SelectItem value="un">Unidades</SelectItem>
                </SelectContent>
              </Select>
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
              {salvando ? "Cadastrando..." : "Cadastrar item"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
