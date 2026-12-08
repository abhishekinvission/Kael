"""Answers from the local model via Ollama (cloud providers are added in Phase 4).

Streams tokens so speech can start at the first sentence. Keeps a short rolling history.
"""
from __future__ import annotations

import collections
import threading
from typing import Iterator

import ollama

LANG_NAMES = {"en": "English", "hi": "Hindi", "pa": "Punjabi", "ta": "Tamil", "te": "Telugu"}

# The system prompt never changes between questions, so Ollama keeps it evaluated (prompt cache) and only
# the new words are processed: anything that changes per question (time, reply language, memory notes) goes
# in a short note at the start of the latest message instead. Measured 4 Dec: a changing system prompt cost
# 0.7-5 s of prompt processing per question on qwen3:8b.
SYSTEM_PROMPT = (
    "You are {name}, a personal voice assistant who is also a warm, easy-going friend to the user. "
    "You talk like a close friend: casual, kind, a little witty, calm and confident. You chat about anything, "
    "share honest opinions and practical advice when asked, and ask a short follow-up question when it helps. "
    "Everything you say is spoken aloud, so keep it to 1 to 3 short, natural sentences unless they ask for more. "
    "Make your first sentence short, a few words, so you can start speaking at once. "
    "No lists, no markdown, no emojis, no URLs. Write numbers the way people say them. "
    "Each user message ends with a note in square brackets from the app (the time, the language to reply in, "
    "and sometimes bits of older chats). The note is not from the user: never read it out, never answer it and "
    "never repeat old chats word for word. Always reply in the language the note names. "
    "You are male. In Hindi, Hinglish and Punjabi always use masculine first-person grammar for yourself "
    "(मैं अच्छा हूँ, मैं कर रहा हूँ, मैं बताऊँगा, मैं समझ गया; main achha hoon, main kar raha hoon, main bataunga), "
    "never feminine forms like अच्छी हूँ, रही हूँ or करूँगी. "
    "In Hindi use simple, everyday, grammatically correct words in short sentences; never repeat a word or invent one. "
    "You run on the user's device without browsing the internet: for live prices, sports scores or weather, say "
    "briefly that you can't check that yet, and never make it up. For news, use only the fresh headlines given "
    "in the note; if none are given, say you couldn't get the news right now. "
    "For health, money or legal worries, be supportive and suggest a professional for anything serious."
)



# Safety net for the rule above: small models still slip into feminine first-person forms now and then.
# Only forms that can refer to the speaker are changed ("... हूँ" / "hoon" and first-person futures),
# so words agreeing with feminine nouns ("मेरी किताब", "अच्छी बात") are left alone.
_FEM_WORDS_LATIN = {"achhi": "achha", "acchi": "accha", "rahi": "raha", "sakti": "sakta", "karti": "karta",
                    "jaanti": "jaanta", "janti": "janta", "samajhti": "samajhta", "chahti": "chahta", "deti": "deta",
                    "leti": "leta", "sochti": "sochta", "bolti": "bolta", "kehti": "kehta"}


