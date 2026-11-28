import { obterTokenAutenticacao, URL_API } from "@/services/cliente-http";

export async function baixarDocumentoMTR(freteId: string) {
  const token = obterTokenAutenticacao();
  const r = await fetch(`${URL_API}/mtr/fretes/${encodeURIComponent(freteId)}/documento/`, { headers: { Authorization: `Bearer ${token}` }, cache: "no-store" });
  if (!r.ok || !r.headers.get("Content-Type")?.startsWith("application/pdf")) throw new Error("O documento oficial ainda não está disponível.");
  const blob = await r.blob();
  if (obterTokenAutenticacao() !== token) throw new Error("A sessão mudou.");
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a"); a.href = url; a.download = `MTR-HOMOLOGACAO-${freteId}.pdf`; a.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}
