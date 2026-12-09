import { defineConfig } from "@playwright/test";

if (!process.env.AUTH_E2E_OUTPUT || !process.env.AUTH_E2E_PASSWORD) throw new Error("Use o ambiente AUTH isolado com dados fictícios.");
const baseURL = process.env.AUTH_E2E_BASE_URL;
const apiURL = process.env.AUTH_E2E_API_URL;
if (!baseURL || !apiURL) throw new Error("Informe explicitamente os servidores locais isolados de frontend e API.");
for (const endereco of [baseURL, apiURL]) {
  const url = new URL(endereco);
  if (url.hostname !== "127.0.0.1" || url.protocol !== "http:" || !url.port || url.username || url.password || url.search || url.hash) {
    throw new Error("Os testes AUTH exigem endpoints locais exclusivos, sem credenciais na URL.");
  }
}
export default defineConfig({
  testDir: "./tests/auth", workers: 1, timeout: 360000,
  outputDir: process.env.AUTH_E2E_OUTPUT,
  reporter: [["line"], ["json", { outputFile: `${process.env.AUTH_E2E_OUTPUT}/resultados.json` }]],
  use: { baseURL, channel: "msedge", trace: "off", screenshot: "only-on-failure", actionTimeout: 25000 },
});
