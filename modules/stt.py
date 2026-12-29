"""Speech-to-text with mlx-whisper. Auto-detects language and never forces English."""
from __future__ import annotations

import os
import re
import threading
import time
from dataclasses import dataclass

import numpy as np

import mlx.core as mx
import mlx_whisper
from mlx_whisper.audio import N_FRAMES, N_SAMPLES, SAMPLE_RATE, log_mel_spectrogram, pad_or_trim
from mlx_whisper.decoding import DecodingOptions, decode
from mlx_whisper.transcribe import ModelHolder


def _local_model_path(repo_or_path: str) -> str:
    """Use the cached copy so no network call is made on each start (privacy + offline).
    Downloads once from Hugging Face only if it is not cached yet."""
    if os.path.isdir(repo_or_path):
        return repo_or_path
    from huggingface_hub import snapshot_download
    try:
        return snapshot_download(repo_or_path, local_files_only=True)
    except Exception:
        print(f"Downloading speech model {repo_or_path} (one time)…", flush=True)
        return snapshot_download(repo_or_path)


# Whisper doesn't know the name and writes "Hello Kyle". A short hint fixes most cases; fix_name catches the rest.
_NAME_HINT = {"en": "Hello Kael.", "hi": "हेलो केल।"}
_NAME_RX = re.compile(r"(^|\b(?:hello|hey|hi|ok|okay|thanks|thank you)[,!. ]+)(kyle|kale|kail|kayl|cael|kaël|kel|kayle|cale)\b",
                      re.IGNORECASE)
_NAME_RX_HI = re.compile(r"(^|(?:हेलो|हैलो|हलो|हाय|हे)[,।! ]+)(काइल|कायल|केल|कैल|काइले)(?=[\s,।!?]|$)")


def fix_name(text: str) -> str:
    """'Hello Kyle, how are you' -> 'Hello Kael, how are you' (only where the name is being called)."""
    text = _NAME_RX.sub(lambda m: m.group(1) + "Kael", text.strip())
    return _NAME_RX_HI.sub(lambda m: m.group(1) + "केल", text)


_HALLUCINATIONS = (
    "thank you for watching", "thanks for watching", "terima kasih telah menonton",
    "subtitles by", "please subscribe", "ご視聴ありがとうございました", "продолжение следует",
)


def _is_hallucination(text: str) -> bool:
    t = text.strip().lower().strip(".!?। ")
    return any(h in t for h in _HALLUCINATIONS)


@dataclass
class Transcript:
    text: str
    language: str          # Whisper language code, e.g. "en", "hi", "pa", "ta", "te"
    seconds: float         # time spent transcribing


