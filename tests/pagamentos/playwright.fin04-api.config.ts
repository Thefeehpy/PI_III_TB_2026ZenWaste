import { defineConfig } from "@playwright/test";
import { diretorioResultados } from "../suporte/evidencias";

export default defineConfig({
  testDir: ".",
  testMatch: "fin04-api.spec.ts",
  outputDir: diretorioResultados(),
  workers: 1,
  timeout: 90000,
  expect: { timeout: 15000 },
  use: {
    baseURL: "http://localhost:8083",
    channel: "chrome",
    viewport: { width: 1440, height: 1000 },
    screenshot: "only-on-failure",
  },
});
