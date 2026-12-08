#!/usr/bin/env node
// Build KAEL's search index for a static website.
//
//   node tools/build-index.mjs <site-folder> [out.json] [--exclude=pattern,pattern]
//
// Reads every .html file under <site-folder>, drops navigation, scripts, styles, forms and anything
// marked data-kael-ignore, splits the visible text into chunks of about 80-150 words (each keeps its
// page URL, page title and nearest heading), and writes a BM25 index (default <site-folder>/kael-index.json).
// URLs in the index are relative to the index file, so put kael-index.json at the site root.
// Works for English, Hindi (Devanagari) and Hinglish: see src/text.js for the tokenizer.

import { readFile, writeFile, readdir, stat } from 'node:fs/promises';
import { join, relative, resolve, sep, dirname } from 'node:path';
import { createHash } from 'node:crypto';
import { parse } from 'node-html-parser';
import { tokenize, INDEX_VERSION } from '../src/text.js';

const MIN_WORDS = 80;
const MAX_WORDS = 150;
const K1 = 1.2;
const B = 0.75;

const DROP = 'script,style,noscript,template,svg,canvas,iframe,nav,form,button,select,textarea,[aria-hidden="true"],[hidden],[data-kael-ignore],.kael-ignore';
const BLOCK = new Set(['h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'p', 'li', 'tr', 'dt', 'dd', 'blockquote', 'pre', 'figcaption', 'caption', 'address', 'summary']);
const CONTAINER_TEXT = new Set(['div', 'section', 'article', 'main', 'aside', 'td', 'th', 'body', 'header', 'footer', 'span', 'details']);

async function* walk(dir) {
  for (const name of await readdir(dir)) {
    if (name.startsWith('.') || name === 'node_modules') continue;
    const p = join(dir, name);
    const s = await stat(p);
    if (s.isDirectory()) yield* walk(p);
    else if (/\.html?$/i.test(name)) yield p;
  }
}

const clean = (s) => s.replace(/\s+/g, ' ').trim();
const wordCount = (s) => (s.match(/\S+/g) || []).length;

/** Visible text blocks of a page, in reading order: [{text, heading, anchor, isHeading}] */
function blocksOf(root) {
  const blocks = [];
  let heading = '';
  let anchor = '';
  const visit = (el) => {
    for (const node of el.childNodes) {
      if (node.nodeType === 3) {
        // loose text directly in a container (not inside a block element)
        const t = clean(node.text);
        if (t && CONTAINER_TEXT.has((el.rawTagName || '').toLowerCase())) blocks.push({ text: t, heading, anchor });
        continue;
      }
      if (node.nodeType !== 1) continue;
      const tag = (node.rawTagName || '').toLowerCase();
      if (/^h[1-6]$/.test(tag)) {
        heading = clean(node.text);
        anchor = node.getAttribute('id') || (node.querySelector('[id]')?.getAttribute('id')) || anchor;
        if (heading) blocks.push({ text: heading, heading, anchor, isHeading: true });
      } else if (tag === 'tr') {
        const cells = node.querySelectorAll('td,th').map((c) => clean(c.text)).filter(Boolean);
        if (cells.length) blocks.push({ text: cells.join(': '), heading, anchor });
      } else if (BLOCK.has(tag) && !node.querySelector('p,li,tr,h1,h2,h3,h4,h5,h6,div')) {
        const t = clean(node.text);
        if (t) blocks.push({ text: t, heading, anchor });
      } else {
        if (node.getAttribute && node.getAttribute('id') && !anchor) anchor = node.getAttribute('id');
        visit(node);
      }
    }
  };
  visit(root);
  return blocks;
}

/** Pack blocks into chunks of MIN..MAX words, starting a new chunk at headings when the current one is big enough. */
function chunk(blocks) {
  const chunks = [];
  let cur = null;
  const flush = () => { if (cur && cur.lines.length && !cur.lines.every((l) => l.isHeading)) chunks.push(cur); cur = null; };
  for (const bl of blocks) {
    const n = wordCount(bl.text);
    if (cur && (cur.words + n > MAX_WORDS || (bl.isHeading && cur.words >= MIN_WORDS))) flush();
    if (!cur) cur = { lines: [], words: 0, heading: bl.heading, anchor: bl.anchor };
    if (n > MAX_WORDS) {
      // one very long paragraph: split on sentence ends
      const sents = bl.text.match(/[^.!?।]+[.!?।]*\s*/g) || [bl.text];
      for (const s of sents) {
        const m = wordCount(s);
        if (cur.words + m > MAX_WORDS && cur.words >= MIN_WORDS / 2) { flush(); cur = { lines: [], words: 0, heading: bl.heading, anchor: bl.anchor }; }
        cur.lines.push({ text: s.trim() }); cur.words += m;
      }
      continue;
    }
    cur.lines.push(bl); cur.words += n;
  }
  flush();
  // merge a short tail into the previous chunk of the same page when it fits loosely
  for (let i = chunks.length - 1; i > 0; i--) {
    if (chunks[i].words < MIN_WORDS / 2 && chunks[i - 1].words + chunks[i].words <= MAX_WORDS * 1.3) {
      chunks[i - 1].lines.push(...chunks[i].lines); chunks[i - 1].words += chunks[i].words; chunks.splice(i, 1);
    }
  }
  return chunks;
}

async function main() {
  const args = process.argv.slice(2);
  const exclude = (args.find((a) => a.startsWith('--exclude=')) || '').slice(10).split(',').filter(Boolean);
  const pos = args.filter((a) => !a.startsWith('--'));
  if (!pos[0]) { console.error('usage: node tools/build-index.mjs <site-folder> [out.json] [--exclude=a,b]'); process.exit(2); }
  const site = resolve(pos[0]);
  const out = resolve(pos[1] || join(site, 'kael-index.json'));
  const outDir = dirname(out);

  const pages = [];
  const chunks = [];
  const seen = new Set();
  let dupes = 0;
  for await (const file of walk(site)) {
    const relUrl = relative(outDir, file).split(sep).join('/');
    if (exclude.some((x) => relUrl.includes(x))) continue;
    const html = await readFile(file, 'utf8');
    const doc = parse(html, { comment: false, blockTextElements: { script: false, style: false, noscript: false, pre: true } });
    if (doc.querySelector('meta[name="robots"][content*="noindex"]')) continue;
    const title = clean(doc.querySelector('title')?.text || relUrl);
    const lang = doc.querySelector('html')?.getAttribute('lang') || '';
    doc.querySelectorAll(DROP).forEach((el) => el.remove());
    const root = doc.querySelector('main') || doc.querySelector('[role="main"]') || doc.querySelector('body') || doc;
    const pageIdx = pages.length;
    pages.push({ url: relUrl, title, lang });
    for (const c of chunk(blocksOf(root))) {
      const text = c.lines.map((l) => l.text).join('\n');
      // where each section starts inside the chunk, so an answer can link to the exact heading
      const marks = [];
      c.lines.forEach((l, n) => { if (l.anchor && (!marks.length || marks[marks.length - 1][1] !== l.anchor)) marks.push([n, l.anchor]); });
      const anchor = c.anchor || (marks[0] && marks[0][1]) || '';
      const heads = []; // line numbers that are headings
      c.lines.forEach((l, n) => { if (l.isHeading) heads.push(n); });
      const h = createHash('sha1').update(text).digest('hex');
      if (seen.has(h)) { dupes++; continue; }  // same footer/sidebar text on every page: keep once
      seen.add(h);
      const toks = tokenize(title.split('|').pop() + '\n' + text); // the page title helps matching
      chunks.push({ page: pageIdx, url: relUrl + (anchor ? '#' + anchor : ''), heading: c.heading, text, marks, heads, words: c.words, toks });
    }
  }

  const postings = {};
  chunks.forEach((c, i) => {
    const tf = {};
    for (const t of c.toks) tf[t] = (tf[t] || 0) + 1;
    for (const [t, n] of Object.entries(tf)) (postings[t] ||= []).push([i, n]);
    c.len = c.toks.length;
    delete c.toks;
  });
  const avgdl = chunks.reduce((s, c) => s + c.len, 0) / Math.max(1, chunks.length);
  const index = { version: INDEX_VERSION, built: new Date().toISOString(), k1: K1, b: B, N: chunks.length, avgdl, pages, chunks, postings };
  await writeFile(out, JSON.stringify(index));
  const kb = (Buffer.byteLength(JSON.stringify(index)) / 1024).toFixed(1);
  console.log(`KAEL index: ${pages.length} pages, ${chunks.length} chunks (${dupes} duplicate chunks skipped), ${Object.keys(postings).length} terms, ${kb} KB -> ${relative(process.cwd(), out)}`);
  for (const c of chunks) console.log(`  [${String(c.words).padStart(3)} words] ${c.url}  ${c.heading}`);
}

main().catch((e) => { console.error(e); process.exit(1); });
