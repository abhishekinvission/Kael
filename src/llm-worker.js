// KAEL LLM worker: runs WebLLM (Qwen3 on WebGPU) off the main thread.
// Messages in:  {type:'probe'} | {type:'load', model} | {type:'chat', id, messages, max_tokens} | {type:'stop'}
// Messages out: {type:'probe', ok, reason, cached} | {type:'progress', progress, text} | {type:'ready', model, ms}
//               {type:'token', id, text} | {type:'done', id, text, usage} | {type:'error', id, message}
import { MLCEngine, prebuiltAppConfig, hasModelInCache } from '@mlc-ai/web-llm';

let engine = null;
let loaded = '';

async function probe(model) {
  if (!self.navigator.gpu) return { ok: false, reason: 'no navigator.gpu' };
  try {
    const adapter = await self.navigator.gpu.requestAdapter({ powerPreference: 'high-performance' });
    if (!adapter) return { ok: false, reason: 'no WebGPU adapter' };
    const f16 = adapter.features.has('shader-f16');
    const cached = model ? await hasModelInCache(model, prebuiltAppConfig).catch(() => false) : false;
    return { ok: true, f16, cached, maxBuffer: adapter.limits.maxBufferSize };
  } catch (e) {
    return { ok: false, reason: String(e && e.message || e) };
  }
}

self.onmessage = async (ev) => {
  const m = ev.data;
  try {
    if (m.type === 'probe') {
      self.postMessage({ type: 'probe', ...(await probe(m.model)) });
    } else if (m.type === 'load') {
      if (engine && loaded === m.model) { self.postMessage({ type: 'ready', model: m.model, ms: 0 }); return; }
      const t0 = performance.now();
      engine = engine || new MLCEngine({
        appConfig: prebuiltAppConfig,
        initProgressCallback: (r) => self.postMessage({ type: 'progress', progress: r.progress, text: r.text }),
      });
      console.log('[kael-llm] reload start');
      await engine.reload(m.model, { context_window_size: 4096 });
      console.log('[kael-llm] reload done', Math.round(performance.now() - t0), 'ms');
      loaded = m.model;
      // warm up: the first generation compiles GPU pipelines; do it now, not on the visitor's first question
      await engine.chat.completions.create({ messages: [{ role: 'user', content: 'Hi /no_think' }], max_tokens: 2, extra_body: { enable_thinking: false } }).catch(() => {});
      self.postMessage({ type: 'ready', model: m.model, ms: performance.now() - t0 });
    } else if (m.type === 'chat') {
      if (!engine) throw new Error('model not loaded');
      const stream = await engine.chat.completions.create({
        messages: m.messages,
        stream: true,
        stream_options: { include_usage: true },
        temperature: 0, // greedy: the same question gets the same answer
        repetition_penalty: 1.1,
        max_tokens: m.max_tokens || 140,
        extra_body: { enable_thinking: false },
      });
      let text = '';
      let usage = null;
      for await (const part of stream) {
        const d = part.choices[0]?.delta?.content || '';
        if (d) { text += d; self.postMessage({ type: 'token', id: m.id, text: d }); }
        if (part.usage) usage = part.usage;
      }
      self.postMessage({ type: 'done', id: m.id, text, usage });
    } else if (m.type === 'stop') {
      engine?.interruptGenerate();
    }
  } catch (e) {
    self.postMessage({ type: 'error', id: m.id, message: String(e && e.message || e) });
  }
};
