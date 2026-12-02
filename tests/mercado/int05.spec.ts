import { test, expect, type Page } from "@playwright/test";
import { mkdirSync } from "node:fs";
import { resolve } from "node:path";
import { indicadoresDemo, historicoDemo } from "../../src/features/inteligencia-mercado/demonstracao";
import type { Indicadores, Perspectiva } from "../../src/features/inteligencia-mercado/contratos";

const rota="/market-intelligence";
const evidencias=resolve("docs/intelligence/INT-05-20261202/evidencias");
async function captura(page:Page,nome:string) { mkdirSync(evidencias,{recursive:true}); await page.screenshot({path:resolve(evidencias,nome+".png"),fullPage:true}); }
async function base(page:Page,autenticada=false) {
  if (autenticada) await page.addInitScript(()=>localStorage.setItem("zenwaste.auth-token","fixture-A"));
  await page.route("https://**/*", r=>r.abort());
  await page.route("**/api/**", r=>{
    const path=new URL(r.request().url()).pathname;
    if (path.endsWith("/auth/me/")) {
      const empresa=r.request().headers().authorization?.includes("fixture-B") ? "B" : "A";
      return r.fulfill({json:{user:{id:"empresa-"+empresa,razaoSocial:"Empresa "+empresa+" sintética",cnpj:"00000000000001",email:"fixture@example.test",telefone:"11000000001",segmento:"Teste",ativo:true,roles:["compradora","vendedora"]}}});
    }
    return r.fulfill({json:{items:[],movements:[],results:[],unreadCount:0}});
  });
}
async function demo(page:Page) {
  await page.goto(rota);
  await page.getByLabel("Modo de visualização",{exact:true}).selectOption("demonstracao");
  await expect(page.getByRole("img",{name:/Histórico de PEAD/})).toBeVisible();
  await expect.poll(()=>page.locator(".recharts-line-dot").first().evaluate(el=>getComputedStyle(el).fill===getComputedStyle(el).stroke)).toBe(true);
}
test("desktop: demonstração opt-in, filtros, comparação, histórico e tabela",async({page})=>{
  await base(page);await demo(page);
  await expect(page.getByText("Demonstração: dados fictícios",{exact:true})).toBeVisible();
  await page.getByLabel("Categoria",{exact:true}).selectOption("Metais");
  await expect(page.getByRole("img",{name:/Histórico de Alumínio/})).toBeVisible();
  await page.getByRole("button",{name:"Limpar filtros"}).click();
  await page.getByLabel("Unidade",{exact:true}).selectOption("t");
  await expect(page.getByRole("img",{name:/Histórico de Papelão/})).toBeVisible();
  await page.getByRole("button",{name:"Limpar filtros"}).click();
  await page.getByRole("tab",{name:"Minhas vendas",exact:true}).click();
  await expect(page.getByText(/R\$\s*3,45\/ kg/)).toBeVisible();
  await page.getByLabel("Recorte do gráfico",{exact:true}).selectOption("30");
  const resumo=page.locator("summary"); await resumo.focus();await page.keyboard.press("Enter");
  await expect(page.getByRole("table")).toBeVisible();
  await expect(page.getByRole("caption")).toContainText("30 dias");
  await expect(page.getByRole("table").getByText("Sem observações").first()).toBeAttached();
  await page.keyboard.press("Tab");
  const tabelaRolavel=page.getByRole("region",{name:"Dados históricos em tabela"});
  await expect(tabelaRolavel).toBeFocused();
  await page.keyboard.press("End");
  await expect.poll(()=>tabelaRolavel.evaluate(el=>el.scrollTop)).toBeGreaterThan(0);
  await resumo.focus();
  await page.keyboard.press("Enter");
  await page.getByRole("tab",{name:"Visão geral",exact:true}).click();
  await page.getByLabel("Recorte do gráfico",{exact:true}).selectOption("90");
  await expect(page.getByRole("img",{name:/Histórico de PEAD/})).toBeVisible();
  await captura(page,"desktop-demonstracao");
});
test("celular: sem overflow, navegação por teclado e captura",async({page})=>{
  await page.setViewportSize({width:390,height:844});await base(page);await demo(page);
  await page.getByRole("tab",{name:"Visão geral",exact:true}).focus();
  await page.keyboard.press("ArrowRight");
  await expect(page.getByRole("tab",{name:"Minhas compras",exact:true})).toHaveAttribute("aria-selected","true");
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth)).toBe(true);
  await captura(page,"celular-demonstracao");
});
test("cenários navegáveis de indisponibilidade, amostra e dimensões",async({page})=>{
  await base(page);await demo(page);
  for (const [valor,titulo] of [["insuficiente","Amostra insuficiente"],["nao_comparavel","Dados não comparáveis"],["financeiro","Aguardando evidência financeira"],["vazio","Nenhuma negociação elegível"],["erro","Consulta indisponível"],["carregando","Carregando indicadores"]]) {
    await page.getByLabel("Cenário de demonstração",{exact:true}).selectOption(valor);
    await expect(page.getByText(titulo,{exact:true}).last()).toBeVisible();
  }
  await page.getByRole("tab",{name:"Referências externas",exact:true}).click();
  await expect(page.getByText(/publicação das séries depende da validação da licença/)).toBeVisible();
  await expect(page.getByText(/cobertura cambial validada/)).toBeVisible();
  await captura(page,"referencias-bloqueadas");
});
test("cliente conectado: token, filtros contratados, cursor assinado e histórico",async({page})=>{
  await base(page,true);const urls:URL[]=[];
  await page.route("**/api/market/intelligence/**",r=>{
    expect(r.request().headers().authorization).toBe("Bearer fixture-A");
    const url=new URL(r.request().url());urls.push(url);
    const perspectiva=url.searchParams.get("perspectiva") as Perspectiva;
    if (url.pathname.includes("/history/")) {
      const id=decodeURIComponent(url.pathname.split("/series/")[1].split("/history/")[0]);
      return r.fulfill({json:historicoDemo(perspectiva,"disponivel",id)});
    }
    const dados=indicadoresDemo(perspectiva);
    return r.fulfill({json:url.searchParams.has("cursor") ? {...dados,resultados:dados.resultados.slice(1)} : {...dados,resultados:dados.resultados.slice(0,1),proximo_cursor:"opaco:assinado+cursor="}});
  });
  await page.goto(rota);await expect(page.getByRole("img",{name:/Histórico de PEAD/})).toBeVisible();
  await page.getByRole("button",{name:"Carregar mais séries"}).click();
  await expect(page.getByLabel("Material",{exact:true}).locator("option")).toHaveCount(4);
  expect(urls.some(u=>u.searchParams.get("cursor")==="opaco:assinado+cursor=")).toBe(true);
  expect(urls.every(u=>[...u.searchParams.keys()].every(k=>["origem","perspectiva","limit","cursor"].includes(k)))).toBe(true);
  await expect(page.getByText("Demonstração: dados fictícios",{exact:true})).toHaveCount(0);
});
test("conectado com MOCK bloqueia valores mesmo com resultados indevidos",async({page})=>{
  await base(page,true);
  await page.route("**/api/market/intelligence/**",r=>r.fulfill({json:{...indicadoresDemo("comprador"),limitacoes:["PROVENIENCIA_REAL_NAO_COMPROVADA"]}}));
  await page.goto(rota);await expect(page.getByText("Aguardando evidência financeira",{exact:true})).toBeVisible();
  await expect(page.getByRole("img",{name:/Histórico/})).toHaveCount(0);
  await expect(page.getByText(/R\$\s*3,15/)).toHaveCount(0);
  await captura(page,"conectado-evidencia-pendente");
});
test("falha de API permanece conectada e permite nova tentativa sem demo",async({page})=>{
  await base(page,true);
  await page.route("**/api/market/intelligence/**",r=>r.fulfill({status:503,json:{codigo:"CONSULTA_INDISPONIVEL"}}));
  await page.goto(rota);await expect(page.getByRole("alert")).toContainText("Não foi possível consultar os indicadores");
  await page.getByRole("button",{name:"Tentar novamente",exact:true}).click();
  await expect(page.getByRole("alert")).toBeVisible();
  await expect(page.getByLabel("Modo de visualização",{exact:true})).toHaveValue("conectado");
  await expect(page.getByText("Demonstração: dados fictícios",{exact:true})).toHaveCount(0);
  await captura(page,"conectado-indisponivel");
});
test("troca de empresa descarta resposta anterior atrasada",async({page})=>{
  await base(page,true);let liberar:()=>void=()=>{};let iniciou=false;
  const pendente=new Promise<void>(r=>{liberar=r;});
  await page.route("**/api/market/intelligence/**",async r=>{
    if (r.request().url().includes("/history/")) return r.fulfill({json:historicoDemo("comprador","disponivel","DEMO-ZW-PEAD")});
    const dados:Indicadores=indicadoresDemo("comprador");
    if (r.request().headers().authorization?.includes("fixture-A")) {
      iniciou=true;await pendente;dados.resultados[0].material="EMPRESA ANTIGA";
    } else dados.resultados[0].material="EMPRESA NOVA";
    return r.fulfill({json:dados}).catch(()=>undefined);
  });
  await page.goto(rota);await expect.poll(()=>iniciou).toBe(true);
  await page.evaluate(()=>{localStorage.setItem("zenwaste.auth-token","fixture-B");window.dispatchEvent(new Event("zenwaste:sessao-alterada"));});
  await expect(page.getByRole("heading",{name:"EMPRESA NOVA",exact:true})).toBeVisible();
  liberar();
  await expect(page.getByText("EMPRESA ANTIGA",{exact:true})).toHaveCount(0);
});
test("histórico esparso desenha uma observação isolada sem inventar ligação",async({page})=>{
  await base(page,true);
  await page.route("**/api/market/intelligence/**",r=>{
    if (!r.request().url().includes("/history/")) return r.fulfill({json:indicadoresDemo("comprador")});
    const h=historicoDemo("comprador","disponivel","DEMO-ZW-PEAD");
    h.historico=h.historico.map((p,i)=>({...p,operacoes:i===89?1:0,media:i===89?"3.15":null,mediana:i===89?"3.15":null,volume:i===89?"100":null}));
    return r.fulfill({json:h});
  });
  await page.goto(rota);
  await expect(page.locator(".recharts-line-dot")).toHaveCount(1);
  await expect.poll(()=>page.locator(".recharts-line-dot").evaluate(el=>getComputedStyle(el).fill===getComputedStyle(el).stroke)).toBe(true);
});
