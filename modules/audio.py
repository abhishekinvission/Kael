"""Microphone recording with end-of-speech detection (Silero VAD, or webrtcvad if its model is missing),
plus the activation chime.

Audio stays in memory. It is written to disk only when config `debug: true`.
"""
from __future__ import annotations

import collections
import os
import queue
import re
import subprocess
import threading
import time
import wave
from dataclasses import dataclass

import numpy as np
import sounddevice as sd
import webrtcvad
from scipy.signal import butter, sosfilt, sosfilt_zi

from modules import paths


class MicError(RuntimeError):
    pass


def play_chime(path: str) -> None:
    if path:
        subprocess.Popen(["afplay", path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _fourcc(s: str) -> int:
    return int.from_bytes(s.encode(), "big")


def default_input_id() -> int:
    """The system's current default input device id, read live from CoreAudio (PortAudio's list
    is cached, so it can't notice a mic being plugged in or switched)."""
    import ctypes

    class Addr(ctypes.Structure):
        _fields_ = [("sel", ctypes.c_uint32), ("scope", ctypes.c_uint32), ("elem", ctypes.c_uint32)]
    try:
        ca = ctypes.cdll.LoadLibrary("/System/Library/Frameworks/CoreAudio.framework/CoreAudio")
        addr = Addr(_fourcc("dIn "), _fourcc("glob"), 0)
        dev = ctypes.c_uint32(0)
        size = ctypes.c_uint32(4)
        err = ca.AudioObjectGetPropertyData(1, ctypes.byref(addr), 0, None, ctypes.byref(size), ctypes.byref(dev))
        return dev.value if err == 0 else -1
    except Exception:
        return -1


# Always-on system listeners that don't mean "you're in a call".
_IGNORE_MIC_USERS = ("corespeechd", "assistantd", "Siri", "audiomxd", "universalaccessd")


def _pid_name(pid: int) -> str:
    import ctypes
    try:
        lib = ctypes.cdll.LoadLibrary("/usr/lib/libproc.dylib")
        buf = ctypes.create_string_buffer(1024)
        if lib.proc_pidpath(pid, buf, 1024) > 0:
            path = buf.value.decode(errors="ignore")
            app = re.search(r"/([^/]+)\.app/", path)
            return app.group(1) if app else path.rsplit("/", 1)[-1]
    except Exception:
        pass
    return f"pid {pid}"


def other_mic_users() -> list[str]:
    """Names of other apps that are recording from a microphone right now (e.g. a Teams or Zoom call).
    Uses CoreAudio's per-process list (macOS 14+). Empty list if nobody else is, or if unsupported."""
    import ctypes

    class Addr(ctypes.Structure):
        _fields_ = [("sel", ctypes.c_uint32), ("scope", ctypes.c_uint32), ("elem", ctypes.c_uint32)]

    try:
        ca = ctypes.cdll.LoadLibrary("/System/Library/Frameworks/CoreAudio.framework/CoreAudio")
    except Exception:
        return []

    def get(obj, sel, ctype):
        a = Addr(_fourcc(sel), _fourcc("glob"), 0)
        size = ctypes.c_uint32(0)
        if ca.AudioObjectGetPropertyDataSize(obj, ctypes.byref(a), 0, None, ctypes.byref(size)):
            return []
        buf = (ctype * max(1, size.value // ctypes.sizeof(ctype)))()
        if ca.AudioObjectGetPropertyData(obj, ctypes.byref(a), 0, None, ctypes.byref(size), buf):
            return []
        return list(buf)[: size.value // ctypes.sizeof(ctype)]

    me = os.getpid()
    my_name = _pid_name(me)   # our own Settings window is a second copy of this app: not a call
    users = []
    for obj in get(1, "prs#", ctypes.c_uint32):
        running = get(obj, "piri", ctypes.c_uint32)
        if not (running and running[0]):
            continue
        pid = (get(obj, "ppid", ctypes.c_int32) or [0])[0]
        if pid in (0, me):
            continue
        name = _pid_name(pid)
        if name != my_name and not any(name.startswith(i) for i in _IGNORE_MIC_USERS):
            users.append(name)
    return sorted(set(users))


def check_microphone() -> str:
    """Return the default input device name, or raise MicError with a readable message."""
    try:
        dev = sd.query_devices(kind="input")
    except Exception as e:  # no device at all
        raise MicError(f"No microphone found ({e}).") from e
    if not dev or dev.get("max_input_channels", 0) < 1:
        raise MicError("No microphone found.")
    return dev["name"]


@dataclass
class Recording:
    audio: np.ndarray        # float32 mono, -1..1, at sample_rate
    sample_rate: int
    had_speech: bool
    stop_reason: str         # "released" | "silence" | "no_speech" | "max_length" | "cancelled"

    @property
    def seconds(self) -> float:
        return len(self.audio) / self.sample_rate


class Recorder:
    def __init__(self, cfg: dict):
        a = cfg["audio"]
        self.sr = int(a["sample_rate"])
        self.frame_ms = int(a["frame_ms"])
        self.frame_len = self.sr * self.frame_ms // 1000
        self.vad = webrtcvad.Vad(int(a["vad_aggressiveness"]))
        self.silero = None
        if a.get("vad", "silero") == "silero":
            try:
                from modules.silero_vad import SileroVAD
                model = paths.resource("models/silero/silero_vad.onnx")
                if model.exists():
                    self.silero = SileroVAD(model, self.sr)
            except Exception as e:
                print(f"⚠️  Silero VAD not loaded ({e}); using webrtcvad.")
        end_ms = int(a.get("end_silence_ms_silero", 750)) if self.silero else int(a["end_silence_ms"])
        self.end_silence_frames = end_ms // self.frame_ms
        self.no_speech_frames = int(float(a["no_speech_timeout_s"]) * 1000) // self.frame_ms
        self.max_frames = int(float(a["max_record_s"]) * 1000) // self.frame_ms
        self.debug = bool(cfg.get("debug", False))
        # High-pass filter removes mains hum (50/60 Hz) that otherwise looks like speech to the VAD.
        self.hp_sos = butter(4, float(a.get("highpass_hz", 120)), "highpass", fs=self.sr, output="sos")
        # A frame only counts as speech if it is also this many times louder than the room noise.
        self.energy_ratio = float(a.get("energy_ratio", 3.0))
        self.preroll_frames = int(a.get("preroll_ms", 300)) // self.frame_ms
        self._stop = threading.Event()
        self._stop_reason = "released"
        self._silence_stop = False
        self._lock = threading.Lock()
        self._ring: collections.deque = collections.deque(maxlen=100)  # last 3 s: (pcm bytes, rms)
        self._queue: queue.Queue | None = None   # set while a recording is active
        self._before: list = []
        self._listeners: list = []  # functions given every frame (e.g. the wake word detector)
        self._zi = sosfilt_zi(self.hp_sos) * 0.0
        self._stream = None
        self.last_audio = time.monotonic()

    # ---- always-open microphone stream ------------------------------------------------------
    # The stream stays open while the assistant runs (macOS shows the orange mic dot), so a press
    # starts recording instantly and the last 300 ms before the press is kept. Audio stays in memory.
    def open(self) -> None:
        if self._stream:
            return
        try:
            self._stream = sd.RawInputStream(samplerate=self.sr, channels=1, dtype="int16",
                                             blocksize=self.frame_len, callback=self._callback)
            self._stream.start()
        except Exception as e:
            self._stream = None
            raise MicError(f"Could not open the microphone ({e}). "
                           "Check System Settings > Privacy & Security > Microphone.") from e

    def close(self) -> None:
        if self._stream:
            try:
                self._stream.stop()
                self._stream.close()
            except Exception:
                pass  # the device may already be gone (sleep, unplugged mic)
            self._stream = None

    def reopen(self) -> str:
        """Re-create the mic stream on the current default input (after sleep or a mic change).
        Returns the device name. PortAudio caches the device list, so it is reset first."""
        self.close()
        try:
            sd._terminate()
            sd._initialize()
        except Exception:
            pass
        with self._lock:
            self._zi = sosfilt_zi(self.hp_sos) * 0.0
        self.open()
        self.last_audio = time.monotonic()
        return check_microphone()

    def stalled(self, seconds: float = 3.0) -> bool:
        """True if the mic stopped delivering audio (e.g. the Mac slept or the mic was unplugged)."""
        return self._stream is not None and time.monotonic() - self.last_audio > seconds

    def _callback(self, indata, frames, t, status):  # audio thread: keep it light
        self.last_audio = time.monotonic()
        chunk = bytes(indata)
        if len(chunk) != self.frame_len * 2:
            return
        x = np.frombuffer(chunk, dtype=np.int16).astype(np.float64)
        y, self._zi = sosfilt(self.hp_sos, x, zi=self._zi)
        item = (np.clip(y, -32768, 32767).astype(np.int16).tobytes(), float(np.sqrt(np.mean(y * y))))
        with self._lock:
            self._ring.append(item)
            if self._queue is not None:
                self._queue.put(item)
            listeners = list(self._listeners)
        for fn in listeners:
            fn(item[0])

    def add_listener(self, fn) -> None:
        with self._lock:
            self._listeners.append(fn)

    # ---- control from other threads ----------------------------------------------------------
    def stop(self, reason: str = "released") -> None:
        """End the current recording now (e.g. the hotkey was released)."""
        self._stop_reason = reason
        self._stop.set()

    def enable_silence_stop(self) -> None:
        """From now on, end the recording when the speaker goes quiet (used after a quick tap)."""
        self._silence_stop = True

    # ---- one recording -----------------------------------------------------------------------
    def record(self, stop_on_silence: bool = True) -> Recording:
        """Record until stop(), or, when silence-stop is on, until the speaker goes quiet."""
        self.begin(stop_on_silence)
        return self.collect()

    def begin(self, stop_on_silence: bool, preroll: bool = True, no_speech_s: float | None = None) -> None:
        """Start a recording right now. Call from the hotkey thread so a fast release can't be missed."""
        self.open()
        self._stop.clear()
        self._stop_reason = "released"
        self._silence_stop = stop_on_silence
        q: queue.Queue = queue.Queue()
        with self._lock:
            self._before = list(self._ring)
            self._queue = q
        self._use_preroll = preroll
        self._no_speech_frames = (int(no_speech_s * 1000) // self.frame_ms) if no_speech_s else self.no_speech_frames

    def collect(self) -> Recording:
        """Gather audio for the recording started by begin(), until it ends."""
        q = self._queue
        before = self._before
        if q is None:
            raise RuntimeError("collect() called without begin()")
        # Room noise measured just before the press, so the hum/fan level is known up front.
        noise = max(float(np.median([r for _, r in before])) if before else 50.0, 50.0)
        use = self.preroll_frames if getattr(self, "_use_preroll", True) else 0
        frames: list[bytes] = [pcm for pcm, _ in before[-use:]] if use else []
        n_new = 0
        talking = False
        if self.silero:
            self.silero.reset()
        speech_started = False
        silence_run = 0
        speech_run = 0
        reason = None
        try:
            while True:
                if self._stop.is_set():
                    reason = self._stop_reason
                    while not q.empty():  # keep what was already captured before the stop
                        frames.append(q.get_nowait()[0])
                    break
                try:
                    pcm, rms = q.get(timeout=0.1)
                except queue.Empty:
                    if self._stream is None:
                        raise MicError("The microphone stopped.")
                    continue
                frames.append(pcm)
                n_new += 1
                # the first 600 ms after the press is not used for detection, so the chime (0.56 s) is not taken as speech
                is_speech, talking = self._is_speech(pcm, rms, noise, n_new, talking)
                speech_run = speech_run + 1 if is_speech else 0
                if speech_run >= 3:  # 90 ms of steady speech, so a click or bump does not count
                    speech_started = True
                silence_run = 0 if is_speech else silence_run + 1
                if self._silence_stop:
                    if speech_started and silence_run >= self.end_silence_frames:
                        reason = "silence"
                        break
                    if not speech_started and n_new >= getattr(self, "_no_speech_frames", self.no_speech_frames):
                        reason = "no_speech"
                        break
                if n_new >= self.max_frames:
                    reason = "max_length"
                    break
        finally:
            with self._lock:
                self._queue = None
        pcm = np.frombuffer(b"".join(frames), dtype=np.int16)
        audio = pcm.astype(np.float32) / 32768.0
        if self.debug and len(pcm):
            self._save_debug(pcm)
        return Recording(audio, self.sr, speech_started, reason or "released")

    def _is_speech(self, pcm: bytes, rms: float, noise: float, n_new: int, talking: bool) -> tuple[bool, bool]:
        """(is this frame speech, state for the next frame). Silero keeps 'talking' through brief dips
        (on at 0.5, off below 0.35); the first 600 ms after the press is ignored for the chime."""
        if self.silero:
            p = self.silero.feed(pcm)
            talking = p >= 0.5 or (talking and p >= 0.35)
            return (n_new > 20 and talking and rms > noise * 1.5), talking
        return (n_new > 20 and rms > noise * self.energy_ratio and self.vad.is_speech(pcm, self.sr)), False

    def _save_debug(self, pcm: np.ndarray) -> None:
        p = paths.debug_audio_dir() / time.strftime("rec_%Y%m%d_%H%M%S.wav")
        with wave.open(str(p), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(self.sr)
            w.writeframes(pcm.tobytes())
