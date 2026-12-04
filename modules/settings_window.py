"""Settings and first-run setup window (pywebview = macOS's own WebKit, no bundled browser).

Runs as its own short-lived process, so its memory is freed when the window closes.
Changes are written to settings.yaml; the menu-bar app notices and restarts the engine.
API keys go to the macOS Keychain and are never sent back to the page.
"""
from __future__ import annotations

import ctypes
import json
import subprocess
import threading
import urllib.request

import numpy as np

from modules import paths
from modules.config import load_config, save_settings

KEYCHAIN_SERVICE = "VoiceAssistant"
PROVIDERS = {  # id -> (label, environment variable LiteLLM reads)
    "claude": ("Claude (Anthropic)", "ANTHROPIC_API_KEY"),
    "gemini": ("Gemini (Google)", "GEMINI_API_KEY"),
    "openai": ("ChatGPT (OpenAI)", "OPENAI_API_KEY"),
}
LANGS = {"en": "English", "hi": "Hindi", "pa": "Punjabi", "ta": "Tamil", "te": "Telugu"}
SAMPLES = {"en": "Hi! This is how I sound in English.", "hi": "नमस्ते! मैं हिंदी में ऐसे बोलता हूँ।",
           "te": "నమస్కారం! నేను తెలుగులో ఇలా మాట్లాడతాను.", "ta": "வணக்கம்! நான் தமிழில் இப்படிப் பேசுவேன்.",
           "pa": "ਸਤ ਸ੍ਰੀ ਅਕਾਲ!"}
PRIVACY_URLS = {
    "microphone": "x-apple.systempreferences:com.apple.preference.security?Privacy_Microphone",
    "input_monitoring": "x-apple.systempreferences:com.apple.preference.security?Privacy_ListenEvent",
    "accessibility": "x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility",
}


def _mic_permission() -> str:
    try:
        import AVFoundation as av
        s = av.AVCaptureDevice.authorizationStatusForMediaType_(av.AVMediaTypeAudio)
        return {0: "undecided", 1: "denied", 2: "denied", 3: "granted"}.get(int(s), "unknown")
    except Exception:
        return "unknown"


def _input_monitoring() -> str:
    from modules.hotkey import input_monitoring_status
    return input_monitoring_status()


