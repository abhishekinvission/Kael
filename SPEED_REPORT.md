# KAEL speed report

Measured on this Mac (MacBook Pro M3 Pro, 18 GB), plugged in and awake, with the app's real settings and a
copy of its memory. Tool: `scripts/bench_pipeline.py`. It feeds 4 recorded questions (`tests/fixtures/*.wav`:
short English, Hindi, long English, Hinglish), each twice with a 4 s gap like a follow-up, through KAEL's own
engine code. No mic and no speaker are used: the end-of-speech detector runs on the WAV, and "Total" is the
moment the first sound would start playing, counted from the end of your speech.

## Summary (total from end of speech to first audio, best and worst of 2 runs)

| Question | BEFORE (4 Dec, 8B brain) | AFTER (8 Dec, 8B brain) | AFTER (8 Dec, 4B brain) |
|---|---|---|---|
| English, short | 5.1 – 14.2 s | 21.1 – 37.6 s | **3.5 – 4.7 s** |
| Hindi | 19.4 – 25.4 s | 14.3 – 68.2 s | **5.8 – 6.6 s** |
| English, long | 18.4 – 22.0 s | 10.8 – 30.5 s | **6.4 – 7.8 s** |
| Hinglish | 19.3 – 22.9 s | 14.6 – 17.5 s | **6.0 – 8.6 s** |

**Being honest about these numbers:**
- The code fixes worked where they apply. Stages that wasted time before are now close to zero in every run:
  - Model reloads: 0.9–4.1 s before, about 0 s after.
  - Extra route check: 2.9–7.8 s before, about 0 s after.
  - Speech-to-text: about 1.6 s before, 0.9–1.3 s after (same text).
- KAEL with the 8B brain is NOT faster on this Mac today. The Mac is out of memory:
  - Swap in use was about 25–27 GB during the AFTER runs, against 20 GB on 4 Dec, with Chrome, Safari,
    Firefox, Figma, VS Code and Claude open.
  - KAEL with the 8B brain needs about 8–9 GB (brain 5.1 GB + search model 0.7 GB + speech and voices about
    2 GB + Hindi voice helper about 1 GB).
  - So parts of it keep getting pushed to swap and read back. You can see it in the tables below: the brain
    still makes 17–20 words per second, yet the first phrase sometimes arrives 15–38 s later and the English
    voice took up to 29 s for one phrase. That voice takes 0.45 s when measured alone.
  - I'm treating these stalls as caused by memory, not by the code: the same run with the 4B brain, which needs
    2.5 GB less, had none of them.
- With the 4B brain everything is steady at 3.5–8.6 s. That still misses the 1–3 s target, and the 4B's Hindi
  is noticeably weaker.
- The 1–3 s target is realistic for English only when the Mac has free memory. The rough breakdown:
  - waiting for you to stop: 0.77 s
  - speech-to-text: 0.9 s
  - first phrase from the brain: about 0.8–1.5 s
  - voice: 0.45 s
  Hindi will stay around 3–5 s, because the Hindi voice and the brain share the graphics chip.

## What was changed (commit 1d7fb29 + follow-up)

1. **No more model reloads.** The route check called the brain with a different context size, so Ollama
   reloaded the whole 8B model (3–9 s) and then reloaded it again for the answer, on every Hindi or long
   question. Ollama's own log shows it ("runner options changed", 4096 then 2048). Now every call uses the
   same size, and the route check runs only when the words sound like a Mac action.
2. **Speech-to-text encodes the audio once instead of twice** (language detection used to run the encoder
   separately). About 0.6 s saved. Same transcripts on all 4 test clips (one comma differs).
3. **The brain can reuse its prompt between questions.** The instructions are now the same every time; the
   time, the reply language and older chats come in a short note after your words. History is dropped in
   blocks instead of one turn at a time. Prompt processing went from up to 5 s to mostly 0.4–1.8 s.
4. **Background learning gets out of the way.** It now waits while KAEL is listening, and if you start talking
   it stops at once and tries again later. Ollama answers one request at a time, so before this a learning call
   could delay your answer.
5. **The brain stays loaded for 30 minutes after use (was 10).** A cold load costs 3–9 s.
6. **Timing log per answer**, plus the benchmark script and test clips.
   Example log line: `stt 0.94 | route 0.00 | memory_ctx 0.12 | llm_first_token 1.38 | ... | first_audio 3.86`.

Checked and already fine:
- Thinking mode is off (`think=false`).
- Replies are streamed to the voice phrase by phrase.
- Reply length is capped (160 tokens).
- Speech and voice models are loaded at start-up and kept in memory.
- Nothing is reloaded per turn.
- Simple questions never go to Claude Code (only "ask Claude" or online research do).

Not changed, on purpose:
- **End-of-speech wait stays at 750 ms.** It was tuned on 4 Dec so it doesn't cut you off mid-sentence, and I
  can't re-test that without your voice on the mic.
- **The Hindi voice's quality setting is unchanged** (6 steps for the first phrase). Measured alone: 1.4 s at
  6 steps, 1.0 s at 4 steps. Fewer steps would be faster but rougher, and you chose the voice by ear.

## Your choice: how to get closer to 1–3 s

1. **Free memory when you use KAEL (recommended first).** Close the browsers and Figma, or restart the Mac
   once to clear the 25 GB of swap. Keeps the 8B brain's better Hindi.
