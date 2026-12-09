import { test, expect, type Page } from "@playwright/test";

const api = process.env.AUTH_E2E_API_URL!;
const origensPermitidas = [new URL(process.env.AUTH_E2E_BASE_URL!).origin, new URL(api).origin];
const senha = process.env.AUTH_E2E_PASSWORD!;
const cnpjs = ["11222333000181", "11444777000161", "12345678000195"];

async function cadastrar(page: Page, papel: number, sufixo: string) {
  await page.goto("/register");
  await expect(page.getByRole("button", { name: /Cliente/ })).toHaveCount(0);
  if (papel === 2) await page.getByRole("button", { name: /Transportadora Cotações/ }).click();
  await page.getByLabel("Razao Social", { exact: true }).fill(`Empresa FICTÍCIA AUTH ${papel}`);
  await page.getByLabel("CNPJ", { exact: true }).fill(cnpjs[papel]);
  await page.getByLabel("E-mail", { exact: true }).fill(`auth-${papel}-${sufixo}@example.test`);
  await page.getByLabel("Telefone / WhatsApp", { exact: true }).fill(`1198888123${papel}`);
  await page.getByLabel("Senha", { exact: true }).fill(senha);
  await page.getByLabel("Confirmar Senha", { exact: true }).fill(senha);
  // As capturas não contêm campos de senha preenchidos.
  const resposta = page.waitForResponse(r => r.url().endsWith("/auth/register/") && r.request().method() === "POST");
  await page.getByRole("button", { name: papel === 2 ? "Criar conta da transportadora" : "Criar conta", exact: true }).click();
  const cadastro = await resposta;
  expect(cadastro.status()).toBe(201);
  const user = (await cadastro.json()).user;
  expect(user.usuarioId).toBeTruthy();
  expect(user.roles).toEqual(papel === 2 ? ["transportadora"] : ["compradora", "vendedora"]);
  await expect(page).toHaveURL(/\/login$/);
  await expect(page.getByRole("button", { name: /Empresa|Transportadora|Cliente/ })).toHaveCount(0);
  await page.getByLabel("E-mail", { exact: true }).fill(`auth-${papel}-${sufixo}@example.test`);
  await page.getByLabel("Senha", { exact: true }).fill(senha);
  await page.getByRole("button", { name: "Entrar", exact: true }).click();
  await expect(page).toHaveURL(papel === 2 ? /\/carrier\/dashboard$/ : /\/dashboard$/);
  await page.reload();
  await expect(page.getByRole("heading", { name: papel === 2 ? "Oportunidades de frete" : /.+/ }).first()).toBeVisible();
  return user;
}

