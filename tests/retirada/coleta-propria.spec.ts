import { test, expect, type Page } from "@playwright/test";

const contas = JSON.parse(process.env.ZENWASTE_E2E_CENARIO || "{}");
const senha = process.env.ZENWASTE_E2E_SENHA!;
const anuncio = process.env.ZENWASTE_E2E_ANUNCIO!;
const api = process.env.ZENWASTE_E2E_API_URL!;
if (!senha || !anuncio || !api) throw new Error("Execute pelo módulo fretes.executar_e2e em PostgreSQL descartável.");
async function entrar(page: Page, papel: string) {
  await page.goto("/login");
  await page.getByLabel("E-mail", { exact: true }).fill(contas[papel].email);
  await page.getByLabel("Senha", { exact: true }).fill(senha);
  const resposta = page.waitForResponse(r => r.url().endsWith("/auth/login/") && r.request().method() === "POST", { timeout: 60000 });
  await page.getByRole("button", { name: "Entrar no painel", exact: true }).click();
  expect((await resposta).status()).toBe(200);
  await expect(page).toHaveURL(/\/dashboard$/, { timeout: 45000 });
}
function dia(mais: number) {
  const d = new Date(); d.setDate(d.getDate()+mais);
  return `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,"0")}-${String(d.getDate()).padStart(2,"0")}`;
}

test("CEP preenche destino e coleta própria só é paga após aprovação da vendedora", async ({ browser, request }, info) => {
  const comprador = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
  const vendedor = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
  const buyer = await comprador.newPage(); const seller = await vendedor.newPage();
  const erros: string[] = [];
  for (const p of [buyer,seller]) { p.on("pageerror",e=>erros.push(e.message)); await p.route("https://**/*",r=>r.abort()); }
  await buyer.route("https://viacep.com.br/ws/01001000/json/",r=>r.fulfill({ json: { logradouro: "Praça da Sé", bairro: "Sé", localidade: "São Paulo", uf: "SP" } }));
  try {
    await entrar(buyer,"compradora"); await buyer.goto(`/checkout/${anuncio}`);
    await buyer.getByRole("radio",{name:"Cotar transporte antes de pagar",exact:true}).check();
    await buyer.getByLabel("CEP de entrega").fill("01001-000");
    await expect(buyer.getByText("Praça da Sé",{exact:true})).toBeVisible();
    await buyer.getByLabel("Número",{exact:true}).fill("100");
    await buyer.getByLabel("Complemento (opcional)").fill("Galpão B");
    await expect(buyer.getByText(/Entrega em/)).toContainText("Praça da Sé, 100, Galpão B, Sé, São Paulo/SP, CEP 01001-000");
    await buyer.screenshot({path:info.outputPath("01-cep-cotacao.png"),fullPage:true});
    await buyer.getByRole("radio",{name:"Retirada no local",exact:true}).check();
    await buyer.locator("#quantity").fill("2");
    await buyer.getByLabel("Dia proposto para a coleta").fill(dia(2));
    await buyer.locator("#accept-order").check();
    const created=buyer.waitForResponse(r=>r.url().endsWith("/orders/")&&r.request().method()==="POST");
    await buyer.getByRole("button",{name:"Enviar data para aprovação",exact:true}).click();
    const resposta=await created; expect(resposta.status()).toBe(201);
    const pedido=await resposta.json(); expect(pedido.pickup.status).toBe("pending"); expect(pedido.shipping).toBeUndefined();
    await expect(buyer).toHaveURL(`/orders/${pedido.id}`);
    await expect(buyer.getByText("Aguardando aprovação da vendedora",{exact:true})).toBeVisible();
    await expect(buyer.getByRole("link",{name:/continuar para pagamento/})).toBeHidden();
    const login=await request.post(api+"/auth/login/",{data:{email:contas.compradora.email,password:senha}});
    const token=(await login.json()).token;
    const pix=await request.post(api+`/orders/${pedido.id}/pix/`,{data:{},headers:{Authorization:`Bearer ${token}`,"Idempotency-Key":crypto.randomUUID()}});
    expect(pix.status()).toBe(409);
    await entrar(seller,"vendedora"); await seller.goto("/dashboard/reservations");
    let proposta=seller.getByRole("region",{name:"Solicitações de retirada própria"}).locator("article").filter({hasText:pedido.number});
    await expect(proposta).toBeVisible();
    await proposta.getByLabel("Motivo, caso precise recusar o dia").fill("Equipe indisponível neste dia");
    const recusado=seller.waitForResponse(r=>r.url().endsWith("/pickup/decision/"));
    await proposta.getByRole("button",{name:"Recusar dia e pedir outra data",exact:true}).click();
    expect((await recusado).status()).toBe(200);
    await buyer.reload(); await expect(buyer.getByText(/Equipe indisponível neste dia/)).toBeVisible();
    await buyer.getByRole("button",{name:"Propor outra data",exact:true}).click();
    await buyer.getByLabel("Nova data proposta para a coleta").fill(dia(3));
    const nova=buyer.waitForResponse(r=>r.url().endsWith("/pickup/propose/"));
    await buyer.getByRole("button",{name:"Enviar nova data à vendedora",exact:true}).click();
    expect((await nova).status()).toBe(200);
    await seller.reload();
    proposta=seller.getByRole("region",{name:"Solicitações de retirada própria"}).locator("article").filter({hasText:pedido.number});
    await proposta.screenshot({path:info.outputPath("02-proposta-vendedora.png")});
    const aprovado=seller.waitForResponse(r=>r.url().endsWith("/pickup/decision/"));
    await proposta.getByRole("button",{name:"Aprovar dia da coleta",exact:true}).click();
    const decisao=await aprovado; expect(decisao.status()).toBe(200); expect((await decisao.json()).pickup.status).toBe("approved");
    await buyer.reload(); await expect(buyer.getByText("Dia da coleta aprovado",{exact:true})).toBeVisible();
    await buyer.screenshot({path:info.outputPath("03-coleta-aprovada.png"),fullPage:true});
    await buyer.getByRole("link",{name:"Data aprovada · continuar para pagamento",exact:true}).click();
    await expect(buyer.getByText(/Dia aprovado pela vendedora:/)).toBeVisible();
    await buyer.getByRole("button",{name:/Gerar Pix de/}).click();
    await expect(buyer).toHaveURL(/\/checkout\/pix\//);
    await buyer.getByRole("button",{name:"Simular pagamento recebido",exact:true}).click();
    await expect(buyer).toHaveURL(`/orders/${pedido.id}`);
    await expect(buyer.getByText(/Pagamento de homologação confirmado/)).toBeVisible();
    await buyer.setViewportSize({width:390,height:844});
    expect(await buyer.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
    await buyer.screenshot({path:info.outputPath("04-coleta-confirmada-mobile.png"),fullPage:true});
    expect(erros).toEqual([]);
  } finally { await comprador.close(); await vendedor.close(); }
});