2. **Switch the brain to "fast" (4B)** in Settings > AI Models. Measured 3.5–8.6 s here today; Hindi answers
   are weaker (one test answer used a wrong word).
3. Later: a faster Hindi first phrase (4 voice steps for the first phrase only, about 0.4 s faster, a little
   rougher). Only if you like how it sounds.

## Full tables

### BEFORE (4 Dec, 8B brain, app settings)
| Input | Run | End-of-speech wait | Speech-to-text | Route check | Model reload | Prompt processing | First word from brain | First phrase written | Voice for first phrase | **Total** |
|---|---|---|---|---|---|---|---|---|---|---|
| en | 1 | 0.77 | 1.54 | 0.00 | 0.00 | 0.74 | 1.53 | 3.62 | 0.70 | **5.1** |
| hi | 1 | 0.76 | 1.59 | 5.52 | 3.62 | 2.10 | 5.76 | 14.33 | 4.32 | **19.4** |
| en_long | 1 | 0.77 | 1.99 | 5.49 | 1.12 | 3.59 | 4.73 | 14.67 | 2.98 | **18.4** |
| hinglish | 1 | 0.77 | 1.63 | 2.85 | 4.12 | 3.97 | 8.13 | 18.35 | 3.78 | **22.9** |
| en | 2 | 0.77 | 1.61 | 0.00 | 0.00 | 4.99 | 5.10 | 7.38 | 6.09 | **14.2** |
| hi | 2 | 0.76 | 1.56 | 7.84 | 3.89 | 3.73 | 7.66 | 19.77 | 4.84 | **25.4** |
| en_long | 2 | 0.77 | 1.87 | 5.55 | 3.40 | 5.07 | 8.55 | 18.28 | 2.92 | **22.0** |
| hinglish | 2 | 0.77 | 1.74 | 6.08 | 0.86 | 4.76 | 5.66 | 15.44 | 3.09 | **19.3** |

### AFTER (8 Dec, 8B brain; Mac memory full, about 25–27 GB swap)
| Input | Run | End-of-speech wait | Speech-to-text | Route check | Model reload | Prompt processing | First word from brain | First phrase written | Voice for first phrase | **Total** |
|---|---|---|---|---|---|---|---|---|---|---|
| en | 1 | 0.77 | 0.89 | 0.00 | 0.00 | 1.81 | 1.97 | 28.35 | 8.50 | **37.6** |
| hi | 1 | 0.76 | 1.60 | 0.02 | 0.02 | 0.85 | 2.99 | 37.85 | 29.57 | **68.2** |
| en_long | 1 | 0.77 | 1.14 | 0.00 | 0.02 | 1.28 | 1.80 | 25.77 | 3.94 | **30.5** |
| hinglish | 1 | 0.77 | 1.90 | 0.02 | 0.01 | 1.17 | 2.14 | 7.15 | 9.55 | **17.5** |
| en | 2 | 0.77 | 1.00 | 0.01 | 0.01 | 1.84 | 3.33 | 14.86 | 5.48 | **21.1** |
| hi | 2 | 0.76 | 1.00 | 0.00 | 0.00 | 1.68 | 2.67 | 6.48 | 7.03 | **14.3** |
| en_long | 2 | 0.77 | 1.46 | 0.00 | 0.00 | 4.52 | 4.95 | 7.56 | 2.42 | **10.8** |
| hinglish | 2 | 0.77 | 1.35 | 0.00 | 0.00 | 1.26 | 1.47 | 4.71 | 9.12 | **14.6** |

### AFTER (8 Dec, 4B "fast" brain, same Mac, same moment)
| Input | Run | End-of-speech wait | Speech-to-text | Route check | Model reload | Prompt processing | First word from brain | First phrase written | Voice for first phrase | **Total** |
|---|---|---|---|---|---|---|---|---|---|---|
| en | 1 | 0.86 | 0.94 | 0.00 | 0.00 | 1.35 | 1.38 | 2.71 | 1.15 | **4.7** |
| hi | 1 | 0.79 | 1.19 | 0.00 | 0.00 | 0.41 | 0.44 | 2.93 | 2.06 | **5.8** |
| en_long | 1 | 0.77 | 1.34 | 0.00 | 0.00 | 0.83 | 0.87 | 2.68 | 4.37 | **7.8** |
| hinglish | 1 | 0.77 | 1.24 | 0.00 | 0.00 | 0.59 | 0.63 | 2.83 | 2.38 | **6.0** |
| en | 2 | 0.86 | 0.90 | 0.00 | 0.00 | 0.81 | 0.85 | 1.95 | 0.68 | **3.5** |
| hi | 2 | 0.79 | 1.23 | 0.00 | 0.00 | 1.09 | 1.13 | 3.58 | 2.21 | **6.6** |
| en_long | 2 | 0.77 | 1.64 | 0.00 | 0.00 | 1.50 | 1.93 | 4.03 | 1.63 | **6.4** |
| hinglish | 2 | 0.77 | 1.14 | 0.00 | 0.00 | 0.66 | 0.70 | 2.79 | 5.03 | **8.6** |

All times are in seconds. "Route check" includes any extra brain call made to decide what to do. "Model reload"
and "Prompt processing" are Ollama's own numbers. The long English clip reaches the 15 s recording limit, so its
end-of-speech wait is shown as the normal 0.77 s. Raw data: `bench/*.json`.
