// Harness exclusivo do teste; não é importado pelo build da aplicação.
import { createRoot } from "react-dom/client";
import { AreaAmbientalMTR } from "../../src/features/mtr/AreaAmbientalMTR";
import "../../src/index.css";

document.documentElement.classList.add("dark");
createRoot(document.getElementById("root")!).render(<main className="mx-auto max-w-7xl p-4"><AreaAmbientalMTR empresaId="1" empresaNome="Empresa fictícia"><p>Geradora preservada</p></AreaAmbientalMTR></main>);
