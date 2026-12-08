"""End-to-end speed benchmark: recorded WAV in -> first audio out, through KAEL's real engine code.

No microphone and no speaker are used: the WAV is fed to the real end-of-speech detector (Silero VAD)
and to Engine._one_exchange(); TTS synthesises for real, but playback is replaced by a no-op that
notes the moment the first sound would start. Memory uses a COPY of your memory database.

usage: .venv/bin/python scripts/bench_pipeline.py [--rounds 2] [--gap 4] [--out file.json] [--cold]
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import tempfile
import threading
import time
import wave

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np  # noqa: E402

from modules import actions as mac  # noqa: E402
from modules.audio import Recorder, Recording  # noqa: E402
from modules.config import load_config  # noqa: E402
from modules.engine import Assistant  # noqa: E402
from modules.llm import LocalLLM  # noqa: E402
from modules.memory import Memory  # noqa: E402
from modules.news import News  # noqa: E402
from modules import paths  # noqa: E402
from modules.router import Router  # noqa: E402
from modules.stt import STT  # noqa: E402
from modules.tts import TTS  # noqa: E402

FIX = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tests", "fixtures")
INPUTS = [("en", "speech_en.wav"), ("hi", "speech_hi.wav"), ("en_long", "speech_en_long.wav"),
          ("hinglish", "speech_hinglish.wav")]


def load_wav(name: str) -> np.ndarray:
    with wave.open(os.path.join(FIX, name)) as w:
        return np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)


def end_of_speech_wait(cfg: dict, pcm: np.ndarray) -> float:
    """Run the real Recorder VAD logic on the WAV followed by quiet room noise; return how long after
    the last speech sample it decided you had stopped (algorithmic delay, no real-time waiting)."""
    rec = Recorder(cfg)
    rec._stream = object()                      # pretend the mic is open: we feed frames ourselves
    rng = np.random.default_rng(1)
    noise = lambda n: (rng.standard_normal(n) * 30).astype(np.int16)
    for _ in range(20):                          # room noise before the activation
        rec._callback(noise(rec.frame_len).tobytes(), rec.frame_len, None, None)
    rec.begin(stop_on_silence=True, preroll=False)
    lead = noise(rec.frame_len * 21)             # the first 600 ms after activation are ignored (chime)
    stream = np.concatenate([lead, pcm, noise(rec.sr * 4)])
    last_voice = len(lead) + int(np.max(np.nonzero(np.abs(pcm) > 300)[0]))
    out = {}
    th = threading.Thread(target=lambda: out.setdefault("r", rec.collect()))
    th.start()
    fed = 0
    for i in range(0, len(stream) - rec.frame_len, rec.frame_len):
        if not th.is_alive():
            break
        rec._callback(stream[i:i + rec.frame_len].tobytes(), rec.frame_len, None, None)
        fed = i + rec.frame_len
        time.sleep(0.0005)
    th.join(5)
    return (fed - last_voice) / rec.sr


class FakeRecorder:
    def __init__(self):
        self.audio = None

    def collect(self):
        return Recording(self.audio, 16000, True, "silence")

    def begin(self, *a, **k):
        pass

    def stop(self, *a, **k):
        pass


def build(cfg: dict, log) -> Assistant:
    a = Assistant(cfg, log=log)
    a.recorder = FakeRecorder()
    a.tts = TTS(cfg)
    a.tts._play = lambda item: time.sleep(0.05)          # no speaker: note the start, skip playback
    db = os.path.join(tempfile.mkdtemp(), "kael_memory.db")
    src = paths.user_data_dir() / "kael_memory.db"
    if src.exists():
        shutil.copy(src, db)
    a.memory = Memory(db) if (cfg.get("memory") or {}).get("enabled", True) else None
    a.llm = LocalLLM(cfg)
    if a.memory:
        a.memory.enable_learning(a.llm, cfg, busy=lambda: a.state in ("listening", "thinking", "speaking", "starting"), log=log)
    a.router = Router(cfg, a.llm)
    a.gate = mac.Gatekeeper(cfg)
    a.news = News(cfg)
    a.llm.check()
    a.llm.warm()
    if a.memory:
        a.memory.warm()
    a.stt = STT(cfg)
    log(f"speech model warm-up {a.stt.warm_up():.1f}s")
    a.state = "idle"
    return a


def use_app_data() -> str:
    """Run with the installed app's settings and a copy of its memory, the way KAEL.app runs for you."""
    app = os.path.expanduser("~/Library/Application Support/KAEL")
    tmp = tempfile.mkdtemp(prefix="kael-bench-")
    for name in ("settings.yaml", "kael_memory.db", "approvals.json"):
        if os.path.exists(os.path.join(app, name)):
            shutil.copy(os.path.join(app, name), tmp)
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    for name in ("voices", "models"):                      # voice and model files from this checkout
        os.symlink(os.path.join(root, name), os.path.join(tmp, name))
    paths.user_data_dir = lambda: __import__("pathlib").Path(tmp)
    return tmp


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dev-data", action="store_true", help="use the repo's dev settings/memory instead of the app's")
    ap.add_argument("--rounds", type=int, default=2)
    ap.add_argument("--gap", type=float, default=4.0, help="seconds between questions (a follow-up)")
    ap.add_argument("--out", default="")
    ap.add_argument("--model", default="", help='brain to test: "fast", "smart" or an Ollama model name')
    ap.add_argument("--cold", action="store_true", help="unload Ollama models first and time the first question")
    args = ap.parse_args()
    if not args.dev_data:
        print("using a copy of the app's data in", use_app_data())
    cfg = load_config()
    if args.model:
        cfg["llm"]["local_model"] = args.model
    lines = []
    log = lambda m: (lines.append(m), print(m, flush=True))
    if args.cold:
        os.system("ollama stop qwen3:8b-q4_K_M >/dev/null 2>&1; ollama stop qwen3:4b-q4_K_M >/dev/null 2>&1;"
                  " ollama stop qwen3-embedding:0.6b >/dev/null 2>&1")
    t0 = time.perf_counter()
    a = build(cfg, log)
    log(f"startup (models loading) {time.perf_counter() - t0:.1f}s; brain {a.llm.model}")
    time.sleep(6)                                           # let background warm-ups (Kokoro, DhVaani, Ollama) finish
    eos = {k: end_of_speech_wait(cfg, load_wav(f)) for k, f in INPUTS}
    log("end-of-speech wait: " + ", ".join(f"{k} {v:.2f}s" for k, v in eos.items()))
    results = []
    for rnd in range(args.rounds):
        for key, f in INPUTS:
            pcm = load_wav(f)
            # what _start() does while you talk: prime the GPU, warm the brain and memory
            a.stt.prime(); a.llm.warm()
            if a.memory:
                a.memory.warm()
            a.state = "listening"
            time.sleep(len(pcm) / 16000)                    # you are talking
            a.recorder.audio = pcm.astype(np.float32) / 32768.0
            a.timings = {}
            a._one_exchange(first_turn=True)
            a.state = "idle"
            tm = {k: v for k, v in a.timings.items() if k != "t_end"}
            tm["end_of_speech"] = eos[key]
            if "first_audio" in tm:
                tm["total_from_speech_end"] = tm["first_audio"] + eos[key]
            tm.update(input=key, round=rnd + 1, transcript=a.last_transcript, lang=a.last_language,
                      answer=a.last_answer, route=a.last_route)
            results.append(tm)
            log(f"[{key} r{rnd + 1}] total {tm.get('total_from_speech_end', float('nan')):.2f}s  "
                f"answer: {a.last_answer[:100]!r}")
            time.sleep(args.gap)
    if args.out:
        with open(args.out, "w") as fh:
            json.dump({"model": a.llm.model, "eos": eos, "results": results, "log": lines}, fh, ensure_ascii=False, indent=1, default=str)
    a.tts.stop()
    if a.tts._dhvaani:
        a.tts._dhvaani.close()
    os._exit(0)


if __name__ == "__main__":
    main()
