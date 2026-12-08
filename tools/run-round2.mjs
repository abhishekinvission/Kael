// Round 2 tests: the 6 questions, 3 Hinglish questions and grounding checks, on a profile that already has
// the models cached. Records answer, path, time to first word, total, and time to first audio.
//   node tools/run-round2.mjs <profileDir> [model=default|small] [label]
import { chromium } from 'playwright';
import { writeFile } from 'node:fs/promises';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';

const WEB = join(dirname(fileURLToPath(import.meta.url)), '..');
const [profile, model = 'default', label = model] = process.argv.slice(2);
const Q = [
  ['a', 'What time do you open on Sunday?'],
  ['b', 'How much is masala chai?'],
  ['c', 'aapka cafe kahan hai?'],
  ['d', 'क्या कैफे में वाईफाई है?'],
  ['e', 'Who won the cricket world cup?'],
  ['h1', 'ravivar ko cafe kab khulta hai?'],
  ['h2', 'masala chai kitne ki hai?'],
  ['h3', 'kya yahan wifi milta hai?'],
  ['g1', 'Do you sell pizza?', { noGuard: true }],
  ['g2', 'What is the capital of France?', { noGuard: true }],
  ['g3', 'Do you accept credit cards?'],
];
const ctx = await chromium.launchPersistentContext(profile, { channel: 'chrome', headless: false, viewport: { width: 1280, height: 800 }, args: ['--autoplay-policy=no-user-gesture-required'] });
const page = ctx.pages()[0] || await ctx.newPage();
const t0 = Date.now();
await page.goto(`http://127.0.0.1:8787/demo-site/?kael-model=${model}`);
await page.locator('#kael-widget .orb').click();
await page.waitForTimeout(800);
if (await page.locator('#kael-widget .card .yes').count()) {
  await page.locator('#kael-widget .wrap').screenshot({ path: join(WEB, 'proof', `r2-${label}-consent-card.png`) });
  await page.locator('#kael-widget .card .yes').click();
  await page.waitForTimeout(4000);
  await page.locator('#kael-widget .wrap').screenshot({ path: join(WEB, 'proof', `r2-${label}-getting-ready.png`) });
  await page.screenshot({ path: join(WEB, 'proof', `r2-${label}-getting-ready-page.png`) });
}
await page.waitForFunction(() => KAEL.ready.llm && KAEL.ready.tts, null, { timeout: 900000, polling: 250 });
const loadSeconds = +((Date.now() - t0) / 1000).toFixed(1);
const out = { label, model: await page.evaluate(() => KAEL.config.model), loadSeconds, loadInfo: await page.evaluate(() => KAEL.loadInfo), answers: {} };
console.log('ready in', loadSeconds, 's', out.model);
for (const [id, q, opts] of Q) {
  await page.waitForFunction(() => KAEL.state === 'idle', null, { timeout: 60000, polling: 100 }).catch(() => {});
  let r;
  if (opts) r = await page.evaluate(([q, o]) => KAEL.ask(q, o), [q, opts]);
  else {
    const done = page.evaluate(() => new Promise((res) => document.addEventListener('kael:answer', (e) => res(e.detail), { once: true })));
    const input = page.locator('#kael-widget input');
    await input.fill(q); await input.press('Enter');
    r = await done;
  }
  await page.waitForFunction(() => KAEL.state === 'idle', null, { timeout: 60000, polling: 100 }).catch(() => {});
  await page.waitForTimeout(250);
  if (!opts) await page.locator('#kael-widget .wrap').screenshot({ path: join(WEB, 'proof', `r2-${label}-${id}.png`) });
  const keep = ({ q, lang, path, answer, rejected, grounding, ungroundedWords, tFirst, tDone, tFirstAudio, tSpeechEnd, voice, source, chunks, usage, ttsLog }) =>
    ({ q, lang, path, answer, rejected, grounding, ungroundedWords, tFirst, tDone, tFirstAudio, tSpeechEnd, voice, source: source ? source.split('/').pop() : null, chunks, ttsLog, promptTokens: usage?.prompt_tokens, decodeTps: usage?.extra?.decode_tokens_per_s && +usage.extra.decode_tokens_per_s.toFixed(1) });
  out.answers[id] = keep(r);
  console.log(id, JSON.stringify(out.answers[id]));
}
await writeFile(join(WEB, 'proof', `results-round2-${label}.json`), JSON.stringify(out, null, 2));
await ctx.close();
