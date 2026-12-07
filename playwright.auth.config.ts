import { defineConfig } from "@playwright/test";

if (!process.env.AUTH_E2E_OUTPUT || !process.env.AUTH_E2E_PASSWORD) throw new Error("Use o ambiente AUTH isolado com dados fictícios.");
export default defineConfig({
  testDir: "./tests/auth", workers: 1, timeout: 360000,
  outputDir: process.env.AUTH_E2E_OUTPUT,
  reporter: [["line"], ["json", { outputFile: `${process.env.AUTH_E2E_OUTPUT}/resultados.json` }]],
  use: { baseURL: "http://127.0.0.1:5201", channel: "msedge", trace: "off", screenshot: "only-on-failure", actionTimeout: 25000 },
});
