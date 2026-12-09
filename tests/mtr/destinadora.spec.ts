import { test, expect } from "@playwright/test";

test("primeiro MTR abre, conecta e continua a preparação sem vínculo prévio", async ({ page }) => {
  const acoes: string[] = []; const erros: string[] = [];
  page.on("pageerror", e => erros.push(e.message));
  const conexao = { id: 'c1', unidade: 99001, estado: 'VERIFICADA', verificada_em: '2026-12-08T12:00:00Z', autoriza_emissao: false };
  let conectado = false;
  const r = { id: 'r1', tipo: 'HOMOLOGACAO_INDEPENDENTE', ambiente: 'HOMOLOGACAO', frete_id: null,
    empresa: { id: 1, cnpj: '00000000000001', razao_social: 'Empresa fictícia' }, versao: 1, estado: 'RASCUNHO', criado_em: '2026-12-08T12:00:00Z',
    dados: { gerador_cnpj: '00000000000001', transportador_cnpj: '00000000000001', destinador_cnpj: '00000000000001' },
    contexto: { dados_simulados: false, descricoes: {}, fonte_catalogo: '', evidencia_participantes: '', evidencia_classificacao: '', licencas_ficticias_homologacao: false },
    revisao: null, despacho: null, eventos: [], documento: { disponivel: false, motivo: 'Ainda não emitido.' }, emissao_real_habilitada: false };
  await page.route('**/*', async route => {
    const req = route.request(); const url = new URL(req.url());
    if (!['127.0.0.1', 'localhost'].includes(url.hostname)) return route.abort();
    if (url.pathname === '/__mtr_primeiro_mock') return route.fulfill({ contentType: 'text/html', body: '<html><body><div id="root"></div><script type="module">import R from "/@react-refresh";R.injectIntoGlobalHook(window);window.$RefreshReg$=()=>{};window.$RefreshSig$=()=>t=>t;window.__vite_plugin_react_preamble_installed__=true;import("/tests/mtr/destinadora-harness.tsx");</script></body></html>' });
    if (!url.pathname.startsWith('/api/')) return route.continue();
    let data: unknown;
    if (req.method() !== 'GET') acoes.push(`${req.method()} ${url.pathname}`);
    if (url.pathname.endsWith('/perfis-ambientais/')) data = { ambiente: 'HOMOLOGACAO', unidades: [], preparacao_geradora_disponivel: true, autoriza_envio: false };
    else if (url.pathname.endsWith('/conexao/')) {
      if (req.method() === 'POST') { conectado = true; data = conexao; }
      else data = { disponivel: true, ambiente: 'HOMOLOGACAO', conexoes: conectado ? [conexao, { ...conexao, id: 'c2', unidade: 99002 }] : [], autoriza_emissao: false };
    } else if (url.pathname.endsWith('/painel/')) data = { resultados: [], contagens: { aguardando_pagamento: 0, aguardando_emissao: 0, rascunhos: 0, historico: 0 }, paginacao: { pagina: 1, total_paginas: 1, tamanho_pagina: 10, total: 0 } };
    else if (url.pathname.endsWith('/fichas-residuos/')) data = { resultados: [] };
    else if (url.pathname.endsWith('/catalogos/')) data = { ambiente: 'MOCK', aprovado_ambientalmente: false, residuos: [], unidades: [], tratamentos: [], estados: [], acondicionamentos: [], classes: [], fonte: 'Fixture do teste', referencia_operador: { registros: 0, origem: 'TESTE', sha256: 'a'.repeat(64) }, simulado: true };
    else if (url.pathname.endsWith('/rascunhos/') && req.method() === 'POST') {
      expect(req.postDataJSON()).toEqual({ tipo: 'HOMOLOGACAO_INDEPENDENTE', finalidade: 'ENVIO_SIGOR_HML', unidade_geradora: 99001 }); data = r;
    } else if (url.pathname.endsWith('/validar/')) data = { valido: false, pendencias: {} };
    else if (url.pathname.endsWith('/r1/')) data = r;
    else throw new Error(`Requisição inesperada no teste: ${req.method()} ${url.pathname}`);
    return route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(data) });
  });
  await page.goto('/__mtr_primeiro_mock');
  await expect(page.getByRole('button', { name: 'Novo MTR para enviar ao SIGOR' })).toBeVisible();
  await page.getByRole('button', { name: 'Conexão SIGOR', exact: true }).click();
  await page.getByLabel('CPF ou CNPJ de acesso ao SIGOR').fill('00000000000001');
  await page.getByLabel('Senha do SIGOR').fill('SENHA-FICTICIA');
  await page.getByLabel('Código da unidade').fill('99001');
  await page.getByRole('button', { name: 'Verificar e conectar' }).click();
  await expect(page.getByLabel('Senha do SIGOR')).toHaveValue('');
  await page.getByRole('button', { name: 'Continuar no MTR' }).click();
  await expect(page.getByLabel('Unidade geradora do novo MTR')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Novo MTR para enviar ao SIGOR' })).toBeDisabled();
  await page.getByLabel('Unidade geradora do novo MTR').selectOption('99001');
  await page.getByRole('button', { name: 'Novo MTR para enviar ao SIGOR' }).click();
  await page.getByRole('button', { name: 'Continuar para dados ambientais' }).click();
  await expect(page.getByRole('heading', { name: 'Complete os dados ambientais' })).toBeVisible();
  await page.getByRole('button', { name: 'Usar dados fictícios' }).click();
  await expect(page.getByLabel('Quantidade expedida · decimal, sem conversão automática')).toHaveValue('2.000');
  await expect(page.getByText(/Este exemplo contém códigos fictícios/)).toBeVisible();
  await page.getByRole('button', { name: 'Remover códigos fictícios' }).click();
  await expect(page.getByRole('combobox', { name: /Código do resíduo/ })).toHaveValue('');
  expect(acoes).toEqual(['POST /api/mtr/sigor/conexao/', 'POST /api/mtr/rascunhos/']);
  expect(erros).toEqual([]);
});

