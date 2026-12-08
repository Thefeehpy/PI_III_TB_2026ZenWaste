import { test, expect } from "@playwright/test";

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
