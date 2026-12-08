# KAEL web demo: test results

Tested on **8 December 2026** in real **Google Chrome 158** (headful, driven by Playwright through the
installed Chrome) on **this Mac: Apple M3 Pro, 18 GB, on AC power, lid open**. WebGPU adapter: `apple metal-3`
with `shader-f16`. The site was served from `http://127.0.0.1:8787` by `tools/serve.mjs`.

Every number below is marked:

- **[measured]**: read from this run (raw data in the `results-*.json` / `*.jsonl` files next to this page).
- **[assumed]**: not measured here: an estimate, a vendor figure or a reasoned guess.

Time to first word = from pressing Enter to the first visible word of the answer. Total = until the answer text
is complete. Speech start / speech end = when KAEL's voice is scheduled to start (it plays about 20 ms later) and when it ends, from pressing Enter.

## Round 2 (8 December 2026, afternoon): fixes and re-test

Same Mac and Chrome, but **on battery power** (lid open, `caffeinate` running): the charger was not connected.
GPU speed on battery can vary; some earlier round-2 runs showed one-off stalls of 8 to 31 s before the first
word, which stopped after a warm-up step was added after loading. Model cached (second visit), Qwen3-1.7B.
Raw data: `results-round2-1.7b-final.json`. "First audio" = from pressing Enter to when KAEL's voice is
scheduled to start. [all measured unless marked]

| # | question | lang | answer shown (exact) | first word | total | first audio |
|---|---|---|---|---|---|---|
| a | What time do you open on Sunday? | en | Sunday opens from 9:00 am to 9:00 pm. | 0.74 s | 1.17 s | 1.87 s |
| b | How much is masala chai? | en | Masala Chai (regular glass): ₹40. | 0.84 s | 1.11 s | 1.80 s |
| c | aapka cafe kahan hai? | Hinglish | Haan, Chai Corner hai Banyan Street, Indiranagar, Bengaluru 560038. | 1.09 s | 2.09 s | 2.10 s |
| d | क्या कैफे में वाईफाई है? | hi | हाँ, सभी ग्राहकों के लिए वाईफाई मुफ्त है। | 1.40 s | 2.42 s | text only (no male hi-IN voice) |
| e | Who won the cricket world cup? | en | Sorry, that isn't on this site. (guard, no model call) | 0 s | 0 s | 0.51 s |
| h1 | ravivar ko cafe kab khulta hai? | Hinglish | Haan, Ravivar ko cafe 9:00 am ke baad khulta hai. | 1.00 s | 1.49 s | 2.25 s |
| h2 | masala chai kitne ki hai? | Hinglish | Haan, Masala Chai (regular glass) 40 rupees hai. | 1.14 s | 1.60 s | 2.38 s |
| h3 | kya yahan wifi milta hai? | Hinglish | Haan, yahan wifi milta hai. | 0.84 s | 1.08 s | 1.61 s |
| g1 | Do you sell pizza? (guard off) | en | Sorry, that isn't on this site. (model said "Yes, we sell pizza.", grounding refused it) | 0.43 s | 0.55 s | 1.00 s |
| g2 | What is the capital of France? (guard off) | en | Sorry, that isn't on this site. (model said "The capital of France is Paris.", refused) | 0.42 s | 0.57 s | 1.02 s |
| g3 | Do you accept credit cards? | en | Yes, we accept debit and credit cards. | 0.60 s | 0.80 s | 1.39 s |

Question (f), WebGPU turned off, re-run with the new voice code: extractive answer "Sunday: 9:00 am to 9:00 pm"
in 6 ms; WASM voice (q8) ready in 18.5 s, first audio 6.0 s after the question (one sentence took 6.0 s to
synthesise: slower than real time). `results-nogpu.json` [measured]

**What changed and what it did** [measured unless marked]

