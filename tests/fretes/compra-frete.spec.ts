import { test, expect, type Page } from "@playwright/test";

const api = process.env.ZENWASTE_E2E_API_URL!;
const contas = JSON.parse(process.env.ZENWASTE_E2E_CENARIO || "{}");
const senha = process.env.ZENWASTE_E2E_SENHA!;
const anuncio = process.env.ZENWASTE_E2E_ANUNCIO!;
if (!api || !senha || !anuncio) throw new Error("Use o executor com PostgreSQL descartável.");
test.use({ trace: "off", navigationTimeout: 30000, actionTimeout: 30000 });

async function login(page: Page, papel: string) {
  await page.goto("/login", { waitUntil: "domcontentloaded" });
  const carrier = papel === "transportadora";
  if (carrier) await page.getByRole("button", { name: "Transportadora Cotações e fretes reais" }).click();
  await page.getByLabel("E-mail", { exact: true }).fill(contas[papel].email);
  await page.getByLabel("Senha", { exact: true }).fill(senha);
  await page.getByRole("button", { name: carrier ? "Entrar como transportadora" : "Entrar no painel", exact: true }).click();
  await expect(page).toHaveURL(carrier ? /\/carrier\/dashboard$/ : /\/dashboard$/, { timeout: 45000 });
}

