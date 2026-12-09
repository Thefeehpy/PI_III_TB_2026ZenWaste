import { useEffect, useId, useState, type Dispatch, type SetStateAction } from "react";
import { conexaoSIGOR } from "./conexao-api";

export type SelecaoUnidadeMTR = { unidade?: number; obrigatoria: boolean };
export function UnidadeNovoMTR({ empresaId, selecao, selecionar }: {
  empresaId: string; selecao: SelecaoUnidadeMTR; selecionar: Dispatch<SetStateAction<SelecaoUnidadeMTR>>;
}) {
  const [unidades, setUnidades] = useState<number[]>([]);
  const id = useId();
  useEffect(() => {
    const c = new AbortController();
    selecionar({ obrigatoria: false });
    void conexaoSIGOR.consultar(c.signal).then(v => {
      if (c.signal.aborted) return;
      const us = [...new Set(v.conexoes.filter(x => x.estado === "VERIFICADA").map(x => x.unidade))].sort((a, b) => a - b);
      setUnidades(us);
      selecionar({ unidade: us.length === 1 ? us[0] : undefined, obrigatoria: us.length > 1 });
    }).catch(() => { if (!c.signal.aborted) { setUnidades([]); selecionar({ obrigatoria: false }); } });
    return () => c.abort();
  }, [empresaId, selecionar]);
  if (!unidades.length) return null;
  return <div className="max-w-md space-y-2 text-sm"><label htmlFor={id}>Unidade geradora do novo MTR</label>
    <select id={id} aria-describedby={`${id}-ajuda`} className="h-11 w-full rounded-lg border bg-background px-3" value={selecao.unidade || ""}
      onChange={e => selecionar({ unidade: e.target.value ? Number(e.target.value) : undefined, obrigatoria: true })}>
      <option value="">Selecione a unidade conectada</option>
      {unidades.map(u => <option key={u} value={u}>Unidade {u}</option>)}
    </select><p id={`${id}-ajuda`} className="text-xs text-muted-foreground">Uma tentativa pendente bloqueia novos envios na mesma unidade. O histórico anterior será preservado.</p>
  </div>;
}