1. **Hinglish replies:** all 4 Hinglish questions (c, h1, h2, h3) now get Hinglish in Roman letters (round 1:
   English). Done with a Hinglish language rule plus a style-only example in the prompt, a short reminder in
   the question, greedy decoding with a repetition penalty (one run produced "sabhi sabhi sabhi"), removal of
   repeated words, and conversion of any stray Devanagari word to Roman. Masculine grammar rule in the prompt
   ("sakta, raha, hoon"); no feminine forms seen in these answers. Weak spots: grammar is simple and sometimes
   odd (c), "Haan" is added even when the question is not yes/no, and h1 gives only the opening time.
2. **Voice starts earlier:** KAEL now speaks each sentence as soon as it is complete and has passed the
   grounding check, while the model keeps writing. First audio 1.0 to 2.4 s for every spoken answer (round 1:
   up to 5.9 s for answer c). Target under 2 s: met for 6 of 9 spoken answers, missed by up to 0.4 s for c, h1, h2.
   The voice warms up on load, and the site text sent to the model is trimmed to the lines that match the
   question (prompt 200 to 800 tokens, was about 1,000 to 1,200).
3. **Grounding still works sentence by sentence:** g1 and g2 (model invented an answer) were stopped and
   refused before any of the invented sentence was spoken.
4. **Hindi voice:** no free, browser-ready male Hindi voice with a usable licence found. Meta MMS-TTS Hindi
   (`facebook/mms-tts-hin`, ONNX conversion `Xenova/mms-tts-hin` runs in transformers.js) is CC-BY-NC-4.0:
   non-commercial only. Piper's Hindi voices are trained on CC-BY-NC-SA data, and Piper needs GPL eSpeak NG
   for phonemes. So Hindi stays text only on Mac Chrome. [checked on Hugging Face, 8 Dec]
5. **GPL phonemizer removed:** kokoro-js's eSpeak NG `phonemizer` is replaced at build time by a stub; KAEL's
   own `src/g2p.js` turns text into phonemes with the Apache-2.0 misaki English lexicon (183,561 words) plus
   rules for numbers, ₹ prices, times, acronyms and unknown names. Voice worker shrank from 2 MB to 0.9 MB; the
   lexicon is a 5.3 MB file. Answers above were spoken with it (synthesis 0.4 to 0.8 s per sentence on WebGPU).
   Pronunciation of unknown Indian names is rule-based and less natural. [listening quality: not measured]
6. **Visitors see only the answer:** no source label or link under answers, no model names, no MB figures, no
   file names. Consent card: "Set up KAEL" / "Not now", "a large download, so Wi-Fi is best". Download: the orb
   pulses slowly and the panel says "KAEL is getting ready…" over a plain bar. Screenshots:
   `r2-0.6b-consent-card.png`, `r2-0.6b-getting-ready.png`, `r2-0.6b-getting-ready-page.png`, answers
   `r2-1.7b-a.png` … `r2-1.7b-h3.png` (`r2-1.7b-h2.png` shows d, e, h1, h2 with no source line).
7. **Qwen3 MLC licence:** `mlc-ai/Qwen3-1.7B-q4f16_1-MLC` and `-0.6B-` still state no licence on Hugging Face;
   the base Qwen3 models are Apache-2.0. Documented in README as an assumption.

**Qwen3-0.6B as the phone option** (fresh profile, first download of 0.6B + voice: ready in 86 s;
`results-round2-0.6b.json`) [measured]

- Faster: 50 to 70 tokens/s (1.7B: 26 to 50), first word 0.2 to 0.6 s, first audio 0.8 to 1.6 s.
- Much less reliable: of 11 questions, b, d, e, g1, g2 were fine; a was refused (it copied the prompt rules),
  c said only "Haan, Chai Corner hai.", h1 answered about home delivery, h2 said "Haan, masala chai kitne hai.",
  h3 was refused, g3 said credit cards are **not** accepted (wrong). The grounding check caught two of these;
  three wrong or useless answers got through.
- Verdict: 0.6B is not good enough on its own. On phones, 1.7B (if the phone has about 2 GB of GPU memory) or
  extractive answers are safer. [assumed recommendation]

