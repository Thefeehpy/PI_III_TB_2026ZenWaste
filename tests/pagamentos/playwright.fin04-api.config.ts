import { defineConfig } from "@playwright/test";
import { diretorioResultados } from "../suporte/evidencias";

const fin05Offline = process.env.FIN05_OFFLINE === "1";

export default defineConfig({
  testDir: ".",
  testMatch: "fin04-api.spec.ts",
  outputDir: diretorioResultados(),
  workers: 1,
  timeout: 90000,
  expect: { timeout: 15000 },
  use: {
    baseURL: fin05Offline ? "http://localhost:8085" : "http://localhost:8083",
    channel: "chrome",
    serviceWorkers: fin05Offline ? "block" : "allow",
    launchOptions: fin05Offline ? {
      args: ["--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE localhost, EXCLUDE 127.0.0.1"],
    } : undefined,
    viewport: { width: 1440, height: 1000 },
    screenshot: "only-on-failure",
  },
});