test("três cadastros pela interface, estoque, anúncio, cotação, pagamento sandbox e rascunho MTR", async ({ browser, request }, info) => {
  const contexts = await Promise.all([browser.newContext(), browser.newContext(), browser.newContext({ viewport: { width: 390, height: 844 } })]);
  const [seller, buyer, carrier] = await Promise.all(contexts.map(c => c.newPage()));
  const errors: string[] = [];
  for (const p of [seller, buyer, carrier]) {
    p.on("pageerror", e => errors.push(e.message));
    await p.route("**/*", route => {
      const u = new URL(route.request().url());
      return origensPermitidas.includes(u.origin) ? route.continue() : route.abort();
    });
    // Única fronteira HTTP simulada: CEP externo. APIs ZenWaste são reais.
    await p.route("https://viacep.com.br/ws/01001000/json/", r => r.fulfill({ json: { logradouro: "Rua FICTÍCIA", bairro: "Centro", localidade: "São Paulo", uf: "SP" } }));
  }
  try {
    const sufixo = Date.now().toString();
    for (const [i, p] of [seller, buyer, carrier].entries()) {
      await p.goto("/register");
      if (i === 2) await p.getByRole("button", { name: /Transportadora Cotações/ }).click();
      await p.screenshot({ path: info.outputPath(`cadastro-${i}.png`), fullPage: true });
      await cadastrar(p, i, sufixo);
    }
    await expect(carrier.getByText("Carregando fretes...", { exact: true })).toHaveCount(0);
    await carrier.screenshot({ path: info.outputPath("dashboard-transportadora-mobile.png"), fullPage: true });
    expect(await carrier.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    await seller.goto("/dashboard/inventory");
    await seller.getByRole("button", { name: /^Cadastrar (item|estoque)$/ }).first().click();
    const item = seller.getByRole("dialog");
    await item.getByLabel(/^Nome do (resíduo|material)$/).fill("Material FICTÍCIO AUTH");
    const tipo = item.getByRole("combobox").first();
    if (await tipo.evaluate(el => el.tagName === "SELECT")) {
      await tipo.selectOption({ label: "Plástico Industrial" });
    } else {
      await tipo.click();
      await seller.getByRole("option", { name: "Plástico Industrial", exact: true }).click();
    }
    await item.getByLabel("Saldo inicial").fill("100");
    await item.getByRole("button", { name: /^Cadastrar (item|estoque)$/ }).click();
    await expect(item).toHaveCount(0);
    await seller.goto("/dashboard/create-ad");
    await seller.getByRole("combobox").click();
    await seller.getByRole("option", { name: /Material FICTÍCIO AUTH/ }).click();
    await seller.getByRole("button", { name: "Proximo", exact: true }).click();
    await seller.getByLabel("Quantidade para Venda").fill("50");
    await seller.getByLabel("CEP", { exact: true }).fill("01001-000");
    await seller.getByLabel("Número", { exact: true }).fill("200");
    await seller.getByRole("button", { name: "Proximo", exact: true }).click();
    await seller.getByLabel(/Seu Preço/).fill("2");
    await seller.getByRole("button", { name: "Proximo", exact: true }).click();
    const anuncioResp = seller.waitForResponse(r => r.url().endsWith("/marketplace/ads/") && r.request().method() === "POST");
    await seller.getByRole("button", { name: "Publicar Anuncio", exact: true }).click();
    const anuncio = await anuncioResp;
    expect(anuncio.status()).toBe(201);
    const corpoAnuncio = await anuncio.json();
    const idAnuncio = corpoAnuncio.item.id;
    await buyer.goto(`/checkout/${idAnuncio}`);
    await buyer.locator("#quantity").fill("2");
    await buyer.getByLabel("Cotar transporte antes de pagar").check();
    await buyer.getByLabel("CEP de entrega").fill("01001-000");
    await expect(buyer.getByText("Rua FICTÍCIA", { exact: true })).toBeVisible();
    await buyer.getByLabel("Número", { exact: true }).fill("100");
    await buyer.getByLabel("Valor sugerido do frete (R$)").fill("100,00");
    await buyer.locator("#accept-order").check();
    const compraResp = buyer.waitForResponse(r => r.url().endsWith("/orders/") && r.request().method() === "POST");
    await buyer.getByRole("button", { name: "Lançar cotação", exact: true }).click();
    const compra = await compraResp;
    expect(compra.status()).toBe(201);
    const pedido = await compra.json();
    const freteId = pedido.shipping.freightId;
    await seller.goto("/dashboard/freight-audit");
    await seller.locator("article").filter({ hasText: pedido.number }).getByRole("button", { name: /^(Confirmar ou recusar|Revisar carga do)/ }).click();
    await seller.getByRole("button", { name: /^(Confirmar carga|Aprovar e abrir cotação)$/ }).click();
    await carrier.reload();
    await carrier.getByRole("button", { name: `Ver detalhes do frete ${freteId}`, exact: true }).click();
    await carrier.getByLabel("Valor total do frete").fill("125,50");
    await carrier.getByLabel("Prazo de entrega (dias)").fill("2");
    await carrier.getByRole("button", { name: "Enviar proposta", exact: true }).click();
    await expect(carrier.getByRole("button", { name: "Proposta enviada", exact: true })).toBeVisible();
    await carrier.screenshot({ path: info.outputPath("proposta-persistida-mobile.png"), fullPage: true });
    await buyer.getByRole("button", { name: "Atualizar acompanhamento" }).click();
    await buyer.getByRole("radio").check();
    await buyer.getByLabel("Revisei a proposta, suas condições e o total com frete.").check();
    await buyer.getByRole("button", { name: "Confirmar proposta e total", exact: true }).click();
    await buyer.getByRole("button", { name: "Continuar com Pix de homologação" }).click();
    await buyer.getByRole("button", { name: "Simular pagamento recebido", exact: true }).click();
    await expect(buyer).toHaveURL(`/orders/${pedido.id}`);
    await expect(buyer.getByText(/Frete contratado em homologação/)).toBeVisible();
    await seller.goto("/dashboard/mtr");
    const carga = seller.locator("article").filter({ hasText: pedido.number });
    await expect(carga.getByText("Aguardando emissão do MTR", { exact: true })).toBeVisible();
    await carga.getByRole("button", { name: "Conferir MTR", exact: true }).click();
    const jornadaMTR = seller.getByRole("navigation", { name: "Jornada do manifesto" });
    await expect(jornadaMTR).toBeVisible();
    await expect(jornadaMTR.locator('[aria-current="step"]')).toContainText(/Conferir dados|Conferir operação/);
    await expect(seller.getByText("Material FICTÍCIO AUTH", { exact: true }).first()).toBeVisible();
    if (await seller.getByRole("button", { name: "Conexão SIGOR", exact: true }).count()) {
      const tokenVendedora = await seller.evaluate(() => localStorage.getItem("zenwaste.auth-token"));
      const conexao = await request.get(api + "/mtr/sigor/conexao/", { headers: { Authorization: `Bearer ${tokenVendedora}` } });
      expect(conexao.status()).toBe(200);
      expect(await conexao.json()).toMatchObject({ disponivel: false, autoriza_emissao: false, conexoes: [] });
    }
    await seller.screenshot({ path: info.outputPath("rascunho-mtr-comercial.png"), fullPage: true });
    const token = await buyer.evaluate(() => localStorage.getItem("zenwaste.auth-token"));
    const order = await request.get(api + `/orders/${pedido.id}/`, { headers: { Authorization: `Bearer ${token}` } });
    const atual = await order.json();
    expect(atual.status).toBe("paid");
    expect(atual.shipping.status).toBe("contratado");
    expect(atual.shipping.mtr.draftId).toBeTruthy();
    expect(atual.shipping.mtr.documentAvailable).toBe(false);
    expect(errors).toEqual([]);
    await carrier.goto("/dashboard/inventory");
    await expect(carrier).toHaveURL(/\/carrier\/dashboard$/);
  } finally { await Promise.all(contexts.map(c => c.close())); }
});

test("interfaces públicas acessíveis em desktop e celular, sem perfil no login e com teclado", async ({ page }, info) => {
  await page.route("**/*", route => {
    const u = new URL(route.request().url());
    return origensPermitidas.includes(u.origin) ? route.continue() : route.abort();
  });
  for (const width of [1366, 390]) {
    await page.setViewportSize({ width, height: 844 });
    await page.goto("/login");
    await expect(page.getByLabel("E-mail", { exact: true })).toBeVisible();
    await expect(page.getByRole("button", { name: /Empresa|Transportadora|Cliente/ })).toHaveCount(0);
    await page.getByLabel("E-mail", { exact: true }).focus();
    await page.keyboard.press("Tab");
    await expect(page.getByLabel("Senha", { exact: true })).toBeFocused();
    await page.keyboard.press("Tab");
    await expect(page.getByRole("button", { name: "Mostrar senha" })).toBeFocused();
    await page.keyboard.press("Space");
    await expect(page.getByLabel("Senha", { exact: true })).toHaveAttribute("type", "text");
    await page.keyboard.press("Tab");
    await expect(page.getByRole("button", { name: "Entrar", exact: true })).toBeFocused();
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    await page.screenshot({ path: info.outputPath(`login-${width}.png`), fullPage: true });
    await page.goto("/register");
    await page.getByRole("button", { name: /Empresa Compra/ }).focus();
    await page.keyboard.press("Tab");
    await expect(page.getByRole("button", { name: /Transportadora Cotações/ })).toBeFocused();
    await page.keyboard.press("Space");
    await expect(page.getByRole("heading", { name: "Cadastro de transportadora" })).toBeVisible();
    await page.keyboard.press("Tab");
    await expect(page.getByLabel("Razao Social")).toBeFocused();
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    await page.screenshot({ path: info.outputPath(`cadastro-${width}.png`), fullPage: true });
  }
});