class STT:
    def __init__(self, cfg: dict):
        s = cfg["stt"]
        self.model = _local_model_path(s["model"])
        self.language = s.get("language")  # None = auto-detect
        # Auto-detect only picks from these. Short clips otherwise get odd guesses (e.g. Icelandic for "hello").
        self.allowed = [l for l in (s.get("languages") or []) if l]
        self._lock = threading.Lock()  # MLX work runs one job at a time
        # Keep Whisper's weights resident so macOS can't swap them out between questions (a swapped-out
        # model stalled a transcript for 48 s in testing), and cap MLX's scratch cache to save memory.
        try:
            mx.set_wired_limit(int(float(s.get("wired_limit_gb", 2.0)) * 1e9))
            mx.set_cache_limit(int(float(s.get("cache_limit_mb", 256)) * 1e6))
        except Exception as e:
            print(f"⚠️  Could not pin the speech model in memory ({e}); transcripts may sometimes be slow.")

    def warm_up(self) -> float:
        """Load the model once so the first real question is fast. Returns seconds taken."""
        t = time.perf_counter()
        # Run the exact path a real question takes (language detection + decode), so nothing is
        # compiled on the first real question. Twice, because the second run still warms caches.
        noise = (np.random.default_rng(0).standard_normal(16000 * 2) * 0.01).astype(np.float32)
        for _ in range(2):
            self.transcribe(noise)
        return time.perf_counter() - t

    def prime(self) -> None:
        """Wake the GPU up while the user is still talking. After a short idle period the first GPU
        work in this process took 2-40 s in testing; doing it during speech hides that delay."""
        def _go():
            with self._lock:
                try:
                    self.detect_language(np.zeros(16000, dtype=np.float32))
                except Exception:
                    pass
        threading.Thread(target=_go, daemon=True).start()

    def detect_language(self, audio: np.ndarray) -> tuple[str, dict]:
        """Most likely language among the allowed ones, plus the raw probabilities."""
        model = ModelHolder.get_model(self.model, mx.float16)
        mel = log_mel_spectrogram(audio, n_mels=model.dims.n_mels, padding=N_SAMPLES)
        mel = pad_or_trim(mel, N_FRAMES, axis=-2).astype(mx.float16)
        _, probs = model.detect_language(mel)
        pool = {k: v for k, v in probs.items() if k in self.allowed} or probs
        return max(pool, key=pool.get), probs

    def transcribe(self, audio: np.ndarray) -> Transcript:
        with self._lock:
            return self._transcribe(audio)

    def _transcribe(self, audio: np.ndarray) -> Transcript:
        audio = audio.astype(np.float32)
        if len(audio) <= 29 * SAMPLE_RATE:
            return self._transcribe_one_window(audio)
        return self._transcribe_long(audio)

    def _transcribe_one_window(self, audio: np.ndarray) -> Transcript:
        """Spoken questions fit in one 30 s window. The audio is encoded ONCE and used both to pick the
        language and to decode; mlx_whisper.transcribe() would run the encoder again (0.6 s on an M3 Pro)."""
        t = time.perf_counter()
        model = ModelHolder.get_model(self.model, mx.float16)
        mel = log_mel_spectrogram(audio, n_mels=model.dims.n_mels, padding=N_SAMPLES)
        mel = pad_or_trim(mel, N_FRAMES, axis=-2).astype(mx.float16)
        feats = model.encoder(mel[None])
        language = self.language
        if language is None:
            _, probs = model.detect_language(feats)
            probs = probs[0] if isinstance(probs, list) else probs
            pool = {k: v for k, v in probs.items() if k in self.allowed} or probs
            language = max(pool, key=pool.get)
        r = decode(model, feats, DecodingOptions(language=language, task="transcribe", temperature=0.0,
                                                 prompt=_NAME_HINT.get(language, _NAME_HINT["en"]),
                                                 without_timestamps=True, fp16=True))
        r = r[0] if isinstance(r, list) else r
        text = r.text
        if r.avg_logprob < -1.0 or not text.strip() or _is_hallucination(text):   # see _transcribe_long
            text = ""
        return Transcript(text=fix_name(text).strip(), language=language, seconds=time.perf_counter() - t)

    def _transcribe_long(self, audio: np.ndarray) -> Transcript:
        t = time.perf_counter()
        language = self.language
        if language is None and self.allowed:
            language, _ = self.detect_language(audio)
        r = mlx_whisper.transcribe(
            audio,
            path_or_hf_repo=self.model,
            language=language,
            task="transcribe",                  # never "translate"
            temperature=0.0,                    # no retry loop: retries made one test take 25 s
            condition_on_previous_text=False,   # avoids repeated-phrase hallucinations
            initial_prompt=_NAME_HINT.get(language, _NAME_HINT["en"]),   # teaches the spelling "Kael"
            verbose=None,
        )
        segs = r.get("segments") or []
        # Whisper "hears" words in pure noise. Turbo's no_speech_prob is unreliable (always ~0 in tests),
        # so drop low-confidence output and the well-known subtitle hallucinations.
        low_conf = not segs or all(sg.get("avg_logprob", 0) < -1.0 for sg in segs)
        if low_conf or _is_hallucination(r["text"]):
            r["text"] = ""
        r["text"] = fix_name(r["text"])
        return Transcript(text=r["text"].strip(), language=r.get("language") or language or "unknown",
                          seconds=time.perf_counter() - t)
