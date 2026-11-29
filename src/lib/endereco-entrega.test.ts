import { afterEach, expect, it, vi } from "vitest";
import { hojeLocal } from "./endereco-entrega";

afterEach(() => { vi.useRealTimers(); });
it("usa o mesmo dia de Brasília do servidor, inclusive depois da meia-noite UTC", () => {
  vi.setSystemTime(new Date("2026-11-29T01:30:00Z"));
  expect(hojeLocal()).toBe("2026-11-28");
});
