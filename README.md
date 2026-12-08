# KAEL for websites

KAEL becomes a voice assistant on any website with one script tag. It answers **only from that site's own
pages**. Everything runs in the visitor's browser: no server, no API keys, no per-question cost. Visitors see
only the answer: no source labels, no model names, no download figures. The page each answer came from is
kept internally for the grounding check and the logs (`KAEL.metrics`).

- **Search:** a BM25 index of the site, built once with `tools/build-index.mjs`. Works for English, Hindi
  (Devanagari) and Hinglish (romanized Hindi).
- **Answers:** [WebLLM](https://github.com/mlc-ai/web-llm) runs **Qwen3-1.7B** (q4f16_1) on the visitor's GPU
  through WebGPU, in a Web Worker. Thinking is off, replies stream, 1 to 3 short sentences, greedy decoding with
  a repetition penalty. English questions get English, Hindi get Hindi, Hinglish (Hindi in Roman letters) get
  Hinglish, with masculine grammar for KAEL. Qwen3-0.6B is the smaller option (see Known limits).
- **Voice out:** [kokoro-js](https://github.com/hexgrad/kokoro/tree/main/kokoro.js) with the male voice
  `am_michael`, in a Web Worker (WebGPU, else WASM q8). KAEL speaks **sentence by sentence while the answer is
  still being written**, and each sentence only after it passes the grounding check (first audio 1.5 to 2.4 s
  on the test Mac). Text is turned into phonemes by KAEL's own code (`src/g2p.js`) using the Apache-2.0
  [misaki](https://github.com/hexgrad/misaki) English lexicon, so the GPL eSpeak NG phonemizer is **not**
  shipped. Hindi replies use the browser's own `speechSynthesis` **only if it has a known male hi-IN voice**,
  otherwise text only. KAEL never uses a female voice.
- **Voice in:** the Web Speech API (`en-IN`, or `hi-IN` with the language button), and a text box.
- **No WebGPU?** KAEL skips the LLM and answers with the best matching lines from the site (extractive). It
  can still speak (slower: WASM voice).
- **Hologram orb:** a cyan/blue wireframe globe with no solid sphere, in the Mac app's style. States: idle,
  listening, thinking, speaking. The widget lives in a Shadow DOM, so the site's CSS cannot break it and it
  cannot break the site.

Measured results from real Chrome runs on an M3 Pro Mac are in [proof/RESULTS.md](proof/RESULTS.md): first
word in 0.5 to 1.4 s, first audio in 1.5 to 2.4 s, a 1.27 GB first download (149 s), 4 to 6 s to load on a
later visit.

**Get only this widget** (the `kael-on-website` branch of the Kael repo holds nothing else):

```bash
git clone -b kael-on-website --single-branch https://github.com/abhishekinvission/Kael.git kael-web
```

## Add KAEL to any website in 3 steps

1. **Build the index** of your site's HTML (run it again whenever the content changes):

   ```bash
   node tools/build-index.mjs path/to/your-site path/to/your-site/kael-index.json
   ```

   It drops `<nav>`, scripts, styles, forms and anything marked `data-kael-ignore`, splits the text into
   chunks of about 80 to 150 words, keeps each chunk's page URL, title and section anchor, and skips text that
   repeats on every page (footers). Pages with `<meta name="robots" content="noindex">` are skipped.
   Use `--exclude=drafts/,admin/` to leave folders out.

2. **Copy the widget files** to your site, keeping them together:

   ```text
   kael-widget.js                the script you include (56 KB)
   kael/llm-worker.js            WebLLM worker (6 MB, loaded only when the AI model is used)
   kael/tts-worker.js            voice worker (0.9 MB, loaded only when voice is turned on)
   kael/lexicon-en-us.json       English pronunciation lexicon (5.3 MB, with voice), + its LICENSE file
   kael/ort/*                    ONNX Runtime WASM for the voice (21 MB, loaded only when voice is turned on)
   ```

   To rebuild them from source: `npm install && npm run build`.

3. **Add one script tag** to every page (before `</body>`):

   ```html
   <script src="/kael-widget.js" data-index="/kael-index.json" defer></script>
   ```

That's it. Optional attributes:

| attribute | default | meaning |
|---|---|---|
| `data-index` | `kael-index.json` | URL of the index (relative to the page) |
| `data-model` | `Qwen3-1.7B-q4f16_1-MLC` | `small` for Qwen3-0.6B, or any WebLLM prebuilt model id |
| `data-autoload` | `ask` | `ask`: ask before the one-time download; `open`: download when the panel opens; `page`: download on page load |
| `data-voice` | `on` | `off` for text only |
| `data-site-name` | from `<title>` | the site name KAEL uses |
| `data-min-coverage` | `0.25` | how much of a question must match the site before KAEL tries to answer |

JavaScript API (also used by the tests): `KAEL.open()`, `KAEL.ask(text)`, `KAEL.listen()`, `KAEL.stop()`,
`KAEL.loadModels()`, `KAEL.state`, `KAEL.metrics`. Events on `document`: `kael:state`, `kael:answer`,
`kael:progress`, `kael:ready`.

### Try the demo locally

```bash
npm install && npm run build && npm run index
```

```bash
node tools/serve.mjs . 8787
```

Then open http://127.0.0.1:8787/demo-site/ in Chrome and click the orb. The demo site, "Chai Corner", is a
made-up cafe with four pages (home, menu, hours and location, FAQ with a Hindi section).

To re-run the measured tests (real Chrome, headful): `node tools/run-tests.mjs first <profile-dir>`, then
`second` with the same profile, then `nogpu` and `voice`. Round-2 tests (6 questions, 3 Hinglish, grounding,
time to first audio): `node tools/run-round2.mjs <profile-dir> [default|small] [label]`.

## Browser support

| browser | AI answers (WebGPU) | voice out | voice in | tested |
|---|---|---|---|---|
| Chrome / Edge desktop (113+) | yes | yes (Kokoro on WebGPU) | yes (Web Speech API) | Chrome 158 on macOS: measured |
| Chrome without WebGPU | extractive answers | yes (Kokoro on WASM, slow) | yes | measured (WebGPU turned off) |
| Safari 26 (macOS, iOS) | should work (has WebGPU) | yes | yes (Web Speech API) | **not tested** |
| Firefox | WebGPU only in newer versions | yes | no (text box only) | not tested |
| Android Chrome / iOS | needs WebGPU and about 2 GB of GPU memory | yes | yes in browsers, rarely in WebViews | emulation only |

## Phones and mobile apps

- **Mobile websites:** the same script tag. On screens under 520 px the panel becomes a full-width bottom
  sheet that respects the notch and home bar, and the text box uses 16 px text so iOS does not zoom in.
  On phones KAEL picks **Qwen3-0.6B** by default (Qwen3-1.7B needs about 2 GB of GPU memory).
  Tested in Chrome's iPhone 15 and Pixel 7 emulation (layout and the extractive answer path only:
  screenshots `proof/mobile-iphone.png` and `proof/mobile-android.png`). Not yet tested on a real phone.
- **Mobile apps:** load a page that carries the script tag in a WebView (Android `WebView`, iOS
  `WKWebView`, React Native `react-native-webview`, Flutter `webview_flutter`). Serve the page and the
  `kael/` folder from the same origin. In a WebView:
  - the AI model needs WebGPU in that WebView (recent Android System WebView on capable phones; iOS/iPadOS 26
    WKWebView). Where it is missing, KAEL gives extractive answers;
  - voice input through the Web Speech API is usually **not** available inside WebViews, so the text box is
    used. An app can call `KAEL.ask(text)` with text from the platform's own speech recogniser instead;
  - grant the WebView microphone permission only if you use the Web Speech API.

## What gets downloaded, and from where

| what | from | size (measured, see RESULTS.md) | when |
|---|---|---|---|
| `kael-widget.js`, `kael-index.json` | your site | 49 KB + index (14 KB for the demo) | every page view (HTTP cache) |
| Qwen3-1.7B weights + tokenizer | huggingface.co (`mlc-ai/Qwen3-1.7B-q4f16_1-MLC`) | 935 MB | once, after the visitor agrees |
| Qwen3 WebGPU kernels (`.wasm`) | raw.githubusercontent.com (`mlc-ai/binary-mlc-llm-libs`) | 6.3 MB | once |
| Kokoro-82M + `am_michael` voice | huggingface.co (`onnx-community/Kokoro-82M-v1.0-ONNX`) | 310 MB (fp32, WebGPU) or 88 MB (q8, WASM) | once, after the visitor agrees |
| English lexicon (`kael/lexicon-en-us.json`) | your site | 5.3 MB | once (HTTP cache), with voice |

While this happens the visitor sees only the orb pulsing gently and "KAEL is getting ready…" with a plain
progress bar. The consent card says it is a large one-time download (best on Wi-Fi) without naming models or
sizes.

The models are stored in the browser's Cache Storage, so the second visit loads from disk. KAEL asks the
browser for persistent storage so the cache is not evicted early. These model hosts are file downloads only:
no question, answer or audio is ever sent anywhere by KAEL itself. You can self-host the model files too (see
WebLLM's `appConfig` and transformers.js `env.remoteHost`).

**One exception, from the browser:** Chrome's Web Speech API (voice input) may send the microphone audio to
Google's speech service. KAEL asks Chrome for on-device recognition first (`processLocally`) when the browser
offers it; otherwise it is the browser's own service. Typing never leaves the device.

## Licences (checked 4 and 8 Dec 2026)

KAEL's own code is Apache-2.0 ([LICENSE](LICENSE)). Third-party parts keep their own licences:

| component | licence | how it was checked |
|---|---|---|
| WebLLM (`@mlc-ai/web-llm` 0.2.89) | Apache-2.0 | `license` field in its package.json |
| Qwen3-1.7B and Qwen3-0.6B (Alibaba Qwen team) | Apache-2.0 | Hugging Face API for `Qwen/Qwen3-1.7B`, `Qwen/Qwen3-0.6B` (`license:apache-2.0`) |
| MLC builds of Qwen3 (`mlc-ai/Qwen3-*-q4f16_1-MLC`) | **not stated** on the repo (re-checked 8 Dec) | Hugging Face API returns no licence field and no LICENSE file. They are quantized conversions of the Apache-2.0 weights; Apache-2.0 allows redistributing modified versions, so the base licence is assumed to carry over (assumed, not confirmed by MLC) |
| kokoro-js 1.2.1 | Apache-2.0 | package.json |
| Kokoro-82M (`hexgrad/Kokoro-82M`, `onnx-community/Kokoro-82M-v1.0-ONNX`) | Apache-2.0 | Hugging Face API |
| transformers.js (`@huggingface/transformers` 3.8.1) | Apache-2.0 | package.json |
| ONNX Runtime Web | MIT | package.json |
| misaki English lexicon (`us_gold.json`, `us_silver.json`, hexgrad) | Apache-2.0 | its LICENSE, shipped as `kael/lexicon-en-us.LICENSE.txt` |
| phonemizer 1.2.1 (eSpeak NG, GPL-3.0-or-later upstream) | **not shipped** | kokoro-js imports it; the build replaces it with `src/phonemizer-stub.js`, and KAEL's own `src/g2p.js` does the phonemes. It is still installed in `node_modules` as a dependency of kokoro-js but never reaches the browser |
| KAEL web code in this folder | Apache-2.0 | same as the KAEL project |

**Phonemizer trade-off:** KAEL's own G2P is a dictionary (about 180,000 English words) plus simple rules for
unknown words, numbers, prices and times. It covers normal English well, but unknown names and Hinglish words
are spelled out by rules, so they can sound less natural than with eSpeak. See [NOTICE](NOTICE) for the full
third-party list.

Build and test tools only (not shipped to visitors): esbuild (MIT), Playwright (Apache-2.0), node-html-parser (MIT).

## Known limits

- **WebGPU is needed for AI answers.** Chrome and Edge on desktop have it; Safari and Firefox are catching up (KAEL has not been tested in Safari yet);
  many phones lack it or lack the memory. Without it KAEL gives extractive answers: the matching line from the
  site, in the site's own words and language (it cannot translate or combine facts).
- **The first download is big** (about 1.25 GB with voice). KAEL asks before downloading by default. On slow
  connections use `data-model="small"` (Qwen3-0.6B, about 0.35 GB) or `data-voice="off"`.
- **GPU memory:** Qwen3-1.7B needs about 2 GB of GPU memory, Qwen3-0.6B about 1.4 GB (WebLLM's figures).
- **Small models make things up.** In testing, Qwen3-1.7B ignored the "site text only" prompt ("Yes, we sell
  pizza."). KAEL therefore (1) refuses before asking the model when the question barely matches the site, and
  (2) checks every sentence: its numbers and most of its words must appear in the site text it was given, or
  KAEL stops and refuses instead. Each sentence is spoken only after it passes. It cannot catch an answer
  taken from the wrong part of the site, or one that leaves out part of a fact (for example only the opening
  time).
- **Hinglish:** in the last test all 4 Hinglish questions got Hinglish replies, but the grammar of a 1.7B model
  is simple and sometimes odd ("Haan, Chai Corner hai Banyan Street..."). Hinglish is spoken by Kokoro's English
  voice and sounds anglicized.
- **Qwen3-0.6B (phone option)** is about twice as fast but gave a wrong, useless or wrongly refused reply to 6 of 11 test questions
  (it said credit cards are not accepted; it answered a Sunday-hours question with delivery). Use it only if
  1.7B cannot run.
- **Memory:** with both models loaded, Chrome used about 4.4 GB on the test Mac (GPU process 2.8 GB).
- **Hindi voice:** browsers do not report a voice's gender, so KAEL speaks Hindi only with voices known to be
  male (for example Microsoft Madhur or Hemant on Windows/Edge). On a Mac Chrome there is none, so Hindi answers
  are text only. No free male Hindi voice that runs in the browser has a licence that allows this use (checked
  8 Dec): Meta MMS-TTS Hindi is CC-BY-NC-4.0 (non-commercial); the Piper Hindi voices are trained on
  CC-BY-NC-SA data, and Piper's text front end uses GPL eSpeak NG.
- **Voice input** depends on the browser: Chrome and Edge support it, Firefox does not (the text box always
  works). Chrome may use Google's servers for it (see above).
- **Search is keyword based (BM25)** with a small list of Hindi/Hinglish synonyms (kahan → where/location,
  kitna → price, ravivar → Sunday...). Questions phrased with words the site never uses can miss; add synonyms
  in `src/text.js`.
- **Static HTML only:** the index builder reads HTML files. For a site built by JavaScript, point it at the
  rendered output (for example a static export).
- **Same origin:** the workers must be served from the same origin as the page (a browser rule for module
  workers).
