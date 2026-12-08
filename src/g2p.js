// English text -> Kokoro phonemes, without eSpeak NG.
// kokoro-js normally phonemizes with the `phonemizer` package, which is built from eSpeak NG (GPL-3.0).
// KAEL instead looks words up in the misaki lexicon (Apache-2.0, built by tools/build-lexicon.mjs) and
// spells unknown words with simple letter rules tuned for Indian names (Indiranagar, Koramangala, kulhad).
// Output uses Kokoro's phoneme alphabet (the same symbols misaki uses).

const LETTERS = { a: 'ˈA', b: 'bˈi', c: 'sˈi', d: 'dˈi', e: 'ˈi', f: 'ˈɛf', g: 'ʤˈi', h: 'ˈAʧ', i: 'ˈI', j: 'ʤˈA', k: 'kˈA', l: 'ˈɛl', m: 'ˈɛm', n: 'ˈɛn', o: 'ˈO', p: 'pˈi', q: 'kjˈu', r: 'ˈɑɹ', s: 'ˈɛs', t: 'tˈi', u: 'jˈu', v: 'vˈi', w: 'dˈʌbəlju', x: 'ˈɛks', y: 'wˈI', z: 'zˈi' };
const ONES = ['zero', 'one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine', 'ten', 'eleven', 'twelve', 'thirteen', 'fourteen', 'fifteen', 'sixteen', 'seventeen', 'eighteen', 'nineteen'];
const TENS = ['', '', 'twenty', 'thirty', 'forty', 'fifty', 'sixty', 'seventy', 'eighty', 'ninety'];

export function numberWords(n) {
  n = Math.floor(n);
  if (n < 20) return ONES[n];
  if (n < 100) return TENS[Math.floor(n / 10)] + (n % 10 ? ' ' + ONES[n % 10] : '');
  if (n < 1000) return ONES[Math.floor(n / 100)] + ' hundred' + (n % 100 ? ' ' + numberWords(n % 100) : '');
  if (n < 100000) return numberWords(Math.floor(n / 1000)) + ' thousand' + (n % 1000 ? ' ' + numberWords(n % 1000) : '');
  if (n < 10000000) return numberWords(Math.floor(n / 100000)) + ' lakh' + (n % 100000 ? ' ' + numberWords(n % 100000) : '');
  return String(n).split('').map((d) => ONES[+d]).join(' ');
}

/** Spell numbers, prices, times and symbols as words. */
export function normalize(text) {
  return text
    .replace(/[‘’]/g, "'").replace(/[“”]/g, '"')
    .replace(/\+\s*₹\s*(\d[\d,]*)/g, (_, n) => 'plus ' + n + ' rupees')
    .replace(/₹\s*(\d[\d,]*)/g, (_, n) => n + (n === '1' ? ' rupee' : ' rupees'))
    .replace(/\b(\d{1,2}):(\d{2})\s*([ap])\.?\s*m\b\.?/gi, (_, h, m, ap) => `${numberWords(+h)}${m === '00' ? '' : ' ' + (m[0] === '0' ? 'oh ' + ONES[+m[1]] : numberWords(+m))} ⟨${ap.toLowerCase()}m⟩`)
    .replace(/\b(\d{1,2})\s*([ap])\.?\s*m\b\.?/gi, (_, h, ap) => `${numberWords(+h)} ⟨${ap.toLowerCase()}m⟩`)
    .replace(/\b(\d{1,2}):(\d{2})\b/g, (_, h, m) => `${numberWords(+h)}${m === '00' ? '' : ' ' + (m[0] === '0' ? 'oh ' + ONES[+m[1]] : numberWords(+m))}`)
    .replace(/(\d),(?=\d)/g, '$1')
    .replace(/\b(\d+)%/g, '$1 percent')
    .replace(/\b(\d+)(st|nd|rd|th)\b/g, (_, n) => ({ 1: 'first', 2: 'second', 3: 'third', 5: 'fifth' }[n] || numberWords(+n) + 'th'))
    .replace(/\d+/g, (n) => (n.length >= 5 ? n.split('').map((d) => ONES[+d]).join(' ') : numberWords(+n))) // PIN codes, phone numbers: digit by digit
    .replace(/&/g, ' and ').replace(/[()]/g, ',').replace(/\s*[-–]\s*(?=\s)/g, ' ').replace(/\s+/g, ' ').trim();
}

