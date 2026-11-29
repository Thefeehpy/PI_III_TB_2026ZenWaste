import { test, expect, type Page } from "@playwright/test";
import { randomUUID } from "node:crypto";

const api = process.env.ZENWASTE_E2E_API_URL!;
const contas = JSON.parse(process.env.ZENWASTE_E2E_CENARIO || "{}");
const senha = process.env.ZENWASTE_E2E_SENHA!;
if (!api || !senha) throw new Error("Execute no ambiente E2E com PostgreSQL descartável.");
function detalhes(page: Page) { return page.getByRole("dialog").filter({ has: page.getByRole("tab", { name: "Resumo", exact: true }) }); }
async function login(page: Page, papel: string) {
  await page.goto("/login");
  if (papel !== "vendedora") await page.getByRole("button", { name: "Transportadora Cotações e fretes reais" }).click();
  await page.getByLabel("E-mail", { exact: true }).fill(contas[papel].email);
  await page.getByLabel("Senha", { exact: true }).fill(senha);
  await page.getByRole("button", { name: papel === "vendedora" ? "Entrar no painel" : "Entrar como transportadora", exact: true }).click();
  await expect(page).toHaveURL(papel === "vendedora" ? /\/dashboard$/ : /\/carrier\/dashboard$/, { timeout: 30000 });
}

