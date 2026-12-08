// Bundle KAEL web: the widget (one classic script) and its two module workers, and copy the
// ONNX Runtime WASM files next to them so nothing is loaded from a CDN.
//   node tools/build.mjs
import { build } from 'esbuild';
import { cp, mkdir } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const out = join(root, 'kael');
await mkdir(join(out, 'ort'), { recursive: true });

await build({ entryPoints: [join(root, 'src/widget.js')], outfile: join(root, 'kael-widget.js'), bundle: true, format: 'iife', target: 'es2022', minify: false, legalComments: 'none', banner: { js: '/* KAEL web widget. Answers only from this site. https://github.com/abhishekinvission/kael (Apache-2.0 deps: see web/README.md) */' } });
for (const name of ['llm-worker', 'tts-worker']) {
  await build({ entryPoints: [join(root, `src/${name}.js`)], outfile: join(out, `${name}.js`), bundle: true, format: 'esm', target: 'es2022', minify: true, platform: 'browser', legalComments: 'linked', logLevel: 'warning', alias: { phonemizer: join(root, 'src/phonemizer-stub.js') } });
}
const ortDir = join(root, 'node_modules/@huggingface/transformers/dist');
for (const f of ['ort-wasm-simd-threaded.jsep.mjs', 'ort-wasm-simd-threaded.jsep.wasm']) await cp(join(ortDir, f), join(out, 'ort', f));
await cp(join(root, 'vendor/misaki/LICENSE'), join(out, 'lexicon-en-us.LICENSE.txt'));
console.log('built kael-widget.js, kael/llm-worker.js, kael/tts-worker.js, kael/ort/*');