const SPECIAL = { '⟨am⟩': 'ˌAˈɛm', '⟨pm⟩': 'pˌiˈɛm' };
// Common Hinglish words, so KAEL's Hinglish replies sound like Hindi rather than spelled-out English.
export const HINGLISH = {
  hai: 'hˈɛ', hain: 'hˈɛn', mein: 'mˈAn', main: 'mˈAn', hoon: 'hˈun', hu: 'hˈu', ke: 'kˈA', ki: 'kˈi', ka: 'kˈɑ', ko: 'kˈO', se: 'sˈA',
  aur: 'ˈɔɹ', nahi: 'nəhˈi', nahin: 'nəhˈi', haan: 'hˈɑn', han: 'hˈɑn', ji: 'ʤˈi', yeh: 'jˈA', ye: 'jˈA', woh: 'wˈO', aap: 'ˈɑp', aapka: 'ˈɑpkɑ',
  aapke: 'ˈɑpkA', hum: 'hˈʊm', hamara: 'həmˈɑɹɑ', hamare: 'həmˈɑɹA', hamari: 'həmˈɑɹi', mera: 'mˈAɹɑ', mujhe: 'mˈʊʤA', kya: 'kjˈɑ',
  kab: 'kˈəb', kahan: 'kəhˈɑ', kitna: 'kˈɪtnɑ', kitne: 'kˈɪtnA', kitni: 'kˈɪtni', baje: 'bˈəʤA', subah: 'sˈʊbə', raat: 'ɹˈɑt',
  shaam: 'ʃˈɑm', tak: 'tˈək', par: 'pˈəɹ', pe: 'pˈA', milta: 'mˈɪltɑ', milti: 'mˈɪlti', milega: 'mɪlˈAɡɑ', sakta: 'sˈəktɑ',
  sakte: 'sˈəktA', khulta: 'kˈʊltɑ', band: 'bˈənd', liye: 'lˈɪjA', wala: 'wˈɑlɑ', wali: 'wˈɑli', saamne: 'sˈɑmnA', paas: 'pˈɑs',
  ravivar: 'ɹəvˈivɑɹ', rupaye: 'ɹʊpˈəjA', bhi: 'bˈi', toh: 'tˈO', bilkul: 'bˈɪlkʊl', accha: 'ˈəʧʧɑ', achha: 'ˈəʧʧɑ',
};

/** Rules for words not in the lexicon (mostly Indian names and Hinglish), read the way they are written. */
export function spell(word) {
  const w = word.toLowerCase().replace(/[^a-z]/g, '');
  if (!w) return '';
  const rules = [
    ['chh', 'ʧ'], ['aa', 'ɑ'], ['ee', 'i'], ['oo', 'u'], ['ai', 'I'], ['au', 'W'], ['ch', 'ʧ'], ['sh', 'ʃ'], ['kh', 'k'], ['gh', 'ɡ'],
    ['bh', 'b'], ['dh', 'd'], ['th', 't'], ['ph', 'f'], ['jh', 'ʤ'], ['ck', 'k'], ['ng', 'ŋɡ'], ['a', 'a'], ['e', 'A'], ['i', 'ɪ'], ['o', 'O'], ['u', 'ʊ'],
    ['b', 'b'], ['c', 'k'], ['d', 'd'], ['f', 'f'], ['g', 'ɡ'], ['h', 'h'], ['j', 'ʤ'], ['k', 'k'], ['l', 'l'], ['m', 'm'], ['n', 'n'], ['p', 'p'], ['q', 'k'],
    ['r', 'ɹ'], ['s', 's'], ['t', 't'], ['v', 'v'], ['w', 'w'], ['x', 'ks'], ['y', 'j'], ['z', 'z'],
  ];
  const out = [];
  for (let i = 0; i < w.length;) {
    const r = rules.find(([g]) => w.startsWith(g, i));
    out.push(r[1]); i += r[0].length;
  }
  // vowels: 'a' is ɑ in the first syllable and at the end of short words, otherwise ə; final i/u are long
  const V = /[aɑiIɪuʊWAOə]/;
  let first = true;
  for (let k = 0; k < out.length; k++) {
    if (out[k] === 'a') { out[k] = first ? 'ɑ' : (k === out.length - 1 ? 'ə' : 'ə'); }
    if (k === out.length - 1 && out[k] === 'ɪ') out[k] = 'i';
    if (k === out.length - 1 && out[k] === 'ʊ') out[k] = 'u';
    if (V.test(out[k])) { if (first) out[k] = 'ˈ' + out[k]; first = false; }
  }
  return out.join('');
}

/** Turn English (or Hinglish in Roman letters) into Kokoro phonemes. lex = {word: phonemes}. */
export function toPhonemes(text, lex) {
  const parts = normalize(text).match(/⟨[ap]m⟩|[A-Za-z]+(?:'[A-Za-z]+)?|[.,!?;:—…"]+/g) || [];
  const out = [];
  for (const p of parts) {
    if (SPECIAL[p]) { out.push(SPECIAL[p]); continue; }
    if (/^[.,!?;:—…"]+$/.test(p)) { if (out.length) out[out.length - 1] += p.replace(/"/g, ''); continue; }
    const lower = p.toLowerCase();
    let ph = HINGLISH[lower] || lex[p] || lex[lower];
    if (!ph && /^[A-Z]{2,4}$/.test(p)) ph = p.toLowerCase().split('').map((c) => LETTERS[c]).join(' ');
    if (!ph && /'s$/i.test(p)) { const b = lex[lower.slice(0, -2)]; if (b) ph = b + (/[ptkfθ]$/.test(b) ? 's' : 'z'); }
    if (!ph && /s$/.test(lower) && lower.length > 3) { const b = lex[lower.slice(0, -1)]; if (b) ph = b + (/[ptkfθ]$/.test(b) ? 's' : 'z'); }
    if (!ph) ph = spell(p);
    if (ph) out.push(ph);
  }
  return out.join(' ');
}
