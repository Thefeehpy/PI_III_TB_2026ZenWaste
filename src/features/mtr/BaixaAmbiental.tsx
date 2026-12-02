import { useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ErroApi, requisitar } from "@/services/cliente-http";
import { servicoMTR } from "./servico";
import type { FreteDetalheDTO } from "@/features/auditoria-fretes/tipos-api";

export function BaixaAmbiental({ frete }: { frete: FreteDetalheDTO }) {
  const [usuario, setUsuario] = useState(""); const [senha, setSenha] = useState("");
  const [data, setData] = useState(""); const [motorista, setMotorista] = useState(""); const [placa, setPlaca] = useState("");
  const [quantidade, setQuantidade] = useState(""); const [justificativa, setJustificativa] = useState("");
  const [confirmar, setConfirmar] = useState(false); const [busy, setBusy] = useState(false); const [aviso, setAviso] = useState("");
  const trava = useRef(false); const chave = useRef(crypto.randomUUID());
  const [iniciada, setIniciada] = useState(false);
  const mtr = frete.contratacao_compra?.mtr;
  if (!frete.entrega || !mtr?.number) return null;
  const encerrado = mtr.receiptStatus && mtr.receiptStatus !== "pendente";
  return <details className="rounded-xl border p-4"><summary className="cursor-pointer font-medium">Recebimento ambiental do MTR</summary>
    <p className="my-3 text-sm">Ação da destinadora habilitada. Confira os dados e informe o responsável pelo recebimento. Quantidade emitida: {mtr.quantity || "consulte o documento"} {mtr.unit || ""}.</p>
    {encerrado ? <p role="status">{mtr.receiptStatus === "recebido" ? "Recebimento ambiental confirmado em homologação." : "Recebimento ambiental inconclusivo. Consulte a situação oficial com a destinadora."}</p> : !frete.recebimento_confirmado ? <p role="status">Aguardando a confirmação comercial da entrega.</p> : iniciada ? <p role="status">Atualize o acompanhamento para conferir o resultado registrado.</p> : <form onSubmit={async e => {
      e.preventDefault(); if (trava.current) return; trava.current = true; setBusy(true); setAviso("");
      try {
        const pessoa = await servicoMTR.sessao(usuario.trim(), senha);
        setSenha("");
        setIniciada(true);
        const r = await requisitar<{ estado: string }>(`/mtr/fretes/${frete.id}/recebimento/`, { method: "POST", headers: { "X-MTR-Actor-Token": pessoa.token, "Idempotency-Key": chave.current }, body: JSON.stringify({ dataRecebimento: new Date(data).toISOString(), nomeMotorista: motorista, placaVeiculo: placa, quantidadeRecebida: quantidade, justificativa, confirmar }) });
        setAviso(r.estado === "recebido" ? "Recebimento ambiental confirmado em homologação." : "Recebimento ambiental inconclusivo. Consulte a situação oficial com a destinadora.");
      } catch(e) {
        if (e instanceof ErroApi && e.status >= 400 && e.status < 500 && e.status !== 409) { setIniciada(false); chave.current = crypto.randomUUID(); }
        setAviso(e instanceof Error ? e.message : "Não foi possível confirmar a baixa. Atualize o acompanhamento antes de tentar novamente.");
      }
      finally { setSenha(""); setBusy(false); trava.current = false; }
    }} className="space-y-4">
      <fieldset disabled={busy || iniciada} className="grid gap-3 sm:grid-cols-2">
        {([["data", "Data e hora do recebimento", "datetime-local", data, setData], ["motorista", "Nome do motorista", "text", motorista, setMotorista], ["placa", "Placa do veículo", "text", placa, setPlaca], ["quantidade", "Quantidade recebida na unidade do MTR", "number", quantidade, setQuantidade]] as const).map(([id, rotulo, tipo, valor, alterar]) => <div key={id}><Label htmlFor={`baixa-${id}`}>{rotulo}</Label><Input id={`baixa-${id}`} type={tipo} step={tipo === "number" ? "0.001" : undefined} min={tipo === "number" ? "0.001" : undefined} required maxLength={120} value={valor} onChange={e => alterar(id === "placa" ? e.target.value.toUpperCase() : e.target.value)} /></div>)}
        <div className="sm:col-span-2"><Label htmlFor="baixa-justificativa">Observações e justificativa de diferença</Label><Input id="baixa-justificativa" maxLength={1000} value={justificativa} onChange={e => setJustificativa(e.target.value)} /></div>
        <label className="flex items-start gap-2 text-sm sm:col-span-2"><input type="checkbox" required checked={confirmar} onChange={e => setConfirmar(e.target.checked)} />Revisei os dados e autorizo o recebimento ambiental em homologação pela destinadora.</label>
      </fieldset>
      <div><Label htmlFor="baixa-usuario">Usuário pessoal da destinadora</Label><Input id="baixa-usuario" autoComplete="username" required maxLength={150} value={usuario} onChange={e => setUsuario(e.target.value)} disabled={busy} /></div>
      <div><Label htmlFor="baixa-senha">Senha pessoal</Label><Input id="baixa-senha" type="password" autoComplete="current-password" required maxLength={1024} value={senha} onChange={e => setSenha(e.target.value)} disabled={busy} /></div>
      <p className="text-xs text-muted-foreground">As credenciais SIGOR são configuradas separadamente no servidor.</p>
      <Button type="submit" disabled={busy || !confirmar}>{busy ? "Registrando recebimento…" : "Confirmar recebimento ambiental"}</Button>
    </form>}
    {aviso && <p role="status" className="mt-3 text-sm">{aviso}</p>}
  </details>;
}