test("compradora solicita, vendedora confirma carga, transportadora cota e pagamento contrata", async ({ browser, request }, info) => {
  test.setTimeout(360000);
  const contexts = await Promise.all([browser.newContext(), browser.newContext(), browser.newContext({ viewport: { width: 390, height: 844 } })]);
  const [buyer, seller, carrier] = await Promise.all(contexts.map(c => c.newPage()));
  const errors: string[] = [];
  for (const p of [buyer, seller, carrier]) { p.on("pageerror", e => errors.push(e.message)); await p.route("https://**/*", r => r.abort()); }
  try {
    await login(buyer,"compradora");
    await buyer.goto(`/checkout/${anuncio}`, { waitUntil: "domcontentloaded" });
    await buyer.locator("#quantity").fill("2");
    await buyer.getByLabel("Cotar transporte antes de pagar").check();
    await buyer.getByLabel("Endereço completo de entrega").fill("Rua Destino, 100, São Paulo/SP, 01000-000");
    await buyer.locator("#accept-order").check();
    const create = buyer.waitForResponse(r => r.url().endsWith("/orders/") && r.request().method() === "POST");
    await buyer.getByRole("button", { name: "Solicitar cotação de frete", exact: true }).click();
    const response = await create; expect(response.status()).toBe(201);
    const pedido = await response.json(); const freteId = pedido.shipping.freightId;
    await expect(buyer.getByRole("heading", { name: "A vendedora está preparando a carga" })).toBeVisible({ timeout: 30000 });
    await login(seller,"vendedora"); await seller.goto("/dashboard/freight-audit", { waitUntil: "domcontentloaded" });
    await seller.locator("article").filter({ hasText: pedido.number }).getByRole("button", { name: "Detalhes", exact: true }).click();
    const dialog = seller.getByRole("dialog").filter({ has: seller.getByRole("tab", { name: "Resumo", exact: true }) });
    await dialog.getByLabel("Endereço completo de coleta").fill("Rua Origem, 200, São Paulo/SP");
    await dialog.getByLabel("Peso (toneladas)").fill("0.002");
    await dialog.getByLabel("Cubagem (m³)").fill("1");
    await dialog.getByLabel("Quantidade de volumes").fill("1");
    await dialog.getByLabel("Condições e restrições de carregamento").fill("Coleta paletizada, das 8h às 17h.");
    const carga = seller.waitForResponse(r => r.url().endsWith("/preparar-carga/"));
    await dialog.getByRole("button", { name: "Confirmar carga para cotação" }).click();
    expect((await carga).status()).toBe(200);
    await buyer.getByRole("button", { name: "Atualizar acompanhamento" }).click();
    const convites = buyer.getByRole("region", { name: "Convites de cotação" });
    await convites.getByRole("combobox").fill(contas.transportadora.nome);
    await convites.getByRole("option").filter({ hasText: contas.transportadora.nome }).click();
    await convites.getByRole("button", { name: "Enviar convites", exact: true }).click();
    await expect(convites.getByText(/Convites confirmados/)).toBeVisible({ timeout: 20000 });
    await login(carrier,"transportadora");
    await carrier.getByRole("button", { name: `Ver detalhes do frete ${freteId}`, exact: true }).click();
    await carrier.getByLabel("Valor total do frete").fill("125,50");
    await carrier.getByLabel("Prazo de entrega (dias)").fill("2");
    await carrier.getByLabel("Observações (opcional)").fill("Seguro incluso; coleta agendada.");
    await carrier.getByRole("button", { name: "Enviar proposta", exact: true }).click();
    await expect(carrier.getByRole("button", { name: "Proposta enviada", exact: true })).toBeVisible({ timeout: 25000 });
    await buyer.getByRole("button", { name: "Atualizar acompanhamento" }).click();
    await buyer.getByRole("radio").check();
    await buyer.getByLabel("Revisei a proposta, suas condições e o total com frete.").check();
    await expect(buyer.getByTestId("order-total")).toContainText("129,50");
    await buyer.getByRole("button", { name: "Confirmar proposta e total", exact: true }).click();
    await expect(buyer.getByRole("button", { name: "Continuar com Pix de homologação" })).toBeVisible({ timeout: 20000 });
    await buyer.screenshot({ path: info.outputPath("compradora-revisao-frete.png"), fullPage: true });
    await buyer.getByRole("button", { name: "Continuar com Pix de homologação" }).click();
    await expect(buyer).toHaveURL(/\/checkout\/pix\//, { timeout: 20000 });
    await buyer.getByRole("button", { name: "Simular pagamento recebido", exact: true }).click();
    await expect(buyer).toHaveURL(`/orders/${pedido.id}`, { timeout: 25000 });
    await expect(buyer.getByText(/Frete contratado em homologação/)).toBeVisible();
    await expect(buyer.getByText(/aguardando revisão e emissão pela geradora/)).toBeVisible();
    await buyer.screenshot({ path: info.outputPath("compradora-pagamento-mtr-pendente.png"), fullPage: true });
    await carrier.keyboard.press("Escape");
    await carrier.getByRole("button", { name: "Abrir menu da transportadora" }).click();
    await carrier.getByRole("button", { name: "Fretes contratados", exact: true }).click();
    await carrier.getByRole("button", { name: `Ver detalhes do frete ${freteId}`, exact: true }).click();
    await expect(carrier.getByRole("button", { name: "Informar entrega da carga" })).toBeDisabled();
    await carrier.screenshot({ path: info.outputPath("transportadora-contratacao-mobile.png"), fullPage: true });
    expect(await carrier.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    await dialog.getByRole("tab", { name: "Histórico", exact: true }).click();
    await seller.screenshot({ path: info.outputPath("vendedora-acompanhamento.png"), fullPage: true });
    const auth = await request.post(api + "/auth/login/", { data: { email: contas.compradora.email, password: senha } });
    const token = (await auth.json()).token;
    const atual = await request.get(api + `/orders/${pedido.id}/`, { headers: { Authorization: `Bearer ${token}` } });
    const body = await atual.json();
    expect(body.status).toBe("paid"); expect(body.totalCents).toBe(12950);
    expect(body.shipping.status).toBe("contratado"); expect(body.shipping.mtr.documentAvailable).toBe(false);
    expect(body.shipping.mtr.draftId).toBeTruthy(); expect(errors).toEqual([]);
  } finally { await Promise.all(contexts.map(c => c.close())); }
});
