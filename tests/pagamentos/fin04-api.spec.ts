import { execFileSync } from "node:child_process";
import { randomInt, randomUUID } from "node:crypto";
import { fileURLToPath } from "node:url";
import { expect, test, type APIRequestContext, type Page } from "@playwright/test";
import { caminhoEvidencia } from "../suporte/evidencias";

const fin05Offline = process.env.FIN05_OFFLINE === "1";
const api = fin05Offline ? "http://127.0.0.1:8005/api" : "http://127.0.0.1:8003/api";
const origensEnsaio = new Set(["http://localhost:8085", new URL(api).origin]);
const raiz = "/checkout/hospedado";
const senha = "ZenWaste-FIN04-local!";
let lote: number;

const id = (n: number) => `00000000-0000-4000-8000-${lote.toString(16).padStart(8, "0")}04${String(n).padStart(2, "0")}`;
const pedidoUrl = (n: number) => `${raiz}/pedido/${id(n)}`;
const pedidoApi = (n: number) => `${api}/orders/${id(n)}`;

function ensaio(...args: string[]) {
  const { FIN04_PYTHON: python, FIN04_SYSTEM_ID: sistema, FIN04_PGDATA: pgdata } = process.env;
  if (!python || !sistema || !pgdata) throw new Error("Configure FIN04_PYTHON, FIN04_SYSTEM_ID e FIN04_PGDATA.");
  return execFileSync(python, [
    "-X", "utf8", "-B", "-m", "pedidos.ensaio_fin04.executar", "--system-id", sistema, "--data-dir", pgdata,
    "--perfil", fin05Offline ? "fin05" : "fin04", ...args,
  ], { cwd: fileURLToPath(new URL("../../BackEnd/", import.meta.url)), encoding: "utf8", timeout: 45000 });
}

function auditoria(n: number) {
  const json = ensaio("auditar", id(n)).split(/\r?\n/).find(linha => linha.startsWith("{"));
  if (!json) throw new Error("Auditoria sem resultado.");
  return JSON.parse(json);
}

async function token(request: APIRequestContext, empresa = "a"): Promise<string> {
  const resposta = await request.post(api + "/auth/login/", { data: { email: `fin04-${empresa}@example.test`, password: senha } });
  expect(resposta.status()).toBe(200);
  return (await resposta.json()).token;
}

async function abrir(page: Page, request: APIRequestContext, n: number) {
  await page.goto(raiz);
  await trocarSessao(page, await token(request));
  await page.goto(pedidoUrl(n));
  await expect(page.getByRole("heading", { name: "Resumo do material" })).toBeVisible();
}

async function trocarSessao(page: Page, acesso: string) {
  await page.evaluate(valor => {
    localStorage.setItem("zenwaste.auth-token", valor);
    window.dispatchEvent(new Event("zenwaste:sessao-alterada"));
  }, acesso);
}

const iniciar = (page: Page) => page.getByRole("button", { name: "Iniciar checkout MOCK" });
const seguir = (page: Page) => page.getByRole("button", { name: "Ir ao checkout local simulado" });
const consulta = (page: Page) => page.getByRole("button", { name: "Consultar pagamento" });
const tentativa = (page: Page) => page.getByText(/^Tentativa: /);
const guardar = async (page: Page, nome: string) => page.screenshot({ path: caminhoEvidencia(nome), fullPage: true });
const autenticado = (acesso: string) => ({ Authorization: `Bearer ${acesso}` });

test.beforeAll(() => {
  lote = randomInt(1, 0xffffffff);
  ensaio("preparar", String(lote));
});

test.beforeEach(async ({ context }) => {
  if (fin05Offline) {
    await context.route(url => ["http:", "https:"].includes(url.protocol) && !origensEnsaio.has(url.origin),
      route => route.abort("blockedbyclient"));
  }
});

