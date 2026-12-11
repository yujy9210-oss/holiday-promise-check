// Render the dashboard in headless Chromium: node tools/dashboard_shot.js OUT.png [scale] [url]
// Prints the page height, console errors and every figure shown on the page (elements with data-v) as JSON.
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch(); const p = await b.newPage({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: Number(process.argv[3] || 1) });
  const errs = []; p.on('console', m => { if (m.type() === 'error') errs.push(m.text()); }); p.on('pageerror', e => errs.push(String(e)));
  await p.goto(process.argv[4] || 'http://localhost:8090/'); await p.waitForSelector('body[data-ready="1"]', { timeout: 120000 });
  await p.screenshot({ path: process.argv[2], fullPage: true });
  const vals = await p.$$eval('[data-v]', els => Object.fromEntries(els.map(e => [e.dataset.v, e.textContent.trim()])));
  const h = await p.evaluate(() => document.documentElement.scrollHeight);
  console.log(JSON.stringify({ height: h, errs, vals }, null, 1)); await b.close();
})();
