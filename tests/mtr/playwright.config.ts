import { defineConfig } from "@playwright/test";
import { fileURLToPath } from "node:url";
import { diretorioResultados } from "../suporte/evidencias";

export default defineConfig({
  testDir: ".", testMatch: "destinadora.spec.ts", workers: 1,
  timeout: 120000,
  expect: { timeout: 15000 },
  outputDir: diretorioResultados(),
  use: { baseURL: "http://127.0.0.1:5175", channel: "chrome", trace: "off" },
  webServer: { command: "npm run dev -- --host 127.0.0.1 --port 5175 --strictPort",
    cwd: fileURLToPath(new URL("../../", import.meta.url)), url: "http://127.0.0.1:5175", reuseExistingServer: false },
});
