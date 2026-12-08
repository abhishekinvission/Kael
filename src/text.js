// Shared text tools for KAEL web: tokenizer (English, Hindi in Devanagari, Hinglish in Latin script),
// BM25 search over the index written by tools/build-index.mjs, and the extractive fallback.
// The index builder and the widget both import this file, so the two always tokenize the same way.

export const INDEX_VERSION = 1;

const STOP_EN = new Set(`a an the and or but if of to in on at by for from with about into over under is are was were be been
being am do does did done have has had having i me my we our us you your yours he she it its they them their this that these
those there here what which who whom whose when where why how can could would should will shall may might must not no yes
please tell know any some all also just so than then too very get got let lets want like okay ok hi hello hey kael`.split(/\s+/));

// Hinglish function words (romanized Hindi). Question words like kab/kahan/kitna are NOT stop words:
// they carry the meaning, and are expanded through SYNONYMS below.
const STOP_HINGLISH = new Set(`hai hain ho hoon hu tha thi the ka ki ke ko se me mein mai main aap aapka aapki aapke tum tumhara
tera mera meri mere hum hamara kya koi kuch bhi to toh na nahi nahin haan ji yeh ye woh vo wo kar karo karte karta karti raha
rahi rahe hota hoti hote batao bataiye bataye bolo please plz sir bhai yaar yahan yaha wahan idhar udhar`.split(/\s+/));

const STOP_HI = new Set(`है हैं हो हूँ हूं था थी थे का की के को से में मैं आप आपका आपकी आपके तुम क्या कोई कुछ भी तो न नहीं हाँ हां जी यह ये वह वो
कर करो करते करता करती रहा रही रहे होता होती होते बताओ बताइए बताएं बताइये और या पर एक इस उस`.split(/\s+/));

// Query-side expansion: question words and common Hinglish/Hindi words -> words a site is likely to use.
// Expansion terms get a lower weight than the words the visitor actually said.
export const SYNONYMS = {
  // where
  kahan: ['where', 'location', 'address', 'कहाँ', 'find'], kaha: ['where', 'location', 'address', 'कहाँ'],
  'कहाँ': ['where', 'location', 'address'], 'कहां': ['where', 'location', 'address', 'कहाँ'],
  where: ['location', 'address'], located: ['location', 'address'], address: ['location'],
  // when / hours
  kab: ['when', 'open', 'hours', 'time', 'कब'], 'कब': ['open', 'hours', 'खुलता', 'when'],
  khulta: ['open', 'hours', 'खुलता'], khulega: ['open', 'hours', 'खुलता'], 'खुलता': ['open', 'hours'],
  band: ['close', 'closed', 'hours'], open: ['hours', 'opening'], close: ['hours', 'closing', 'closed'],
  timing: ['hours', 'time', 'open'], timings: ['hours', 'time', 'open'], time: ['hours'],
  // price
  kitna: ['price', 'cost', '₹', 'कितना'], kitne: ['price', 'cost', '₹'], kitni: ['price', 'cost', '₹'],
  'कितना': ['price', 'कीमत', 'दाम'], 'कितने': ['price', 'कीमत'], 'कितनी': ['price', 'कीमत'],
  daam: ['price', 'cost'], keemat: ['price', 'cost'], price: ['cost', '₹'], cost: ['price', '₹'], much: ['price', '₹'],
  paisa: ['price', 'cost', 'pay'], paise: ['price', 'cost', 'pay'],
  // days (Hinglish / Hindi -> English)
  ravivar: ['sunday', 'रविवार'], 'रविवार': ['sunday'], itwar: ['sunday', 'रविवार'], sunday: ['रविवार'],
  shanivar: ['saturday', 'शनिवार'], 'शनिवार': ['saturday'], saturday: ['शनिवार'],
  somvar: ['monday', 'सोमवार'], 'सोमवार': ['monday'], monday: ['सोमवार'],
  // common nouns
  'वाईफाई': ['wifi'], 'वाई-फाई': ['wifi', 'वाईफाई'], wifi: ['वाईफाई', 'internet'], internet: ['wifi'],
  chai: ['tea', 'चाय'], 'चाय': ['chai', 'tea'], tea: ['chai'], coffee: ['कॉफी'], 'कॉफी': ['coffee'],
  khana: ['food', 'snacks', 'menu'], nashta: ['breakfast', 'snacks'], menu: ['price'],
  pay: ['payment', 'upi', 'card'], payment: ['pay', 'upi', 'card'], 'पेमेंट': ['payment', 'pay'],
  parking: ['park'], delivery: ['deliver'], deliver: ['delivery'], pet: ['pets', 'dogs'], pets: ['dogs'], dog: ['dogs', 'pets'],
  phone: ['call', 'number'], number: ['phone', 'call'], call: ['phone'],
};