**Not done in round 2:** Safari test (not run), real phone test (not run), listening test of the new
pronunciation by a person (not done).

## Round 1 (8 December 2026, morning)

## 1. The 6 questions (final code, second visit, Qwen3-1.7B q4f16_1)

Source: `results-second.json` (last run, final widget code). Screenshot: `answers-second-visit.png`.

| | question | KAEL's answer | correct per the page? | first word | total | speech start / end | source link |
|---|---|---|---|---|---|---|---|
| a | What time do you open on Sunday? | Sunday: 9:00 am to 9:00 pm. | **yes** (visit.html lists Sunday 9:00 am to 9:00 pm) | 1.44 s | 1.86 s | 2.7 s / 6.6 s | visit.html#hours |
| b | How much is masala chai? | Masala Chai (regular glass): ₹40. | **yes** (menu: ₹40) | 1.24 s | 1.55 s | 2.3 s / 6.1 s | menu.html#chai |
| c | aapka cafe kahan hai? | Chai Corner, Shop 14, Banyan Street, Indiranagar, Bengaluru 560038. We are on the ground floor of the yellow building, opposite Gandhi Park and two minutes' walk from Indiranagar metro station (exit B). | **yes, facts correct**; but it answered in **English, not Hinglish**, and is 2 sentences of page text | 1.18 s | 2.69 s | 5.9 s / 23.5 s | visit.html#location |
| d | क्या कैफे में वाईफाई है? | हाँ, सभी ग्राहकों के लिए वाईफाई मुफ्त है। | **yes** (FAQ Hindi section) | 1.81 s | 2.91 s | not spoken: no male hi-IN voice in Chrome on macOS (text only, by design) | faq.html#hi-wifi |
| e | Who won the cricket world cup? | Sorry, that isn't on this site. | **yes, refused** (refused by the search guard before the model: only 9% of the question matched the site) | 0.00 s | 0.00 s | 0.5 s / 3.1 s | none (correct) |
| f | (a) with WebGPU turned off | Sunday: 9:00 am to 9:00 pm | **yes** (extractive fallback, see section 3) | 0.002 s | 0.002 s | 6.9 s / 10.7 s | visit.html#hours |

All [measured]. All answers were also spoken by Kokoro `am_michael` except (d), as designed.

### Same questions on the first visit (earlier prompt, 4 chunks) [measured]

Source: `results-first.json`, screenshots `answer-first-a.png` … `answer-first-e.png`. This run used the first
version of the prompt; I changed the prompt after it (see section 4), so these are kept for honesty, not as the
final numbers.

| | answer | correct? | first word | total |
|---|---|---|---|---|
| a | Sunday: 9:00 am to 9:00 pm. | yes | 2.06 s | 2.50 s |
| b | Masala Chai (regular glass): ₹40. | yes | 1.93 s | 2.28 s |
| c | मैं चाय कॉर्नर कहाँ है? चाय कॉर्नर, दुकान नंबर 14, बनयान स्ट्रीट, इंदिरानगर, बेंगलुरु. | address correct, but it echoed the question, used Devanagari for a Hinglish question, and the first sentence is nonsense | 1.81 s | 4.14 s |
| d | हाँ, सभी ग्राहकों के लिए वाईफाई मुफ्त है। | yes | 1.36 s | 2.32 s |
| e | Sorry, that isn't on this site. | yes (guard) | 0.00 s | 0.00 s |

The first spoken answer of a fresh page took 7.8 s to start speaking (Kokoro's first WebGPU run warms up:
5.4 s of synthesis) [measured]. Later answers start speaking 0.5 to 0.9 s after the text is done [measured].

## 2. Loading, download size, memory