test("compra com frete: revisão, simulador, retorno, inbox e confirmação registrada no Django", async ({ page }) => {
  const realizadas = new Set<string>();
  page.on("response", resposta => {
    if (resposta.url().startsWith(pedidoApi(1))) realizadas.add(`${resposta.request().method()} ${new URL(resposta.url()).pathname}`);
  });
  await page.goto(raiz);
  await page.getByRole("link", { name: "Entrar com a empresa compradora" }).click();
  await page.getByLabel("E-mail").fill("fin04-a@example.test");
  await page.getByLabel("Senha", { exact: true }).fill(senha);
  await page.getByRole("button", { name: "Entrar no painel" }).click();
  await page.getByLabel("Identificador do pedido").fill(id(1));
  await page.getByRole("button", { name: "Revisar pedido" }).click();
  await expect(page.getByText(/R\$\s*20,00/)).toBeVisible();
  await expect(page.getByText(/R\$\s*125,50/)).toBeVisible();
  await expect(page.getByText("FIN-04 VENDE sintética")).toBeVisible();
  await guardar(page, "revisao-conectada.png");
  const post = page.waitForResponse(r => r.url() === pedidoApi(1) + "/checkout/" && r.request().method() === "POST");
  await iniciar(page).dblclick();
  expect((await post).status()).toBe(200);
  await seguir(page).focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { name: "Checkout local simulado" })).toBeVisible();
  await expect(page.getByLabel("Número do cartão")).toHaveCount(0);
  await page.getByRole("button", { name: "Simular retorno à aplicação" }).click();
  await expect(page).toHaveURL(/\/status\?approved=true$/);
  await expect(page.getByRole("heading", { name: "Aguardando pagamento" })).toBeVisible();
  const identificador = await tentativa(page).textContent();
  await page.reload();
  await expect(tentativa(page)).toHaveText(identificador!);
  await guardar(page, "retorno-aguardando.png");

  ensaio("evento", id(1), "receber");
  await consulta(page).click();
  await expect(page.getByRole("heading", { name: "Pagamento em conciliação" })).toBeVisible();
  await expect(seguir(page)).toHaveCount(0);
  await guardar(page, "inbox-pendente.png");
  ensaio("evento", id(1), "confirmar");
  await consulta(page).click();
  await expect(page.getByRole("heading", { name: "Pagamento MOCK confirmado pelo servidor" })).toBeVisible();
  await page.reload();
  await expect(page.getByRole("heading", { name: "Pagamento MOCK confirmado pelo servidor" })).toBeVisible();
  await expect(tentativa(page)).toHaveText(identificador!);
  await guardar(page, "confirmado-no-django.png");
  expect([...realizadas].map(x => x.replace(id(1), "{pedido}"))).toEqual(expect.arrayContaining([
    "GET /api/orders/{pedido}/checkout-review/", "POST /api/orders/{pedido}/checkout/",
    "GET /api/orders/{pedido}/payment-status/", expect.stringMatching(/^GET .*\/checkout\/[a-f0-9-]+\/$/),
  ]));
  expect(auditoria(1)).toMatchObject({
    tentativas: 1, sessao_fake: 1, despachos: 1, confirmacoes: 1, material_centavos: 2000,
    total_pedido_centavos: 14550, valor_frete_centavos: 12550, producao_comprovada: false, elegivel_intelligence: false,
  });
});

test("três POSTs concorrentes do navegador persistem uma tentativa e um despacho", async ({ page, request }) => {
  await abrir(page, request, 2);
  const respostas = await page.evaluate(async ({ base, chave, outra }) => {
    const headers = { Authorization: `Bearer ${localStorage.getItem("zenwaste.auth-token")}`, "Content-Type": "application/json" };
    const revisao = await (await fetch(base + "/checkout-review/", { headers })).json();
    const body = JSON.stringify({ finalidade: "material", snapshot_digest: revisao.snapshot_digest });
    return Promise.all([chave, chave, outra].map(async idempotencia => {
      const r = await fetch(base + "/checkout/", {
        method: "POST", body, headers: { ...headers, "Idempotency-Key": idempotencia },
      });
      return { status: r.status, tentativa: (await r.json()).tentativa_id };
    }));
  }, { base: pedidoApi(2), chave: randomUUID(), outra: randomUUID() });
  expect(respostas.some(r => r.status === 409)).toBe(true);
  expect(respostas.every(r => [200, 202, 409].includes(r.status))).toBe(true);
  expect(new Set(respostas.flatMap(r => r.tentativa ? [r.tentativa] : [])).size).toBe(1);
  await page.reload();
  await expect(seguir(page)).toBeEnabled();
  expect(auditoria(2)).toMatchObject({ tentativas: 1, sessao_fake: 1, despachos: 1 });
});

test("resposta perdida no fake, recarga e replay conservam chave, corpo e sessão", async ({ page, request }) => {
  const envios: Array<{ chave: string; corpo: unknown }> = [];
  page.on("request", r => {
    if (r.url() === pedidoApi(3) + "/checkout/" && r.method() === "POST") {
      envios.push({ chave: r.headers()["idempotency-key"], corpo: r.postDataJSON() });
    }
  });
  await abrir(page, request, 3);
  await iniciar(page).click();
  await expect(page.getByRole("heading", { name: "Pagamento em conciliação" })).toBeVisible();
  const anterior = await tentativa(page).textContent();
  await page.reload();
  await expect(tentativa(page)).toHaveText(anterior!);
  const headers = autenticado(await token(request));
  await expect.poll(async () => (await (await request.get(pedidoApi(3) + "/checkout-review/", { headers })).json()).replay_permitido).toBe(true);
  await consulta(page).click();
  await page.getByRole("button", { name: "Recuperar mesma intenção" }).click();
  await expect(seguir(page)).toBeEnabled();
  await expect(tentativa(page)).toHaveText(anterior!);
  expect(envios).toHaveLength(2);
  expect(envios[0].chave).toMatch(/^[a-f0-9-]{36}$/);
  expect(envios[1]).toEqual(envios[0]);
  expect(auditoria(3)).toMatchObject({ tentativas: 1, sessao_fake: 1, despachos: 2 });
});

