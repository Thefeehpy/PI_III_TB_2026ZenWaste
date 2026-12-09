import type { EmpresaAutenticada } from "@/types/empresa";

export function rotaPainelEmpresa(empresa: Pick<EmpresaAutenticada, "roles"> | null): string {
  const papeis = empresa?.roles ?? [];
  return papeis.includes("transportadora") && !papeis.includes("compradora") && !papeis.includes("vendedora")
    ? "/carrier/dashboard"
    : "/dashboard";
}

export function destinoSessao(empresa: Pick<EmpresaAutenticada, "roles"> | null, solicitado: unknown): string {
  if (typeof solicitado === "string" && solicitado.startsWith("/") && !solicitado.startsWith("//") &&
      !["/login", "/register"].includes(solicitado.split(/[?#]/)[0]) && rotaPermitida(empresa, solicitado)) return solicitado;
  return rotaPainelEmpresa(empresa);
}

export function rotaPermitida(empresa: Pick<EmpresaAutenticada, "roles"> | null, rota: string): boolean {
  const caminho = rota.split(/[?#]/)[0].replace(/\/$/, "");
  if (caminho.startsWith("/carrier/")) return Boolean(empresa?.roles.includes("transportadora"));
  // Rotas comerciais legadas permanecem disponíveis para contas legadas.
  if (rotaPainelEmpresa(empresa) !== "/carrier/dashboard") return true;
  return !["/dashboard", "/dashboard/inventory", "/dashboard/reservations", "/dashboard/ads",
    "/dashboard/create-ad", "/dashboard/esg"].includes(caminho);
}
