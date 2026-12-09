import { defineConfig } from "@playwright/test";
import { diretorioResultados } from "../suporte/evidencias";

export default defineConfig({
  testDir:"..", testMatch:["mercado/int05.spec.ts","frontend/integracoes.spec.ts"],
  outputDir:diretorioResultados(), workers:1, timeout:45000,
  use:{ baseURL:"http://localhost:8080", channel:"chrome", viewport:{width:1440,height:1000}, screenshot:"only-on-failure" },
  webServer:{ command:"npm run dev -- --host localhost --port 8080 --strictPort", url:"http://localhost:8080", reuseExistingServer:true },
});
