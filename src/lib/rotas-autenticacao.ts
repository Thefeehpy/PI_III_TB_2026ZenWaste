import type { EmpresaAutenticada } from "@/types/empresa";

export function rotaPainelEmpresa(empresa: Pick<EmpresaAutenticada, "roles"> | null): string {
  const papeis = empresa?.roles ?? [];
  return papeis.includes("transportadora") && !papeis.includes("compradora") && !papeis.includes("vendedora")
    ? "/carrier/dashboard"
    : "/dashboard";
}

export function destinoSessao(empresa: Pick<EmpresaAutenticada, "roles"> | null, solicitado: unknown): string {
  if (typeof solicitado === "string" && solicitado.startsWith("/") && !solicitado.startsWith("//") &&
      !["/login", "/register"].includes(solicitado.split(/[?#]/)[0])) return solicitado;
  return rotaPainelEmpresa(empresa);
}
