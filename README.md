# KAEL

A private, voice-first personal assistant for macOS. KAEL runs **offline on your Mac**: speech recognition,
answers, voice and memory all stay on the device. The internet is used only for tasks that need it (news,
research), and only after you allow it.

Say **"Hello Kael"** or hold **⌥ Space**, then talk.

## What it does

- **Listens** for a wake word or a push-to-talk hotkey, and keeps listening for follow-ups until you say "stop" or "bas".
- **Understands** English, Hindi, Hinglish, Tamil, Telugu and Punjabi (Whisper large-v3-turbo on Apple Silicon).
- **Answers** with a local model (Qwen3 8B or 4B via Ollama), like a friend: casual, with advice when you ask.
- **Remembers and learns**: your name, things you tell it, and lasting facts it notices in conversation, plus which
  Mac actions you use often. Past chats are found by meaning. See and delete everything in Settings > Memory.
- **Reads the news** from free RSS feeds (Indian, Hindi, markets and IPOs, tech, cricket, world). No account or key.
- **Speaks** with male voices only: Kokoro (English), DhVaani (Hindi, Hinglish), Piper (Telugu) and Meta MMS (Tamil, Punjabi).
- **Controls your Mac** only from an allowlist, with per-action permissions (Allow / Ask once / Ask every time / Never)
  and an action log. "Ask once" is only offered for low-risk actions.
- **Shares its tools with Claude Code** through MCP (`scripts/connect_claude_code.sh`).
- **Hands big jobs to Claude** in the background through your signed-in Claude Code CLI (`claude -p`, your subscription, no API key):
  research with sources, writing, and more.
- **Drafts, never sends by itself**: messages wait in an Outbox (menu bar) until you press Send. Submitting, paying, posting,
  deleting and signing out in other apps are always blocked.
- **Searches in one go**: "find..." looks through mail, calendar, files and the web, after you allow it.
- **Stays quiet during calls**: if another app (Teams, Zoom…) is using the microphone, KAEL closes its mic and doesn't speak.

## Opening KAEL the first time (macOS security warning)

KAEL isn't signed with an Apple Developer ID yet, so the first time you open a downloaded copy, macOS shows
**"KAEL" Not Opened / can't be verified**. This is expected. To open it, you only need to do this once:

1. Double-click **KAEL** in Applications, then click **Done** (not "Move to Trash").
2. Open **System Settings → Privacy & Security** and scroll to the **Security** section.
3. Next to *"KAEL" was blocked to protect your Mac*, click **Open Anyway**.
4. Enter your Mac password (or use Touch ID), then click **Open Anyway** again.

After that, KAEL opens normally. Step-by-step pictures will be added to the release notes.

## Requirements

