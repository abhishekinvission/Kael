# What KAEL can take from 4 repos (final list)

Reviewed 2026-12-04. Research only. No KAEL code was changed.

Repos read (cloned and read the code, nothing was run):

| Repo | License (checked in repo) | What it is |
|---|---|---|
| open-jarvis/openjarvis | **Apache-2.0** | Big local-first AI framework (Stanford). Memory, permissions, learning from logs. |
| SAGAR-TAMANG/sarvam-jev | **No license file** (so no code reuse, ideas only) | Research: read a model's answer to a multiple-choice question straight from its scores in 1 step, instead of letting it write text. |
| SAGAR-TAMANG/friday-tony-stark-demo | **No license file** (ideas only) | Voice assistant demo. Uses paid cloud services (Gemini, OpenAI voice "nova", Sarvam, LiveKit, Deepgram). |
| SAGAR-TAMANG/ultron-by-sagar-builds | **MIT** | Web-page 3D orb (Three.js) you can spin with hand pinches on webcam (MediaPipe). |

Rule for reuse: Apache-2.0 and MIT allow free reuse if we keep their copyright/license note in copied files. "No license" means all rights reserved, so we only take the idea and write our own code.

## Priority list

| # | What | From | License | Effort (my estimate) | Why for KAEL |
|---|---|---|---|---|---|
| 1 | **Auto-remember facts** after each chat, on a background thread, with trust labels and a trick-text scanner | OpenJarvis `memory/extractor.py`, `memory/service.py`, `security/injection_scanner.py` | Apache-2.0 | Small, ~1 day | Main answer to "can KAEL learn from conversations". Fits KAEL's existing facts table. |
| 2 | **Faster turn ending with Silero VAD** + short end-of-speech delay | Friday `agent_friday.py` (VAD turn detection, 0.1–0.3 s endpointing) | Idea only (Friday has no license). Silero VAD itself is **MIT** (checked its LICENSE) and runs locally, free | Small, ~0.5–1 day | Helps the 1–3 s speed goal. **Unsure** whether KAEL already uses a VAD; I need to check KAEL's code first. |
| 3 | **Permission tiers that remember** (trivial / ask-once-remember / ask-each-time / always-ask) | OpenJarvis `tools/approval_store.py` | Apache-2.0 | Small–medium | Upgrade to KAEL's allow/ask/never. Shell stays "always ask". |
| 4 | **Memory search by meaning**: SQLite keyword search + vector search, merged with RRF | OpenJarvis `tools/storage/hybrid.py`, `sqlite.py` | Apache-2.0 | Medium, ~2 days | Pattern for KAEL's planned sqlite-vec memory. |
| 5 | **Free news via RSS feeds** fetched in parallel with a 5 s timeout | Friday `friday/tools/web.py` | Idea only | Small | KAEL wants news and stock/IPO news without paid APIs. We'd pick our own feeds (incl. Indian ones); their feed list is world/US. |
| 6 | **KAEL tools as an MCP server** | Friday `server.py` (FastMCP, Apache-2.0 library) | Idea only; FastMCP is **Apache-2.0** (checked) | Medium | Lets the signed-in Claude Code (KAEL's free helper) call KAEL's own local tools. **Likely** useful, needs a design check. |
| 7 | **Task log → suggested shortcuts** (same tool steps succeed 3+ times → new skill) + thumbs up/down score | OpenJarvis `traces/`, `learning/agents/skill_discovery.py`, `learning/optimize/feedback/` | Apache-2.0 | Medium, after tools exist | Second way KAEL "learns from tasks". |
| 8 | **Fast one-step decisions** (yes/no for permission, "needs internet?", "which tool?") read from the model's scores instead of generated text | sarvam-jev `src/sarvam_jev/` | Idea only | Medium | Could cut delay on small decisions. **Unsure** it works through Ollama (it needs per-token scores); may need mlx-lm. Their own test shows the small Sarvam-1 model is weak at this (0.516 vs 0.813 for a 4B Qwen), so don't switch model. |
| 9 | **Question difficulty score** to pick a smaller model / shorter reply for easy questions | OpenJarvis `learning/routing/complexity.py` | Apache-2.0 | Small | Speed on 16/8 GB machines. |
| 10 | **Hand-pinch gestures** (pinch to spin, two hands to zoom), with on/off thresholds so it doesn't flicker | Ultron `lib/handTracker.ts` | MIT | Medium | Optional fun extra for KAEL's orb. Needs camera permission. **Unsure** it fits: only works if KAEL's orb runs in a web view. Don't copy their orb look. |

## Skip

- **OpenJarvis model training (LoRA/GRPO):** needs PyTorch/GPU, too heavy for 16/8 GB.
- **OpenJarvis "Pearl mining":** optional crypto-mining add-on. Leave out.
- **Paid voice/speech services** (ElevenLabs, Cartesia, Deepgram, OpenAI, Sarvam API, Gemini, Groq, LiveKit Cloud, Google STT): break the free rule. Friday's voice is OpenAI "nova" (female), and OpenJarvis' Kokoro default is "af_heart" (female): both break male-only.
- **OpenJarvis Claude agent:** reads `ANTHROPIC_API_KEY` (paid API).
- **Friday code itself:** no license and built around paid cloud.
- **Ultron orb visuals and all Jarvis/Friday/Ultron names, logos, greetings ("Good evening, boss"):** branding rule. KAEL keeps its own cyan hologram orb.
- **sarvam-1 model:** weaker than Qwen in their own benchmark.
- **OpenJarvis 30+ chat-app connectors:** not needed now.

## Verified vs inferred

- Verified by reading code: licenses (LICENSE files; none present in sarvam-jev and friday), the file paths and behaviours named above, Friday's paid keys (`.env.example`), voice defaults, Silero VAD = MIT, FastMCP = Apache-2.0.
- Inferred / my estimate: all effort numbers, speed benefits, Ollama score support (#8), whether KAEL already has VAD (#2), whether KAEL's orb is a web view (#10).

## Approved plan (person's picks, 2026-12-04)

From the 4 repos (6 picks): auto-remember facts, Silero VAD turn end, permissions that remember, meaning-based memory search, RSS news, KAEL tools as MCP server.

From hedwig-ai.com (3 picks, ideas only, no Hedwig code or branding):
7. **Outbox**: every email/message KAEL drafts waits in an Outbox until the person presses Send. Nothing leaves the computer without that press.
8. **Hard block on risky clicks**: when KAEL clicks/types for you, it never presses submit, pay, post, delete or sign out, even if asked. Stays on top of the permission system.
9. **One search across everything**: one question searches mail, calendar, web and local files together. Free only: Apple Mail/Calendar locally or the official Gmail/Google Calendar API (free); no paid services.

Not picked: Hedwig #4 (results that stay on screen as lists/schedules).

## freefall (walidboulanouar/freefall), reviewed 2026-12-17

**License: MIT** (LICENSE read). Mac voice + screen agent: you talk, it clicks. Swift menu-bar app + Python "brain". Mostly built for paid cloud models; local options exist. Research only, nothing adopted.

New ideas (not in the 9 built picks), ranked:

| # | Idea | File in freefall | Confidence | Why for KAEL |
|---|---|---|---|---|
| 1 | Stable self-signed signing so rebuilds keep Mic/Accessibility/Input Monitoring | `app/scripts/local-identity.sh` | Sure it exists; Likely fixes KAEL | KAEL `packaging/build_app.sh` ad-hoc signs (verified), which drops grants on each rebuild |
| 2 | Instant commands with no model call (open app, scroll, tabs, zoom, type, "again") | `src/freefall/instant.py` | Likely | KAEL actions go through the LLM (`actions.understand`) |
| 3 | Early transcription in the pause before turn end | `src/freefall/audio/early.py` | Likely | Cuts wait for 1-3 s goal; local STT so only CPU cost |
| 4 | Esc twice = stop all; touching mouse/keyboard pauses actions | `safety/killswitch.py` | Unsure KAEL lacks it | Safety for desktop control |
| 5 | Per-step timing log (6 clocks) + replay table | `src/freefall/clock.py` | Likely | Find where KAEL's seconds go |
| 6 | Guide mode: explains "how do I...", points/draws on screen, never clicks | README, `draw.py` | Likely | Friend-style teaching |
| 7 | Risky-word list with word forms + "back-out button" exceptions | `decide/local.py` | Likely | Strengthens KAEL hard block |
| 8 | Notes for one app only | `app_notes.py` | Likely | Small personalisation |
| 9 | Act on accessibility element numbers, recheck before acting, pointer never moves | `elements.py`, README | Unsure | Bigger; depends on desktop-control scope |
| 10 | Scrub keys/secrets from logs and errors | `redact.py` | Likely | Small safety win |

Skip: paid providers (OpenAI/Gemini/Anthropic/OpenRouter/DeepSeek keys), OpenAI cloud voices, Live mode (streams mic+screen to cloud), Parakeet STT (25 European languages, no Hindi), Dexter pointer server, sponsor links, Freefall name/look.
