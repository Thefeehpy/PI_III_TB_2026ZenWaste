import { describe, expect, it } from "vitest";
import { destinoSessao, rotaPermitida } from "./rotas-autenticacao";

describe("capacidades persistidas determinam destino e navegação", () => {
  it("transportadora não retoma uma rota de estoque nem redirecionamento externo", () => {
    const empresa = { roles: ["transportadora"] as const };
    const roles = { roles: [...empresa.roles] };
    expect(destinoSessao(roles, "/dashboard/inventory")).toBe("/carrier/dashboard");
    expect(destinoSessao(roles, "//outro.example")).toBe("/carrier/dashboard");
    expect(rotaPermitida(roles, "/dashboard/mtr")).toBe(true);
  });
  it("empresa com capacidades múltiplas mantém painel comercial e portal", () => {
    const empresa = { roles: ["vendedora", "transportadora"] as ("vendedora" | "transportadora")[] };
    expect(destinoSessao(empresa, undefined)).toBe("/dashboard");
    expect(rotaPermitida(empresa, "/carrier/dashboard")).toBe(true);
    expect(rotaPermitida({ roles: ["compradora"] }, "/carrier/dashboard")).toBe(false);
  });
});
