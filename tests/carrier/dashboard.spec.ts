import { expect, test, type Page } from "@playwright/test";

test.beforeEach(async ({ page }) => {
  await page.route("https://**/*", route => route.abort());
  await page.route("**/api/**", route => route.fulfill({ json: { items: [], movements: [] } }));
});

async function abrir(page: Page) {
  await page.goto("/carrier/dashboard");
  await expect(page.getByRole("heading", { level: 1, name: "Oportunidades de frete" })).toBeVisible();
}

test("alterna temas, preserva a escolha e não apresenta fundo branco no modo claro", async ({ page }) => {
  await abrir(page);
  await page.getByRole("button", { name: "Escuro", exact: true }).click();
  await expect(page.locator("html")).toHaveClass(/dark/);
  await page.reload();
  await expect(page.getByRole("button", { name: "Escuro", exact: true })).toHaveAttribute("aria-pressed", "true");
  await page.getByRole("button", { name: "Claro", exact: true }).click();
  await expect(page.locator("html")).not.toHaveClass(/dark/);
  const cor = await page.locator(".carrier-layout").evaluate(elemento => getComputedStyle(elemento).backgroundColor);
  expect(cor).not.toBe("rgb(255, 255, 255)");
});

test("busca, filtra, recupera resultados vazios e pagina as oportunidades", async ({ page }) => {
  await abrir(page);
  await page.getByRole("button", { name: "Próxima página" }).click();
  await expect(page.getByRole("button", { name: "Ver detalhes do frete FRT-1047" })).toBeVisible();
  await page.getByRole("textbox", { name: "Buscar frete, origem ou destino" }).fill("plastico");
  await expect(page.getByRole("button", { name: "Ver detalhes do frete FRT-1042" })).toBeVisible();
  await page.getByRole("button", { name: "Filtros", exact: true }).click();
  await page.getByLabel("Entrega prevista até").fill("2026-11-25");
  await expect(page.getByRole("button", { name: "Ver detalhes do frete FRT-1046" })).toHaveCount(0);
  await page.getByRole("textbox", { name: "Buscar frete, origem ou destino" }).fill("não existe");
  await expect(page.getByRole("heading", { name: "Nenhuma oportunidade encontrada" })).toBeVisible();
  await page.getByRole("button", { name: "Limpar busca e filtros" }).click();
  await expect(page.getByRole("button", { name: "Ver detalhes do frete FRT-1042" })).toBeVisible();
});

test("simula cotação sem POST e sem transformá-la em frete contratado", async ({ page }) => {
  const escritas: string[] = [];
  page.on("request", pedido => { if (["POST", "PUT", "PATCH", "DELETE"].includes(pedido.method())) escritas.push(pedido.url()); });
  await abrir(page);
  await page.getByLabel("Valor total do frete").fill("1.250,00");
  await page.getByLabel("Prazo de entrega (dias)").fill("2");
  await page.getByLabel("Observações (opcional)").fill("Coleta mediante agendamento.");
  await page.getByRole("button", { name: "Simular proposta" }).click();
  await expect(page.getByRole("button", { name: "Proposta simulada" })).toBeDisabled();
  await page.getByRole("button", { name: "Ver minhas cotações" }).click();
  await expect(page.getByRole("button", { name: "Ver detalhes do frete FRT-1042" })).toBeVisible();
  await page.getByRole("navigation", { name: "Navegação da transportadora" }).getByRole("button", { name: "Fretes contratados" }).click();
  await expect(page.getByRole("button", { name: "Ver detalhes do frete FRT-1042" })).toHaveCount(0);
  expect(escritas).toEqual([]);
});

test("no celular o menu e o formulário são acessíveis sem transbordamento", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await abrir(page);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.getByRole("button", { name: "Ver detalhes do frete FRT-1042" }).click();
  const formulario = page.getByRole("dialog");
  await expect(formulario.getByRole("heading", { name: "Preparar cotação" })).toBeVisible();
  await formulario.getByLabel("Valor total do frete").fill("850,00");
  await formulario.getByLabel("Prazo de entrega (dias)").fill("3");
  await formulario.getByRole("button", { name: "Simular proposta" }).click();
  await expect(formulario.getByRole("button", { name: "Proposta simulada" })).toBeDisabled();
  await page.keyboard.press("Escape");
  await expect(formulario).not.toBeVisible();
  await page.getByRole("button", { name: "Abrir menu da transportadora" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Histórico" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Histórico de fretes" })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
});
