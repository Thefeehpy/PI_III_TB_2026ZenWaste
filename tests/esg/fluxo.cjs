// Todas as chamadas de API são redirecionadas ao LiveServer de teste.
const { chromium } = require('@playwright/test');
const fs = require('fs');
const assert = require('assert');
const os = require('os');
const path = require('path');
const { spawnSync } = require('child_process');

(async () => {
  if (!process.env.ZEN_ESG_API_TESTE || !process.env.ZEN_ESG_TOKEN_TESTE || !process.env.ZENWASTE_DB_NAME?.startsWith('test_zenwaste_fretes_')) {
    throw new Error('A verificação exige servidor e banco PostgreSQL descartável.');
  }
  const chromeWindows = 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe';
  const executablePath = process.env.ZEN_ESG_CHROME || (fs.existsSync(chromeWindows) ? chromeWindows : undefined);
  const browser = await chromium.launch({ headless: true, executablePath });
  try {
    const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
    await page.addInitScript(token => localStorage.setItem('zenwaste.auth-token', token), process.env.ZEN_ESG_TOKEN_TESTE);
    await page.route('**/api/**', route => {
      const original = new URL(route.request().url());
      const teste = new URL(original.pathname + original.search, process.env.ZEN_ESG_API_TESTE);
      return route.continue({ url: teste.toString() });
    });
    await page.goto('http://127.0.0.1:8080/dashboard/esg', { waitUntil: 'domcontentloaded', timeout: 90000 });
    await page.getByRole('heading', { name: 'Relatório ambiental' }).waitFor({ timeout: 60000 });
    await page.getByRole('button', { name: 'Novo registro' }).click();
    await page.getByLabel('Produto do estoque').selectOption({ label: 'Papelão E2E · Papel' });
    await page.getByLabel('Data do reaproveitamento').fill('2026-11-15');
    await page.getByLabel('Quantidade reaproveitada (kg)').fill('2000');
    await page.getByLabel('Destino', { exact: true }).fill('Recicladora de teste');
    await page.getByLabel('Referência do comprovante').fill('DOC-E2E');
    await page.getByLabel('Fator de emissão evitada').fill('0.5');
    await page.getByLabel('Fonte do fator', { exact: true }).fill('Fonte evitado E2E');
    await page.getByLabel('Distância percorrida (km)').fill('50');
    await page.getByLabel('Fator de transporte', { exact: true }).fill('0.2');
    await page.getByLabel('Fonte do fator de transporte').fill('Fonte transporte E2E');
    await page.getByRole('button', { name: 'Salvar registro' }).click();
    await page.getByText('1.000 kg CO₂e', { exact: true }).waitFor();
    await page.getByText('20 kg CO₂e', { exact: true }).waitFor();
    await page.reload({ waitUntil: 'domcontentloaded' });
    await page.getByText('DOC-E2E', { exact: false }).waitFor();
    await page.getByRole('button', { name: 'Editar Papelão E2E' }).click();
    await page.getByLabel('Quantidade reaproveitada (kg)').fill('1000');
    await page.getByRole('button', { name: 'Salvar registro' }).click();
    await page.getByText('500 kg CO₂e', { exact: true }).waitFor();
    const [download] = await Promise.all([page.waitForEvent('download'), page.getByRole('button', { name: 'CSV', exact: true }).click()]);
    const csv = fs.readFileSync(await download.path(), 'utf8');
    assert(csv.includes('DOC-E2E') && csv.includes('Fonte evitado E2E') && csv.includes('Fonte transporte E2E'));
    if (process.env.ZEN_ESG_SCREENSHOT) await page.screenshot({ path: process.env.ZEN_ESG_SCREENSHOT, fullPage: true });
    await page.emulateMedia({ media: 'print' });
    const pdf = await page.pdf({ format: 'A4', printBackground: true });
    assert(pdf.subarray(0, 5).toString() === '%PDF-' && pdf.length > 5000);
    const pdftotextWindows = 'C:\\Program Files\\Git\\mingw64\\bin\\pdftotext.exe';
    const pdftotext = process.env.ZEN_ESG_PDFTOTEXT || (fs.existsSync(pdftotextWindows) ? pdftotextWindows : null);
    if (pdftotext) {
      const diretorio = fs.mkdtempSync(path.join(os.tmpdir(), 'zenwaste-esg-pdf-'));
      const arquivo = path.join(diretorio, 'relatorio.pdf');
      try {
        fs.writeFileSync(arquivo, pdf);
        const leitura = spawnSync(pdftotext, ['-enc', 'UTF-8', arquivo, '-']);
        assert.strictEqual(leitura.status, 0, `Não foi possível ler o PDF gerado: ${leitura.stderr?.toString()}`);
        const texto = leitura.stdout.toString('utf8');
        for (const trecho of ['Papelão E2E', 'DOC-E2E', 'Fonte evitado E2E', 'Fonte transporte E2E']) assert(texto.includes(trecho), `Ausente no PDF: ${trecho}`);
      } finally {
        fs.unlinkSync(arquivo);
        fs.rmdirSync(diretorio);
      }
    }
    await page.emulateMedia({ media: 'screen' });
    await page.setViewportSize({ width: 390, height: 844 });
    const dimensoes = await page.evaluate(() => ({ largura: document.documentElement.clientWidth, conteudo: document.documentElement.scrollWidth }));
    assert(dimensoes.conteudo <= dimensoes.largura + 1, `Rolagem horizontal indevida: ${JSON.stringify(dimensoes)}`);
    page.once('dialog', dialog => dialog.accept());
    await page.getByRole('button', { name: 'Excluir Papelão E2E' }).click();
    await page.getByText('Nenhum registro para o período selecionado.', { exact: false }).waitFor();
    console.log('Navegador: criação, persistência, edição, cálculos, CSV, PDF, tela móvel e exclusão verificados em banco descartável.');
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