const LATIN_RE = /[a-z]/;
const DEVANAGARI_RE = /[ऀ-ॿ]/;

/** Normalize one token so spelling variants meet: Hinglish vowel doubling, English plurals. */
export function normToken(t) {
  if (DEVANAGARI_RE.test(t)) {
    // Chandrabindu and anusvara are written interchangeably (कहाँ / कहां); nukta is often dropped.
    return t.replace(/ँ/g, 'ं').replace(/़/g, '');
  }
  if (!LATIN_RE.test(t)) return t;
  let w = t;
  if (w.length > 4 && w.endsWith('ies')) w = w.slice(0, -3) + 'y';
  else if (w.length > 3 && w.endsWith('s') && !w.endsWith('ss') && !w.endsWith('us')) w = w.slice(0, -1);
  // Hinglish spellings vary: kahaan/kahan, chaai/chai, kitnaa/kitna. Collapse repeated letters.
  w = w.replace(/(.)\1+/g, '$1');
  return w;
}

/** Split text into raw lowercase words. Keeps Devanagari matras (\p{M}) inside words, and ₹ as a word. */
export function words(text) {
  return (text.normalize('NFC').toLowerCase().match(/[\p{L}\p{M}\p{N}]+|₹/gu) || []);
}

export function isStop(w) {
  return STOP_EN.has(w) || STOP_HINGLISH.has(w) || STOP_HI.has(w);
}

/** Tokens for indexing and searching: words minus stop words, normalized. */
export function tokenize(text) {
  const out = [];
  for (const w of words(text)) {
    if (isStop(w)) continue;
    if (w.length < 2 && !/\p{N}|₹/u.test(w) && !DEVANAGARI_RE.test(w)) continue;
    out.push(normToken(w));
  }
  return out;
}

/** Query terms with weights: the visitor's own words weigh 1, synonym expansions 0.45. */
export function queryTerms(query) {
  const terms = new Map();
  for (const w of words(query)) {
    if (isStop(w)) continue;
    const base = normToken(w);
    if (w.length < 2 && !/\p{N}/u.test(w) && !DEVANAGARI_RE.test(w)) continue;
    terms.set(base, Math.max(terms.get(base) || 0, 1));
    const syn = SYNONYMS[w] || SYNONYMS[base] || [];
    for (const s of syn) {
      for (const t of tokenize(s)) if (!terms.has(t)) terms.set(t, 0.45);
    }
  }
  return terms;
}

/** 'hi' for Devanagari, 'hinglish' for romanized Hindi, else 'en'. */
export function detectLang(text) {
  const dev = (text.match(/[ऀ-ॿ]/g) || []).length;
  const lat = (text.match(/[a-zA-Z]/g) || []).length;
  if (dev > 0 && dev >= lat * 0.5) return 'hi';
  const ws = words(text);
  const markers = ws.filter((w) => STOP_HINGLISH.has(w) || /^(kahan|kaha|kab|kitna|kitne|kitni|kaise|kyun|kyon|kaun|chahiye|milega|milta|milti|khulta|khulega)$/.test(w)).length;
  if (ws.length && markers / ws.length >= 0.25 && markers >= 1) return 'hinglish';
  return 'en';
}

/**
 * BM25 search. index = parsed kael-index.json. Returns [{chunk, score, coverage}], best first.
 * coverage = share of the query's own (weight 1) term IDF that the chunk contains: used to refuse
 * questions the site cannot answer (a single shared word like "cup" is not enough).
 */
