// End-to-end test of the KAEL web demo in real Google Chrome on this machine (Playwright drives the
// installed Chrome, headful, so WebGPU uses the real GPU).
//
//   node tools/serve.mjs . 8787 &
//   node tools/run-tests.mjs <phase> [profileDir]
//
// phase: first   = first visit on a fresh profile: download models, ask a-e, screenshots, audio
//        second  = second visit on the same profile: cached load time, ask a-e again, screen recording
//        nogpu   = Chrome launched with WebGPU turned off: ask (a) through the extractive fallback
//        voice   = speak a question through a fake microphone (macOS `say` audio) to test voice input
// Results go to proof/results-<phase>.json and screenshots to proof/.

import { chromium } from 'playwright';
import { writeFile, mkdir, readdir, rename } from 'node:fs/promises';
import { execSync } from 'node:child_process';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';

const WEB = join(dirname(fileURLToPath(import.meta.url)), '..');
const PROOF = join(WEB, 'proof');
const URL_ = 'http://127.0.0.1:8787/demo-site/';
const phase = process.argv[2] || 'first';
const profile = process.argv[3] || join(process.env.TMPDIR || '/tmp', 'kael-chrome-profile');
await mkdir(PROOF, { recursive: true });

const QUESTIONS = [
  ['a', 'What time do you open on Sunday?'],
  ['b', 'How much is masala chai?'],
  ['c', 'aapka cafe kahan hai?'],
  ['d', 'क्या कैफे में वाईफाई है?'],
  ['e', 'Who won the cricket world cup?'],
];

const args = ['--autoplay-policy=no-user-gesture-required', '--enable-unsafe-webgpu'];
if (phase === 'nogpu') args.splice(1, 1, '--disable-features=WebGPU,WebGPUService', '--disable-gpu');
if (phase === 'voice') args.push('--use-fake-ui-for-media-stream', '--use-fake-device-for-media-stream', `--use-file-for-fake-audio-capture=${join(process.env.TMPDIR || '/tmp', 'kael-voice-q.wav')}`);
const videoDir = join(PROOF, 'video-tmp');
const ctx = await chromium.launchPersistentContext(profile, {
  channel: 'chrome', headless: false, viewport: { width: 1280, height: 800 }, args,
  permissions: ['microphone'],
  ...(phase === 'second' ? { recordVideo: { dir: videoDir, size: { width: 1280, height: 800 } } } : {}),
});
const page = ctx.pages()[0] || await ctx.newPage();
const logs = [];
page.on('console', (m) => { const t = m.text(); if (!/onnxruntime|content-length/.test(t)) logs.push(`${m.type()}: ${t.slice(0, 400)}`); });
page.on('pageerror', (e) => logs.push('pageerror: ' + e.message));