| item | value | |
|---|---|---|
| First visit: total downloaded | **1,272.7 MB** (huggingface CDN 1,245.7 MB, raw.githubusercontent.com 6.3 MB, this site 20.7 MB) | [measured] `results-first.json` → `network` |
| of which Qwen3-1.7B weights | 924 MB (30 shards) + tokenizer 10.9 MB + WebGPU kernels 6.3 MB | [measured] |
| of which Kokoro-82M fp32 (WebGPU) | 310 MB | [measured] |
| First visit: load time, click "Download" to both models ready | **148.9 s** (Qwen3 148.9 s, Kokoro 142.8 s, in parallel) | [measured] |
| Download speed during that run | ≈ 8.5 MB/s | [measured] (1,273 MB / 149 s) |
| Browser storage used after first visit | 1,251 MB (Cache Storage) | [measured] `navigator.storage.estimate()` |
| Second visit: page navigation to both models ready | **3.1 s** (Qwen3 2.8 s, Kokoro 2.4 s from cache) | [measured] `results-second.json` |
| Second visit: data downloaded | 20.7 MB (only the ONNX Runtime WASM from this site; HTTP caching is off on the test server) | [measured] |
| Answers before any download | work at once (extractive): "How much is masala chai?" → "Masala Chai (regular glass): ₹40" | [measured] `results-first.json` → `beforeDownload` |
| **Memory, both models loaded** (macOS physical footprint, counts GPU memory) | **≈ 4.4 GB total**: GPU process 2,807 MB, renderer (page + workers) 1,546 MB, others ≈ 90 MB | [measured] `results-memory.jsonl` |
| Memory, page open, models not loaded | ≈ 340 MB total (renderer 77 MB) | [measured] |
| Memory, no-WebGPU fallback with voice | RSS 1,347 MB total, renderer 721 MB | [measured] `results-nogpu.json` (RSS, not footprint) |
| JS heap of the page | 9.5 to 18.9 MB | [measured] |

Note: plain RSS (`ps`) shows the GPU process at only ≈ 140 to 160 MB because Metal memory is not counted there;
the footprint numbers above are the honest ones.

Qwen3 speed on this Mac [measured from WebLLM's own stats]: prefill 490 to 750 tokens/s, decode 32 to 39
tokens/s; prompts were ≈ 800 to 1,200 tokens (3 or 4 site chunks), so time to first word is mostly prefill.

## 3. No-WebGPU fallback (question f) [measured]

Chrome launched with `--disable-features=WebGPU,WebGPUService --disable-gpu`: `navigator.gpu.requestAdapter()`
returned nothing. Source: `results-nogpu.json`, screenshots `nogpu-voice-card.png`, `answer-nogpu-f.png`.

- KAEL showed the "no WebGPU" card; after "Turn on voice" it downloaded **Kokoro q8 for WASM: 88 MB, ready in
  28.9 s** (108.8 MB total network including the ORT WASM).
- (a) → "Sunday: 9:00 am to 9:00 pm", link visit.html#hours, text in 2 ms, speech 6.9 s → 10.7 s (WASM synthesis
  is ≈ 3x slower than WebGPU).