export function search(index, query, k = 4) {
  const { N, avgdl, k1, b, postings, chunks } = index;
  const qt = queryTerms(query);
  const idf = (t) => {
    const df = postings[t] ? postings[t].length : 0;
    return Math.log(1 + (N - df + 0.5) / (df + 0.5));
  };
  let ownIdf = 0;
  for (const [t, w] of qt) if (w === 1) ownIdf += idf(t) || Math.log(1 + N + 0.5);
  const scores = new Map();
  const covered = new Map();
  for (const [t, w] of qt) {
    const plist = postings[t];
    if (!plist) continue;
    const i = idf(t);
    for (const [ci, tf] of plist) {
      const dl = chunks[ci].len;
      const s = w * i * (tf * (k1 + 1)) / (tf + k1 * (1 - b + b * dl / avgdl));
      scores.set(ci, (scores.get(ci) || 0) + s);
      if (w === 1) covered.set(ci, (covered.get(ci) || 0) + i);
      else covered.set(ci, (covered.get(ci) || 0) + i * 0.6); // a synonym hit counts, a bit less
    }
  }
  return [...scores.entries()]
    .map(([ci, score]) => ({ chunk: chunks[ci], index: ci, score, coverage: ownIdf ? Math.min(1, (covered.get(ci) || 0) / ownIdf) : 0 }))
    .sort((a, b2) => b2.score - a.score)
    .slice(0, k);
}

/** Split a chunk into answerable units: lines (list items, table rows) and sentences, with their line number. */
export function sentences(text) {
  const out = [];
  text.split('\n').forEach((line, ln) => {
    // split on . ! ? । followed by a space or the end, so "7:30 am" and "₹40" stay whole
    const parts = line.split(/(?<=[.!?।])\s+/);
    for (const p of parts) { const s = p.trim(); if (s.length > 2) out.push({ s, ln }); }
  });
  return out;
}

/** The section anchor (from the index's marks) that line ln of a chunk belongs to. */
export function anchorFor(chunk, ln) {
  let a = '';
  for (const [n, id] of chunk.marks || []) if (n <= ln) a = id;
  return a;
}

/**
 * Extractive answer for browsers without WebGPU: the best answer line(s) from the top chunks.
 * A line inherits part of the score of its section heading ("Where to find us" -> the address line).
 * Headings themselves are never returned as answers. Returns null when the site has no good match.
 */
export function extractiveAnswer(index, query, hits, minCoverage = 0.5) {
  if (!hits.length || hits[0].coverage < minCoverage) return null;
  const qt = queryTerms(query);
  const N = index.N;
  const idf = (t) => { const df = index.postings[t] ? index.postings[t].length : 0; return df ? Math.log(1 + (N - df + 0.5) / (df + 0.5)) : 0; };
  // words found all over the site ("cafe" on a cafe's site) say little about which line answers
  const generic = (t) => (index.postings[t] ? index.postings[t].length : 0) >= Math.max(2, N * 0.4);
  // the visitor's words in order, for a phrase bonus ("masala chai" beats "masala maggi")
  const own = tokenize(query);
  const pairs = new Set(own.slice(1).map((t, i) => own[i] + ' ' + t));
  const scoreOf = (text) => {
    const arr = tokenize(text);
    const toks = new Set(arr);
    let sc = 0;
    for (const [t, w] of qt) if (toks.has(t)) sc += w * idf(t) * (generic(t) ? 0.3 : 1);
    for (let i = 1; i < arr.length; i++) if (pairs.has(arr[i - 1] + ' ' + arr[i])) sc += 0.5 * (idf(arr[i - 1]) + idf(arr[i]));
    return { sc, n: toks.size };
  };
  const cands = [];
  hits.slice(0, 3).filter((h) => h.coverage >= minCoverage * 0.6).forEach((h, rank) => {
    const heads = new Set(h.chunk.heads || []);
    const lines = h.chunk.text.split('\n');
    let headScore = 0;
    let sinceHead = 0;
    sentences(h.chunk.text).forEach((x, pos) => {
      if (heads.has(x.ln)) { headScore = scoreOf(lines[x.ln]).sc; sinceHead = 0; return; }
      const { sc, n } = scoreOf(x.s);
      // the line right under a matching heading is usually its answer
      const total = sc + headScore * (sinceHead++ === 0 ? 1.5 : 0.6);
      if (total > 0) cands.push({ s: x.s, ln: x.ln, sc: total / Math.pow(Math.max(n, 4), 0.25) - rank * 0.15, hit: h, pos });
    });
  });
  if (!cands.length) return null;
  cands.sort((a, b) => b.sc - a.sc);
  const best = cands[0];
  const picked = [best];
  // add the next sentence of the same paragraph when it also scores well ("We do not deliver yet. You can order...")
  const next = cands.find((c) => c.hit === best.hit && c.ln === best.ln && c.pos === best.pos + 1 && c.sc >= best.sc * 0.5);
  if (next) picked.push(next);
  return { text: picked.map((c) => c.s).join(' '), hit: best.hit, anchor: anchorFor(best.hit.chunk, best.ln) };
}
