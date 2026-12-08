import { afterEach, expect, it, vi } from "vitest";
import { destinadoraAPI } from "./destinadora-api";
import * as http from "@/services/cliente-http";

afterEach(() => vi.restoreAllMocks());
it.each([true, false, undefined])("preparação exige capacidade explícita: %s", async capacidade => {
  vi.spyOn(http, "requisitar").mockResolvedValue({ ambiente: "HOMOLOGACAO", unidades: [], preparacao_geradora_disponivel: capacidade });
  expect(await destinadoraAPI.perfis()).toEqual({ unidades: [], preparacao_geradora_disponivel: capacidade === true });
});
it.each(["true", 1, null])("recusa capacidade de preparação incompatível: %s", async capacidade => {
  vi.spyOn(http, "requisitar").mockResolvedValue({ ambiente: "HOMOLOGACAO", unidades: [], preparacao_geradora_disponivel: capacidade });
  await expect(destinadoraAPI.perfis()).rejects.toThrow("Perfis ambientais indisponíveis");
});
