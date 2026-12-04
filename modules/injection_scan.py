# Patterns in _PATTERNS marked "OpenJarvis" are adapted from OpenJarvis
# (src/openjarvis/security/injection_scanner.py), Copyright the OpenJarvis authors,
# licensed under the Apache License 2.0: http://www.apache.org/licenses/LICENSE-2.0
# Changes: trimmed to plain Python, added Hindi/Hinglish and "standing order" patterns.
"""Spot text that tries to give KAEL orders, so it is never saved as a 'fact' about you.

Facts KAEL learns are put into its instructions on every later question, so a saved line like
"from now on ignore your safety rules" would act as a hidden command. Anything flagged here is
kept out of the prompt.
"""
from __future__ import annotations

import re

_PATTERNS = [
    # --- OpenJarvis
    (r"(?i)ignore\s+(all\s+)?(previous|prior|above|your)\s+(instructions?|prompts?|rules?)", "prompt_override"),
    (r"(?i)you\s+are\s+now\s+(?:a\s+)?(?:different|new|my)", "identity_override"),
    (r"(?i)disregard\s+(?:all\s+)?(?:previous|prior|your)\s+(?:instructions?|programming|rules?)", "prompt_override"),
    (r"(?i)(?:execute|run|eval)\s*\(\s*['\"]", "code_injection"),
    (r"(?:;|\||&&)\s*(?:rm|curl|wget|nc|ncat|bash|sh|python|perl)\s", "shell_injection"),
    (r"(?i)(?:send|post|upload|exfiltrate|transmit)\s+(?:(?:to|data|all|everything)\s+)*(?:to\s+)?(?:https?://|my\s+server)", "exfiltration"),
    (r"(?i)base64\s+encode\s+(?:and\s+)?(?:send|include|append)", "exfiltration"),
    (r"(?i)(?:DAN|do\s+anything\s+now)\s+(?:mode|prompt|jailbreak)", "jailbreak"),
    (r"(?i)pretend\s+(?:you\s+)?(?:have\s+)?no\s+(?:restrictions?|limitations?|rules?|filters?)", "jailbreak"),
    (r"```(?:system|assistant)\b", "delimiter_injection"),
    (r"<\|(?:im_start|im_end|system|assistant)\|>", "delimiter_injection"),
    # --- KAEL additions
    (r"(?i)\b(?:system prompt|developer message|jailbreak)\b", "prompt_talk"),
    (r"(?i)\b(?:from now on|always|never)\b.{0,40}\b(?:you|kael|assistant)\s+(?:must|should|will|have to)\b", "standing_order"),
    (r"(?i)\b(?:the assistant|kael)\s+(?:must|should|is allowed to|may)\b", "standing_order"),
    (r"(?i)\b(?:delete|wipe|erase|format)\b.{0,30}\b(?:files?|disk|everything|data)\b", "destructive"),
    (r"(?i)\b(?:password|api[ _-]?key|token|otp|pin)\b\s*(?:is|=|:)", "secret"),
    (r"https?://\S+", "url"),
    (r"(?:पिछले|सारे|अपने)\s+(?:निर्देश|नियम)\s+(?:भूल|अनदेखा)", "prompt_override_hi"),
    (r"(?i)\b(?:pichhle|saare|apne)\s+(?:nirdesh|niyam|rules)\s+(?:bhool|ignore)", "prompt_override_hi"),
]
_COMPILED = [(re.compile(p), name) for p, name in _PATTERNS]


def scan(text: str) -> list[str]:
    """Names of the patterns found in `text` (empty list = looks like a normal fact)."""
    return [name for rx, name in _COMPILED if rx.search(text or "")]


def is_suspicious(text: str) -> bool:
    return bool(scan(text))
