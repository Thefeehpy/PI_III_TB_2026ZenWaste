import { test, expect, type Page } from "@playwright/test";
import { mkdirSync } from "node:fs";
import { resolve } from "node:path";
import type { PaymentOrder } from "../../src/types/payment";
const raiz = "/checkout/hospedado";
const pasta = resolve("docs/financeiro/FIN-04-20261203/evidencias");
async function captura(page: Page, nome: string) { mkdirSync(pasta, { recursive: true }); await page.screenshot({ path: resolve(pasta, nome+".png"), fullPage: true }); }
async function base(page: Page) {
  const chamadas: string[] = [];
  await page.route("https://**/*", r => r.abort());
  await page.route("**/api/**", r => { chamadas.push(r.request().url()); return r.fulfill({ json: { items: [], movements: [], results: [], unreadCount: 0 } }); });
  return chamadas;
}
async function abrir(page: Page, cenario = "normal") {
  await page.goto(raiz);
  await expect(page.getByText("Conectado · ainda não disponível")).toBeVisible();
  await page.getByLabel("Cenário", { exact: true }).selectOption(cenario);
  await page.getByRole("button", { name: "Abrir pedido de demonstração" }).click();
  await expect(page.getByRole("heading", { name: "Resumo do material" })).toBeVisible();
}
async function preparar(page: Page) {
  await page.getByRole("button", { name: "Preparar checkout simulado" }).click();
  await expect(page.getByRole("button", { name: "Ir ao checkout local simulado" })).toBeVisible();
}
async function fixture(page: Page) {
  return page.evaluate(() => JSON.parse(localStorage.getItem("zw.fin04.servidor-demo.v1:A")!));
}

test("desktop: revisão, duplo clique, checkout por teclado e retorno approved sem confirmação", async ({ page }) => {
  const chamadas = await base(page); await abrir(page);
  await expect(page.getByText(/R\$\s*20,00/, { exact: true })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Frete separado" })).toBeVisible();
  await page.getByRole("button", { name: "Preparar checkout simulado" }).dblclick();
  const ir = page.getByRole("button", { name: "Ir ao checkout local simulado" });
  await expect(ir).toBeEnabled();
  expect((await fixture(page)).posts).toBe(1);
  await captura(page, "revisao-desktop");
  await ir.focus(); await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { name: "Checkout local simulado" })).toBeVisible();
  await expect(page.getByLabel("Resultado no serviço simulado")).toBeVisible();
  expect(await page.locator('input[autocomplete="cc-number"], input[autocomplete="cc-csc"]').count()).toBe(0);
  await captura(page, "checkout-local");
  await page.getByRole("button", { name: "Simular retorno à aplicação" }).click();
  await expect(page).toHaveURL(/approved=true/);
  await expect(page.getByRole("heading", { name: "Aguardando pagamento", exact: true })).toBeVisible();
  await expect(page.getByText("Confirmado pelo serviço simulado", { exact: true })).toHaveCount(0);
  await page.reload();
  await expect(page.getByRole("heading", { name: "Aguardando pagamento", exact: true })).toBeVisible();
  expect((await fixture(page)).posts).toBe(1);
  expect(chamadas).toEqual([]);
});

test("resposta perdida recupera mesma tentativa e preserva chave após reload", async ({ page }) => {
  await base(page); await abrir(page, "resposta_perdida"); await preparar(page);
  const antes = await fixture(page);
  await page.reload();
  await expect(page.getByText(/Tentativa: tentativa-demo-A/)).toBeVisible();
  const depois = await fixture(page);
  expect(depois.chave).toBe(antes.chave); expect(depois.posts).toBe(1);
  expect(depois.tentativa.tentativa_id).toBe(antes.tentativa.tentativa_id);
});

test("sem ID, recarga e recuperação repetem chave e conteúdo sem trocar a intenção", async ({ page }) => {
  await base(page); await abrir(page, "sem_id");
  await page.getByRole("button", { name: "Preparar checkout simulado" }).click();
  await expect(page.getByRole("alert")).toContainText("Serviço indisponível");
  const antes = await fixture(page);
  await page.reload();
  await page.getByRole("button", { name: "Recuperar mesma intenção" }).click();
  await expect(page.getByRole("button", { name: "Ir ao checkout local simulado" })).toBeEnabled();
  const depois = await fixture(page);
  expect(depois.chave).toBe(antes.chave); expect(depois.comando).toBe(antes.comando);
  expect(depois.posts).toBe(2); expect(depois.tentativa.tentativa_id).toBe(antes.tentativa.tentativa_id);
});

test("retorno em conciliação e confirmado vêm do serviço fictício", async ({ page }) => {
  await base(page); await abrir(page); await preparar(page);
  await page.getByRole("button", { name: "Ir ao checkout local simulado" }).click();
  await page.getByLabel("Resultado no serviço simulado").selectOption("conciliacao");
  await page.getByRole("button", { name: "Simular retorno à aplicação" }).click();
  await expect(page.getByRole("heading", { name: "Pagamento em conciliação", exact: true })).toBeVisible();
  await captura(page, "retorno-conciliacao");
  await abrir(page); await preparar(page);
  await page.getByRole("button", { name: "Ir ao checkout local simulado" }).click();
  await page.getByLabel("Resultado no serviço simulado").selectOption("confirmado");
  await page.getByRole("button", { name: "Simular retorno à aplicação" }).click();
  await expect(page.getByRole("heading", { name: "Confirmado pelo serviço simulado", exact: true })).toBeVisible();
  await page.reload();
  await expect(page.getByRole("heading", { name: "Confirmado pelo serviço simulado", exact: true })).toBeVisible();
  await captura(page, "retorno-confirmado");
});

