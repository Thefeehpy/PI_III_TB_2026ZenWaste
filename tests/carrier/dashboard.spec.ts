import { expect, test } from "@playwright/test";
import { freteSintetico } from "../../src/test/fixtures/fretes";

const frete = freteSintetico({ situacao: "em_cotacao", modalidade: "cotar", previsao_entrega: "2026-12-02" });
test.beforeEach(async ({ page }) => {
  let cotacao = false;
  await page.addInitScript(() => localStorage.setItem("zenwaste.auth-token", "sessao-sintetica"));
  await page.route("https://**/*", route => route.abort());
  await page.route("**/api/**", async route => {
    const url = new URL(route.request().url());
    if (url.pathname.endsWith("/auth/me/")) return route.fulfill({ json: { user: { id: "3", razaoSocial: "Transportadora de teste", cnpj: "12345678000190", email: "teste@example.test", telefone: "", segmento: "Transporte", ativo: true, roles: ["transportadora"] } } });
    if (url.pathname.endsWith("/portal-transportadora/")) {
      const secao = url.searchParams.get("secao");
      const visivel = !url.searchParams.get("busca") && (secao === "oportunidades" ? !cotacao : secao === "cotacoes" && cotacao);
      return route.fulfill({ json: { resultados: visivel ? [{ ...frete, pode_enviar_cotacao: !cotacao, retirada_registrada: null, situacao_cotacao: cotacao ? "em_analise" : null, cotacao_propria: cotacao ? { id: "q", transportadora: { id: 3, razao_social: "Transportadora de teste" }, valor: "1250.00", prazo_dias: 2, observacao: "", aprovada: false } : null }] : [], paginacao: { pagina: 1, total: visivel ? 1 : 0, tamanho_pagina: 3, total_paginas: 1 }, materiais: [frete.material], indicadores: { aguardando_cotacao: cotacao ? 0 : 1, propostas_em_analise: cotacao ? 1 : 0, fretes_contratados: 0, recebimentos_pendentes: 0 } } });
    }
    if (url.pathname.endsWith("/enviar-cotacao/")) {
      cotacao = true;
      return route.fulfill({ json: { ...frete, cotacoes: [{ id: "q", transportadora: { id: 3, razao_social: "Transportadora de teste" }, ...route.request().postDataJSON(), aprovada: false }] } });
    }
    return route.fulfill({ json: { items: [], movements: [] } });
  });
  await page.goto("/carrier/dashboard");
  await expect(page.getByRole("heading", { name: "Oportunidades de frete", exact: true })).toBeVisible();
});

test("temas persistem e o modo claro mantém as cores do site", async ({ page }) => {
  await page.getByRole("button", { name: "Escuro", exact: true }).click(); await page.reload();
  await expect(page.locator("html")).toHaveClass(/dark/);
  await page.getByRole("button", { name: "Claro", exact: true }).click();
  expect(await page.locator(".carrier-layout").evaluate(e => getComputedStyle(e).backgroundColor)).not.toBe("rgb(255, 255, 255)");
});
test("busca vazia pode ser limpa e recupera resultados do servidor", async ({ page }) => {
  await page.getByRole("textbox", { name: "Buscar frete, origem ou destino" }).fill("inexistente");
  await expect(page.getByRole("heading", { name: "Nenhuma oportunidade encontrada" })).toBeVisible();
  await page.getByRole("button", { name: "Limpar busca e filtros" }).click();
  await expect(page.getByRole("button", { name: `Ver detalhes do frete ${frete.id}` })).toBeVisible();
});
test("envia proposta por HTTP sem inferir contratação", async ({ page }) => {
  await page.getByRole("button", { name: `Ver detalhes do frete ${frete.id}` }).click();
  await page.getByLabel("Valor total do frete").fill("1.250,00"); await page.getByLabel("Prazo de entrega (dias)").fill("2");
  const envio = page.waitForRequest(r => r.url().endsWith("/enviar-cotacao/") && r.method() === "POST");
  await page.getByRole("button", { name: "Enviar proposta", exact: true }).click();
  expect((await envio).postDataJSON()).toEqual({ valor: "1250.00", prazo_dias: 2, observacao: "" });
  await expect(page.getByRole("button", { name: "Proposta enviada", exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Fretes contratados", exact: true }).click();
  await expect(page.getByRole("button", { name: `Ver detalhes do frete ${frete.id}` })).toHaveCount(0);
});
test("menu e formulário funcionam no celular sem transbordamento", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.getByRole("button", { name: `Ver detalhes do frete ${frete.id}` }).click();
  await expect(page.getByRole("dialog").getByLabel("Valor total do frete")).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.keyboard.press("Escape"); await page.getByRole("button", { name: "Abrir menu da transportadora" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Histórico", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Histórico de fretes", exact: true })).toBeVisible();
});
