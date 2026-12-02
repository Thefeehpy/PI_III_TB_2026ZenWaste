import { obterTokenAutenticacao, URL_API } from "@/services/cliente-http";

async function baixarPdfPrivado(rota: string, nome: string, operador?: string) {
  const token = obterTokenAutenticacao();
  const r = await fetch(`${URL_API}${rota}`, { headers: { Authorization: `Bearer ${token}`, ...(operador ? { "X-MTR-Actor-Token": operador } : {}) }, cache: "no-store" });
  if (!r.ok || !r.headers.get("Content-Type")?.startsWith("application/pdf")) throw new Error("O documento oficial ainda não está disponível.");
  const blob = await r.blob();
  if (obterTokenAutenticacao() !== token) throw new Error("A sessão mudou.");
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a"); a.href = url; a.download = nome; a.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function baixarDocumentoMTR(freteId: string) {
  return baixarPdfPrivado(`/mtr/fretes/${encodeURIComponent(freteId)}/documento/`, `MTR-HOMOLOGACAO-${freteId}.pdf`);
}

export function baixarPdfEnsaio(intencao: string, numero: string, operador: string) {
  return baixarPdfPrivado(`/mtr/sigor/despachos/${encodeURIComponent(intencao)}/pdf-ensaio/`, `MTR-HOMOLOGACAO-ENSAIO-${numero}.pdf`, operador);
}
