# KAEL progress

Last updated: 29 December 2026. Development is paused and will continue on another computer. Start here, then follow **Setup** in the [README](README.md).

## 1. Completed

**Mac app** (`main` branch, last built on 8 December 2026)

- Wakes on "Hello Kael" or ⌥ Space, then keeps listening for follow-ups.
- Runs offline: speech recognition (Whisper), brain (Qwen3 through Ollama), voices and memory.
- Understands English, Hindi, Hinglish, Tamil, Telugu and Punjabi.
- Male voices: Kokoro Michael (English), DhVaani (Hindi and Hinglish), Piper (Telugu), Meta MMS (Tamil and Punjabi).
- Cyan hologram orb, menu-bar app and Settings window.
- Learns facts from conversations, and finds past chats by meaning. You can see and delete them in Settings > Memory.
- Mac actions from a fixed list, each with a permission: Allow, Ask once, Ask every time or Never.
- Closes its mic and stays silent while another app uses the mic.
- News from free RSS feeds.
- Hands research to your signed-in Claude Code, and shares KAEL's tools with it through MCP.
- Outbox: drafts wait until you press Send.
- Hard block on submit, pay, post, delete and sign-out buttons.
- One search across mail, calendar, files and the web.
- Speed fixes, with a timing line in the log for each answer. See [SPEED_REPORT.md](SPEED_REPORT.md).

**Website version** ([`kael-on-website`](https://github.com/abhishekinvission/Kael/tree/kael-on-website) branch)

- A widget that answers only from the website's own pages and runs in the visitor's browser. Tested in Chrome on a Mac.

**Project**

- Setup guide, contributor guide, Apache-2.0 licence and automatic tests.

## 2. Pending and known problems

**Mac app**

- Answers took 3.5 to 8.6 seconds with the 4B brain. The target is 1 to 3 seconds.
- Hindi answers are weaker with the 4B brain than with 8B. Tamil and Punjabi answers are also weak.
- DhVaani mispronounces some English words. Spelling them in Devanagari was tried and sounded wrong.
- macOS asks for Input Monitoring again after each rebuild.
- The wake word caught 81% of attempts in a test with 12 new voices. It can also wake for "Hello Kyle".
- Not tried live: calendar search, and mail search (the development Mac had no indexed mail).
- The app isn't signed by Apple, so the first open needs "Open Anyway".

**Website version**

- Hindi answers are text only in Chrome on a Mac. No free male Hindi browser voice with a suitable licence was found.
- The small model for phones is too weak: 6 of its 11 test answers were bad.
- Not tested in Safari, Firefox or on real phones.

## 3. Planned

1. **Windows version.** Today KAEL needs an Apple Silicon Mac: speech recognition (MLX), the menu bar and the Mac actions must be replaced.
2. **Easy install:** a first-run setup and a `.dmg` on GitHub Releases, so nobody needs Terminal.
3. **Phones, on hold:** Android with LiteRT-LM, iOS with Foundation Models or llama.cpp.
4. **One shared core** with thin shells, so KAEL can be embedded in websites and apps.
5. **A better wake word,** trained with real recordings of "Hello Kael".

Ideas not picked yet, with details in [docs/repo-ideas.md](docs/repo-ideas.md):

- Sign builds with one fixed certificate, so permissions survive a rebuild.
- Run simple commands instantly, without the brain.
- Start transcribing during the pause before you finish speaking.
- Guide mode: explain and point at the screen, never click.

## 4. In progress

Nothing is being built. The last job was moving everything to GitHub, on 29 December 2026.

## 5. Discussions and decisions

| Topic | What we decided |
| --- | --- |
| Cost | Everything stays free. No paid APIs. Claude is used only through a signed-in Claude Code. |
| Internet | Offline first. Internet only for tasks that need it, after permission. |
| Hardware | It must run on 16 GB computers. |
| Brain | Qwen3 4B is the default. 8B gives better Hindi, but it stalled because the Mac's memory was full. |
| Voices | Male voices only, chosen by ear. KAEL speaks Hindi in the masculine form. The user's own voice is never cloned. |
| Personality | KAEL should feel like a friend: casual, with advice when asked. |
| Calls | KAEL never uses the mic or speaker while another app uses the mic. |
| Safety | KAEL never sends, pays, posts or deletes by itself. It can't run shell commands today. If that is added, it must ask every time and have a deny-list. |
| Wake word and look | "Hello Kael" and KAEL's own cyan orb. No Jarvis, Friday or Ultron names or looks. |
| Packaging | Keep Briefcase. No Apple Developer account for now. |
| Website | Show only the answer, with no source links or model names. |
| Licence | Apache-2.0 for KAEL's own code. Models keep their own licences. |

**Projects reviewed for ideas:** OpenJarvis (Apache-2.0), two sagar-tamang projects without a licence (ideas only), Ultron orb (MIT), freefall (MIT) and hedwig-ai.com (ideas only). Notes are in [docs/repo-ideas.md](docs/repo-ideas.md). They are a record from December 2026, so some status lines there are older than this file.

## Not on GitHub

- **Models and voices:** the README commands download them again.
- **Wake-word training data:** the prepared feature files are in the private repository. The raw audio (LibriSpeech and computer voices) is downloaded or made again, see `scripts/train_wakeword.py`. The trained wake word is included here.
- **Personal data:** restored from a separate private repository, `abhishekinvission/kael-private`. Its README has the steps.
- **Keys and passwords:** never commit these.