for (const viewport of [{ width: 1440, height: 1050 }, { width: 390, height: 844 }]) {
  test(`destinadora consulta, confere, revisa e recebe em MOCK ${viewport.width}px`, async ({ page }, info) => {
    await page.setViewportSize(viewport);
    const erros: string[] = []; const acoes: string[] = [];
    page.on("pageerror", e => erros.push(e.message));
    const parceiro = { nome: "Empresa fictícia", documento: "00000000000001", unidade: 99001 };
    let r = {
      id: "f97ca35c-43d1-4214-a1c4-f67ca26e9c61", numero: "123456789", unidade: 99001, ambiente: "HOMOLOGACAO", versao: 1,
      estado: "AGUARDANDO_CONFERENCIA", original_sha256: "a".repeat(64), original: {
        numero: "123456789", geradora: parceiro, transportadora: { ...parceiro, nome: "Transportadora fictícia" }, destinadora: parceiro,
        situacao: "Ativo", data_emissao: 100000, motorista: "Motorista fictício", placa: "ABC1D23",
        residuos: ["010101", "010102"].map((codigo, indice) => ({ indice, resCodigoIbama: codigo, descricao: indice ? "Papel e papelão" : "Plástico industrial",
          marQuantidade: "5.125", marQuantidadeRecebida: null, uniCodigo: 3, uniDescricao: "Tonelada", traCodigo: 4, traDescricao: "Tratamento original",
          tieCodigo: 1, tieDescricao: "Sólido", tiaCodigo: 21, tiaDescricao: "Caixa", claCodigo: 1, claDescricao: "Classe de teste" })),
      }, dados: {} as Record<string, unknown>, revisao_sha256: "", revisao: {}, tentativas: 0,
      resultado: {} as Record<string, unknown>, autorizado_projeto: false, editavel: true, historico: [] as Record<string, unknown>[],
    };
    await page.route("**/*", async route => {
      const req = route.request(); const url = new URL(req.url());
      if (!['127.0.0.1', 'localhost'].includes(url.hostname)) return route.abort();
      if (url.pathname === '/__mtr_destinadora_mock') return route.fulfill({ contentType: 'text/html', body: '<html><body><div id="root"></div><script type="module">import R from "/@react-refresh";R.injectIntoGlobalHook(window);window.$RefreshReg$=()=>{};window.$RefreshSig$=()=>t=>t;window.__vite_plugin_react_preamble_installed__=true;import("/tests/mtr/destinadora-harness.tsx");</script></body></html>' });
      if (!url.pathname.startsWith('/api/')) return route.continue();
      let data: unknown = {};
      if (url.pathname.endsWith('/perfis-ambientais/')) data = { ambiente: 'HOMOLOGACAO', unidades: [{ vinculo_id: 'v1', unidade: 99001, papel: 'DESTINADOR' }] };
      else if (url.pathname.endsWith('/conexao/')) data = { disponivel: true, ambiente: 'HOMOLOGACAO', conexoes: [{ id: 'c1', unidade: 99001, estado: 'VERIFICADA', verificada_em: new Date().toISOString(), autoriza_emissao: false }], autoriza_emissao: false };
      else if (url.pathname.endsWith('/tratamentos/')) data = { itens: [{ codigo: 4, descricao: 'Tratamento original' }, { codigo: 17, descricao: 'Reciclagem · catálogo de teste' }] };
      else if (url.pathname.endsWith('/sessoes-operador/')) data = { token_operador: 'ATOR-FICTICIO', operador: { nome: 'Pessoa Fictícia', id: 1, verificado_homologacao: true }, validade_segundos: 900, emissao_real_habilitada: false };
      else if (url.pathname.endsWith('/recebimentos/')) data = { resultados: [r], conhecidos: [] };
      else if (url.pathname.endsWith('/consultar/')) { acoes.push('consultar'); data = r; }
      else if (url.pathname.includes('/recebimentos/')) {
        if (req.method() !== 'GET' && req.method() !== 'OPTIONS') {
          const entrada = req.postDataJSON(); const acao = req.method() === 'PATCH' ? 'salvar' : url.pathname.split('/').filter(Boolean).at(-1)!;
          acoes.push(acao);
          if (acao === 'salvar') r = { ...r, versao: 2, estado: 'EM_CONFERENCIA', dados: entrada.dados };
          if (acao === 'revisar') r = { ...r, estado: 'VALIDADO', revisao_sha256: 'b'.repeat(64) };
          if (acao === 'preparar') r = { ...r, estado: 'AGUARDANDO_AUTORIZACAO' };
          if (acao === 'enviar') r = { ...r, estado: 'SIMULADO', tentativas: 1, editavel: false, resultado: { origem: 'MOCK', confirmado_sigor: false } };
          r.historico.push({ id: String(r.historico.length + 1), acao: acao.toUpperCase(), criado_em: new Date().toISOString(), detalhes: {} });
        }
        data = r;
      }
      return route.fulfill({ status: 200, contentType: 'application/json', headers: {
        'Access-Control-Allow-Origin': '*', 'Access-Control-Allow-Headers': '*', 'Access-Control-Allow-Methods': 'GET,POST,PATCH,OPTIONS',
      }, body: JSON.stringify(data) });
    });
    await page.goto('/__mtr_destinadora_mock', { waitUntil: 'domcontentloaded' });
    await page.getByLabel('Número do MTR').fill('123456789');
    await page.getByRole('button', { name: 'Consultar no SIGOR' }).click();
    await expect(page.getByRole('heading', { name: 'Conferir recebimento · MTR 123456789' })).toBeVisible();
    await page.getByLabel('Usuário pessoal').fill('operador-ficticio');
    await page.getByLabel('Senha pessoal').fill('SENHA-FICTICIA');
    await page.getByRole('button', { name: 'Entrar como operador', exact: true }).click();
    const residuo = page.getByRole('region', { name: 'Resíduo 010101' });
    await residuo.getByLabel(/Quantidade recebida/).fill('4');
    await expect(residuo.getByLabel(/Justificativa/)).toHaveAttribute('required', '');
    await residuo.getByLabel(/Justificativa/).fill('Diferença fictícia de pesagem');
    await residuo.getByLabel('Tratamento no recebimento').selectOption('17');
    await page.getByRole('button', { name: 'Salvar conferência' }).click();
    await page.getByRole('button', { name: 'Revisar recebimento' }).click();
    const revisao = page.getByRole('region', { name: 'Revisão do recebimento' });
    await revisao.getByRole('checkbox').check();
    await revisao.getByRole('button', { name: 'Registrar revisão' }).click();
    await page.getByRole('button', { name: 'Registrar intenção · sem enviar' }).click();
    await expect(page.getByRole('button', { name: 'Confirmar recebimento no SIGOR' })).toBeDisabled();
    expect(acoes).toEqual(['consultar', 'salvar', 'revisar', 'preparar']);
    await page.screenshot({ path: info.outputPath(`destinadora-preparada-${viewport.width}.png`), fullPage: true });
    r.autorizado_projeto = true;
    await page.getByRole('button', { name: 'Atualizar resultado', exact: true }).click();
    await page.getByLabel('Autorizo um único envio do recebimento ao SIGOR de homologação.').check();
    page.once('dialog', dialog => dialog.accept());
    await page.getByRole('button', { name: 'Confirmar recebimento no SIGOR' }).click();
    await expect(page.getByText('Origem: Simulação MOCK · sem confirmação governamental')).toBeVisible();
    await expect(page.getByLabel('Motorista', { exact: true })).toBeDisabled();
    expect(acoes.filter(x => x === 'enviar')).toHaveLength(1);
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
    await page.screenshot({ path: info.outputPath(`destinadora-mock-${viewport.width}.png`), fullPage: true });
    expect(erros).toEqual([]);
  });
}


