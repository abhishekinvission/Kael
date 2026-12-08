// Build KAEL's English pronunciation lexicon for Kokoro from the misaki dictionaries (Apache-2.0,
// https://github.com/hexgrad/misaki, copied in vendor/misaki with its LICENSE). Gold entries win over silver.
// Words with several pronunciations keep the DEFAULT one. Output: kael/lexicon-en-us.json
import { readFile, writeFile, mkdir } from 'node:fs/promises';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const load = async (f) => JSON.parse(await readFile(join(root, 'vendor/misaki', f), 'utf8'));
const out = {};
for (const [w, p] of Object.entries(await load('us_silver.json'))) out[w] = p;
for (const [w, p] of Object.entries(await load('us_gold.json'))) out[w] = p;
const flat = {};
for (const [w, p] of Object.entries(out)) {
  const v = typeof p === 'string' ? p : (p && (p.DEFAULT || Object.values(p).find(Boolean)));
  if (v) flat[w] = v;
}
await mkdir(join(root, 'kael'), { recursive: true });
const json = JSON.stringify(flat);
await writeFile(join(root, 'kael/lexicon-en-us.json'), json);
console.log(`lexicon: ${Object.keys(flat).length} words, ${(json.length / 1048576).toFixed(1)} MB`);