class Api:
    def __init__(self):
        self._stream = None
        self._level = 0.0
        self._tts = None

    # ------------------------------------------------------------------ state
    def get_state(self) -> dict:
        cfg = load_config()
        return {
            "permissions": {"microphone": _mic_permission(), "input_monitoring": _input_monitoring()},
            "ollama": self.ollama_status(),
            "speech_model": self._speech_model_status(cfg),
            "voices": self._voices(cfg),
            "keys": {p: self._has_key(p) for p in PROVIDERS},
            "actions": self._actions(cfg),
            "providers": {p: v[0] for p, v in PROVIDERS.items()},
            "languages": LANGS,
            "config": {
                "wake_enabled": bool(cfg["wakeword"].get("enabled")),
                "wake_phrase": cfg["wakeword"].get("phrase", "Hello Kael"),
                "wake_threshold": float(cfg["wakeword"].get("threshold", 0.5)),
                "conversation": bool((cfg.get("conversation") or {}).get("enabled", True)),
                "hotkey": cfg["hotkey"]["combo"],
                "chime": bool(cfg["audio"].get("chime")),
                "stt_languages": cfg["stt"].get("languages") or [],
                "default_provider": cfg["router"].get("default_cloud_provider", "claude"),
                "non_english_to_cloud": bool(cfg["router"].get("non_english_to_cloud", True)),
                "local_model": cfg["llm"]["local_model"],
                "model_choice": cfg["llm"].get("local_model", "auto"),
                "ram_gb": round(__import__("modules.llm", fromlist=["ram_gb"]).ram_gb()),
                "keep_alive": cfg["llm"].get("keep_alive", "10m"),
                "debug": bool(cfg.get("debug")),
                "actions_enabled": bool(cfg["actions"].get("enabled")),
                "learn": bool((cfg.get("memory") or {}).get("learn", True)),
            },
            "paths": {"data": str(paths.user_data_dir())},
        }

    def ollama_status(self) -> dict:
        from modules.llm import resolve_model
        model = resolve_model(load_config()["llm"])
        out = {"running": False, "downloaded": False, "loaded": False, "size_gb": None, "model": model}
        try:
            with urllib.request.urlopen("http://127.0.0.1:11434/api/tags", timeout=1.5) as r:
                tags = json.load(r)
            out["running"] = True
            for m in tags.get("models", []):
                if m.get("name") == model or m.get("model") == model:
                    out["downloaded"] = True
                    out["size_gb"] = round(m.get("size", 0) / 1e9, 1)
            with urllib.request.urlopen("http://127.0.0.1:11434/api/ps", timeout=1.5) as r:
                ps = json.load(r)
            out["loaded"] = any(m.get("name") == model for m in ps.get("models", []))
        except Exception:
            pass
        return out

    def _actions(self, cfg) -> list:
        from modules.actions import ACTIONS, Gatekeeper, allowed_permissions
        g = Gatekeeper(cfg)
        return [{"id": k, "label": v[1], "perm": g.perms[k], "risk": v[2], "choices": list(allowed_permissions(k))}
                for k, v in ACTIONS.items()]

    def _speech_model_status(self, cfg) -> dict:
        repo = cfg["stt"]["model"]
        try:
            from huggingface_hub import snapshot_download
            snapshot_download(repo, local_files_only=True)
            return {"ready": True, "name": repo.split("/")[-1]}
        except Exception:
            return {"ready": False, "name": repo.split("/")[-1]}

    def _voices(self, cfg) -> list:
        rows = []
        for code, name in LANGS.items():
            v = (cfg.get("tts", {}).get("voices") or {}).get(code) or {}
            piper = v.get("piper") if v.get("piper") and (paths.voices_dir() / f"{v['piper']}.onnx").exists() else None
            mms = v.get("mms") if v.get("mms") and (paths.voices_dir() / v["mms"] / "model.onnx").exists() else None
            kokoro = v.get("kokoro") and (paths.voices_dir() / "kokoro" / "kokoro-v1.0.fp16.onnx").exists()
            dhv = False
            if v.get("dhvaani"):
                from modules.dhvaani_voice import DhVaaniVoice
                dhv = DhVaaniVoice((cfg.get("tts", {}).get("dhvaani") or {}).get("home")).available()
            engine = ("DhVaani (male, natural)" if dhv else
                      f"Kokoro · {v['kokoro'].split('_')[-1].title()} (male, natural)" if kokoro else
                      f"Piper · {piper.split('-')[1].title()} (male)" if piper else
                      "Meta MMS (male)" if mms else (f"macOS · {v['say']} (male)" if v.get("say") else None))
            reply = (cfg["llm"].get("reply_language") or {}).get(code)
            rows.append({"code": code, "name": name, "voice": engine,
                         "note": f"No voice available, so answers come in {LANGS.get(reply, reply)}" if reply else ""})
        return rows

    # ------------------------------------------------------------------ settings
    def set_setting(self, key: str, value):
        mapping = {
            "wake_enabled": lambda v: {"wakeword": {"enabled": bool(v)}},
            "wake_threshold": lambda v: {"wakeword": {"threshold": round(float(v), 2)}},
            "conversation": lambda v: {"conversation": {"enabled": bool(v)}},
            "hotkey": lambda v: {"hotkey": {"combo": str(v)}},
            "chime": lambda v: {"audio": {"chime": "/System/Library/Sounds/Tink.aiff" if v else ""}},
            "stt_languages": lambda v: {"stt": {"languages": [c for c in v if c in LANGS]}},
            "default_provider": lambda v: {"router": {"default_cloud_provider": v if v in PROVIDERS else "claude"}},
            "non_english_to_cloud": lambda v: {"router": {"non_english_to_cloud": bool(v)}},
            "debug": lambda v: {"debug": bool(v)},
            "actions_enabled": lambda v: {"actions": {"enabled": bool(v)}},
            "action_permission": lambda v: {"actions": {"permissions": {str(v[0]): str(v[1])}}}
                if isinstance(v, list) and len(v) == 2 and v[1] in __import__("modules.actions", fromlist=["x"]).allowed_permissions(str(v[0])) else {},
            "learn": lambda v: {"memory": {"learn": bool(v)}},
            "model_choice": lambda v: {"llm": {"local_model": v if v in ("auto", "fast", "smart") else "auto"}},
        }
        if key not in mapping:
            return {"ok": False, "error": f"unknown setting {key}"}
        if key == "hotkey":
            from pynput import keyboard
            try:
                keyboard.HotKey.parse(str(value))
            except Exception:
                return {"ok": False, "error": "That key combination can't be used."}
        save_settings(mapping[key](value))
        return {"ok": True}

    # ------------------------------------------------------------------ remembered approvals
    def approvals(self) -> list:
        from modules.actions import Gatekeeper, ACTIONS
        out = []
        for key, t in sorted(Gatekeeper(load_config()).approvals().items(), key=lambda kv: -kv[1]):
            action, _, target = key.partition(":")
            label = ACTIONS.get(action, ("", action))[1]
            out.append({"text": f"{label}: {target.title()}" if target else label,
                        "when": __import__("time").strftime("%d %b %Y", __import__("time").localtime(t))})
        return out

    def forget_approvals(self):
        from modules.actions import Gatekeeper
        Gatekeeper(load_config()).forget_approvals()
        return True

    # ------------------------------------------------------------------ memory
    def memory_facts(self) -> list:
        from modules.memory import Memory
        return Memory().all_facts()

    def memory_delete(self, fact_id):
        from modules.memory import Memory
        Memory().delete_fact(int(fact_id))
        return True

    def memory_forget_all(self):
        from modules.memory import Memory
        Memory().forget_everything()
        return True

    # ------------------------------------------------------------------ permissions
    def open_privacy(self, kind: str):
        url = PRIVACY_URLS.get(kind)
        if url:
            subprocess.Popen(["open", url])

    def request_microphone(self):
        import AVFoundation as av
        done = threading.Event()
        av.AVCaptureDevice.requestAccessForMediaType_completionHandler_(av.AVMediaTypeAudio, lambda ok: done.set())
        done.wait(60)
        return _mic_permission()

    def request_input_monitoring(self):
        """macOS ties this permission to the app's exact build. After an update the switch in System
        Settings can still look ON while it no longer applies, so clear KAEL's old entry and ask again."""
        if _input_monitoring() != "granted":
            try:
                import AppKit
                bundle_id = AppKit.NSBundle.mainBundle().bundleIdentifier()
                if bundle_id and "." in bundle_id and "python" not in bundle_id.lower():
                    subprocess.run(["tccutil", "reset", "ListenEvent", bundle_id], capture_output=True, timeout=10)
            except Exception:
                pass
            iokit = ctypes.cdll.LoadLibrary("/System/Library/Frameworks/IOKit.framework/IOKit")
            iokit.IOHIDRequestAccess.argtypes = [ctypes.c_int]
            iokit.IOHIDRequestAccess(1)
        return _input_monitoring()

    # ------------------------------------------------------------------ model download (no commands for the user)
    def pull_model(self):
        """Download the brain model through Ollama's own API, in the background, with progress."""
        if getattr(self, "_pull", {}).get("state") == "running":
            return self._pull
        from modules.llm import resolve_model
        model = resolve_model(load_config()["llm"])
        self._pull = {"state": "running", "model": model, "done_gb": 0.0, "total_gb": None, "message": "Starting…"}

        def go():
            try:
                req = urllib.request.Request("http://127.0.0.1:11434/api/pull",
                                             data=json.dumps({"model": model, "stream": True}).encode(),
                                             headers={"Content-Type": "application/json"})
                with urllib.request.urlopen(req, timeout=60) as r:
                    for line in r:
                        d = json.loads(line or b"{}")
                        if d.get("error"):
                            raise RuntimeError(d["error"])
                        if d.get("total"):
                            self._pull.update(total_gb=round(d["total"] / 1e9, 1),
                                              done_gb=round(d.get("completed", 0) / 1e9, 1))
                        self._pull["message"] = d.get("status", "")
                self._pull.update(state="done", message="Downloaded")
            except Exception as e:
                self._pull.update(state="error", message=f"Download stopped: {e}. Click Download to resume.")
        threading.Thread(target=go, daemon=True).start()
        return self._pull

    def pull_status(self):
        return getattr(self, "_pull", {"state": "idle"})

    # ------------------------------------------------------------------ ollama
    def start_ollama(self):
        try:
            subprocess.run(["/opt/homebrew/bin/brew", "services", "start", "ollama"],
                           capture_output=True, timeout=30)
        except Exception as e:
            return {"ok": False, "error": str(e)}
        return {"ok": True, "status": self.ollama_status()}

    # ------------------------------------------------------------------ keys (never returned)
    def _has_key(self, provider: str) -> bool:
        import keyring
        try:
            return bool(keyring.get_password(KEYCHAIN_SERVICE, PROVIDERS[provider][1]))
        except Exception:
            return False

    def save_key(self, provider: str, key: str):
        import keyring
        key = (key or "").strip()
        if provider not in PROVIDERS or len(key) < 20 or " " in key:
            return {"ok": False, "error": "That doesn't look like an API key."}
        keyring.set_password(KEYCHAIN_SERVICE, PROVIDERS[provider][1], key)
        return {"ok": True}

    def remove_key(self, provider: str):
        import keyring
        try:
            keyring.delete_password(KEYCHAIN_SERVICE, PROVIDERS[provider][1])
        except Exception:
            pass
        return {"ok": True}

    # ------------------------------------------------------------------ mic test
    def mic_start(self):
        import sounddevice as sd
        if self._stream:
            return True

        def cb(indata, frames, t, status):
            x = indata[:, 0].astype(np.float32)
            x = x - x.mean()
            self._level = 0.6 * self._level + 0.4 * min(1.0, float(np.sqrt(np.mean(x * x))) * 12)
        try:
            self._stream = sd.InputStream(samplerate=16000, channels=1, dtype="float32", blocksize=800, callback=cb)
            self._stream.start()
            return True
        except Exception:
            self._stream = None
            return False

    def mic_level(self) -> float:
        return round(self._level, 3)

    def mic_stop(self):
        if self._stream:
            self._stream.stop()
            self._stream.close()
            self._stream = None
        self._level = 0.0

    # ------------------------------------------------------------------ voices
    def play_sample(self, code: str):
        from modules.tts import TTS
        if self._tts is None:
            self._tts = TTS(load_config())
        cfg = load_config()
        reply = (cfg["llm"].get("reply_language") or {}).get(code, code)
        threading.Thread(target=self._tts.speak, args=(SAMPLES.get(reply, SAMPLES["en"]), reply), daemon=True).start()
        return True


def settings_html() -> str:
    """The Settings page with KAEL's icon inlined (the page is loaded from a string, not a file)."""
    import base64
    html = paths.resource("assets/settings.html").read_text(encoding="utf-8")
    mark = base64.b64encode(paths.resource("assets/kael-mark.png").read_bytes()).decode()
    return html.replace("{{KAEL_MARK}}", f"data:image/png;base64,{mark}")


def _window_background() -> str:
    """Match the page's own theme while it loads (no vibrancy: the page paints every surface itself,
    so light and dark can never mix)."""
    r = subprocess.run(["defaults", "read", "-g", "AppleInterfaceStyle"], capture_output=True, text=True)
    return "#1c1c1e" if "Dark" in r.stdout else "#f5f5f7"


def run_settings() -> int:
    import webview
    api = Api()
    html = settings_html()
    win = webview.create_window("KAEL Settings", html=html, js_api=api, width=820, height=600,
                                min_size=(720, 520), background_color=_window_background())
    win.events.closed += lambda: api.mic_stop()
    webview.start()
    return 0
