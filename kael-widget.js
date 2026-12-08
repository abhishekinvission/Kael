/* KAEL web widget. Answers only from this site. https://github.com/abhishekinvission/kael (Apache-2.0 deps: see web/README.md) */
(() => {
  // src/text.js
  var STOP_EN = new Set(`a an the and or but if of to in on at by for from with about into over under is are was were be been
being am do does did done have has had having i me my we our us you your yours he she it its they them their this that these
those there here what which who whom whose when where why how can could would should will shall may might must not no yes
please tell know any some all also just so than then too very get got let lets want like okay ok hi hello hey kael`.split(/\s+/));
  var STOP_HINGLISH = new Set(`hai hain ho hoon hu tha thi the ka ki ke ko se me mein mai main aap aapka aapki aapke tum tumhara
tera mera meri mere hum hamara kya koi kuch bhi to toh na nahi nahin haan ji yeh ye woh vo wo kar karo karte karta karti raha
rahi rahe hota hoti hote batao bataiye bataye bolo please plz sir bhai yaar yahan yaha wahan idhar udhar`.split(/\s+/));
  var STOP_HI = new Set(`\u0939\u0948 \u0939\u0948\u0902 \u0939\u094B \u0939\u0942\u0901 \u0939\u0942\u0902 \u0925\u093E \u0925\u0940 \u0925\u0947 \u0915\u093E \u0915\u0940 \u0915\u0947 \u0915\u094B \u0938\u0947 \u092E\u0947\u0902 \u092E\u0948\u0902 \u0906\u092A \u0906\u092A\u0915\u093E \u0906\u092A\u0915\u0940 \u0906\u092A\u0915\u0947 \u0924\u0941\u092E \u0915\u094D\u092F\u093E \u0915\u094B\u0908 \u0915\u0941\u091B \u092D\u0940 \u0924\u094B \u0928 \u0928\u0939\u0940\u0902 \u0939\u093E\u0901 \u0939\u093E\u0902 \u091C\u0940 \u092F\u0939 \u092F\u0947 \u0935\u0939 \u0935\u094B
\u0915\u0930 \u0915\u0930\u094B \u0915\u0930\u0924\u0947 \u0915\u0930\u0924\u093E \u0915\u0930\u0924\u0940 \u0930\u0939\u093E \u0930\u0939\u0940 \u0930\u0939\u0947 \u0939\u094B\u0924\u093E \u0939\u094B\u0924\u0940 \u0939\u094B\u0924\u0947 \u092C\u0924\u093E\u0913 \u092C\u0924\u093E\u0907\u090F \u092C\u0924\u093E\u090F\u0902 \u092C\u0924\u093E\u0907\u092F\u0947 \u0914\u0930 \u092F\u093E \u092A\u0930 \u090F\u0915 \u0907\u0938 \u0909\u0938`.split(/\s+/));
  var SYNONYMS = {
    // where
    kahan: ["where", "location", "address", "\u0915\u0939\u093E\u0901", "find"],
    kaha: ["where", "location", "address", "\u0915\u0939\u093E\u0901"],
    "\u0915\u0939\u093E\u0901": ["where", "location", "address"],
    "\u0915\u0939\u093E\u0902": ["where", "location", "address", "\u0915\u0939\u093E\u0901"],
    where: ["location", "address"],
    located: ["location", "address"],
    address: ["location"],
    // when / hours
    kab: ["when", "open", "hours", "time", "\u0915\u092C"],
    "\u0915\u092C": ["open", "hours", "\u0916\u0941\u0932\u0924\u093E", "when"],
    khulta: ["open", "hours", "\u0916\u0941\u0932\u0924\u093E"],
    khulega: ["open", "hours", "\u0916\u0941\u0932\u0924\u093E"],
    "\u0916\u0941\u0932\u0924\u093E": ["open", "hours"],
    band: ["close", "closed", "hours"],
    open: ["hours", "opening"],
    close: ["hours", "closing", "closed"],
    timing: ["hours", "time", "open"],
    timings: ["hours", "time", "open"],
    time: ["hours"],
    // price
    kitna: ["price", "cost", "\u20B9", "\u0915\u093F\u0924\u0928\u093E"],
    kitne: ["price", "cost", "\u20B9"],
    kitni: ["price", "cost", "\u20B9"],
    "\u0915\u093F\u0924\u0928\u093E": ["price", "\u0915\u0940\u092E\u0924", "\u0926\u093E\u092E"],
    "\u0915\u093F\u0924\u0928\u0947": ["price", "\u0915\u0940\u092E\u0924"],
    "\u0915\u093F\u0924\u0928\u0940": ["price", "\u0915\u0940\u092E\u0924"],
    daam: ["price", "cost"],
    keemat: ["price", "cost"],
    price: ["cost", "\u20B9"],
    cost: ["price", "\u20B9"],
    much: ["price", "\u20B9"],
    paisa: ["price", "cost", "pay"],
    paise: ["price", "cost", "pay"],
    // days (Hinglish / Hindi -> English)
    ravivar: ["sunday", "\u0930\u0935\u093F\u0935\u093E\u0930"],
    "\u0930\u0935\u093F\u0935\u093E\u0930": ["sunday"],
    itwar: ["sunday", "\u0930\u0935\u093F\u0935\u093E\u0930"],
    sunday: ["\u0930\u0935\u093F\u0935\u093E\u0930"],
    shanivar: ["saturday", "\u0936\u0928\u093F\u0935\u093E\u0930"],
    "\u0936\u0928\u093F\u0935\u093E\u0930": ["saturday"],
    saturday: ["\u0936\u0928\u093F\u0935\u093E\u0930"],
    somvar: ["monday", "\u0938\u094B\u092E\u0935\u093E\u0930"],
    "\u0938\u094B\u092E\u0935\u093E\u0930": ["monday"],
    monday: ["\u0938\u094B\u092E\u0935\u093E\u0930"],
    // common nouns
    "\u0935\u093E\u0908\u092B\u093E\u0908": ["wifi"],
    "\u0935\u093E\u0908-\u092B\u093E\u0908": ["wifi", "\u0935\u093E\u0908\u092B\u093E\u0908"],
    wifi: ["\u0935\u093E\u0908\u092B\u093E\u0908", "internet"],
    internet: ["wifi"],
    chai: ["tea", "\u091A\u093E\u092F"],
    "\u091A\u093E\u092F": ["chai", "tea"],
    tea: ["chai"],
    coffee: ["\u0915\u0949\u092B\u0940"],
    "\u0915\u0949\u092B\u0940": ["coffee"],
    khana: ["food", "snacks", "menu"],
    nashta: ["breakfast", "snacks"],
    menu: ["price"],
    pay: ["payment", "upi", "card"],
    payment: ["pay", "upi", "card"],
    "\u092A\u0947\u092E\u0947\u0902\u091F": ["payment", "pay"],
    parking: ["park"],
    delivery: ["deliver"],
    deliver: ["delivery"],
    pet: ["pets", "dogs"],
    pets: ["dogs"],
    dog: ["dogs", "pets"],
    phone: ["call", "number"],
    number: ["phone", "call"],
    call: ["phone"]
  };
  var LATIN_RE = /[a-z]/;
  var DEVANAGARI_RE = /[ऀ-ॿ]/;
  function normToken(t) {
    if (DEVANAGARI_RE.test(t)) {
      return t.replace(/ँ/g, "\u0902").replace(/़/g, "");
    }
    if (!LATIN_RE.test(t)) return t;
    let w = t;
    if (w.length > 4 && w.endsWith("ies")) w = w.slice(0, -3) + "y";
    else if (w.length > 3 && w.endsWith("s") && !w.endsWith("ss") && !w.endsWith("us")) w = w.slice(0, -1);
    w = w.replace(/(.)\1+/g, "$1");
    return w;
  }
  function words(text) {
    return text.normalize("NFC").toLowerCase().match(/[\p{L}\p{M}\p{N}]+|₹/gu) || [];
  }
  function isStop(w) {
    return STOP_EN.has(w) || STOP_HINGLISH.has(w) || STOP_HI.has(w);
  }
  function tokenize(text) {
    const out = [];
    for (const w of words(text)) {
      if (isStop(w)) continue;
      if (w.length < 2 && !/\p{N}|₹/u.test(w) && !DEVANAGARI_RE.test(w)) continue;
      out.push(normToken(w));
    }
    return out;
  }
  function queryTerms(query) {
    const terms = /* @__PURE__ */ new Map();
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
  function detectLang(text) {
    const dev = (text.match(/[ऀ-ॿ]/g) || []).length;
    const lat = (text.match(/[a-zA-Z]/g) || []).length;
    if (dev > 0 && dev >= lat * 0.5) return "hi";
    const ws = words(text);
    const markers = ws.filter((w) => STOP_HINGLISH.has(w) || /^(kahan|kaha|kab|kitna|kitne|kitni|kaise|kyun|kyon|kaun|chahiye|milega|milta|milti|khulta|khulega)$/.test(w)).length;
    if (ws.length && markers / ws.length >= 0.25 && markers >= 1) return "hinglish";
    return "en";
  }
  function search(index, query, k = 4) {
    const { N, avgdl, k1, b, postings, chunks } = index;
    const qt = queryTerms(query);
    const idf = (t) => {
      const df = postings[t] ? postings[t].length : 0;
      return Math.log(1 + (N - df + 0.5) / (df + 0.5));
    };
    let ownIdf = 0;
    for (const [t, w] of qt) if (w === 1) ownIdf += idf(t) || Math.log(1 + N + 0.5);
    const scores = /* @__PURE__ */ new Map();
    const covered = /* @__PURE__ */ new Map();
    for (const [t, w] of qt) {
      const plist = postings[t];
      if (!plist) continue;
      const i = idf(t);
      for (const [ci, tf] of plist) {
        const dl = chunks[ci].len;
        const s = w * i * (tf * (k1 + 1)) / (tf + k1 * (1 - b + b * dl / avgdl));
        scores.set(ci, (scores.get(ci) || 0) + s);
        if (w === 1) covered.set(ci, (covered.get(ci) || 0) + i);
        else covered.set(ci, (covered.get(ci) || 0) + i * 0.6);
      }
    }
    return [...scores.entries()].map(([ci, score]) => ({ chunk: chunks[ci], index: ci, score, coverage: ownIdf ? Math.min(1, (covered.get(ci) || 0) / ownIdf) : 0 })).sort((a, b2) => b2.score - a.score).slice(0, k);
  }
  function sentences(text) {
    const out = [];
    text.split("\n").forEach((line, ln) => {
      const parts = line.split(/(?<=[.!?।])\s+/);
      for (const p of parts) {
        const s = p.trim();
        if (s.length > 2) out.push({ s, ln });
      }
    });
    return out;
  }
  function anchorFor(chunk, ln) {
    let a = "";
    for (const [n, id] of chunk.marks || []) if (n <= ln) a = id;
    return a;
  }
  function extractiveAnswer(index, query, hits, minCoverage = 0.5) {
    if (!hits.length || hits[0].coverage < minCoverage) return null;
    const qt = queryTerms(query);
    const N = index.N;
    const idf = (t) => {
      const df = index.postings[t] ? index.postings[t].length : 0;
      return df ? Math.log(1 + (N - df + 0.5) / (df + 0.5)) : 0;
    };
    const generic = (t) => (index.postings[t] ? index.postings[t].length : 0) >= Math.max(2, N * 0.4);
    const own = tokenize(query);
    const pairs = new Set(own.slice(1).map((t, i) => own[i] + " " + t));
    const scoreOf = (text) => {
      const arr = tokenize(text);
      const toks = new Set(arr);
      let sc = 0;
      for (const [t, w] of qt) if (toks.has(t)) sc += w * idf(t) * (generic(t) ? 0.3 : 1);
      for (let i = 1; i < arr.length; i++) if (pairs.has(arr[i - 1] + " " + arr[i])) sc += 0.5 * (idf(arr[i - 1]) + idf(arr[i]));
      return { sc, n: toks.size };
    };
    const cands = [];
    hits.slice(0, 3).filter((h) => h.coverage >= minCoverage * 0.6).forEach((h, rank) => {
      const heads = new Set(h.chunk.heads || []);
      const lines = h.chunk.text.split("\n");
      let headScore = 0;
      let sinceHead = 0;
      sentences(h.chunk.text).forEach((x, pos) => {
        if (heads.has(x.ln)) {
          headScore = scoreOf(lines[x.ln]).sc;
          sinceHead = 0;
          return;
        }
        const { sc, n } = scoreOf(x.s);
        const total = sc + headScore * (sinceHead++ === 0 ? 1.5 : 0.6);
        if (total > 0) cands.push({ s: x.s, ln: x.ln, sc: total / Math.pow(Math.max(n, 4), 0.25) - rank * 0.15, hit: h, pos });
      });
    });
    if (!cands.length) return null;
    cands.sort((a, b) => b.sc - a.sc);
    const best = cands[0];
    const picked = [best];
    const next = cands.find((c) => c.hit === best.hit && c.ln === best.ln && c.pos === best.pos + 1 && c.sc >= best.sc * 0.5);
    if (next) picked.push(next);
    return { text: picked.map((c) => c.s).join(" "), hit: best.hit, anchor: anchorFor(best.hit.chunk, best.ln) };
  }

  // src/g2p.js
  var HINGLISH = {
    hai: "h\u02C8\u025B",
    hain: "h\u02C8\u025Bn",
    mein: "m\u02C8An",
    main: "m\u02C8An",
    hoon: "h\u02C8un",
    hu: "h\u02C8u",
    ke: "k\u02C8A",
    ki: "k\u02C8i",
    ka: "k\u02C8\u0251",
    ko: "k\u02C8O",
    se: "s\u02C8A",
    aur: "\u02C8\u0254\u0279",
    nahi: "n\u0259h\u02C8i",
    nahin: "n\u0259h\u02C8i",
    haan: "h\u02C8\u0251n",
    han: "h\u02C8\u0251n",
    ji: "\u02A4\u02C8i",
    yeh: "j\u02C8A",
    ye: "j\u02C8A",
    woh: "w\u02C8O",
    aap: "\u02C8\u0251p",
    aapka: "\u02C8\u0251pk\u0251",
    aapke: "\u02C8\u0251pkA",
    hum: "h\u02C8\u028Am",
    hamara: "h\u0259m\u02C8\u0251\u0279\u0251",
    hamare: "h\u0259m\u02C8\u0251\u0279A",
    hamari: "h\u0259m\u02C8\u0251\u0279i",
    mera: "m\u02C8A\u0279\u0251",
    mujhe: "m\u02C8\u028A\u02A4A",
    kya: "kj\u02C8\u0251",
    kab: "k\u02C8\u0259b",
    kahan: "k\u0259h\u02C8\u0251",
    kitna: "k\u02C8\u026Atn\u0251",
    kitne: "k\u02C8\u026AtnA",
    kitni: "k\u02C8\u026Atni",
    baje: "b\u02C8\u0259\u02A4A",
    subah: "s\u02C8\u028Ab\u0259",
    raat: "\u0279\u02C8\u0251t",
    shaam: "\u0283\u02C8\u0251m",
    tak: "t\u02C8\u0259k",
    par: "p\u02C8\u0259\u0279",
    pe: "p\u02C8A",
    milta: "m\u02C8\u026Alt\u0251",
    milti: "m\u02C8\u026Alti",
    milega: "m\u026Al\u02C8A\u0261\u0251",
    sakta: "s\u02C8\u0259kt\u0251",
    sakte: "s\u02C8\u0259ktA",
    khulta: "k\u02C8\u028Alt\u0251",
    band: "b\u02C8\u0259nd",
    liye: "l\u02C8\u026AjA",
    wala: "w\u02C8\u0251l\u0251",
    wali: "w\u02C8\u0251li",
    saamne: "s\u02C8\u0251mnA",
    paas: "p\u02C8\u0251s",
    ravivar: "\u0279\u0259v\u02C8iv\u0251\u0279",
    rupaye: "\u0279\u028Ap\u02C8\u0259jA",
    bhi: "b\u02C8i",
    toh: "t\u02C8O",
    bilkul: "b\u02C8\u026Alk\u028Al",
    accha: "\u02C8\u0259\u02A7\u02A7\u0251",
    achha: "\u02C8\u0259\u02A7\u02A7\u0251"
  };

  // src/widget.js
  var HINGLISH_WORDS = new Set([
    ...Object.keys(HINGLISH),
    "khuli",
    "khula",
    "khulti",
    "rehti",
    "rehta",
    "rehte",
    "hoti",
    "hota",
    "hote",
    "milegi",
    "milenge",
    "jaankari",
    "jankari",
    "yahan",
    "wahan",
    "dukaan",
    "dukan",
    "sabhi",
    "sab",
    "muft",
    "free",
    "dopahar",
    "lagta",
    "lagti",
    "lagte",
    "karte",
    "karta",
    "kar",
    "sakti",
    "chahiye",
    "mil",
    "jata",
    "jati",
    "jate",
    "deta",
    "dete",
    "lete",
    "leta",
    "hamesha",
    "abhi",
    "pehle",
    "baad",
    "andar",
    "bahar",
    "wale",
    "waale"
  ].flatMap((w) => tokenize(w)));
  var SCRIPT = document.currentScript;
  var SCRIPT_URL = SCRIPT ? SCRIPT.src : location.href;
  var ds = SCRIPT && SCRIPT.dataset || {};
  var params = new URLSearchParams(location.search);
  var modelAlias = (m) => !m ? "Qwen3-1.7B-q4f16_1-MLC" : /^(small|0\.6b)$/i.test(m) ? "Qwen3-0.6B-q4f16_1-MLC" : /^(default|1\.7b)$/i.test(m) ? "Qwen3-1.7B-q4f16_1-MLC" : m;
  var CFG = {
    index: new URL(ds.index || "kael-index.json", document.baseURI).href,
    // Phones get the small model unless the site picks one: 1.7B needs ~2 GB of GPU memory.
    model: modelAlias(params.get("kael-model") || ds.model || (navigator.userAgentData?.mobile || /Android|iPhone|iPad/i.test(navigator.userAgent) ? "small" : "")),
    autoload: (ds.autoload || "ask").toLowerCase(),
    // ask | open | page
    voice: (params.get("kael-voice") || ds.voice || "on") !== "off",
    webgpu: (params.get("kael-webgpu") || ds.webgpu || "auto").toLowerCase(),
    // auto | off
    site: ds.siteName || (document.title.split(/[|–—-]/)[0] || location.hostname).trim(),
    minCoverage: parseFloat(ds.minCoverage || "0.25"),
    debug: params.has("kael-debug"),
    workerBase: new URL("kael/", SCRIPT_URL).href
  };
  var REFUSAL = {
    en: "Sorry, that isn't on this site.",
    hi: "\u092E\u093E\u092B\u093C \u0915\u0940\u091C\u093F\u090F, \u092F\u0939 \u091C\u093E\u0928\u0915\u093E\u0930\u0940 \u0907\u0938 \u0938\u093E\u0907\u091F \u092A\u0930 \u0928\u0939\u0940\u0902 \u0939\u0948\u0964",
    hinglish: "Sorry, yeh jaankari is site par nahi hai."
  };
  var isRefusal = (t) => /isn'?t on this site|not on this site|is site par nahi|इस साइट पर नहीं|couldn'?t find/i.test(t);
  var S = {
    state: "idle",
    level: 0,
    index: null,
    indexPromise: null,
    gpu: null,
    llm: null,
    llmReady: false,
    llmLoading: null,
    llmProgress: 0,
    tts: null,
    ttsReady: false,
    ttsLoading: null,
    consent: false,
    audioCtx: null,
    analyser: null,
    playing: 0,
    playEnd: 0,
    queue: Promise.resolve(),
    stopToken: 0,
    recog: null,
    micLang: (document.documentElement.lang || "").startsWith("hi") ? "hi-IN" : "en-IN",
    busy: false,
    nextId: 1,
    history: [],
    lastAudio: [],
    metrics: [],
    loadInfo: {}
  };
  var log = (...a) => {
    if (CFG.debug) console.log("[KAEL]", ...a);
  };
  var now = () => performance.now();
  var emit = (name, detail) => document.dispatchEvent(new CustomEvent("kael:" + name, { detail }));
  var host = document.createElement("div");
  host.id = "kael-widget";
  host.setAttribute("data-kael-ignore", "");
  var root = host.attachShadow({ mode: "open" });
  root.innerHTML = `
<style>
  :host { all: initial; }
  * { box-sizing: border-box; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Noto Sans Devanagari", Roboto, sans-serif; }
  .wrap { position: fixed; right: 20px; bottom: 20px; z-index: 2147483000; display: flex; flex-direction: column; align-items: flex-end; gap: 12px; }
  .orb { width: 84px; height: 84px; border-radius: 22px; border: 1px solid rgba(97,224,255,.18); cursor: pointer; padding: 0;
         background: rgba(1,3,5,.92); box-shadow: 0 10px 40px rgba(0,20,40,.45), inset 0 0 22px rgba(41,133,255,.10); position: relative; }
  .orb:focus-visible { outline: 2px solid #61e0ff; outline-offset: 3px; }
  .orb canvas { width: 84px; height: 84px; display: block; }
  .orb .tag { position: absolute; left: 0; right: 0; bottom: 3px; text-align: center; font-size: 8.5px; letter-spacing: .18em; color: rgba(140,230,255,.75); font-weight: 600; pointer-events: none; }
  .panel { width: min(380px, calc(100vw - 40px)); max-height: min(560px, calc(100vh - 140px)); display: none; flex-direction: column;
           background: rgba(2,6,10,.95); color: #e8f8ff; border: 1px solid rgba(97,224,255,.20); border-radius: 18px;
           box-shadow: 0 18px 60px rgba(0,15,30,.55); overflow: hidden; backdrop-filter: blur(12px); }
  .panel.open { display: flex; }
  .head { padding: 12px 16px 10px; border-bottom: 1px solid rgba(97,224,255,.12); display: flex; align-items: center; gap: 10px; }
  .head b { font-size: 13px; letter-spacing: .2em; color: #8ce6ff; }
  .head span { font-size: 12px; color: rgba(200,235,250,.65); flex: 1; }
  .head button { background: none; border: 0; color: rgba(200,235,250,.6); font-size: 18px; cursor: pointer; padding: 2px 6px; }
  .log { padding: 12px 14px; overflow-y: auto; flex: 1; display: flex; flex-direction: column; gap: 10px; min-height: 120px; }
  .msg { max-width: 88%; padding: 9px 12px; border-radius: 14px; font-size: 14.5px; line-height: 1.45; white-space: pre-wrap; word-wrap: break-word; }
  .me { align-self: flex-end; background: rgba(41,133,255,.22); border: 1px solid rgba(41,133,255,.35); }
  .kael { align-self: flex-start; background: rgba(97,224,255,.07); border: 1px solid rgba(97,224,255,.18); }
  .kael .src { display: block; margin-top: 7px; font-size: 12.5px; }
  .kael .src a { color: #61e0ff; text-decoration: none; border-bottom: 1px solid rgba(97,224,255,.35); }
  .kael .meta { display: block; margin-top: 4px; font-size: 11px; color: rgba(200,235,250,.45); }
  .hint { font-size: 12.5px; color: rgba(200,235,250,.6); align-self: center; text-align: center; padding: 4px 8px; }
  .card { border: 1px solid rgba(97,224,255,.25); border-radius: 12px; padding: 10px 12px; font-size: 13px; color: rgba(225,245,255,.85); background: rgba(97,224,255,.05); }
  .card .row { display: flex; gap: 8px; margin-top: 8px; }
  .btn { background: rgba(97,224,255,.16); color: #bff1ff; border: 1px solid rgba(97,224,255,.4); border-radius: 9px; padding: 6px 11px; font-size: 13px; cursor: pointer; }
  .btn.ghost { background: transparent; border-color: rgba(200,235,250,.2); color: rgba(200,235,250,.7); }
  .status { padding: 0 14px; font-size: 11.5px; color: rgba(200,235,250,.55); min-height: 0; }
  .status.on { padding: 6px 14px 2px; }
  .bar { height: 3px; background: rgba(97,224,255,.12); border-radius: 2px; margin-top: 4px; overflow: hidden; display: none; }
  .bar.on { display: block; }
  .bar i { display: block; height: 100%; width: 0; background: linear-gradient(90deg, #2985ff, #61e0ff); transition: width .3s; }
  .inrow { display: flex; gap: 8px; padding: 10px 12px 12px; border-top: 1px solid rgba(97,224,255,.10); }
  .inrow input { flex: 1; background: rgba(255,255,255,.05); border: 1px solid rgba(97,224,255,.22); color: #eafaff; border-radius: 10px; padding: 9px 11px; font-size: 14.5px; outline: none; }
  .inrow input:focus { border-color: rgba(97,224,255,.6); }
  .icon { width: 38px; height: 38px; border-radius: 10px; border: 1px solid rgba(97,224,255,.3); background: rgba(97,224,255,.08); color: #8ce6ff; cursor: pointer; font-size: 15px; display: grid; place-items: center; }
  .icon.live { background: rgba(97,224,255,.3); color: #fff; }
  .lang { width: auto; padding: 0 8px; font-size: 12px; }
  /* phones and in-app web views: the panel becomes a bottom sheet, the orb stays clear of the home bar */
  @media (max-width: 520px) {
    .wrap { right: max(12px, env(safe-area-inset-right)); bottom: max(12px, env(safe-area-inset-bottom)); left: max(12px, env(safe-area-inset-left)); }
    .panel { width: 100%; max-height: calc(100dvh - 110px); border-radius: 16px; }
    .orb, .orb canvas { width: 68px; height: 68px; }
    .inrow input { font-size: 16px; } /* 16px stops iOS zooming into the field */
    .icon { width: 42px; height: 42px; }
  }
  @media (prefers-reduced-motion: reduce) { .bar i { transition: none; } }
</style>
<div class="wrap">
  <div class="panel" role="dialog" aria-label="KAEL, assistant for this site">
    <div class="head"><b>KAEL</b><span>answers from this site only</span>
      <button class="mute" title="Voice on/off" aria-label="Voice on or off">\u{1F50A}</button>
      <button class="close" title="Close" aria-label="Close">\xD7</button></div>
    <div class="log" aria-live="polite"></div>
    <div class="status"><span class="stxt"></span><div class="bar"><i></i></div></div>
    <form class="inrow">
      <input type="text" placeholder="Ask about this site\u2026" aria-label="Your question" autocomplete="off">
      <button type="button" class="icon lang" title="Voice language" aria-label="Voice language">EN</button>
      <button type="button" class="icon mic" title="Speak" aria-label="Speak">\u{1F399}</button>
    </form>
  </div>
  <button class="orb" aria-label="Ask KAEL" title="Ask KAEL"><canvas width="168" height="168"></canvas><span class="tag">KAEL</span></button>
</div>`;
  var $ = (s) => root.querySelector(s);
  var ui = {
    panel: $(".panel"),
    log: $(".log"),
    input: $("input"),
    form: $("form"),
    mic: $(".mic"),
    lang: $(".lang"),
    orb: $(".orb"),
    canvas: $("canvas"),
    status: $(".status"),
    stxt: $(".stxt"),
    bar: $(".bar"),
    barFill: $(".bar i"),
    mute: $(".mute"),
    close: $(".close")
  };
  ui.lang.textContent = S.micLang === "hi-IN" ? "\u0939\u093F" : "EN";
  function setStatus(text, progress) {
    ui.stxt.textContent = text || "";
    ui.status.classList.toggle("on", !!text);
    const showBar = typeof progress === "number";
    ui.bar.classList.toggle("on", showBar);
    if (showBar) ui.barFill.style.width = Math.round(progress * 100) + "%";
  }
  function addMsg(cls, text) {
    const d = document.createElement("div");
    d.className = "msg " + cls;
    d.textContent = text;
    ui.log.appendChild(d);
    ui.log.scrollTop = ui.log.scrollHeight;
    return d;
  }
  function setState(st) {
    if (S.state === st) return;
    S.state = st;
    host.dataset.state = st;
    ui.orb.setAttribute("aria-label", "Ask KAEL (" + st + ")");
    emit("state", { state: st });
  }
  var CYAN = [97, 224, 255];
  var BLUE = [41, 133, 255];
  var ICE = [219, 247, 255];
  var rgba = (c, a) => `rgba(${c[0]},${c[1]},${c[2]},${a})`;
  var specks = Array.from({ length: 26 }, () => ({ r: Math.random(), a: Math.random() * Math.PI * 2, z: Math.random() * 2 - 1, s: 0.4 + Math.random() * 0.9, v: 0.2 + Math.random() * 0.6 }));
  var orb = { rot: 0, g1: 0, g2: 0, scale: 0.9, glow: 0.2, core: 0.25, data: 0.1, speed: 0.3, t0: now(), last: now() };
  var ctx = ui.canvas.getContext("2d");
  var reduceMotion = matchMedia("(prefers-reduced-motion: reduce)").matches;
  function ring(cx, cy, rx, ry, rot, color, alpha, width, dash) {
    ctx.save();
    ctx.translate(cx, cy);
    ctx.rotate(rot);
    ctx.setLineDash(dash || []);
    for (const [w, a] of [[width * 5, alpha * 0.08], [width * 2.6, alpha * 0.22], [width * 1.3, alpha * 0.55], [width * 0.7, Math.min(1, alpha * 1.15)]]) {
      ctx.beginPath();
      ctx.ellipse(0, 0, Math.max(0.01, rx), Math.max(0.01, ry), 0, 0, Math.PI * 2);
      ctx.strokeStyle = rgba(color, a);
      ctx.lineWidth = w;
      ctx.stroke();
    }
    ctx.restore();
  }
  function drawOrb() {
    const t = now();
    const dt = Math.min(0.05, (t - orb.last) / 1e3);
    orb.last = t;
    let lv = 0;
    if (S.state === "speaking" && S.analyser) {
      const buf = new Uint8Array(S.analyser.fftSize);
      S.analyser.getByteTimeDomainData(buf);
      let sum = 0;
      for (const v of buf) sum += ((v - 128) / 128) ** 2;
      lv = Math.min(1, Math.sqrt(sum / buf.length) * 4.5);
    } else if (S.state === "listening") lv = 0.35 + 0.25 * Math.sin(t / 180) * Math.sin(t / 470);
    S.level += (lv - S.level) * 0.25;
    lv = S.level;
    let target;
    if (S.state === "listening") target = [0.94 + 0.16 * lv, 0.55 + 0.45 * lv, 0.45 + 0.4 * lv, 0.6 + 1.6 * lv, 1];
    else if (S.state === "speaking") target = [0.97 + 0.1 * lv, 0.65 + 0.35 * lv, 0.6 + 0.9 * lv, 0.8 + 1.2 * lv, 1.4];
    else if (S.state === "thinking") {
      const p = 0.5 + 0.5 * Math.sin(t / 160);
      target = [0.95 + 0.03 * p, 0.5 + 0.3 * p, 0.5 + 0.5 * p, 1.6, 3.5];
    } else if (S.preparing) {
      const p = 0.5 + 0.5 * Math.sin(t / 900);
      target = [0.9 + 0.03 * p, 0.25 + 0.25 * p, 0.3 + 0.25 * p, 0.3, 0.5];
    } else target = [0.9, 0.2, 0.25, 0.1, 0.3];
    const k = 0.12;
    orb.scale += (target[0] - orb.scale) * k;
    orb.glow += (target[1] - orb.glow) * k;
    orb.core += (target[2] - orb.core) * k;
    orb.data += (target[3] - orb.data) * k;
    orb.speed += (target[4] - orb.speed) * k;
    const sp = reduceMotion ? 0.15 : orb.speed;
    orb.rot += dt * sp * (2 * Math.PI / 14);
    orb.g1 -= dt * sp * (2 * Math.PI / 6);
    orb.g2 += dt * sp * (2 * Math.PI / 8.5);
    const W = ui.canvas.width, cx = W / 2, cy = W / 2 - 6, R = W * 0.3 * orb.scale;
    ctx.clearRect(0, 0, W, W);
    ctx.globalCompositeOperation = "lighter";
    const g = ctx.createRadialGradient(cx, cy, 0, cx, cy, R * 1.9);
    g.addColorStop(0, rgba(CYAN, 0.3 * orb.glow));
    g.addColorStop(0.45, rgba(BLUE, 0.18 * orb.glow));
    g.addColorStop(1, rgba(BLUE, 0));
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, W, W);
    ctx.save();
    ctx.beginPath();
    ctx.arc(cx, cy, R, 0, Math.PI * 2);
    ctx.clip();
    ctx.fillStyle = rgba(CYAN, 0.035 + 0.03 * orb.glow);
    const off = t / 60 % 6;
    for (let y = cy - R + off; y < cy + R; y += 6) ctx.fillRect(cx - R, y, 2 * R, 1);
    ctx.restore();
    const tilt = 0.2;
    [[1, 2], [0.6, 1.2], [0.9, 1.7], [0.5, 1.1]].forEach(([a, w], i) => {
      const phi = orb.rot + i * Math.PI / 4;
      ring(cx, cy, R * Math.abs(Math.cos(phi)), R, tilt, CYAN, a * (0.55 + 0.45 * orb.glow + 0.25), w);
    });
    ring(cx, cy, R, R * 0.26, tilt, BLUE, 0.55, 0.9, [2, 5]);
    ring(cx, cy, R * 0.33 * Math.abs(Math.cos(orb.g1)), R * 0.33, 1.1, CYAN, 0.75, 1);
    ring(cx, cy, R * 0.24, R * 0.24 * Math.abs(Math.cos(orb.g2)), 0.4, CYAN, 0.75, 1);
    ring(cx, cy, R + 1, R + 1, 0, ICE, 0.32, 0.8);
    for (const p of specks) {
      p.a += dt * p.v * sp * 0.8;
      const rr = R * (0.25 + 0.7 * p.r);
      const x = cx + rr * Math.cos(p.a) * Math.sqrt(1 - p.z * p.z), y = cy + rr * p.z * 0.9;
      ctx.fillStyle = rgba(ICE, Math.min(1, 0.15 + 0.5 * orb.data) * (0.5 + 0.5 * Math.sin(t / 300 + p.a * 3)));
      ctx.fillRect(x, y, 1.6 * p.s, 1.6 * p.s);
    }
    const cr = R * (0.35 + 0.35 * orb.core);
    const c = ctx.createRadialGradient(cx, cy, 0, cx, cy, cr);
    c.addColorStop(0, rgba([255, 255, 255], 0.85 * Math.min(1, orb.core + 0.2)));
    c.addColorStop(0.14, rgba(ICE, 0.55 * orb.core));
    c.addColorStop(0.45, rgba(CYAN, 0.18 * orb.core));
    c.addColorStop(1, rgba(BLUE, 0));
    ctx.fillStyle = c;
    ctx.beginPath();
    ctx.arc(cx, cy, cr, 0, Math.PI * 2);
    ctx.fill();
    ctx.globalCompositeOperation = "source-over";
    requestAnimationFrame(drawOrb);
  }
  requestAnimationFrame(drawOrb);
  function loadIndex() {
    if (!S.indexPromise) {
      const t0 = now();
      S.indexPromise = fetch(CFG.index).then((r) => {
        if (!r.ok) throw new Error("index " + r.status);
        return r.json();
      }).then((ix) => {
        S.index = ix;
        S.loadInfo.indexMs = now() - t0;
        log("index", ix.N, "chunks");
        return ix;
      });
    }
    return S.indexPromise;
  }
  var pageTitle = (chunk) => {
    const t = S.index.pages[chunk.page]?.title || chunk.url;
    const parts = t.split(/\s[|–—]\s/);
    return (parts.length > 1 ? parts[parts.length - 1] : t).trim();
  };
  var chunkHref = (chunk, anchor) => {
    const base = chunk.url.split("#")[0];
    return new URL(base + (anchor ? "#" + anchor : chunk.url.includes("#") ? "#" + chunk.url.split("#")[1] : ""), CFG.index).href;
  };
  async function hasWebGPU() {
    if (S.gpu !== null) return S.gpu;
    if (CFG.webgpu === "off" || !navigator.gpu) {
      S.gpu = false;
      return false;
    }
    try {
      S.gpu = !!await navigator.gpu.requestAdapter();
    } catch {
      S.gpu = false;
    }
    return S.gpu;
  }
  function llmWorker() {
    if (!S.llm) {
      S.llm = new Worker(CFG.workerBase + "llm-worker.js", { type: "module" });
      S.llmHandlers = /* @__PURE__ */ new Map();
      S.llm.onmessage = (ev) => {
        const m = ev.data;
        if (m.type === "progress") {
          S.llmProgress = m.progress;
          setStatus("KAEL is getting ready\u2026", m.progress);
          emit("progress", { what: "llm", progress: m.progress, text: m.text });
        } else if (m.id && S.llmHandlers.has(m.id)) S.llmHandlers.get(m.id)(m);
        else if (m.type === "probe" || m.type === "ready" || m.type === "error") S.llmHandlers.get(m.type)?.(m);
      };
    }
    return S.llm;
  }
  function llmCall(type, payload) {
    llmWorker();
    const replies = type === "load" ? ["ready", "error"] : [type];
    return new Promise((resolve) => {
      const done = (m) => {
        replies.forEach((r) => S.llmHandlers.delete(r));
        resolve(m);
      };
      replies.forEach((r) => S.llmHandlers.set(r, done));
      llmWorker().postMessage({ type, ...payload });
    });
  }
  async function modelCached() {
    const r = await llmCall("probe", { model: CFG.model });
    return !!(r && r.ok && r.cached);
  }
  function loadLLM() {
    if (S.llmLoading) return S.llmLoading;
    const t0 = now();
    S.llmLoading = (async () => {
      if (!await hasWebGPU()) return false;
      if (navigator.storage?.persist) navigator.storage.persist().catch(() => {
      });
      S.preparing = true;
      setStatus("KAEL is getting ready\u2026", 0);
      const r = await llmCall("load", { model: CFG.model });
      if (r.type === "error") {
        S.preparing = false;
        setStatus("");
        S.loadInfo.llmError = r.message;
        console.warn("[KAEL] model:", r.message);
        emit("llm-error", r);
        return false;
      }
      S.llmReady = true;
      S.preparing = false;
      S.loadInfo.llmMs = now() - t0;
      setStatus("");
      emit("ready", { what: "llm", model: CFG.model, ms: S.loadInfo.llmMs });
      return true;
    })();
    return S.llmLoading;
  }
  function audioCtx() {
    if (!S.audioCtx) {
      S.audioCtx = new (window.AudioContext || window.webkitAudioContext)();
      S.analyser = S.audioCtx.createAnalyser();
      S.analyser.fftSize = 512;
      S.analyser.connect(S.audioCtx.destination);
    }
    if (S.audioCtx.state === "suspended") S.audioCtx.resume().catch(() => {
    });
    return S.audioCtx;
  }
  function ttsWorker() {
    if (!S.tts) {
      S.tts = new Worker(CFG.workerBase + "tts-worker.js", { type: "module" });
      S.ttsWaiters = /* @__PURE__ */ new Map();
      S.tts.onmessage = (ev) => {
        const m = ev.data;
        if (m.type === "progress") {
          emit("progress", { what: "tts", ...m });
          if (!S.llmLoading || S.llmReady) setStatus("KAEL is getting ready\u2026", (m.progress || 0) / 100);
        } else if (m.type === "ready") {
          S.ttsReady = true;
          S.loadInfo.tts = { device: m.device, dtype: m.dtype, ms: m.ms };
          emit("ready", { what: "tts", ...m });
          if (S.llmReady || !S.llmLoading) setStatus("");
          S.ttsWaiters.get("ready")?.(m);
        } else if (S.ttsWaiters.has(m.id)) {
          S.ttsWaiters.get(m.id)(m);
          S.ttsWaiters.delete(m.id);
        } else if (m.type === "error") {
          console.warn("[KAEL] voice:", m.message);
          S.loadInfo.ttsError = m.message;
        }
      };
    }
    return S.tts;
  }
  function loadTTS() {
    if (!S.ttsLoading) S.ttsLoading = new Promise((res) => {
      ttsWorker();
      S.ttsWaiters.set("ready", res);
      S.tts.postMessage({ type: "load", device: S.gpu ? "webgpu" : "wasm" });
    });
    return S.ttsLoading;
  }
  function kokoroSay(text) {
    return new Promise((res) => {
      const id = "a" + S.nextId++;
      ttsWorker();
      S.ttsWaiters.set(id, res);
      S.tts.postMessage({ type: "speak", id, text });
    });
  }
  var maleHindiVoice;
  function findMaleHindiVoice() {
    if (maleHindiVoice !== void 0) return maleHindiVoice;
    const voices = speechSynthesis?.getVoices?.() || [];
    if (!voices.length) return null;
    maleHindiVoice = voices.find((v) => /^hi[-_]IN$/i.test(v.lang) && /\b(madhur|hemant|aarav|prabhat|kunal|male)\b/i.test(v.name) && !/female/i.test(v.name)) || null;
    return maleHindiVoice;
  }
  if (window.speechSynthesis) speechSynthesis.onvoiceschanged = () => {
    maleHindiVoice = void 0;
    findMaleHindiVoice();
  };
  function speak(text, m) {
    text = text.replace(/[*_#`>]/g, "").trim();
    if (!text || !CFG.voice || S.muted) return;
    const token = S.stopToken;
    const hindi = /[ऀ-ॿ]/.test(text);
    if (hindi) {
      const v = findMaleHindiVoice();
      if (!v) {
        m.voice = m.voice || "none (no male hi-IN voice in this browser: text only)";
        return;
      }
      m.voice = "speechSynthesis " + v.name;
      S.queue = S.queue.then(() => new Promise((res) => {
        if (token !== S.stopToken) return res();
        const u = new SpeechSynthesisUtterance(text);
        u.voice = v;
        u.lang = v.lang;
        u.onstart = () => {
          if (!m.tFirstAudio) m.tFirstAudio = now() - m.t0;
          setState("speaking");
        };
        u.onend = u.onerror = () => res();
        speechSynthesis.speak(u);
      }));
      return;
    }
    if (!S.ttsLoading) {
      m.voice = m.voice || "none (voice not downloaded yet)";
      return;
    }
    m.voice = "kokoro am_michael";
    const tSent = now() - m.t0;
    const gen = kokoroSay(text);
    S.queue = S.queue.then(async () => {
      const r = await gen;
      if (token !== S.stopToken || r.type !== "audio") {
        if (r.type === "error") m.ttsError = r.message;
        return;
      }
      S.lastAudio.push({ audio: r.audio, rate: r.rate, text });
      (m.ttsLog ||= []).push({ sentAt: Math.round(tSent), readyAt: Math.round(now() - m.t0), synthMs: Math.round(r.ms), words: text.split(/\s+/).length });
      const ac = audioCtx();
      const buf = ac.createBuffer(1, r.audio.length, r.rate);
      buf.copyToChannel(r.audio, 0);
      const src = ac.createBufferSource();
      src.buffer = buf;
      src.connect(S.analyser);
      const start = Math.max(ac.currentTime + 0.02, S.playEnd);
      src.start(start);
      S.playEnd = start + buf.duration;
      S.playing++;
      S.sources = (S.sources || []).concat(src);
      const lead = (start - ac.currentTime) * 1e3;
      if (!m.tFirstAudio) m.tFirstAudio = now() - m.t0 + Math.max(0, lead);
      setTimeout(() => {
        if (token !== S.stopToken) return;
        setState("speaking");
      }, Math.max(0, lead));
      src.onended = () => {
        S.playing--;
        if (S.playing <= 0 && !S.busy && S.state === "speaking") setState("idle");
      };
      m.ttsMs = (m.ttsMs || 0) + r.ms;
    });
  }
  function stopSpeaking() {
    S.stopToken++;
    (S.sources || []).forEach((s) => {
      try {
        s.stop();
      } catch {
      }
    });
    S.sources = [];
    S.playing = 0;
    S.playEnd = 0;
    if (window.speechSynthesis) speechSynthesis.cancel();
    if (S.state === "speaking") setState("idle");
  }
  var LANG_NAME = {
    en: "English",
    hi: "Hindi, written in Devanagari script",
    hinglish: "Hinglish: Hindi sentences written ONLY in Roman (English) letters. Keep names, prices, times and places exactly as in the SITE TEXT. Never use Devanagari script"
  };
  var HINGLISH_EXAMPLE = [
    "Style example for Hinglish (a different, made-up shop; never use its facts):",
    "Q: kya home delivery milti hai? A: Haan, home delivery milti hai.",
    "Q: kya card se payment ho sakta hai? A: Nahi, yahan sirf cash chalta hai.",
    "Q: aapki shop kahan hai? A: Hamari shop Lotus Lane par hai, Rose Garden ke saamne."
  ].join("\n");
  function trimChunk(text, heads, q) {
    const all = [...queryTerms(q).entries()];
    const ix = S.index;
    const df = (t) => (ix.postings[t] || []).length;
    const useful = (t) => df(t) > 0 && df(t) < Math.max(2, ix.N * 0.4);
    let specific = all.filter(([t, w]) => w === 1 && useful(t)).map(([t]) => t);
    if (!specific.length) specific = all.filter(([t]) => useful(t)).map(([t]) => t);
    const qt = new Set(specific.length ? specific : all.map(([t]) => t));
    const lines = text.split("\n");
    const headSet = new Set(heads || []);
    const keep = /* @__PURE__ */ new Set();
    lines.forEach((l, i) => {
      if (!tokenize(l).some((t) => qt.has(t))) return;
      keep.add(i);
      if (headSet.has(i) && i + 1 < lines.length) keep.add(i + 1);
      for (let j = i - 1; j >= 0; j--) if (headSet.has(j)) {
        keep.add(j);
        break;
      }
    });
    if (!keep.size) return lines.slice(0, 3).join("\n");
    return lines.filter((_, i) => keep.has(i)).join("\n");
  }
  function buildMessages(q, lang, hits) {
    const ctxText = hits.map((h) => `Page "${pageTitle(h.chunk)}":
${trimChunk(h.chunk.text, h.chunk.heads, q)}`).join("\n\n");
    const system = [
      `You are KAEL, a friendly male voice assistant on the website "${CFG.site}".`,
      "Answer ONLY with facts written in the SITE TEXT below. Never use outside knowledge, never guess.",
      "Questions about anything the SITE TEXT does not mention (news, sports, other businesses, general knowledge) are never answered.",
      `If the SITE TEXT does not state the answer, reply exactly: "${REFUSAL[lang]}"`,
      "Start directly with the answer. Do not repeat the question.",
      `Reply in ${LANG_NAME[lang]}. Use 1 to 3 short sentences of plain text: no lists, no markdown, no links.`,
      "You are male: whenever you refer to yourself in Hindi or Hinglish, use masculine verb endings (sakta, raha, hoon), never feminine ones (sakti, rahi).",
      "Answer only what was asked, nothing extra.",
      ...lang === "hinglish" ? ["", HINGLISH_EXAMPLE] : [],
      "",
      "SITE TEXT:",
      ctxText
    ].join("\n");
    const hint = lang === "hinglish" ? '\n(Reply in Hinglish, in Roman letters, like: "Haan, ... hai.")' : "";
    return [{ role: "system", content: system }, { role: "user", content: q + hint + " /no_think" }];
  }
  function pickSource(answer, q, hits) {
    if (!hits.length) return null;
    const a = new Set(tokenize(answer + " " + q));
    let best = null;
    hits.forEach((h, rank) => {
      const lines = sentences(h.chunk.text);
      let bestLine = null;
      for (const x of lines) {
        const toks = tokenize(x.s);
        if (!toks.length) continue;
        const ov = toks.filter((t) => a.has(t)).length / Math.sqrt(toks.length);
        if (!bestLine || ov > bestLine.ov) bestLine = { ov, ln: x.ln };
      }
      const sc = (bestLine ? bestLine.ov : 0) + 0.25 * h.score / (hits[0].score || 1) - rank * 0.05;
      if (!best || sc > best.sc) best = { sc, hit: h, ln: bestLine ? bestLine.ln : 0 };
    });
    return { hit: best.hit, anchor: anchorFor(best.hit.chunk, best.ln) };
  }
  var ANSWER_FILLER = /* @__PURE__ */ new Set(["yes", "sorry", "sure", "available", "hamara", "hamare", "hamari", "humara", "apna", "apne", "sakta", "sakte", "haan", "\u0939\u093E\u0901", "\u0939\u093E\u0902", "\u091C\u0940", "\u0939\u092E\u093E\u0930\u093E", "\u0939\u092E\u093E\u0930\u0947", "\u0939\u092E\u093E\u0930\u0940", "\u0938\u0915\u0924\u093E", "\u0938\u0915\u0924\u0947", "\u0909\u092A\u0932\u092C\u094D\u0927", "bilkul", "\u092C\u093F\u0932\u094D\u0915\u0941\u0932"]);
  function grounded(answer, hits, m) {
    const ctx2 = new Set(tokenize(hits.map((h) => pageTitle(h.chunk) + " " + (h.chunk.heading || "") + " " + h.chunk.text).join("\n")));
    const ok = (t) => ctx2.has(t) || (SYNONYMS[t] || []).some((x) => tokenize(x).some((y) => ctx2.has(y)));
    const toks = tokenize(answer).filter((t) => !ANSWER_FILLER.has(t) && !HINGLISH_WORDS.has(t));
    if (!toks.length) return true;
    const missing = toks.filter((t) => !ok(t));
    const numbersOk = toks.filter((t) => /^\d+$/.test(t)).every((t) => ctx2.has(t));
    const score = +(1 - missing.length / toks.length).toFixed(2);
    m.grounding = Math.min(m.grounding ?? 1, score);
    if (missing.length) m.ungroundedWords = (m.ungroundedWords || []).concat(missing).slice(0, 8);
    return numbersOk && score >= 0.6;
  }
  var DEV_TO_ROMAN = { "\u092E\u0947\u0902": "mein", "\u0939\u0948": "hai", "\u0939\u0948\u0902": "hain", "\u0915\u093E": "ka", "\u0915\u0940": "ki", "\u0915\u0947": "ke", "\u0938\u0947": "se", "\u0924\u0915": "tak", "\u092A\u0930": "par", "\u0915\u094B": "ko", "\u0914\u0930": "aur", "\u0939\u093E\u0901": "haan", "\u0939\u093E\u0902": "haan", "\u0928\u0939\u0940\u0902": "nahi", "\u092D\u0940": "bhi", "\u0916\u0941\u0932\u0924\u093E": "khulta", "\u0916\u0941\u0932\u093E": "khula", "\u092C\u091C\u0947": "baje", "\u0938\u0941\u092C\u0939": "subah", "\u0930\u093E\u0924": "raat", "\u0939\u092E": "hum", "\u0939\u092E\u093E\u0930\u093E": "hamara", "\u0939\u092E\u093E\u0930\u0940": "hamari" };
  var dropRepeats = (t) => t.replace(/\b(\p{L}+)(?:\s+\1\b)+/gu, "$1");
  var romanizeLeaks = (t) => t.replace(/[\u0900-\u097F]+/g, (w) => DEV_TO_ROMAN[w] || w).replace(/।/g, ".");
  var cleanLLM = (t) => t.replace(/<think>[\s\S]*?<\/think>/g, "").replace(/<think>[\s\S]*$/, "").replace(/\s*\/no_think/g, "").replace(/^\s+/, "");
  async function ask(q, opts = {}) {
    q = (q || "").trim();
    if (!q || S.busy) return null;
    stopSpeaking();
    S.busy = true;
    const m = { q, t0: now(), lang: detectLang(q), path: "", via: opts.via || "text" };
    addMsg("me", q);
    const bubble = addMsg("kael", "\u2026");
    setState("thinking");
    try {
      const ix = await loadIndex();
      let hits = search(ix, q, 4);
      if (m.lang !== "hi") {
        const latin = hits.map((h) => {
          const text = h.chunk.text.split("\n").filter((l) => !/[\u0900-\u097F]{4,}/.test(l.replace(/\s/g, ""))).join("\n");
          return text === h.chunk.text ? h : { ...h, chunk: { ...h.chunk, text, marks: [], heads: [] } };
        }).filter((h) => h.chunk.text.trim());
        if (latin.length) hits = latin;
      }
      hits = hits.slice(0, 3);
      m.hits = hits.map((h) => ({ url: h.chunk.url, score: +h.score.toFixed(3), coverage: +h.coverage.toFixed(2) }));
      let answer = "", source = null;
      const answerable = hits.length && hits[0].coverage >= CFG.minCoverage;
      const useLLM = S.llmReady && opts.mode !== "extractive";
      if (!answerable && !opts.noGuard) {
        m.path = "guard";
        answer = REFUSAL[m.lang];
        bubble.textContent = answer;
        m.tFirst = now() - m.t0;
        speak(answer, m);
      } else if (useLLM) {
        m.path = "llm";
        m.model = CFG.model;
        const id = "q" + S.nextId++;
        let raw = "", shown = "", done = 0, failed = false, refusing = false;
        const nextChunk = (final) => {
          const rest = shown.slice(done);
          const sent = /[.!?।](?=\s|$)/.exec(rest);
          let cut = sent ? sent.index + 1 : -1;
          if (cut < 0 && !m.chunks) {
            const re = /[,;:](?=\s)/g;
            let mm;
            while (mm = re.exec(rest)) {
              if (rest.slice(0, mm.index).trim().split(/\s+/).length >= 6) {
                cut = mm.index + 1;
                break;
              }
            }
          }
          if (cut < 0 && final && rest.trim()) cut = rest.length;
          if (cut < 0) return null;
          done += cut;
          return rest.slice(0, cut).trim();
        };
        const checkAndSpeak = (final) => {
          if (failed) return;
          if (!refusing && isRefusal(shown)) refusing = true;
          let chunk;
          while ((chunk = nextChunk(final)) !== null) {
            if (!chunk) continue;
            if (!refusing && !grounded(chunk, hits, m, ix)) {
              failed = true;
              m.rejected = shown;
              S.llm.postMessage({ type: "stop" });
              return;
            }
            m.chunks = (m.chunks || 0) + 1;
            speak(chunk, m);
          }
        };
        await new Promise((resolve) => {
          S.llmHandlers.set(id, (msg) => {
            if (msg.type === "token") {
              raw += msg.text;
              shown = dropRepeats(cleanLLM(raw));
              if (m.lang === "hinglish") shown = romanizeLeaks(shown);
              if (shown && !m.tFirst && /\S/.test(shown)) m.tFirst = now() - m.t0;
              if (shown && !failed) bubble.textContent = shown;
              ui.log.scrollTop = ui.log.scrollHeight;
              checkAndSpeak(false);
            } else if (msg.type === "done") {
              m.usage = msg.usage;
              S.llmHandlers.delete(id);
              resolve();
            } else if (msg.type === "error") {
              m.error = msg.message;
              S.llmHandlers.delete(id);
              resolve();
            }
          });
          S.llm.postMessage({ type: "chat", id, messages: buildMessages(q, m.lang, hits), max_tokens: 140 });
        });
        if (!failed) checkAndSpeak(true);
        answer = shown.trim();
        if (!failed && answer && !isRefusal(answer)) {
          const qs = new Set(tokenize(q)), as = tokenize(answer).filter((t) => !HINGLISH_WORDS.has(t));
          if (as.length && as.filter((t) => qs.has(t)).length / as.length >= 0.8 && /\?\s*$/.test(answer)) {
            m.rejected = answer;
            m.echo = true;
            answer = "";
            shown = "";
            stopSpeaking();
          }
        }
        if (failed) {
          stopSpeaking();
          setState("thinking");
          m.path = "llm-ungrounded->refused";
          answer = REFUSAL[m.lang];
          bubble.textContent = answer;
          speak(answer, m);
        } else if (!answer) {
          const ex = extractiveAnswer(ix, q, hits, CFG.minCoverage);
          answer = ex ? ex.text : REFUSAL[m.lang];
          m.path = "llm-empty->extractive";
          if (ex) source = { hit: ex.hit, anchor: ex.anchor };
          bubble.textContent = answer;
          speak(answer, m);
        } else if (!isRefusal(answer)) {
          source = pickSource(answer, q, hits);
        }
      } else {
        const ex = extractiveAnswer(ix, q, hits, Math.max(CFG.minCoverage, 0.45));
        m.path = "extractive";
        if (ex) {
          answer = ex.text;
          source = { hit: ex.hit, anchor: ex.anchor };
        } else answer = REFUSAL[m.lang];
        bubble.textContent = answer;
        m.tFirst = now() - m.t0;
        speak(answer, m);
      }
      m.answer = answer;
      m.tDone = now() - m.t0;
      if (source) m.source = chunkHref(source.hit.chunk, source.anchor);
      ui.log.scrollTop = ui.log.scrollHeight;
    } catch (e) {
      m.error = String(e && e.message || e);
      console.warn("[KAEL]", m.error);
      bubble.textContent = "Sorry, I couldn\u2019t answer that just now. Please try again.";
    } finally {
      S.busy = false;
      await S.queue;
      const ac = S.audioCtx;
      const left = ac && S.playEnd > ac.currentTime ? (S.playEnd - ac.currentTime) * 1e3 : 0;
      m.tSpeechScheduled = now() - m.t0;
      m.tSpeechEnd = m.tSpeechScheduled + left;
      if (!S.playing && !(window.speechSynthesis && speechSynthesis.speaking) && S.state !== "listening") setState("idle");
      if (S.state === "thinking") setState("idle");
      const out = { ...m };
      delete out.t0;
      for (const k of ["tFirst", "tDone", "tFirstAudio", "tSpeechScheduled", "tSpeechEnd", "ttsMs"]) if (typeof out[k] === "number") out[k] = Math.round(out[k]);
      S.metrics.push(out);
      emit("answer", out);
      log(out);
    }
    return S.metrics[S.metrics.length - 1];
  }
  var SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SR) {
    ui.mic.disabled = true;
    ui.mic.title = "Voice input is not supported in this browser: please type";
    ui.mic.style.opacity = 0.35;
    ui.lang.style.display = "none";
  }
  async function listen() {
    if (!SR) return;
    if (S.recog) {
      S.recog.stop();
      return;
    }
    stopSpeaking();
    const r = new SR();
    r.lang = S.micLang;
    r.interimResults = true;
    r.maxAlternatives = 1;
    r.continuous = false;
    try {
      if ("processLocally" in r && SR.available) {
        const st = await SR.available({ langs: [r.lang], processLocally: true });
        if (st === "available") {
          r.processLocally = true;
          S.loadInfo.speechRecognition = "on-device";
        } else S.loadInfo.speechRecognition = "browser service (" + st + " on-device)";
      } else S.loadInfo.speechRecognition = "browser service";
    } catch {
      S.loadInfo.speechRecognition = "browser service";
    }
    S.recog = r;
    let finalText = "";
    r.onstart = () => {
      setState("listening");
      ui.mic.classList.add("live");
      ui.input.placeholder = S.micLang === "hi-IN" ? "\u092C\u094B\u0932\u093F\u090F\u2026" : "Listening\u2026";
    };
    r.onresult = (e) => {
      let interim = "";
      for (let i = e.resultIndex; i < e.results.length; i++) {
        const t = e.results[i][0].transcript;
        if (e.results[i].isFinal) finalText += t;
        else interim += t;
      }
      ui.input.value = finalText || interim;
    };
    r.onerror = (e) => {
      setStatus(e.error === "not-allowed" ? "Microphone is blocked. You can type instead." : "I couldn\u2019t hear that. You can type instead.");
      setTimeout(() => setStatus(""), 4e3);
      emit("listen-error", { error: e.error });
    };
    r.onend = () => {
      S.recog = null;
      ui.mic.classList.remove("live");
      ui.input.placeholder = "Ask about this site\u2026";
      if (S.state === "listening") setState("idle");
      const q = finalText.trim();
      if (q) {
        ui.input.value = "";
        ask(q, { via: "voice" });
      }
    };
    r.start();
  }
  function consentCard() {
    if (root.querySelector(".card")) return;
    const card = document.createElement("div");
    card.className = "card";
    card.innerHTML = `KAEL can answer in his own words and speak to you after a one-time setup on this device. It is a large download, so Wi-Fi is best. It stays on your device for next time.<div class="row"><button class="btn yes">Set up KAEL</button><button class="btn ghost no">Not now</button></div>`;
    card.querySelector(".yes").onclick = () => {
      card.remove();
      S.consent = true;
      startModels();
    };
    card.querySelector(".no").onclick = () => {
      card.remove();
    };
    ui.log.appendChild(card);
  }
  function voiceCard() {
    if (root.querySelector(".card") || !CFG.voice) return;
    const card = document.createElement("div");
    card.className = "card";
    card.innerHTML = `Would you like KAEL to speak his answers? This needs a one-time download on this device.<div class="row"><button class="btn yes">Turn on voice</button><button class="btn ghost no">Text only</button></div>`;
    card.querySelector(".yes").onclick = () => {
      card.remove();
      S.consent = true;
      loadTTS();
    };
    card.querySelector(".no").onclick = () => {
      card.remove();
    };
    ui.log.appendChild(card);
  }
  async function startModels() {
    const gpu = await hasWebGPU();
    if (CFG.voice) loadTTS();
    if (gpu) await loadLLM();
  }
  var opened = false;
  async function open() {
    ui.panel.classList.add("open");
    ui.input.focus({ preventScroll: true });
    if (opened) return;
    opened = true;
    addMsg("kael", document.documentElement.lang.startsWith("hi") ? "\u0928\u092E\u0938\u094D\u0924\u0947, \u092E\u0948\u0902 KAEL \u0939\u0942\u0901\u0964 \u0907\u0938 \u0938\u093E\u0907\u091F \u0915\u0947 \u092C\u093E\u0930\u0947 \u092E\u0947\u0902 \u0915\u0941\u091B \u092D\u0940 \u092A\u0942\u091B\u093F\u090F\u0964" : `Hi, I'm KAEL. Ask me anything about ${CFG.site}. I answer only from this site's pages.`);
    loadIndex().catch((e) => {
      console.warn("[KAEL] index:", e.message);
      setStatus("KAEL isn\u2019t available on this page right now.");
    });
    const gpu = await hasWebGPU();
    if (!gpu) {
      if (CFG.autoload !== "ask") loadTTS();
      else voiceCard();
      return;
    }
    if (CFG.autoload !== "ask" || S.consent || await modelCached()) startModels();
    else consentCard();
  }
  ui.orb.addEventListener("click", () => {
    if (S.state === "speaking") {
      stopSpeaking();
      return;
    }
    if (!ui.panel.classList.contains("open")) open();
    else if (SR && S.state === "idle") listen();
  });
  ui.close.onclick = () => {
    ui.panel.classList.remove("open");
  };
  ui.mute.onclick = () => {
    S.muted = !S.muted;
    ui.mute.textContent = S.muted ? "\u{1F507}" : "\u{1F50A}";
    if (S.muted) stopSpeaking();
  };
  ui.mic.onclick = () => listen();
  ui.lang.onclick = () => {
    S.micLang = S.micLang === "hi-IN" ? "en-IN" : "hi-IN";
    ui.lang.textContent = S.micLang === "hi-IN" ? "\u0939\u093F" : "EN";
  };
  ui.form.onsubmit = (e) => {
    e.preventDefault();
    const q = ui.input.value;
    ui.input.value = "";
    audioCtx();
    ask(q);
  };
  function mount() {
    document.body.appendChild(host);
    if (CFG.autoload === "page") {
      loadIndex();
      hasWebGPU().then((g) => g ? startModels() : loadTTS());
    }
  }
  if (document.body) mount();
  else document.addEventListener("DOMContentLoaded", mount);
  window.KAEL = {
    open,
    ask,
    listen,
    stop: stopSpeaking,
    loadModels: () => {
      S.consent = true;
      return startModels();
    },
    get state() {
      return S.state;
    },
    get ready() {
      return { llm: S.llmReady, tts: S.ttsReady, webgpu: S.gpu };
    },
    get metrics() {
      return S.metrics;
    },
    get loadInfo() {
      return S.loadInfo;
    },
    get lastAudio() {
      return S.lastAudio;
    },
    config: CFG,
    version: "0.1.0"
  };
})();
