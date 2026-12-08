// Diagnostic: open the demo, load the models, print every KAEL event with a timestamp.
//   node tools/diag.mjs <profileDir> [seconds=300] [extra chrome args...]
import { chromium } from 'playwright';
const [profile, secs = '300', ...extra] = process.argv.slice(2);
const ctx = await chromium.launchPersistentContext(profile, { channel: 'chrome', headless: false, viewport: { width: 1280, height: 800 }, args: ['--autoplay-policy=no-user-gesture-required', ...extra] });
const page = ctx.pages()[0] || await ctx.newPage();
const t0 = Date.now(); const ts = () => ((Date.now() - t0) / 1000).toFixed(1).padStart(6);
page.on('console', (m) => { const t = m.text(); if (!/onnxruntime|content-length/.test(t)) console.log(ts(), 'console', m.type(), t.slice(0, 300)); });
page.on('pageerror', (e) => console.log(ts(), 'pageerror', e.message));
ctx.on('weberror', (e) => console.log(ts(), 'weberror', e.error().message));
page.on('worker', (w) => { console.log(ts(), 'worker', w.url()); w.on('console', (m) => console.log(ts(), 'W', m.type(), m.text().slice(0, 400))); w.on('close', () => console.log(ts(), 'worker closed', w.url())); });
await page.exposeFunction('__ev', (s) => console.log(ts(), s));
await page.addInitScript(() => { let lastP = {}; for (const n of ['progress', 'ready', 'llm-error', 'state', 'answer']) document.addEventListener('kael:' + n, (e) => { const d = e.detail; if (n === 'progress') { const k = d.what; const p = Math.floor((d.progress > 1 ? d.progress / 100 : d.progress) * 10); if (lastP[k] === p) return; lastP[k] = p; } window.__ev(n + ' ' + JSON.stringify(d).slice(0, 300)); }); });
await page.goto('http://127.0.0.1:8787/demo-site/' + (process.env.QS || ''));
await page.evaluate(() => KAEL.open());
await page.waitForTimeout(1000);
await page.evaluate(() => KAEL.loadModels());
await page.waitForFunction(() => KAEL.ready.llm && KAEL.ready.tts, null, { timeout: +secs * 1000 }).catch(() => console.log(ts(), 'TIMEOUT waiting for models', ));
console.log(ts(), 'ready', JSON.stringify(await page.evaluate(() => ({ r: KAEL.ready, li: KAEL.loadInfo }))));
if (process.env.ASK) { const r = await page.evaluate((q) => KAEL.ask(q), process.env.ASK); console.log(ts(), 'ASK', JSON.stringify(r)); await page.waitForTimeout(8000); }
await ctx.close();
