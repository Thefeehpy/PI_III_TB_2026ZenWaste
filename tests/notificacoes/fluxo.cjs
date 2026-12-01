const { chromium } = require('@playwright/test');
const fs = require('fs');
const assert = require('assert');

(async () => {
  if (!process.env.ZEN_NOTIF_API_TESTE || !process.env.ZEN_NOTIF_VENDEDORA || !process.env.ZENWASTE_DB_NAME?.startsWith('test_zenwaste_fretes_')) throw new Error('Banco descartável obrigatório');
  const chrome = 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe';
  const browser = await chromium.launch({ headless: true, executablePath: fs.existsSync(chrome) ? chrome : undefined });
  try {
    async function pagina(token) {
      const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
      await page.addInitScript(t => localStorage.setItem('zenwaste.auth-token', t), token);
      await page.route('**/api/**', route => {
        const original = new URL(route.request().url());
        return route.continue({ url: new URL(original.pathname + original.search, process.env.ZEN_NOTIF_API_TESTE).toString() });
      });
      return page;
    }
    const seller = await pagina(process.env.ZEN_NOTIF_VENDEDORA);
    await seller.goto('http://127.0.0.1:8080/dashboard/notifications', { waitUntil: 'domcontentloaded', timeout: 90000 });
    await seller.getByRole('heading', { name: 'Notificações', exact: true }).waitFor({ timeout: 60000 });
    await seller.getByText('2 não lidas', { exact: false }).waitFor();
    await seller.getByText('Pagamento de teste').waitFor();
    await seller.getByText('2,5 kg').first().waitFor();
    await seller.getByText('R$ 31,25').first().waitFor();
    await seller.getByRole('button', { name: 'Marcar como lida' }).first().click();
    await seller.getByText('1 não lida', { exact: false }).waitFor();
    await seller.reload({ waitUntil: 'domcontentloaded' });
    await seller.getByText('1 não lida', { exact: false }).waitFor();
    await seller.getByRole('button', { name: 'Marcar como não lida' }).click();
    await seller.getByText('2 não lidas', { exact: false }).waitFor();
    await seller.getByRole('button', { name: 'Marcar todas como lidas' }).click();
    await seller.getByText('0 não lidas', { exact: false }).waitFor();
    await seller.setViewportSize({ width: 390, height: 844 });
    const tamanho = await seller.evaluate(() => ({ viewport: document.documentElement.clientWidth, conteudo: document.documentElement.scrollWidth }));
    assert(tamanho.conteudo <= tamanho.viewport + 1, `Rolagem horizontal: ${JSON.stringify(tamanho)}`);
    const buyer = await pagina(process.env.ZEN_NOTIF_COMPRADORA);
    await buyer.goto('http://127.0.0.1:8080/dashboard/notifications', { waitUntil: 'domcontentloaded', timeout: 90000 });
    await buyer.getByText('Nenhuma notificação nesta página').waitFor({ timeout: 60000 });
    console.log('Central: detalhes, leitura, persistência, leitura em lote, celular e isolamento verificados.');
  } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exitCode = 1; });
