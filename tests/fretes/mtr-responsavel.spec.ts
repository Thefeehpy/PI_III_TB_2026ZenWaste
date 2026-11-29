import { test, expect } from "@playwright/test";

const contas = JSON.parse(process.env.ZENWASTE_E2E_CENARIO || "{}");
const senha = process.env.ZENWASTE_E2E_SENHA!;
if (!senha || !contas.vendedora) throw new Error("Execute com PostgreSQL descartável.");
test.use({ trace: "off", navigationTimeout: 60000, actionTimeout: 45000 });

test("MTR valida, avança e registra responsável por nome e matrícula sem login pessoal", async ({ page }, info) => {
  test.setTimeout(420000);
  const erros: string[] = [];
  page.on("pageerror", e => erros.push(e.message));
  await page.route("https://**/*", r => r.abort());
  await page.goto("/login", { waitUntil: "domcontentloaded" });
  await page.getByLabel("E-mail", { exact: true }).fill(contas.vendedora.email);
  await page.getByLabel("Senha", { exact: true }).fill(senha);
  await page.getByRole("button", { name: "Entrar no painel", exact: true }).click();
  await expect(page).toHaveURL(/\/dashboard$/, { timeout: 45000 });
  await page.goto("/dashboard/mtr", { waitUntil: "domcontentloaded" });
  await page.getByText("Ferramentas de homologação e testes", { exact: true }).click();
  const criacao = page.waitForResponse(r => r.url().endsWith("/mtr/rascunhos/") && r.request().method() === "POST");
  await page.getByRole("button", { name: "Novo MTR de homologação", exact: true }).click();
  const criado = await (await criacao).json();

  // Pendências permanecem na segunda etapa.
  await page.getByRole("button", { name: "Validar e continuar", exact: true }).click();
  await expect(page.getByRole("button", { name: "2. Conferir dados", exact: true })).toHaveAttribute("aria-current", "step");
  await expect(page.getByText("Corrija os campos indicados para continuar.")).toBeVisible();

  // Sem exigir um clique separado em salvar: a edição atual é persistida e validada.
  await page.getByRole("button", { name: "Preencher exemplo fictício", exact: true }).click();
  await page.getByRole("button", { name: "Validar e continuar", exact: true }).click();
  await expect(page.getByRole("button", { name: "3. Revisar e autorizar", exact: true })).toHaveAttribute("aria-current", "step", { timeout: 45000 });
  await expect(page.locator('input[type="password"]')).toHaveCount(0);
  await page.getByLabel("Nome do responsável", { exact: true }).fill("Gerente de homologação");
  await page.getByLabel("RE / matrícula", { exact: true }).fill("00111445");
  const declaracao = page.waitForResponse(r => r.url().endsWith("/mtr/responsaveis/"));
  await page.getByRole("button", { name: "Registrar responsável", exact: true }).click();
  const declarada = await declaracao;
  expect(declarada.status()).toBe(201);
  expect(JSON.parse(declarada.request().postData()!)).toEqual({ nome: "Gerente de homologação", matricula: "00111445" });
  await expect(page.getByText(/RE\/matrícula 00111445/)).toBeVisible();
  for (const check of await page.getByRole("checkbox").all()) await check.check();
  await page.screenshot({ path: info.outputPath("mtr-revisao-nome-matricula.png"), fullPage: true });

  const revisao = page.waitForResponse(r => r.url().endsWith(`/rascunhos/${criado.id}/revisoes/`));
  await page.getByRole("button", { name: "Aprovar revisão e continuar", exact: true }).click();
  const revisado = await (await revisao).json();
  expect(revisado.revisao.responsavel).toBe("Gerente de homologação");
  expect(revisado.revisao.responsavel_matricula).toBe("00111445");
  expect(revisado.revisao.tipo_identificacao).toBe("DECLARACAO_EMPRESA");
  await expect(page.getByRole("button", { name: "4. Emissão e documento", exact: true })).toHaveAttribute("aria-current", "step");
  await page.getByRole("button", { name: "Preparar emissão para conferência", exact: true }).click();
  await page.getByRole("button", { name: "Testar emissão sem enviar à CETESB", exact: true }).click();
  await expect(page.getByText("Simulação confirmada · sem emissão oficial", { exact: true })).toBeVisible({ timeout: 45000 });
  await page.screenshot({ path: info.outputPath("mtr-emissao-simulada.png"), fullPage: true });
  await page.getByRole("button", { name: "3. Revisar e autorizar", exact: true }).click();
  await expect(page.getByText(/Revisão aprovada por Gerente de homologação/)).toContainText("00111445");
  expect(erros).toEqual([]);
});

test("MTR separa rascunhos e exclui teste sem apagar seu histórico", async ({ page, request }, info) => {
  test.setTimeout(240000);
  await page.route("https://**/*", r => r.abort());
  await page.goto("/login", { waitUntil: "domcontentloaded" });
  await page.getByLabel("E-mail", { exact: true }).fill(contas.vendedora.email);
  await page.getByLabel("Senha", { exact: true }).fill(senha);
  await page.getByRole("button", { name: "Entrar no painel", exact: true }).click();
  await expect(page).toHaveURL(/\/dashboard$/, { timeout: 45000 });
  await page.goto("/dashboard/mtr", { waitUntil: "domcontentloaded" });
  await page.getByText("Ferramentas de homologação e testes", { exact: true }).click();
  const criacao = page.waitForResponse(r => r.url().endsWith("/mtr/rascunhos/") && r.request().method() === "POST");
  await page.getByRole("button", { name: "Novo MTR de homologação", exact: true }).click();
  const criado = await (await criacao).json();
  await page.getByRole("button", { name: "1. Escolher MTR", exact: true }).click();
  await page.getByRole("tab", { name: /^Rascunhos/ }).click();
  const referencia = `Rascunho ${criado.id.slice(0, 8)}`;
  const registro = page.locator("article").filter({ hasText: referencia });
  await expect(registro).toBeVisible();
  await page.getByRole("button", { name: "Escuro", exact: true }).click();
  await page.screenshot({ path: info.outputPath("mtr-rascunhos-escuro.png"), fullPage: true });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.screenshot({ path: info.outputPath("mtr-rascunhos-mobile.png"), fullPage: true });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await registro.getByRole("button", { name: `Excluir rascunho ${referencia}`, exact: true }).click();
  const modal = page.getByRole("dialog", { name: "Excluir rascunho de teste?" });
  await expect(modal).toBeVisible();
  await modal.getByRole("button", { name: "Voltar", exact: true }).click();
  await expect(registro).toBeVisible();
  await registro.getByRole("button", { name: `Excluir rascunho ${referencia}`, exact: true }).click();
  const exclusao = page.waitForResponse(r => r.url().endsWith(`/rascunhos/${criado.id}/excluir/`));
  await modal.getByRole("button", { name: "Excluir rascunho", exact: true }).click();
  expect((await exclusao).status()).toBe(200);
  await expect(registro).toHaveCount(0, { timeout: 30000 });
  await expect(page.getByText("Rascunho excluído da lista. Histórico preservado.", { exact: true })).toBeVisible();
  const auth = await request.post(process.env.ZENWASTE_E2E_API_URL + "/auth/login/", { data: { email: contas.vendedora.email, password: senha } });
  const { token } = await auth.json();
  const consulta = await request.get(process.env.ZENWASTE_E2E_API_URL + `/mtr/rascunhos/${criado.id}/`, { headers: { Authorization: `Bearer ${token}` } });
  expect(consulta.status()).toBe(404);
});
