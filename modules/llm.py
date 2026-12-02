"""Answers from the local model via Ollama (cloud providers are added in Phase 4).

Streams tokens so speech can start at the first sentence. Keeps a short rolling history.
"""
from __future__ import annotations

import collections
import threading
from typing import Iterator

import ollama

LANG_NAMES = {"en": "English", "hi": "Hindi", "pa": "Punjabi", "ta": "Tamil", "te": "Telugu"}

SYSTEM_PROMPT = (
    "You are {name}, a personal voice assistant who is also a warm, easy-going friend to the user. "
    "You talk like a close friend: casual, kind, a little witty, calm and confident. You chat about anything, "
    "share honest opinions and practical advice when asked, and ask a short follow-up question when it helps. "
    "Everything you say is spoken aloud, so keep it to 1 to 3 short, natural sentences unless they ask for more. "
    "No lists, no markdown, no emojis, no URLs. Write numbers the way people say them. "
    "Reply in {language}{script}. "
    "You run fully offline on the user's device, so you have no internet: for news, live prices, sports scores or "
    "weather, say briefly that you can't check that offline yet, and never make it up. "
    "For health, money or legal worries, be supportive and suggest a professional for anything serious. "
    "It is now {now}."
)


def ram_gb() -> float:
    import os
    return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 2**30  # GiB, as Apple quotes it


def resolve_model(l: dict) -> str:
    """'auto' picks the smart model on Macs with enough RAM, else the fast one."""
    choice = l.get("local_model", "auto")
    models = {"fast": "qwen3:4b-q4_K_M", "smart": "qwen3:8b-q4_K_M"} | (l.get("models") or {})
    if choice == "auto":
        choice = "smart" if ram_gb() >= float(l.get("auto_smart_min_ram_gb", 17)) else "fast"
    return models.get(choice, choice)


class OllamaNotRunning(RuntimeError):
    pass


class LocalLLM:
    def __init__(self, cfg: dict):
        l = cfg["llm"]
        self.model = resolve_model(l)
        self.keep_alive = l.get("keep_alive", "10m")
        self.options = {"temperature": float(l.get("temperature", 0.6)),
                        "num_predict": int(l.get("max_tokens", 160)),
                        "num_ctx": int(l.get("num_ctx", 2048))}
        self.reply_language: dict = l.get("reply_language") or {}
        self.assistant_name = (cfg.get("identity") or {}).get("name", "KAEL")
        self.client = ollama.Client(host=l.get("host", "http://127.0.0.1:11434"), timeout=60)
        self.history: collections.deque = collections.deque(maxlen=2 * int(l.get("history_turns", 3)))

    # --------------------------------------------------------------- health
    def check(self) -> None:
        """Raise OllamaNotRunning with a readable message if Ollama or the model is missing."""
        try:
            names = [m.model for m in self.client.list().models]
        except Exception as e:
            raise OllamaNotRunning("Ollama isn't running. Start it with: brew services start ollama") from e
        if self.model not in names:
            raise OllamaNotRunning(f"The brain model isn't downloaded yet. Open KAEL Settings, AI Models, and click Download.")

    def warm(self) -> None:
        """Load the model into memory in the background (call when you start listening)."""
        def _go():
            try:
                # same options as real answers, otherwise Ollama reloads the model when they differ
                self.client.generate(model=self.model, prompt="", keep_alive=self.keep_alive,
                                     options={"num_ctx": self.options["num_ctx"]})
            except Exception:
                pass
        threading.Thread(target=_go, daemon=True).start()

    def is_loaded(self) -> bool:
        try:
            return any(m.model == self.model for m in self.client.ps().models)
        except Exception:
            return False

    # --------------------------------------------------------------- answering
    def system_prompt(self, lang: str, memory_context: str = "") -> str:
        import time as _t
        reply_lang = self.reply_language.get(lang, lang)
        lang_name = LANG_NAMES.get(reply_lang, "the same language the user spoke")
        script = {"hi": " (Devanagari script, the way people speak casual Hindi)", "pa": " (Gurmukhi script)",
                  "ta": " (Tamil script)", "te": " (Telugu script)"}.get(reply_lang, "")
        now = _t.strftime("%A %d %B %Y, %I:%M %p")
        prompt = SYSTEM_PROMPT.format(name=self.assistant_name, language=lang_name, script=script, now=now)
        return prompt + ("\n\n" + memory_context if memory_context else "")

    def stream_answer(self, text: str, lang: str, memory_context: str = "") -> Iterator[str]:
        messages = [{"role": "system", "content": self.system_prompt(lang, memory_context)}, *self.history,
                    {"role": "user", "content": text}]
        reply = []
        try:
            for part in self.client.chat(model=self.model, messages=messages, stream=True, think=False,
                                         keep_alive=self.keep_alive, options=self.options):
                tok = part.message.content or ""
                reply.append(tok)
                yield tok
        except ollama.ResponseError as e:
            raise OllamaNotRunning(f"Ollama error: {e.error}") from e
        except Exception as e:
            if "connect" in str(e).lower():
                raise OllamaNotRunning("Ollama isn't running. Start it with: brew services start ollama") from e
            raise
        self.history.append({"role": "user", "content": text})
        self.history.append({"role": "assistant", "content": "".join(reply).strip()})
