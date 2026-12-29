"""Text-to-speech, one sentence at a time.

English: Kokoro (am_michael). Hindi/Hinglish: DhVaani (helper process). Other languages: Piper or
Meta MMS. macOS `say` is the last fallback. If a preferred voice is missing, the next one is used.

The voice is chosen per sentence from the script it is written in (Devanagari -> Hindi voice,
Telugu script -> Telugu voice, ...), so a reply that mixes scripts still sounds right.
Synthesis of the next sentence overlaps playback of the current one. stop() interrupts at once.
"""
from __future__ import annotations

import queue
import re
import subprocess
import threading
import time
from typing import Iterable

import numpy as np
import sounddevice as sd

from modules import paths

# Unicode blocks -> language code
_SCRIPTS = [
    ("hi", re.compile(r"[ऀ-ॿ]")),  # Devanagari
    ("pa", re.compile(r"[਀-੿]")),  # Gurmukhi
    ("ta", re.compile(r"[஀-௿]")),  # Tamil
    ("te", re.compile(r"[ఀ-౿]")),  # Telugu
]

_SENTENCE_END = re.compile(r"(?<=[.!?।॥])\s+|\n+")
_MARKDOWN = re.compile(r"[*_`#>|]+|^\s*[-•]\s+", re.MULTILINE)


def script_language(text: str, default: str = "en") -> str:
    counts = {lang: len(rx.findall(text)) for lang, rx in _SCRIPTS}
    lang, n = max(counts.items(), key=lambda kv: kv[1])
    return lang if n else default


def clean_for_speech(text: str) -> str:
    return re.sub(r"\s+", " ", _MARKDOWN.sub(" ", text)).strip()


_CLAUSE_END = re.compile(r"(?<=[,;:،])\s+")


def split_sentences(tokens: Iterable[str], min_chars: int = 12, clause_chars: int = 60, first_clause_chars: int = 24):
    """Turn a stream of LLM tokens into speakable pieces as soon as each one is complete.
    Long sentences are also cut at a comma, so speech can start before the whole sentence is written.
    The very first piece is cut at the first comma sooner, because that is the delay you hear."""
    buf = ""
    first = True
    for tok in tokens:
        buf += tok
        while True:
            m = _SENTENCE_END.search(buf)
            limit = first_clause_chars if first else clause_chars
            if not (m and m.start() >= min_chars) and len(buf) >= limit:
                m = _CLAUSE_END.search(buf, 5 if first else min_chars)
            if not m or m.start() < (5 if first else min_chars):
                break
            sentence, buf = buf[:m.start()], buf[m.end():]
            if sentence.strip():
                first = False
                yield sentence.strip()
    if buf.strip():
        yield buf.strip()