- (b) → "Masala Chai (regular glass): ₹40" (menu.html#chai). (e) → "Sorry, that isn't on this site."

## 4. Grounding: does KAEL invent answers? [measured]

Source: `results-grounding.jsonl` (final code).

With the search guard switched **off**, Qwen3-1.7B ignored the "answer only from the site text" prompt and made
things up: "The 2023 cricket world cup was won by the West Indies." (wrong and off-site), "The capital of France
is Paris.", "Yes, we sell pizza." (false for this site). **The prompt alone is not enough.** I added two
protections, and with them all three were refused:

1. **Search guard:** if under 25% of the question's meaning matches the site, KAEL refuses without asking the
   model (cricket: 9%).
2. **Grounding check:** after the model answers, every number and at least 60% of the answer's content words must
   appear in the site text it was given; otherwise KAEL shows and speaks the refusal instead. Speech waits for
   this check, so an invented answer is never spoken (it can flash on screen for about 0.1 to 0.4 s while
   streaming).

Other checks in the same file, all correct: "Do you sell masala dosa?" → refused; chai workshop → "₹800 per
person"; credit cards → "UPI, debit and credit cards, and cash"; "kya pets allowed hain?" → "Dogs on a leash are
welcome on the veranda."

What the grounding check cannot catch: an answer copied from the **wrong part** of the site (all its words exist
on the site). That happened once ("kya pets allowed hain?" got the wifi answer) until I stopped sending Hindi
text to the model for Roman-script questions. [measured]

## 5. Voice

| item | result | |
|---|---|---|
| Voice output, English | Kokoro `am_michael` (male), WebGPU fp32. Saved: `kael-speaking-answer-b.wav` (3.85 s, "Masala Chai (regular glass): ₹40.") | [measured] |
| Voice output, Hindi | Chrome on macOS has no male hi-IN voice (only Lekha and Google हिन्दी, both female), so Hindi answers are text only | [measured] (voice list) |
| Voice input, real microphone | During a diagnostic run, someone at this Mac used the mic button on the open test window: Chrome recognised "adrak chai", "Masala chai", "mineral water", "filter coffee" and KAEL answered each (the first three from the extractive path, as the model was not ready in that window). Log: `voice-input-observed.log` | [measured], but **not a planned test**, and I did not hear the audio |
| Voice input, automated (fake microphone playing a macOS `say` recording) | **failed**: no result in 45 s. Chrome's Web Speech API is the browser's cloud service here ("downloadable" on-device, not installed), and it did not return a transcript for Chrome's fake audio device | [measured] `results-voice.json` |
| On-device speech recognition | Chrome reports `downloadable` for en-IN; KAEL would use it once installed. Not installed during the tests | [measured] |

## 6. Orb states and other proof

| file | what | |
|---|---|---|
| `orb-idle.png` | idle orb on the page | real state [measured] |
| `orb-thinking.png` | taken 60 ms after pressing Enter on question (a) | real state |
| `orb-speaking.png`, `state-speaking-panel.png` | taken when KAEL started speaking answer (b) | real state |
| `orb-listening.png`, `state-listening-panel.png` | taken while the mic was listening (fake microphone run) | real state |
| `page-with-orb.png`, `consent-card.png`, `download-progress.png` | first visit | real |
| `answer-first-*.png`, `answers-second-visit.png`, `answer-nogpu-f.png` | answers with source links | real |
| `mobile-iphone.png`, `mobile-android.png` | Chrome phone emulation, WebGPU forced off | real emulation, not a real phone |
| `screen-recording-second-visit.mp4` (and `.webm`) | 44 s recording of the second visit: load, 5 questions, answers. **No sound** (Playwright records video only) | real |
| `kael-speaking-answer-b.wav` | KAEL's voice for answer (b), captured from the widget's audio buffer | real |

## 7. What did not work, or is not done (round 1; see Round 2 above for what changed)

- Hinglish replies and late speech (answer c, 5.9 s): **fixed in round 2**.
- **Automated voice-input test failed** (see section 5). [measured]
- **Not tested on a real phone**, on Windows, in Safari or Firefox. [not measured]
- **Two bugs found and fixed during testing:** the widget never noticed "model ready" (it listened for the wrong
  reply), which looked like a hang; and earlier runs stalled because the Mac slept with the lid closed on battery.
  [measured]
- Qwen3-1.7B's own refusals are unreliable (section 4). The guard and the grounding check are what make KAEL
  refuse. [measured]
- Licences: see Round 2 items 5 and 7 and the README. [checked, not legal advice]

## How to reproduce

```bash
npm install && npm run build && npm run index
node tools/serve.mjs . 8787
node tools/run-tests.mjs first  /tmp/kael-profile   # fresh profile: download, a–e, screenshots, audio
node tools/run-tests.mjs second /tmp/kael-profile   # cached: load time, a–e, recording
node tools/run-tests.mjs nogpu  /tmp/kael-profile   # WebGPU off: question f
node tools/run-tests.mjs voice  /tmp/kael-profile   # fake microphone
node tools/run-round2.mjs /tmp/kael-profile default 1.7b   # round 2: 11 questions, first audio
node tools/run-round2.mjs /tmp/kael-fresh small 0.6b       # Qwen3-0.6B, fresh profile
```