test("convite pela vendedora, cotação pelo portal e aprovação com retorno e isolamento", async ({ browser, request }, info) => {
  test.setTimeout(300000);
  const auth = await request.post(api + "/auth/login/", { data: { email: contas.vendedora.email, password: senha } });
  expect(auth.ok()).toBeTruthy();
  const token = (await auth.json()).token;
  async function comando(path: string, data: unknown, status = 200) {
    const result = await request.post(api + path, { headers: { Authorization: `Bearer ${token}`, "Idempotency-Key": randomUUID() }, data });
    expect(result.status(), await result.text()).toBe(status); return result.json();
  }
  const material = "PEAD - integração entre vendedora e transportadoras";
  const frete = await comando("/fretes/", { empresa_compradora_id: contas.compradora.id, material, unidade: "KG", quantidade: "3400.000", origem: "São Paulo - SP", destino: "Campinas - SP", peso_toneladas: "3.400", cubagem_m3: "12.000", quantidade_volumes: 18, previsao_entrega: "2026-12-02" }, 201);
  await comando(`/fretes/${frete.id}/classificar/`, { modalidade: "cotar" });
  const vendedora = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
  const transportadora = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
  const concorrente = await browser.newContext({ viewport: { width: 390, height: 844 } });
  const seller = await vendedora.newPage(), carrier = await transportadora.newPage(), rival = await concorrente.newPage();
  const erros: string[] = [];
  for (const page of [seller, carrier, rival]) { page.on("pageerror", erro => erros.push(erro.message)); await page.route("https://**/*", route => route.abort()); }
  try {
    await login(carrier, "transportadora");
    await expect(carrier.getByRole("heading", { name: "Nenhuma oportunidade encontrada" })).toBeVisible();
    await login(seller, "vendedora"); await seller.goto("/dashboard/freight-audit");
    await seller.getByRole("tab", { name: "Em acompanhamento", exact: true }).click();
    await seller.locator("article").filter({ hasText: material }).getByRole("button", { name: "Ver detalhes", exact: true }).click();
    await detalhes(seller).getByRole("tab", { name: "Cotações", exact: true }).click();
    const convites = detalhes(seller).getByRole("region", { name: "Convites de cotação" });
    for (const papel of ["transportadora", "concorrente"]) {
      await convites.getByRole("combobox").fill(contas[papel].nome);
      await convites.getByRole("option").filter({ hasText: contas[papel].nome }).click();
    }
    const convitePost = seller.waitForResponse(r => r.url().endsWith("/convidar-transportadoras/") && r.request().method() === "POST");
    await convites.getByRole("button", { name: "Enviar convites", exact: true }).click();
    expect((await convitePost).status()).toBe(200);
    await expect(convites.getByText(/Convites confirmados/)).toBeVisible();
    await seller.screenshot({ path: info.outputPath("vendedora-convites.png"), fullPage: true });
    // A oportunidade deve aparecer sem recarregar a página já aberta.
    await expect(carrier.getByRole("button", { name: `Ver detalhes do frete ${frete.id}`, exact: true })).toBeVisible({ timeout: 25000 });
    await carrier.getByRole("button", { name: `Ver detalhes do frete ${frete.id}`, exact: true }).click();
    await carrier.getByLabel("Valor total do frete").fill("1.250,50");
    await carrier.getByLabel("Prazo de entrega (dias)").fill("2");
    await carrier.getByLabel("Observações (opcional)").fill("Coleta agendada com a empresa vendedora.");
    const posts: unknown[] = [];
    carrier.on("request", req => { if (req.method() === "POST" && req.url().endsWith("/enviar-cotacao/")) posts.push(req.postDataJSON()); });
    await carrier.getByRole("button", { name: "Enviar proposta", exact: true }).dblclick();
    await expect(carrier.getByRole("button", { name: "Proposta enviada", exact: true })).toBeVisible();
    expect(posts).toEqual([{ valor: "1250.50", prazo_dias: 2, observacao: "Coleta agendada com a empresa vendedora." }]);
    await carrier.screenshot({ path: info.outputPath("transportadora-proposta-enviada.png"), fullPage: true });
    const propostas = detalhes(seller).getByRole("region", { name: "Propostas de transporte" });
    const proposta = propostas.locator("article").filter({ hasText: contas.transportadora.nome });
    await expect(proposta).toContainText("1.250,50", { timeout: 25000 });
    await expect(proposta).toContainText("Coleta agendada com a empresa vendedora.");
    await login(rival, "concorrente");
    expect(await rival.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    await rival.getByRole("button", { name: `Ver detalhes do frete ${frete.id}` }).click();
    await rival.getByLabel("Valor total do frete").fill("900,00"); await rival.getByLabel("Prazo de entrega (dias)").fill("3");
    await rival.getByRole("button", { name: "Enviar proposta", exact: true }).click();
    await expect(rival.getByRole("button", { name: "Proposta enviada", exact: true })).toBeVisible();
    await rival.keyboard.press("Escape");
    await detalhes(seller).getByRole("button", { name: "Atualizar cotações e convites" }).click();
    await expect(propostas.locator("article")).toHaveCount(2);
    await proposta.getByRole("button", { name: "Revisar aprovação" }).click();
    const aprovacao = seller.getByRole("dialog", { name: "Aprovar cotação", exact: true });
    await aprovacao.getByRole("button", { name: "Confirmar aprovação", exact: true }).click();
    await expect(aprovacao).not.toBeVisible(); await expect(proposta).toContainText("Proposta aprovada");
    await carrier.getByRole("button", { name: "Fretes contratados", exact: true }).click();
    await carrier.getByRole("button", { name: `Ver detalhes do frete ${frete.id}` }).click();
    await expect(carrier.getByText("Aguardando registro da vendedora", { exact: true })).toBeVisible();
    await carrier.getByRole("button", { name: "Escuro", exact: true }).click(); await expect(carrier.locator("html")).toHaveClass(/dark/);
    await carrier.screenshot({ path: info.outputPath("transportadora-contratada-escuro.png"), fullPage: true });
    await carrier.reload(); await expect(carrier.locator("html")).toHaveClass(/dark/);
    await carrier.getByRole("button", { name: "Claro", exact: true }).click();
    expect(await carrier.locator(".carrier-layout").evaluate(e => getComputedStyle(e).backgroundColor)).not.toBe("rgb(255, 255, 255)");
    await rival.getByRole("button", { name: "Abrir menu da transportadora" }).click();
    await rival.getByRole("dialog").getByRole("button", { name: "Histórico", exact: true }).click();
    await rival.getByRole("button", { name: `Ver detalhes do frete ${frete.id}` }).click();
    await expect(rival.getByRole("dialog")).toContainText("Proposta não selecionada");
    await expect(rival.getByRole("dialog")).toContainText("900,00");
    await expect(rival.getByRole("dialog")).not.toContainText("1.250,50");
    await expect(rival.getByRole("dialog")).not.toContainText("Acompanhamento físico");
    expect(await rival.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    await rival.screenshot({ path: info.outputPath("transportadora-historico-mobile.png"), fullPage: true });
    expect(erros).toEqual([]);
  } finally { await Promise.all([vendedora.close(), transportadora.close(), concorrente.close()]); }
});