// network accounting: every response, including those fetched inside the workers
const net = {};
const onFinished = async (req) => {
  try {
    const s = await req.sizes();
    const host = new URL(req.url()).host;
    const n = (net[host] ||= { requests: 0, bytes: 0, files: {} });
    n.requests++; n.bytes += s.responseBodySize + s.responseHeadersSize;
    if (s.responseBodySize > 1e6) n.files[(decodeURIComponent(req.url()).match(/filename="([^"]+)"/) || [, req.url().split('?')[0].split('/').slice(-2).join('/')])[1]] = +(s.responseBodySize / 1048576).toFixed(1);
  } catch {}
};
ctx.on('requestfinished', onFinished);

const shot = async (name, el) => { const p = join(PROOF, name + '.png'); await (el ? el.screenshot({ path: p }) : page.screenshot({ path: p })); return name + '.png'; };
const orbEl = () => page.locator('#kael-widget .orb');
const panelEl = () => page.locator('#kael-widget .wrap');
const mb = (x) => +(x / 1048576).toFixed(1);

async function memory() {
  const heap = await page.evaluate(() => performance.memory ? { usedJSHeapMB: +(performance.memory.usedJSHeapSize / 1048576).toFixed(1) } : {});
  // RSS of this Chrome instance's processes, by type (the renderer holds the page and its workers; the GPU process holds WebGPU buffers)
  const out = execSync(`ps -axo rss=,command= | grep -F -- "${profile}" | grep -v grep || true`).toString();
  const byType = {};
  for (const line of out.trim().split('\n').filter(Boolean)) {
    const rss = parseInt(line.trim().split(/\s+/)[0], 10) * 1024;
    const type = (line.match(/--type=([\w-]+)/) || [, 'browser'])[1] + (/--utility-sub-type=([\w.]+)/.test(line) ? ':' + line.match(/--utility-sub-type=([\w.]+)/)[1].split('.').pop() : '');
    byType[type] = (byType[type] || 0) + rss;
  }
  for (const k in byType) byType[k] = mb(byType[k]);
  const total = Object.values(byType).reduce((a, b) => a + b, 0);
  return { ...heap, rssMBByProcessType: byType, rssMBTotal: +total.toFixed(1) };
}

async function waitIdle(timeout = 60000) {
  await page.waitForFunction(() => window.KAEL && KAEL.state === 'idle', null, { timeout, polling: 100 }).catch(() => {});
}

async function askViaUI(id, q, { screenshots = false, opts } = {}) {
  await waitIdle();
  if (opts) { // API path (used for the extra "no guard" test)
    const r = await page.evaluate(([q, o]) => KAEL.ask(q, o), [q, opts]);
    await waitIdle(90000);
    return r;
  }
  const done = page.evaluate(() => new Promise((res) => document.addEventListener('kael:answer', (e) => res(e.detail), { once: true })));
  const sawSpeaking = page.evaluate(() => new Promise((res) => { const f = (e) => { if (e.detail.state === 'speaking') { document.removeEventListener('kael:state', f); res(true); } }; document.addEventListener('kael:state', f); setTimeout(() => res(false), 120000); }));
  const input = page.locator('#kael-widget input');
  await input.fill(q);
  await input.press('Enter');
  if (screenshots && id === 'a') { await page.waitForTimeout(60); await shot('orb-thinking', orbEl()); }
  const r = await done;
  if (screenshots && id === 'b') { if (await sawSpeaking) { await shot('orb-speaking', orbEl()); await shot('state-speaking-panel', panelEl()); } }
  await waitIdle(90000);
  await page.waitForTimeout(300);
  if (screenshots) r.screenshot = await shot(`answer-${phase}-${id}`, panelEl());
  return r;
}

await page.exposeFunction('__kaelEv', (s) => console.log(new Date().toISOString().slice(11, 19), s));
await page.addInitScript(() => { const last = {}; for (const n of ['progress', 'ready', 'llm-error']) document.addEventListener('kael:' + n, (e) => { const d = e.detail; if (n === 'progress') { const p = Math.floor((d.progress > 1 ? d.progress / 100 : d.progress) * 4); if (last[d.what] === p) return; last[d.what] = p; } window.__kaelEv(n + ' ' + JSON.stringify(d).slice(0, 200)); }); });
const result = { phase, chrome: ctx.browser()?.version() || '', startedAt: new Date().toISOString(), profile };
const tNav = Date.now();
await page.goto(URL_, { waitUntil: 'load' });
result.env = await page.evaluate(async () => {
  const a = await navigator.gpu?.requestAdapter?.().catch(() => null);
  return { userAgent: navigator.userAgent, webgpu: !!a, gpu: a ? `${a.info?.vendor} ${a.info?.architecture}` : null, shaderF16: a ? a.features.has('shader-f16') : null, deviceMemoryGB: navigator.deviceMemory, storage: await navigator.storage.estimate() };
});
result.storageBeforeMB = mb(result.env.storage.usage);
console.log(phase, 'env', JSON.stringify(result.env));

if (phase === 'first') {
  await page.waitForTimeout(800);
  await shot('orb-idle', orbEl());
  await shot('page-with-orb');
  await orbEl().click();
  await page.waitForTimeout(1200);
  await shot('consent-card', panelEl());
  // a quick answer before any download (extractive path, shows the site works immediately)
  result.beforeDownload = await askViaUI('pre', 'How much is masala chai?', {});
  const tLoad = Date.now();
  await page.locator('#kael-widget .card .yes').click();
  let progShot = false;
  page.on('console', () => {});
  const ready = page.evaluate(() => new Promise((res) => { const got = {}; const f = (e) => { got[e.detail.what] = e.detail; if (got.llm && got.tts) res(got); }; document.addEventListener('kael:ready', f); document.addEventListener('kael:llm-error', (e) => res({ error: e.detail })); }));
  const prog = setInterval(async () => { if (!progShot) { const p = await page.evaluate(() => document.querySelector('#kael-widget').shadowRoot.querySelector('.bar i')?.style.width || '').catch(() => ''); if (parseInt(p) > 20) { progShot = true; await shot('download-progress', panelEl()).catch(() => {}); } } }, 2000);
  result.ready = await ready;
  clearInterval(prog);
  result.firstLoadSeconds = +((Date.now() - tLoad) / 1000).toFixed(1);
  result.storageAfterMB = mb((await page.evaluate(() => navigator.storage.estimate())).usage);
  result.answers = {};
  for (const [id, q] of QUESTIONS) { result.answers[id] = await askViaUI(id, q, { screenshots: true }); console.log(id, JSON.stringify(result.answers[id])); }
  result.extraNoGuard = await askViaUI('e-noguard', 'Who won the cricket world cup?', { opts: { noGuard: true } });
  console.log('e-noguard', JSON.stringify(result.extraNoGuard));
  // save KAEL's voice for answer (b) as a WAV
  const audio = await page.evaluate(() => KAEL.lastAudio.map((x) => ({ rate: x.rate, text: x.text, data: Array.from(x.audio) })));
  result.audioClips = audio.map((a) => ({ text: a.text, seconds: +(a.data.length / a.rate).toFixed(2) }));
  const pick = audio.filter((a) => /40/.test(a.text));
  const clip = pick.length ? pick : audio.slice(0, 1);
  if (clip.length) {
    const rate = clip[0].rate; const samples = clip.flatMap((a) => a.data);
    const buf = Buffer.alloc(44 + samples.length * 2);
    buf.write('RIFF', 0); buf.writeUInt32LE(36 + samples.length * 2, 4); buf.write('WAVEfmt ', 8); buf.writeUInt32LE(16, 16); buf.writeUInt16LE(1, 20); buf.writeUInt16LE(1, 22);
    buf.writeUInt32LE(rate, 24); buf.writeUInt32LE(rate * 2, 28); buf.writeUInt16LE(2, 32); buf.writeUInt16LE(16, 34); buf.write('data', 36); buf.writeUInt32LE(samples.length * 2, 40);
    samples.forEach((s, i) => buf.writeInt16LE(Math.max(-32768, Math.min(32767, Math.round(s * 32767))), 44 + i * 2));
    await writeFile(join(PROOF, 'kael-speaking-answer-b.wav'), buf);
    result.audioFile = { file: 'kael-speaking-answer-b.wav', text: clip.map((c) => c.text).join(' '), seconds: +(samples.length / rate).toFixed(2) };
  }
} else if (phase === 'second') {
  // models are in the browser cache now: KAEL loads them without asking
  await orbEl().click();
  const ready = await page.evaluate(() => new Promise((res) => { const got = {}; const f = (e) => { got[e.detail.what] = e.detail; if (got.llm && got.tts) res(got); }; document.addEventListener('kael:ready', f); setTimeout(() => res(got), 120000); }));
  result.ready = ready;
  result.secondLoadSecondsFromNavigation = +((Date.now() - tNav) / 1000).toFixed(1);
  result.answers = {};
  for (const [id, q] of QUESTIONS) { result.answers[id] = await askViaUI(id, q, {}); console.log(id, JSON.stringify(result.answers[id])); }
  await shot('answers-second-visit', panelEl());
} else if (phase === 'nogpu') {
  await orbEl().click();
  await page.waitForTimeout(1000);
  await shot('nogpu-voice-card', panelEl());
  const tLoad = Date.now();
  await page.locator('#kael-widget .card .yes').click();
  result.ready = await page.evaluate(() => new Promise((res) => { document.addEventListener('kael:ready', (e) => res(e.detail), { once: true }); setTimeout(() => res(null), 180000); }));
  result.voiceLoadSeconds = +((Date.now() - tLoad) / 1000).toFixed(1);
  result.answers = { f: await askViaUI('f', QUESTIONS[0][1], { screenshots: true }) };
  console.log('f', JSON.stringify(result.answers.f));
  result.answers.f_b = await askViaUI('f-b', QUESTIONS[1][1], {});
  result.answers.f_e = await askViaUI('f-e', QUESTIONS[4][1], {});
} else if (phase === 'voice') {
  await orbEl().click();
  await page.waitForTimeout(1500);
  await page.evaluate(() => KAEL.loadModels());
  await page.evaluate(() => new Promise((res) => { const got = {}; const f = (e) => { got[e.detail.what] = 1; if (got.llm && got.tts) res(); }; document.addEventListener('kael:ready', f); setTimeout(res, 120000); }));
  const done = page.evaluate(() => new Promise((res) => { document.addEventListener('kael:answer', (e) => res(e.detail), { once: true }); document.addEventListener('kael:listen-error', (e) => res({ listenError: e.detail.error }), { once: true }); setTimeout(() => res({ timeout: true }), 45000); }));
  await page.locator('#kael-widget .mic').click();
  await page.waitForFunction(() => KAEL.state === 'listening', null, { timeout: 8000 }).catch(() => {});
  await page.waitForTimeout(700);
  if (await page.evaluate(() => KAEL.state) === 'listening') { await shot('orb-listening', orbEl()); await shot('state-listening-panel', panelEl()); }
  result.voice = await done;
  result.voiceInfo = await page.evaluate(() => KAEL.loadInfo.speechRecognition);
  await waitIdle(60000);
  await page.waitForTimeout(300);
  await shot('answer-voice', panelEl());
  console.log('voice', JSON.stringify(result.voice), result.voiceInfo);
}

result.loadInfo = await page.evaluate(() => KAEL.loadInfo);
result.memory = await memory();
result.network = net;
result.networkTotalMB = mb(Object.values(net).reduce((a, n) => a + n.bytes, 0));
result.storageEndMB = mb((await page.evaluate(() => navigator.storage.estimate())).usage);
result.consoleLog = logs.slice(-60);
await writeFile(join(PROOF, `results-${phase}.json`), JSON.stringify(result, null, 2));
console.log('memory', JSON.stringify(result.memory), 'net MB', result.networkTotalMB);
await page.close();
await ctx.close();
if (phase === 'second') {
  const f = (await readdir(videoDir).catch(() => [])).find((x) => x.endsWith('.webm'));
  if (f) await rename(join(videoDir, f), join(PROOF, 'screen-recording-second-visit.webm'));
}
console.log('done', phase);