class TTS:
    def __init__(self, cfg: dict):
        t = cfg.get("tts") or {}
        self.voices: dict = t.get("voices") or {}
        self.fallback_lang: dict = t.get("fallback_language") or {}
        self.fallback_voice: dict = t.get("fallback_voice") or {"say": "Rishi"}
        self._piper_cache: dict = {}
        self._kokoro = None
        self._first_piece = False
        self._dhvaani = None
        dh = t.get("dhvaani") or {}
        if any((v or {}).get("dhvaani") for v in self.voices.values()):
            from modules.dhvaani_voice import DhVaaniVoice
            self._dhvaani = DhVaaniVoice(dh.get("home"), steps=int(dh.get("steps", 8)), speed=float(dh.get("speed", 1.0)))
            self._dh_first_steps = int(dh.get("first_steps", dh.get("steps", 8)))
            if self._dhvaani.available():
                self._dhvaani.warm()          # loads in the background; English never waits for it
        self._stop = threading.Event()
        self._say_proc: subprocess.Popen | None = None
        self.speaking = threading.Event()
        self.first_audio_at = None
        self.first_synth_s = None
        # Load the English voice now so the first answer isn't delayed.
        try:
            if self.voice_for("en") and self.voice_for("en")[0] == "kokoro":
                k, name = self._kokoro_model(), self.voice_for("en")[1]
                # the first synthesis is ~3x slower (graph warm-up), so do it now, in the background
                threading.Thread(target=lambda: k.create("Hi there.", voice=name, lang="en-us"), daemon=True).start()
            else:
                self._piper("en")
        except Exception as e:
            print(f"⚠️  English voice not loaded ({e}); using a fallback.")

    # ---------------------------------------------------------------- voices
    def _piper(self, lang: str):
        name = (self.voices.get(lang) or {}).get("piper")
        if not name:
            return None
        if name not in self._piper_cache:
            from piper import PiperVoice
            path = paths.voices_dir() / f"{name}.onnx"
            if not path.exists():
                return None
            self._piper_cache[name] = PiperVoice.load(path)
        return self._piper_cache[name]

    def _kokoro_model(self):
        if self._kokoro is None:
            from kokoro_onnx import Kokoro
            d = paths.voices_dir() / "kokoro"
            self._kokoro = Kokoro(str(d / "kokoro-v1.0.fp16.onnx"), str(d / "voices-v1.0.bin"))
        return self._kokoro

    def _mms(self, name: str):
        if name not in self._piper_cache:
            from modules.mms_voice import MMSVoice
            self._piper_cache[name] = MMSVoice(paths.voices_dir() / name)
        return self._piper_cache[name]

    def voice_for(self, lang: str) -> tuple[str, str] | None:
        """('dhvaani'|'kokoro'|'piper'|'mms'|'say', voice name) for a language, or None if nothing can speak it."""
        v = self.voices.get(lang) or {}
        if v.get("dhvaani") and self._dhvaani and self._dhvaani.available():
            return ("dhvaani", v["dhvaani"])
        if v.get("kokoro") and (paths.voices_dir() / "kokoro" / "kokoro-v1.0.fp16.onnx").exists():
            return ("kokoro", v["kokoro"])
        if v.get("mms") and (paths.voices_dir() / v["mms"] / "model.onnx").exists():
            return ("mms", v["mms"])
        if v.get("piper") and (paths.voices_dir() / f"{v['piper']}.onnx").exists():
            return ("piper", v["piper"])
        if v.get("say"):
            return ("say", v["say"])
        return None

    # ---------------------------------------------------------------- speaking
    def stop(self) -> None:
        """Interrupt speech now (e.g. the hotkey was pressed)."""
        self._stop.set()
        sd.stop()
        if self._say_proc and self._say_proc.poll() is None:
            self._say_proc.terminate()

    def speak(self, text: str, lang: str = "en") -> bool:
        return self.speak_stream([text], lang)

    def speak_stream(self, sentences: Iterable[str], lang: str = "en") -> bool:
        """Speak sentences as they arrive. Returns False if interrupted."""
        self._stop.clear()
        self.speaking.set()
        self.first_audio_at = None        # perf_counter() when the first sound started (for timing logs)
        self.first_synth_s = None         # seconds spent synthesising the first piece
        q: queue.Queue = queue.Queue(maxsize=3)

        def produce():
            self._first_piece = True
            try:
                for s in sentences:
                    if self._stop.is_set():
                        break
                    s = clean_for_speech(s)
                    if not s:
                        continue
                    t0 = time.perf_counter()
                    item = self._synth(s, script_language(s, lang))
                    if self._first_piece:
                        self.first_synth_s = time.perf_counter() - t0
                    q.put(item)
                    self._first_piece = False
            except Exception as e:
                q.put(e)
            finally:
                q.put(None)

        threading.Thread(target=produce, daemon=True).start()
        try:
            while True:
                item = q.get()
                if item is None:
                    break
                if isinstance(item, Exception):
                    raise item
                if self._stop.is_set():
                    continue  # drain the producer
                if self.first_audio_at is None:
                    self.first_audio_at = time.perf_counter()
                self._play(item)
        finally:
            self.speaking.clear()
        return not self._stop.is_set()

    def _synth(self, text: str, lang: str):
        lang = self.fallback_lang.get(lang, lang)
        choice = self.voice_for(lang) or self.voice_for("en")
        if choice and choice[0] == "dhvaani":
            try:
                audio, sr = self._dhvaani.synthesize(text, self._dh_first_steps if self._first_piece else None)
                if len(audio):
                    return ("pcm", audio, sr)
            except Exception as e:
                print(f"⚠️  DhVaani failed ({e}); using Piper for this sentence.")
            choice = ("piper", "") if (self.voices.get(lang) or {}).get("piper") else None
        if choice and choice[0] == "kokoro":
            try:
                audio, sr = self._kokoro_model().create(text, voice=choice[1], speed=1.0, lang="en-us")
                if len(audio):
                    return ("pcm", (np.clip(audio, -1, 1) * 32767).astype(np.int16), sr)
            except Exception as e:
                print(f"⚠️  Kokoro failed ({e}); using Piper for this sentence.")
            choice = ("piper", "") if (self.voices.get(lang) or {}).get("piper") else None
        if choice and choice[0] == "mms":
            audio, sr = self._mms(choice[1]).synthesize(text)
            if len(audio):
                return ("pcm", audio, sr)
        if choice and choice[0] == "piper":
            voice = self._piper(lang) if self.voice_for(lang) else self._piper("en")
            chunks = list(voice.synthesize(text))
            if chunks:
                audio = np.concatenate([c.audio_int16_array for c in chunks])
                return ("pcm", audio, chunks[0].sample_rate)
        if choice and choice[0] == "say":
            return ("say", text, choice[1])
        # Never fall back to the system default voice (it may be female): use the configured male voice.
        return ("say", text, self.fallback_voice.get("say", "Rishi"))

    def current_level(self) -> float:
        """Loudness (0..1) of what KAEL is saying right now, for the orb."""
        env = getattr(self, "_env", None)
        if not env or not self.speaking.is_set():
            return 0.0
        t0, hop, values = env
        i = int((time.monotonic() - t0) / hop)
        return float(values[i]) if 0 <= i < len(values) else 0.0

    def _play(self, item) -> None:
        if item[0] == "pcm":
            _, audio, sr = item
            hop = int(sr * 0.03)
            frames = audio[: len(audio) // hop * hop].astype(np.float32).reshape(-1, hop) / 32768.0
            env = np.sqrt((frames ** 2).mean(axis=1))
            self._env = (time.monotonic(), 0.03, np.clip(env / (env.max() + 1e-6), 0, 1))
            sd.play(audio, sr)
            sd.wait()
        else:
            _, text, voice = item
            cmd = ["say"] + (["-v", voice] if voice else []) + [text]
            self._env = (time.monotonic(), 0.12, 0.35 + 0.35 * np.abs(np.sin(np.arange(400) * 0.9)))
            self._say_proc = subprocess.Popen(cmd)
            self._say_proc.wait()
