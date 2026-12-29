# Contributing to KAEL

Thanks for helping. KAEL is a private, offline voice assistant. These notes get you from a fresh clone to a
pull request.

## 1. Set up

Follow **Setup** in the [README](README.md). You need an Apple Silicon Mac with macOS 14+ and 16 GB RAM.
Model files are never stored in git; `scripts/download_voices.sh` and `ollama pull` fetch them.

Run the tests before you change anything, so you know your setup is good:

```bash
.venv/bin/python -m pytest tests/
```

The wake-word tests are skipped until `scripts/download_voices.sh` has run. Some tests use the macOS `say`
command to make speech, so they need a Mac.

## 2. House rules

These are product decisions, not style preferences. A pull request that breaks one won't be merged.

- **Offline and private first.** Speech, answers, voice and memory run on the device. The internet is only for
  tasks that need it (news, research), and only after the user allows it. No telemetry.
- **Free only.** No paid APIs, paid services or API keys. Background research goes through the user's own
  signed-in Claude Code CLI (`claude -p`).
- **Male voices only.** Never add a female voice or fall back to the system default voice.
- **Actions are allowlisted** in `modules/actions.py`, each with a permission (Allow / Ask once / Ask every time /
  Never). Deleting or wiping files is always refused. New risky actions default to "ask every time".
- **Never commit** model weights (`*.onnx` except the wake word, `*.gguf`, `*.safetensors`), memory databases
  (`*.db`), logs, recordings, `settings.yaml`, `.env` files, keys, or anyone's personal details (use made-up
  names like "Ravi" in tests). `.gitignore` covers most of this; check `git status` before you commit.
- **Model licences matter.** Check a model's licence before adding it and list it under "Licences of
  third-party models" in the README. Don't copy code from projects without a licence.

## 3. Where things are

| Area | Files |
| --- | --- |
| Main loop, conversation, call guard | `modules/engine.py` |
| Mic, voice activity, wake word, hotkey | `modules/audio.py`, `modules/silero_vad.py`, `modules/wakeword.py`, `modules/hotkey.py` |
| Speech to text | `modules/stt.py` |
| What to do with a request | `modules/router.py` |
| Local model, personality, Hindi grammar | `modules/llm.py` |
| Memory and learning | `modules/memory.py` |
| Mac actions and permissions | `modules/actions.py`, `modules/injection_scan.py` |
| Voices | `modules/tts.py`, `modules/mms_voice.py`, `modules/dhvaani_*.py` |
| Menu bar, orb, Settings window | `modules/ui.py`, `modules/orb.py`, `modules/settings_window.py`, `assets/settings.html` |
| Claude Code bridge and MCP server | `modules/claude_bridge.py`, `modules/mcp_server.py` |
| Website version | the `kael-on-website` branch |
| Defaults (documented) | `config.yaml` |

## 4. Make a change

1. Fork the repo (or make a branch if you have write access): `git checkout -b short-description`.
2. Keep each pull request to one change. Add or update a test in `tests/` for behaviour you change.
3. Run `.venv/bin/python -m pytest tests/` and try it for real: `.venv/bin/python main.py --cli`.
4. Open a pull request that says what changed, why, and how you tested it (paste the test output; for UI
   changes add a screenshot, `scripts/snap_settings.py` renders the Settings window).

For speed changes, include before/after timings from the same Mac on mains power (battery and sleep make
benchmarks unreliable). `scripts/bench_llm.py` measures the brain.

By sending a pull request you agree that your contribution is licensed under the project's
[Apache License 2.0](LICENSE).

## 5. Reporting bugs

Open an issue with your Mac model and RAM, macOS version, what you said, what KAEL did, and the log from
`~/Library/Application Support/KAEL/logs/` (or the `--cli` output). Remove anything personal before you post it:
transcripts are hidden in the log unless debug is on.