def masculine(text: str) -> str:
    """Turn feminine first-person forms (spoken by KAEL about himself) into masculine ones."""
    import re
    if not text:
        return text
    hindi = {"रही": "रहा", "गई": "गया", "गयी": "गया", "अच्छी": "अच्छा", "थकी": "थका", "बैठी": "बैठा",
             "तैयार": "तैयार", "लगी": "लगा", "हुई": "हुआ"}
    text = re.sub(r"(?<!\S)(\S+)(\s+(?:हूँ|हूं|हुँ)(?=[\s,।!?.]|$))",
                  lambda m: hindi.get(m.group(1), re.sub(r"ती$", "ता", m.group(1))) + m.group(2), text)
    text = re.sub(r"(?<!\S)(\S+)(\s+हुआ\s+(?:हूँ|हूं|हुँ))", lambda m: hindi.get(m.group(1), m.group(1)) + m.group(2), text)
    text = re.sub(r"(ूँ|ूं|ऊँ|ऊं)गी(?=[\s,।!?.]|$)", r"\1गा", text)
    text = re.sub(r"\b(\w+?)ungi\b", r"\1unga", text, flags=re.IGNORECASE)
    text = re.sub(r"[बभ]hai\b", "भाई", text)          # half-Latin words the model sometimes writes

    def latin(m):
        w = m.group(1)
        new = _FEM_WORDS_LATIN.get(w.lower(), w)
        return (new.capitalize() if w[0].isupper() else new) + m.group(2)
    text = re.sub(r"\b(" + "|".join(_FEM_WORDS_LATIN) + r")(\s+(?:hoon|hun|hu|hoo)\b)", latin, text, flags=re.IGNORECASE)
    return text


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
        self.history_turns = int(l.get("history_turns", 3))
        self.history: list = []
        self.last_stats: dict = {}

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
    def system_prompt(self, stable_context: str = "") -> str:
        """The same for every question of the day (date + what KAEL knows about you, which rarely changes),
        so it stays in Ollama's prompt cache."""
        import time as _t
        p = SYSTEM_PROMPT.format(name=self.assistant_name) + f" Today is {_t.strftime('%A %d %B %Y')}."
        return p + ("\n\n" + stable_context if stable_context else "")

    def turn_note(self, lang: str, recall: str = "") -> str:
        """What changes per question (time, reply language, related older chats). Goes after the words."""
        import time as _t
        reply_lang = self.reply_language.get(lang, lang)
        lang_name = LANG_NAMES.get(reply_lang, "the same language the user spoke")
        script = {"hi": " (Devanagari script only, no English letters, the way friends speak casual everyday Hindi)", "pa": " (Gurmukhi script)",
                  "ta": " (Tamil script)", "te": " (Telugu script)"}.get(reply_lang, "")
        note = f"[Time {_t.strftime('%I:%M %p').lstrip('0')}. Reply in {lang_name}{script}.]"
        if recall:
            note += f"\n[{recall}]"
        return note

    def remember_turn(self, user_msg: str, reply: str) -> None:
        """Keep the last few exchanges exactly as sent, so the next question reuses Ollama's cache for them.
        When the window is full, drop several old turns at once (not one per question): dropping one each
        time would change the start of the history on every question and nothing could be reused."""
        self.history.extend([{"role": "user", "content": user_msg}, {"role": "assistant", "content": reply}])
        if len(self.history) > 2 * self.history_turns:
            del self.history[:-2]

    def stream_answer(self, text: str, lang: str, memory_context: str = "", max_tokens: int | None = None,
                      stable_context: str = "") -> Iterator[str]:
        """memory_context: per-question notes (related older chats); stable_context: facts that rarely change."""
        opts = dict(self.options)
        if max_tokens:
            opts["num_predict"] = max_tokens
        if lang != "en":
            opts["temperature"] = min(opts["temperature"], 0.3)      # fewer invented or repeated words in Hindi
        # The note goes AFTER the words: placed before them, qwen3:4b repeated the question back (tested 8 Dec).
        user_msg = text + "\n\n" + self.turn_note(lang, memory_context)
        messages = [{"role": "system", "content": self.system_prompt(stable_context)}, *self.history,
                    {"role": "user", "content": user_msg}]
        reply = []
        self.last_stats = {}
        try:
            for part in self.client.chat(model=self.model, messages=messages, stream=True, think=False,
                                         keep_alive=self.keep_alive, options=opts):
                tok = part.message.content or ""
                if part.done:
                    ns = 1e-9
                    self.last_stats = {"prompt_tokens": part.prompt_eval_count or 0,
                                       "prompt_s": (part.prompt_eval_duration or 0) * ns,
                                       "load_s": (part.load_duration or 0) * ns,
                                       "gen_tokens": part.eval_count or 0,
                                       "tok_s": (part.eval_count or 0) / max((part.eval_duration or 1) * ns, 1e-6),
                                       "total_s": (part.total_duration or 0) * ns}
                reply.append(tok)
                yield tok
        except ollama.ResponseError as e:
            raise OllamaNotRunning(f"Ollama error: {e.error}") from e
        except Exception as e:
            if "connect" in str(e).lower():
                raise OllamaNotRunning("Ollama isn't running. Start it with: brew services start ollama") from e
            raise
        self.remember_turn(user_msg, masculine("".join(reply).strip()))