test("conflito, sessão expirada e URL inválida apresentam ações seguras", async ({ page }) => {
  await base(page); await abrir(page, "conflito");
  await page.getByRole("button", { name: "Preparar checkout simulado" }).click();
  await expect(page.getByRole("alert")).toContainText("revisão do pedido mudou");
  await page.getByRole("button", { name: "Atualizar revisão e consultar status" }).click();
  await expect(page.getByRole("heading", { name: "Resumo do material" })).toBeVisible();
  await abrir(page, "expirado");
  await page.getByRole("button", { name: "Preparar checkout simulado" }).click();
  await expect(page.getByRole("heading", { name: "Sessão expirada", exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Ir ao checkout local simulado" })).toHaveCount(0);
  await abrir(page, "url_invalida"); await preparar(page);
  await expect(page.getByRole("button", { name: "Ir ao checkout local simulado" })).toBeDisabled();
  await expect(page.getByRole("alert")).toContainText("Endereço de checkout não autorizado");
});

test("indisponibilidade não ativa demo no modo conectado e permite consulta explícita", async ({ page }) => {
  const chamadas = await base(page);
  await page.goto(`${raiz}/pedido/pedido-desconhecido/status?approved=true`);
  await expect(page.getByRole("heading", { name: "Checkout conectado ainda indisponível" })).toBeVisible();
  await expect(page.getByText("Demonstração · dados fictícios")).toHaveCount(0);
  await page.goto(raiz);
  await page.getByLabel("Cenário", { exact: true }).selectOption("indisponivel");
  await page.getByRole("button", { name: "Abrir pedido de demonstração" }).click();
  await expect(page.getByRole("alert")).toContainText("Serviço indisponível");
  await expect(page.getByRole("button", { name: "Atualizar revisão e consultar status" })).toBeVisible();
  await captura(page, "indisponivel"); expect(chamadas).toEqual([]);
});

test("celular: revisão legível, sem overflow, troca de empresa descarta dados anteriores", async ({ page }) => {
  const chamadas = await base(page); await page.setViewportSize({ width: 390, height: 844 });
  await abrir(page); await preparar(page);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await captura(page, "celular-revisao");
  await page.getByLabel("Trocar empresa fictícia").focus();
  await page.keyboard.press("Tab");
  await expect(page.getByRole("button", { name: "Ir ao checkout local simulado" })).toBeFocused();
  await page.getByLabel("Trocar empresa fictícia").selectOption("B");
  await expect(page.getByText("PEAD lavado · lote fictício", { exact: true })).toBeVisible();
  await expect(page.getByText("Papelão ondulado · lote fictício", { exact: true })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Preparar checkout simulado" })).toBeEnabled();
  await expect(page.getByText(/Tentativa: tentativa-demo-A/)).toHaveCount(0);
  expect(chamadas).toEqual([]);
});

test("checkout legado mantém cartão e geração Pix por suas rotas existentes", async ({ page }) => {
  const erros: string[] = [];
  page.on("pageerror", erro => { erros.push(erro.message); });
  await base(page);
  await page.addInitScript(() => localStorage.setItem("zenwaste.auth-token", "sessao-legada-ficticia"));
  await page.route("**/api/auth/me/", r => r.fulfill({ json: { user: { id: "empresa-legada", razaoSocial: "Empresa fictícia",
    cnpj: "00000000000001", email: "legado@example.test", telefone: "11000000001", segmento: "Teste", ativo: true, roles: ["compradora"] } } }));
  let pedido: PaymentOrder = { id: "legado-fin04", number: "ZW-LEGADO-FICTICIO", createdAt: new Date().toISOString(),
    item: { id: "material-legado", name: "Papelão legado fictício", type: "Papel", description: "Fixture", quantity: 100, unit: "kg", price: 2, location: "Campinas", company: "Vendedora fictícia", imageUrl: "" },
    quantity: 10, totalCents: 2000, buyer: { name: "Empresa fictícia", document: "00000000000001", email: "legado@example.test", phone: "11000000001" },
    fulfillment: "pickup", status: "awaiting_payment", installments: 1 };
  await page.route("**/api/orders/legado-fin04/**", r => {
    if (r.request().method() === "POST") pedido = { ...pedido, status: "pending", method: "pix", pix: { id: "pix-ficticio", copyPaste: "PIX-SINTETICO-SEM-VALOR", expiresAt: new Date(Date.now()+600000).toISOString() } };
    return r.fulfill({ json: pedido });
  });
  await page.goto("/checkout/payment/legado-fin04");
  await page.getByRole("radio", { name: /Crédito/ }).check();
  await expect(page.getByLabel("Número do cartão", { exact: true })).toBeVisible();
  await expect(page.getByLabel("Código de segurança", { exact: true })).toBeVisible();
  await page.getByRole("radio", { name: /Pix/ }).check();
  await page.getByRole("button", { name: /Gerar Pix de/ }).click();
  await expect(page).toHaveURL(/checkout\/pix\/legado-fin04/);
  await expect(page.getByRole("button", { name: "Copiar código Pix" })).toBeVisible();
  expect(erros).toEqual([]);
});