test("retirada paga abre pedido e preenche ficha sem transmitir", async ({ page }) => {
  const acoes: string[] = [];
  const erros: string[] = [];
  page.on("pageerror", e => erros.push(e.message));
  const r = { id: "r-pickup", tipo: "HOMOLOGACAO_PEDIDO", ambiente: "HOMOLOGACAO", frete_id: "f-pickup", unidade_negociada: "kg",
    empresa: { id: 1, cnpj: "00000000000001", razao_social: "Empresa fictícia" }, versao: 1, estado: "RASCUNHO", criado_em: "2026-12-09T10:00:00Z",
    dados: { gerador_cnpj: "00000000000001", transportador_cnpj: "00000000000002", destinador_cnpj: "", marQuantidade: "876" },
    contexto: { dados_simulados: false, descricoes: {}, fonte_catalogo: "", evidencia_participantes: "", evidencia_classificacao: "", licencas_ficticias_homologacao: false },
    revisao: null, despacho: null, eventos: [], documento: { disponivel: false, motivo: "Ainda não emitido." }, emissao_real_habilitada: false };
  await page.route("**/*", async route => {
    const req = route.request(); const u = new URL(req.url());
    if (!["127.0.0.1", "localhost"].includes(u.hostname)) return route.abort();
    if (u.pathname === "/__mtr_retirada_mock") return route.fulfill({ contentType: "text/html", body: '<html><body><div id="root"></div><script type="module">import R from "/@react-refresh";R.injectIntoGlobalHook(window);window.$RefreshReg$=()=>{};window.$RefreshSig$=()=>t=>t;window.__vite_plugin_react_preamble_installed__=true;import("/tests/mtr/destinadora-harness.tsx");</script></body></html>' });
    if (!u.pathname.startsWith("/api/")) return route.continue();
    if (req.method() !== "GET") acoes.push(`${req.method()} ${u.pathname}`);
    let data: unknown;
    if (u.pathname.endsWith("/perfis-ambientais/")) data = { ambiente: "HOMOLOGACAO", unidades: [], preparacao_geradora_disponivel: true, autoriza_envio: false };
    else if (u.pathname.endsWith("/conexao/")) data = { disponivel: true, ambiente: "HOMOLOGACAO", conexoes: [], autoriza_emissao: false };
    else if (u.pathname.endsWith("/painel/")) data = { resultados: [{ id: "p1", pedido_id: "p1", retirada_propria: true, rascunho_id: null, frete_id: null, versao: null, referencia: "ZW-TESTE-MADEIRA", material: "Madeira", quantidade: "876", unidade: "kg", compradora: "Compradora fictícia", transportadora: null, situacao: "aguardando_emissao", processamento: "PEDIDO_PAGO", simulado: false, emissao_oficial: false, pode_excluir: false, atualizado_em: r.criado_em }], contagens: { aguardando_pagamento: 0, aguardando_emissao: 1, rascunhos: 0, historico: 0 }, paginacao: { pagina: 1, total_paginas: 1, tamanho_pagina: 10, total: 1 } };
    else if (u.pathname.endsWith("/preparar-retirada/")) { expect(req.postDataJSON()).toEqual({}); data = r; }
    else if (u.pathname.endsWith("/f-pickup/")) data = { id: "f-pickup", material: "Madeira", quantidade: "876", unidade: "kg", origem: "Origem de teste", destino: "Destino a confirmar", cliente: "Compradora fictícia", modalidade: "retirada_cliente" };
    else if (u.pathname.endsWith("/catalogos/")) data = { ambiente: "MOCK", aprovado_ambientalmente: false, residuos: [], unidades: [], tratamentos: [], estados: [], acondicionamentos: [], classes: [], fonte: "Fixture do teste", referencia_operador: { registros: 0, origem: "TESTE", sha256: "a".repeat(64) }, simulado: true };
    else if (u.pathname.endsWith("/fichas-residuos/")) data = { resultados: [{ id: 1, nome: "Madeira conferida de teste", dados: { resCodigoIbama: "010101", origem_codigo: "referencia_operador_homologacao", uniCodigo: "3", traCodigo: "4", tieCodigo: "4", tiaCodigo: "26", claCodigo: "42" }, descricoes: { uniCodigo: "Quilograma", traCodigo: "Tratamento declarado de teste", tieCodigo: "Estado declarado de teste", tiaCodigo: "Embalagem declarada de teste", claCodigo: "Classe declarada de teste" }, fonte_catalogo: "Referencia fictícia exclusiva deste teste de interface", evidencia_classificacao: "b".repeat(64) }] };
    else if (u.pathname.endsWith("/r-pickup/")) data = r;
    else if (u.pathname.endsWith("/validacao/")) data = { valido_para_preparacao: false, pendencias: {}, emissao_real_habilitada: false, habilitacao_governamental_automatica: false, avisos: [] };
    else throw new Error(`Requisição inesperada: ${req.method()} ${u.pathname}`);
    return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(data) });
  });
  await page.goto("/__mtr_retirada_mock");
  await page.getByRole("button", { name: "Preparar MTR da retirada" }).click();
  await page.getByRole("button", { name: "Continuar para dados ambientais" }).click();
  await expect(page.getByRole("heading", { name: "Complete os dados ambientais" })).toBeVisible();
  await page.getByLabel(/Tipo de res.*ficha da empresa/).selectOption("1");
  await expect(page.getByLabel(/Quantidade expedida/)).toHaveValue("876");
  await expect(page.getByText("Tratamento declarado de teste", { exact: true }).first()).toBeAttached();
  expect(acoes).toEqual(["POST /api/mtr/pedidos/p1/preparar-retirada/"]);
  expect(erros).toEqual([]);
});
