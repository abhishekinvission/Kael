// KAEL TTS worker: kokoro-js (Kokoro-82M) with the male voice am_michael only.
// WebGPU (fp32) when available, else WASM (q8). The ONNX Runtime WASM files are served locally (./ort/),
// not from a CDN.
// Messages in:  {type:'load', device?} | {type:'speak', id, text}
// Messages out: {type:'progress', file, progress, loaded, total} | {type:'ready', device, dtype, ms}
//               {type:'audio', id, audio(Float32Array), rate, ms} | {type:'error', id, message}
import { KokoroTTS } from 'kokoro-js';
import { env } from '@huggingface/transformers';
import { toPhonemes } from './g2p.js';

const VOICE = 'am_michael'; // male voices only, ever
const MODEL = 'onnx-community/Kokoro-82M-v1.0-ONNX';
env.backends.onnx.wasm.wasmPaths = new URL('./ort/', self.location.href).href;
env.allowLocalModels = false;
env.useBrowserCache = true;

let tts = null;
let lex = null; // English lexicon (misaki, Apache-2.0)
let loading = null;

async function synth(text) {
  const phonemes = toPhonemes(text, lex);
  const { input_ids } = tts.tokenizer(phonemes, { truncation: true });
  return tts.generate_from_ids(input_ids, { voice: VOICE, speed: 1.0 });
}

async function load(prefer) {
  const t0 = performance.now();
  let device = 'wasm';
  if (prefer !== 'wasm' && self.navigator.gpu) {
    try { if (await self.navigator.gpu.requestAdapter()) device = 'webgpu'; } catch {}
  }
  const dtype = device === 'webgpu' ? 'fp32' : 'q8';
  const progress_callback = (p) => { if (p.status === 'progress') self.postMessage({ type: 'progress', file: p.file, progress: p.progress, loaded: p.loaded, total: p.total }); };
  try {
    tts = await KokoroTTS.from_pretrained(MODEL, { dtype, device, progress_callback });
  } catch (e) {
    if (device !== 'webgpu') throw e;
    device = 'wasm';
    tts = await KokoroTTS.from_pretrained(MODEL, { dtype: 'q8', device, progress_callback });
  }
  lex = await (await fetch(new URL('./lexicon-en-us.json', self.location.href))).json();
  // warm up: the first generation on a fresh page compiles the GPU kernels (several seconds), so do it now
  await synth('Hello.');
  self.postMessage({ type: 'ready', device, dtype: device === 'webgpu' ? 'fp32' : 'q8', ms: performance.now() - t0 });
}

self.onmessage = async (ev) => {
  const m = ev.data;
  try {
    if (m.type === 'load') {
      loading = loading || load(m.device);
      await loading;
    } else if (m.type === 'speak') {
      if (!tts) { loading = loading || load(); await loading; }
      const t0 = performance.now();
      const out = await synth(m.text);
      const audio = out.audio;
      self.postMessage({ type: 'audio', id: m.id, audio, rate: out.sampling_rate, ms: performance.now() - t0 }, [audio.buffer]);
    }
  } catch (e) {
    self.postMessage({ type: 'error', id: m.id, message: String(e && e.message || e) });
  }
};
