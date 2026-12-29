"""Decide where each request goes: local_answer, cloud_answer (with provider) or pc_action.

Fast rules run first and cost nothing:
  - "ask Claude / Gemini / ChatGPT" (also in Devanagari) -> that cloud provider
  - sounds like a Mac action (open, set volume, remind me...) -> pc_action
  - spoken language isn't English -> cloud, default provider (configurable)
  - otherwise -> local
The local model is asked to classify (strict JSON, validated) only when rules can't decide AND
the answer would change anything, i.e. cloud providers or actions are switched on. Until then
it is skipped, so local answers start as fast as possible.
If a chosen route isn't available (no cloud key yet, actions off), it falls back to local.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass

ROUTES = ("local_answer", "cloud_answer", "pc_action")
PROVIDERS = ("claude", "gemini", "openai")

_PROVIDER_RX = [
    ("claude", re.compile(r"\b(ask|use)\s+claude\b|क्लॉड|क्लाउड से पूछ", re.I)),
    ("gemini", re.compile(r"\b(ask|use)\s+gemini\b|जेमिनी|जैमिनी", re.I)),
    ("openai", re.compile(r"\b(ask|use)\s+(chat\s*gpt|gpt|open\s*ai)\b|चैट\s*जीपीटी|चैटजीपीटी", re.I)),
]
_ACTION_RX = re.compile(
    r"^\W*(please\s+|hey\s+|can you\s+|could you\s+)?(open|launch|start|search for|search|google|look up|"
    r"set (the )?volume|turn (the )?volume|volume|mute|unmute|read (my |the )?clipboard|create (a )?(note|reminder)|"
    r"remind me|make a note|take a note|lock (the |my )?screen|go to|email|e-mail|mail|message|text|draft|"
    r"write (an? )?(email|mail|message)|send (an? )?(email|mail|message|text))\b"
    r"|\b(find|where is|where's)\b.*\b(my|mere|meri)\b|\b(search|check) (in )?my (mail|email|emails|calendar|files)\b"
    r"|\b(dhundo|dhoondo|dhoondh|dhundh)\b|ढूंढो|ढूँढो|ढूंढ|ढूँढ"
    r"|\b(kholo|khol do|khol|chalao|chala do|band karo|awaaz|volume)\b|खोलो|खोल दो|चलाओ|आवाज़?|याद दिला|मैसेज|ईमेल|मेल\s*(भेज|लिख)|"
    r"\b(open|ask|use|tell) claude\b|क्लॉड",
    re.I)


# Words that might mean "do something on the Mac" but that the rules above didn't place. Only then is the
# local model asked to classify (a model call costs ~0.5-1 s); everything else goes straight to an answer.
_MAYBE_ACTION_RX = re.compile(
    r"\b(open|launch|start|close|quit|play|pause|search|find|google|volume|mute|remind|reminder|note|lock|"
    r"screenshot|folder|app|website|safari|chrome|youtube|spotify|whatsapp|mail|email|calendar|settings|"
    r"khol\w*|chala\w*|band|dhoondh\w*|dhundh\w*|bajao|laga\w*|bhej\w*|kar do|kardo)\b|"
    r"खोल|चला|बंद|ढूंढ|ढूँढ|बजा|लगा|भेज|कर दो|सेट|ऐप|वेबसाइट|फोल्डर|याद", re.I)


# Questions that only the internet can answer (handled as a "research" task when allowed).
_ONLINE_RX = re.compile(
    r"\b(news|headlines?|latest|this week|today'?s|what'?s new|new features?|release notes|update[sd]? (in|to|of|for)|"
    r"stocks?|shares?|share price|stock price|ipos?|sensex|nifty|nasdaq|dow jones|market cap|crypto|bitcoin|weather|"
    r"forecast|score|match result|khabar|samachar|taaza)\b|खबर|ख़बर|समाचार|न्यूज़|शेयर|आईपीओ|मौसम",
    re.I)


@dataclass
class Route:
    route: str                 # one of ROUTES
    provider: str | None = None
    reason: str = ""


class Router:
    def __init__(self, cfg: dict, llm=None):
        r = cfg.get("router") or {}
        self.default_provider = r.get("default_cloud_provider", "claude")
        self.non_english_to_cloud = bool(r.get("non_english_to_cloud", True))
        self.actions_enabled = bool((cfg.get("actions") or {}).get("enabled", False))
        self.available_providers: set[str] = set()   # filled in Phase 4 when keys exist
        self.llm = llm

    def route(self, text: str, lang: str) -> Route:
        r = self._rules(text, lang)
        if r is None and self.llm and (self.available_providers or
                                       (self.actions_enabled and _MAYBE_ACTION_RX.search(text))):
            r = self._classify_with_llm(text, lang)
        r = r or Route("local_answer", reason="simple question")
        return self._make_available(r)

    def _rules(self, text: str, lang: str) -> Route | None:
        from modules.actions import refuses
        from modules.ui_guard import refuses_request
        if refuses(text) or refuses_request(text):
            return Route("pc_action", reason="never-do request: refused by the action layer")
        if _ACTION_RX.search(text):
            return Route("pc_action", reason="sounds like a Mac action")
        if _ONLINE_RX.search(text):
            return Route("pc_action", reason="needs the internet")
        for provider, rx in _PROVIDER_RX:
            if rx.search(text):
                return Route("cloud_answer", provider, f"you asked for {provider}")
        if lang != "en" and self.non_english_to_cloud:
            return Route("cloud_answer", self.default_provider, f"language is {lang}")
        if lang == "en" and len(text.split()) <= 25:
            return Route("local_answer", reason="short English question")
        return None

    def _make_available(self, r: Route) -> Route:
        if r.route == "cloud_answer" and r.provider not in self.available_providers:
            return Route("local_answer", None, f"{r.reason}; cloud ({r.provider}) not set up yet, answering locally")
        return r  # pc_action is decided by the engine (it knows whether actions are on)

    def _classify_with_llm(self, text: str, lang: str) -> Route | None:
        schema = {"type": "object", "properties": {
            "route": {"type": "string", "enum": list(ROUTES)},
            "provider": {"type": ["string", "null"], "enum": [*PROVIDERS, None]}},
            "required": ["route", "provider"]}
        prompt = ("Classify this voice request. route=pc_action only for controlling the Mac (open apps, "
                  "volume, notes). route=cloud_answer for hard, current or long questions. Otherwise "
                  f"local_answer. Request ({lang}): {text}")
        try:
            out = self.llm.client.generate(model=self.llm.model, prompt=prompt, format=schema, think=False,
                                           keep_alive=self.llm.keep_alive,
                                           # same num_ctx as answers: a different one makes Ollama reload
                                           # the whole model (measured 3-9 s, twice per question)
                                           options={"temperature": 0, "num_predict": 40,
                                                    "num_ctx": self.llm.options["num_ctx"]})
            return parse_route_json(out.response, self.default_provider)
        except Exception:
            return None


def parse_route_json(raw: str, default_provider: str) -> Route | None:
    """Strictly validate the model's JSON. Anything unexpected -> None (caller falls back to local)."""
    try:
        d = json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        return None
    if not isinstance(d, dict) or d.get("route") not in ROUTES:
        return None
    provider = d.get("provider")
    if d["route"] == "cloud_answer":
        provider = provider if provider in PROVIDERS else default_provider
    else:
        provider = None
    return Route(d["route"], provider, "model classified")