test("recarga com POST em andamento recupera tentativa mesmo sem resposta do navegador", async ({ page, request }) => {
  await abrir(page, request, 8);
  let respostaRecebida = false;
  page.on("response", r => {
    if (r.url() === pedidoApi(8) + "/checkout/" && r.request().method() === "POST") respostaRecebida = true;
  });
  const headers = autenticado(await token(request));
  await iniciar(page).click();
  await expect.poll(async () => {
    const status = await (await request.get(pedidoApi(8) + "/payment-status/", { headers })).json();
    return status.tentativa?.tentativa_id ?? "";
  }).toMatch(/^[a-f0-9-]{36}$/);
  expect(respostaRecebida).toBe(false);
  await page.reload();
  await expect(tentativa(page)).toBeVisible();
  const anterior = await tentativa(page).textContent();
  await expect.poll(async () => {
    const status = await (await request.get(pedidoApi(8) + "/payment-status/", { headers })).json();
    return status.tentativa?.redirect_confirmado;
  }).toBe(true);
  await consulta(page).click();
  await expect(seguir(page)).toBeEnabled();
  await expect(tentativa(page)).toHaveText(anterior!);
  expect(auditoria(8)).toMatchObject({ tentativas: 1, sessao_fake: 1, despachos: 1 });
});

test("revisão alterada exige atualização e não cria uma tentativa", async ({ page, request }) => {
  await abrir(page, request, 4);
  ensaio("revisar", id(4));
  await iniciar(page).click();
  await expect(page.getByRole("alert")).toContainText("A revisão do pedido mudou");
  await page.getByRole("button", { name: "Atualizar revisão e consultar status" }).click();
  await expect(page.getByText("Papelão sintético com revisão alterada")).toBeVisible();
  expect(auditoria(4)).toMatchObject({ tentativas: 0, sessao_fake: 0 });
});

test("sessão da empresa B descarta o pedido e a tentativa da A", async ({ page, request }) => {
  await abrir(page, request, 9);
  await iniciar(page).click();
  await expect(seguir(page)).toBeEnabled();
  const recuperacao = (await (await request.get(pedidoApi(9) + "/payment-status/", {
    headers: autenticado(await token(request)),
  })).json()).tentativa.tentativa_id;
  const acessoB = await token(request, "b");
  await trocarSessao(page, acessoB);
  await expect(page.getByRole("alert")).toContainText("Pedido ou tentativa não encontrados");
  await expect(page.getByText("Papelão sintético manual")).toHaveCount(0);
  await expect(tentativa(page)).toHaveCount(0);
  const headers = autenticado(acessoB);
  for (const base of [pedidoApi(9), pedidoApi(5)]) {
    expect((await request.get(`${base}/checkout/${recuperacao}/`, { headers })).status()).toBe(404);
  }
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(pedidoUrl(5));
  await expect(page.getByText("Papelão sintético empresa_b", { exact: true })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await expect(tentativa(page)).toHaveCount(0);
  await guardar(page, "revisao-celular-empresa-b.png");
});

test("cartão e Pix legados continuam passando pelo Django com o sandbox existente", async ({ page, request }) => {
  await abrir(page, request, 6);
  await page.goto(`/checkout/payment/${id(6)}`);
  await page.getByRole("radio", { name: /Pix/ }).check();
  await page.getByRole("button", { name: /Gerar Pix de/ }).click();
  await expect(page.getByRole("button", { name: "Copiar código Pix" })).toBeVisible();
  await page.goto(`/checkout/payment/${id(7)}`);
  await page.getByRole("radio", { name: /Crédito/ }).check();
  await page.getByRole("button", { name: "Preencher dados de teste" }).click();
  const resposta = page.waitForResponse(r => r.url() === pedidoApi(7) + "/payments/" && r.request().method() === "POST");
  await page.getByRole("button", { name: /^Simular pagamento de / }).click();
  expect((await (await resposta).json()).status).toBe("paid");
});