- Apple Silicon Mac, macOS 14 or later, 16 GB RAM or more, about 15 GB of free disk space for models and packages
- [Homebrew](https://brew.sh), Python 3.11+ (developed on 3.14)
- Optional: [Claude Code](https://claude.com/claude-code), signed in, for background tasks and internet research

Picking the project up again? [PROGRESS.md](PROGRESS.md) says what is done, what is pending, what comes next and what was decided.
The website version of KAEL is on the [`kael-on-website`](https://github.com/abhishekinvission/Kael/tree/kael-on-website) branch.

## Setup

Everything below is free. No model files are stored in this repository: the commands download them.

```bash
git clone https://github.com/abhishekinvission/Kael.git && cd Kael

brew install portaudio ffmpeg ollama uv
brew services start ollama
ollama pull qwen3:4b-q4_K_M      # the default brain, "Faster" (2.6 GB download, 2.9 GB in memory)
ollama pull qwen3:8b-q4_K_M      # optional: "Smarter" brain (5.2 GB download), choose it in Settings > AI Models
ollama pull qwen3-embedding:0.6b # memory search by meaning (optional; falls back to word search)

python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/pip install phonemizer==3.6.0 espeakng-loader==0.2.4      # English voice (Kokoro). Its package says Python < 3.14
.venv/bin/pip install --no-deps --ignore-requires-python kokoro-onnx==0.6.1   # but works on 3.14, hence the extra flags
.venv/bin/pip install transformers onnx      # only needed once, to convert the Tamil and Punjabi voices
./scripts/download_voices.sh                 # voices, end-of-speech and wake-word models
uvx --from huggingface_hub hf auth login     # only for the next line
./scripts/setup_dhvaani.sh                   # optional: Hindi/Hinglish voice (needs a free Hugging Face
                                             # login that has accepted the DhVaani-0.5 terms)
```

The speech model (`mlx-community/whisper-large-v3-turbo`, about 1.6 GB) downloads on first start.
Downloaded files go to `voices/`, `models/` and `~/Library/Application Support/KAEL/`; all are ignored by git.

## Run

```bash
.venv/bin/python main.py            # menu-bar app
.venv/bin/python main.py --cli      # Terminal only, prints everything
.venv/bin/python main.py --settings # just the Settings window
.venv/bin/python -m pytest tests/   # tests
```

macOS asks for **Microphone** on first use. For the ⌥ Space hotkey, allow **Input Monitoring**. To type into
other apps, allow **Accessibility**. All three are under System Settings → Privacy & Security.

## Configure

Defaults live in `config.yaml` (documented inline). Changes made in the Settings window are saved to
`settings.yaml` (not in git) and layered on top. Useful keys: `hotkey.combo`, `wakeword.model` (path to your own
`.onnx`; KAEL's own is trained with `scripts/train_wakeword.py`), `llm.local_model` (`auto`, `fast`, `smart`), `stt.languages`, `tts.voices`, `actions.permissions`.

## Packaging

```bash
python3 -m venv .venv-build && .venv-build/bin/pip install briefcase==0.4.7
./packaging/build_app.sh     # builds, ad-hoc signs and installs /Applications/KAEL.app
```

Re-run it after code changes. It's ad-hoc signed for personal use, so macOS may ask for permissions again
after a rebuild. Sharing it would need an Apple Developer ID certificate and notarization.

## Project layout

```
main.py                 entry point (menu bar, --cli, --settings)
config.yaml             documented defaults
modules/                engine, audio, wake word, hotkey, speech-to-text, router, local model, memory,
                        actions (permissions), Claude bridge, voices, menu-bar UI, Settings window
assets/settings.html    Settings window UI
scripts/                setup, benchmarks and demo scripts
experiments/            voice comparison and fine-tuning tests (not used by the app)
tests/                  pytest suite
packaging/              Briefcase build script, icon
```

## Contributing

New here? Read [CONTRIBUTING.md](CONTRIBUTING.md): setup, how to run the tests, the house rules (offline first,
free only, male voices only, no personal data or model files in git) and how to send a pull request.

## Privacy

Audio is never written to disk unless you turn on debug recordings. There's no telemetry. Memory, logs and
settings stay in `~/Library/Application Support/KAEL/` and are excluded from this repository.

## Licence

KAEL's own code is free and open source under the [Apache License 2.0](LICENSE): you can use, change and share it,
also commercially, as long as you keep the licence and copyright notices. Downloaded models keep their own
licences, listed below. The Tamil and Punjabi voices are non-commercial (CC-BY-NC 4.0).

## Licences of third-party models

Piper voices: see each voice's model card. Meta MMS Tamil and Punjabi voices: CC-BY-NC 4.0 (non-commercial).
openWakeWord pre-trained models, Whisper and Qwen3: see their own licences. Kokoro-82M: Apache-2.0.
DhVaani-0.5 (ARTPARK-IISc): Apache-2.0. Vocos vocoder: MIT. Silero VAD: MIT. Qwen3-Embedding-0.6B: Apache-2.0.
This repository doesn't include any model weights.

## Credits

- **OpenJarvis** (Apache-2.0): the prompt-injection patterns in `modules/injection_scan.py` are adapted from its
  `security/injection_scanner.py` (licence note kept in the file). KAEL's permission tiers and rank-merged memory
  search follow ideas from its `tools/approval_store.py` and `tools/storage/hybrid.py` (KAEL's own code).
- **Silero VAD** (MIT, Silero Team): end-of-speech detection; `modules/silero_vad.py` follows its ONNX wrapper.
- **Friday demo** (no licence, so ideas only, no code): fetching RSS feeds in parallel, and exposing tools over MCP.
