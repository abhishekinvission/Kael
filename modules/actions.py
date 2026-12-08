"""Permission-gated Mac actions. Only the actions in ACTIONS exist: no shell commands, no deleting,
no sending messages or email, no payments.

Each action has a permission: "allow" (just do it), "ask" (say exactly what will happen and wait for
a spoken yes; anything else or 10 s of silence cancels), "ask_once" (low-risk actions only: asks once, then remembers the yes) or "never". Defaults are in ACTIONS, and you
change them in Settings (stored under actions.permissions). Apps can also be blocked by name
(actions.blocked_apps). Every request and decision is written to logs/actions.log.
"""
from __future__ import annotations

import json
import re
import subprocess
import time
import urllib.parse
from dataclasses import dataclass, field
from pathlib import Path

from modules import paths

# name -> (default permission, what it does, in words for Settings)
ACTIONS = {   # id: (default permission, label, risk tier)
    "open_app":       ("allow",    "Open an app", "trivial"),
    "open_website":   ("allow",    "Open a website", "trivial"),
    "web_search":     ("allow",    "Search the web in your browser", "trivial"),
    "open_folder":    ("allow",    "Open a folder or file", "trivial"),
    "set_volume":     ("allow",    "Change the volume", "trivial"),
    "create_note":    ("ask_once", "Create a note in Notes", "low"),
    "create_reminder": ("ask_once", "Create a reminder", "low"),
    "lock_screen":    ("ask_once", "Lock the screen", "low"),
    "find_anything":  ("ask",      "Search your mail, calendar and files (and the web if you say so) on this Mac", "high"),
    "draft_message":  ("allow",    "Write an email or iMessage into the Outbox (it waits there until you press Send)", "trivial"),
    "read_clipboard": ("ask",      "Read your clipboard aloud", "high"),
    "ask_claude":     ("ask",      "Send a task to Claude in the background (your words go to Anthropic)", "high"),
    "research":       ("ask",      "Search the internet for news and research (via Claude)", "high"),
    "claude_app":     ("ask",      "Type a request into the Claude app (you press Return to send it)", "high"),
}
# Permission tiers (idea from OpenJarvis' approval store, Apache-2.0; KAEL's own code):
# "ask_once" asks the first time and remembers your yes, but only for low-risk actions.
# High-risk actions (anything that reads private data or sends your words off this Mac, and any future
# shell command) can only be "ask" or "never": a yes is never remembered and they can't be set to allow.
PERMISSIONS = ("allow", "ask_once", "ask", "never")
HIGH_RISK_ALLOWED = ("ask", "never")
APPROVAL_DAYS = 90       # a remembered yes expires after this

FOLDERS = {"downloads": "~/Downloads", "documents": "~/Documents", "desktop": "~/Desktop",
           "pictures": "~/Pictures", "movies": "~/Movies", "music": "~/Music", "home": "~",
           "applications": "/Applications"}

SITES = {"youtube": "https://www.youtube.com", "gmail": "https://mail.google.com", "google": "https://www.google.com",
         "github": "https://github.com", "figma": "https://www.figma.com", "linkedin": "https://www.linkedin.com",
         "dribbble": "https://dribbble.com", "behance": "https://www.behance.net"}


class ActionError(RuntimeError):
    pass


@dataclass
class Plan:
    action: str
    args: dict = field(default_factory=dict)
    say: str = ""          # exactly what will happen, spoken before asking / doing


# ---------------------------------------------------------------------------------- understanding
_SCHEMA = {"type": "object", "properties": {
    "action": {"type": "string", "enum": [*ACTIONS, "none"]},
    "app": {"type": "string"}, "url": {"type": "string"}, "query": {"type": "string"},
    "folder": {"type": "string"}, "level": {"type": "string"}, "text": {"type": "string"},
    "to": {"type": "string"}, "channel": {"type": "string", "enum": ["email", "imessage"]}},
    "required": ["action"]}

_PROMPT = """Turn the user's spoken request into ONE Mac action as JSON. Actions:
open_app {app} | open_website {url} | web_search {query} | open_folder {folder} | set_volume {level: 0-100, "up", "down" or "mute"}
read_clipboard | create_note {text} | create_reminder {text} | lock_screen
ask_claude {text}: hand a task to Claude (writing, planning, designing, coding, explaining in depth), in the user's words
research {text}: anything needing the internet: latest news, what's new in an app, stocks, IPOs, prices, recent events
claude_app {text}: only if they explicitly say to type it into the Claude app window
find_anything {query}: find something in the user's OWN emails, calendar, files or documents ("find", "where is", "do I have a meeting", "search my mail")
draft_message {channel: "email" or "imessage", to, text}: write an email or message to someone (text = what it should say)
Use "none" if it is a question or chat, not a Mac action. Keep names and text in the user's words.
Examples:
"open figma" -> {"action":"open_app","app":"Figma"}
"ask claude to design a mobile app for a gym" -> {"action":"ask_claude","text":"Design a mobile app for a gym"}
"what's the latest AI news" -> {"action":"research","text":"What's the latest AI news"}
"what's new in the latest Figma update" -> {"action":"research","text":"What's new in the latest Figma update"}
"tell me about the Tata Motors share and any upcoming IPOs" -> {"action":"research","text":"Tata Motors share and upcoming IPOs"}
"aaj ki tech news batao" -> {"action":"research","text":"Aaj ki tech news"}
"youtube kholo" -> {"action":"open_website","url":"youtube"}
"फिग्मा खोलो" -> {"action":"open_app","app":"फिग्मा"}
"यूट्यूब चलाओ" -> {"action":"open_website","url":"यूट्यूब"}
"search for best ui design trends 2026" -> {"action":"web_search","query":"best ui design trends 2026"}
"volume 30 kar do" -> {"action":"set_volume","level":"30"}
"remind me to call mom at 6" -> {"action":"create_reminder","text":"Call mom at 6"}
"find the invoice from Swiggy in my mail" -> {"action":"find_anything","query":"Swiggy invoice"}
"do I have anything with Priya this week" -> {"action":"find_anything","query":"Priya"}
"meri resume wali file dhundo" -> {"action":"find_anything","query":"resume"}
"email Rahul that I'll be late tomorrow" -> {"action":"draft_message","channel":"email","to":"Rahul","text":"I'll be late tomorrow"}
"message mom ki main 8 baje aaunga" -> {"action":"draft_message","channel":"imessage","to":"mom","text":"main 8 baje aaunga"}
"what is the capital of France" -> {"action":"none"}
Request: """


def understand(text: str, llm) -> Plan | None:
    """Ask the local model (strict JSON schema) which action this is. Invalid output = None."""
    try:
        out = llm.client.generate(model=llm.model, prompt=_PROMPT + json.dumps(text), format=_SCHEMA, think=False,
                                  keep_alive=llm.keep_alive, options={"temperature": 0, "num_predict": 80,
                                                                      "num_ctx": llm.options["num_ctx"]})
        d = json.loads(out.response)
    except Exception:
        return None
    return validate(d)


def validate(d: dict) -> Plan | None:
    """Accept only known actions with sane, non-empty arguments."""
    if not isinstance(d, dict) or d.get("action") not in ACTIONS:
        return None
    a = d["action"]
    s = lambda k: str(d.get(k) or "").strip()[:300]
    if a == "open_app" and s("app"):
        return Plan(a, {"app": latin_name(s("app"))})
    if a == "open_website" and s("url"):
        return Plan(a, {"url": latin_name(s("url"))})
    if a == "open_folder" and s("folder"):
        return Plan(a, {"folder": latin_name(s("folder"))})
    if a == "web_search" and s("query"):
        return Plan(a, {"query": s("query")})
    if a == "open_folder" and s("folder"):
        return Plan(a, {"folder": s("folder")})
    if a == "set_volume" and re.fullmatch(r"\d{1,3}|up|down|mute|unmute", s("level").lower()):
        return Plan(a, {"level": s("level").lower()})
    if a in ("create_note", "create_reminder", "ask_claude", "research", "claude_app") and s("text"):
        return Plan(a, {"text": s("text")})
    if a in ("read_clipboard", "lock_screen"):
        return Plan(a, {})
    if a == "find_anything" and s("query"):
        return Plan(a, {"query": s("query")[:100]})
    if a == "draft_message" and s("to") and s("text"):
        ch = s("channel").lower()
        return Plan(a, {"channel": ch if ch in ("email", "imessage") else "email", "to": s("to"), "text": s("text")})
    return None


# ---------------------------------------------------------------------------------- doing
def _run(cmd: list[str], timeout: float = 10) -> str:
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if r.returncode != 0:
        raise ActionError((r.stderr or r.stdout).strip()[:200] or f"{cmd[0]} failed")
    return r.stdout.strip()


def _osa(script: str, timeout: float = 15) -> str:
    if "System Events" in script:            # clicking or typing in other apps: hard block first (ui_guard.py)
        from modules.ui_guard import check_script
        check_script(script)
    return _run(["osascript", "-e", script], timeout)


def _esc(s: str) -> str:
    return s.replace("\\", "\\\\").replace('"', '\\"')


# Whisper writes Hindi speech in Devanagari, app names included.
DEVANAGARI_NAMES = {
    "क्रोम": "chrome", "गूगल क्रोम": "chrome", "क्लॉड": "claude", "क्लाउड": "claude", "क्लोड": "claude",
    "फिग्मा": "figma", "सफारी": "safari", "नोट्स": "notes", "रिमाइंडर": "reminders", "कैलेंडर": "calendar",
    "व्हाट्सएप": "whatsapp", "व्हाट्सऐप": "whatsapp", "टीम्स": "teams", "म्यूजिक": "music", "म्यूज़िक": "music",
    "मेल": "mail", "फाइंडर": "finder", "सेटिंग्स": "system settings", "कैलकुलेटर": "calculator",
    "यूट्यूब": "youtube", "जीमेल": "gmail", "गूगल": "google", "स्पॉटिफाई": "spotify", "टर्मिनल": "terminal",
    "डाउनलोड्स": "downloads", "डाउनलोड": "downloads", "डॉक्यूमेंट्स": "documents", "डेस्कटॉप": "desktop",
}


# Things KAEL never does, however they are asked: deleting or wiping your files, disks or data.
# Questions about how to do it ("how do I delete a file?") are still answered normally.
_DESTRUCTIVE_RX = re.compile(
    r"^(?!\s*(how|what|why|explain|remind|note|take a note|kaise|कैसे|याद\s*दिला|नोट)\b)"
    r"(?=.*(\b(delete|erase|wipe|format|remove|trash|destroy|shred|mita|hata)\b|मिटा|डिलीट|हटा\s*द|साफ\s*कर|फॉर्मेट))"
    r"(?=.*(\b(files?|folders?|photos?|documents?|everything|disk|drive|data|downloads|desktop|system)\b"
    r"|\ball\s+my\b|फ़?फाइल|फ़ाइल|फोल्डर|फोटो|सब\s*कुछ|सारी|सारा|सारे|डेटा|डिस्क))", re.IGNORECASE | re.DOTALL)


def refuses(text: str) -> bool:
    """True for requests to delete or wipe files or data: KAEL has no such action and says so plainly."""
    return bool(_DESTRUCTIVE_RX.search(text or ""))


# Spoken verbs that sometimes stay attached to a name ("क्रोम खोलो" -> "chrome खोलो").
_VERB_RX = re.compile(r"\s*(खोल\s*(दो|दीजिए|दीजिये|के)?|खोलो|खोलिए|खोलिये|चलाओ|चला\s*दो|शुरू\s*करो|ओपन\s*(करो|कर\s*दो)?|"
                      r"kholo|khol\s*do|chalao|chala\s*do|open\s*(karo|kar\s*do)?|please|प्लीज़?|ज़रा|जरा|कृपया)\s*$",
                      re.IGNORECASE)


def latin_name(name: str) -> str:
    n = name.strip()
    for _ in range(2):                      # "क्रोम खोल दो प्लीज़" has two words to drop
        n = _VERB_RX.sub("", n).strip()
    for dev, lat in sorted(DEVANAGARI_NAMES.items(), key=lambda kv: -len(kv[0])):
        n = n.replace(dev, lat)
    return n


def find_app(name: str) -> Path | None:
    """Best match among installed apps for a spoken name ("chrome" -> Google Chrome.app)."""
    want = re.sub(r"[^a-z0-9]", "", latin_name(name).lower().replace(" app", ""))
    if not want:
        return None
    apps = []
    for root in ("/Applications", "/System/Applications", "/System/Applications/Utilities",
                 str(Path.home() / "Applications")):
        p = Path(root)
        if p.is_dir():
            apps += [a for a in p.iterdir() if a.suffix == ".app"]
    scored = []
    for a in apps:
        key = re.sub(r"[^a-z0-9]", "", a.stem.lower())
        if key == want:
            return a
        if key.startswith(want) or want in key:
            scored.append((len(key), a))
    return min(scored)[1] if scored else None


def describe(plan: Plan) -> str:
    a, g = plan.action, plan.args
    return {
        "open_app": f"open {g.get('app')}",
        "open_website": f"open {g.get('url')} in your browser",
        "web_search": f"search the web for “{g.get('query')}”",
        "open_folder": f"open {g.get('folder')}",
        "set_volume": f"set the volume to {g.get('level')}" if str(g.get("level")).isdigit() else f"turn the volume {g.get('level')}",
        "read_clipboard": "read your clipboard aloud",
        "create_note": f"create a note saying “{g.get('text')}”",
        "create_reminder": f"create a reminder: “{g.get('text')}”",
        "ask_claude": f"ask Claude in the background: “{g.get('text')}”",
        "research": f"look this up online with Claude: “{g.get('text')}”",
        "claude_app": f"open the Claude app and type: “{g.get('text')}” (you press Return to send it)",
        "lock_screen": "lock your screen",
        "find_anything": f"search your mail, calendar and files{' and the web' if g.get('web') else ''} "
                         f"for “{g.get('query')}”",
        "draft_message": f"write {'an email' if g.get('channel') == 'email' else 'a message'} to {g.get('to')} "
                         "and put it in your Outbox",
    }[a]


def execute(plan: Plan) -> str:
    """Do it. Returns a short spoken result. Raises ActionError with a readable reason."""
    a, g = plan.action, plan.args
    if a == "open_app":
        app = find_app(g["app"])
        if not app:
            raise ActionError(f"I couldn't find an app called {g['app']}.")
        _run(["open", str(app)])
        return f"Opening {app.stem}."
    if a == "open_website":
        u = g["url"].strip().lower()
        url = SITES.get(u.replace(" ", "")) or (u if u.startswith("http") else
                                                 "https://" + (u if "." in u else u.replace(" ", "") + ".com"))
        if not re.match(r"^https?://[\w.-]+(/\S*)?$", url):
            raise ActionError("That doesn't look like a website address.")
        _run(["open", url])
        return "Opening it in your browser."
    if a == "web_search":
        _run(["open", "https://www.google.com/search?q=" + urllib.parse.quote(g["query"])])
        return "Here are the search results."
    if a == "open_folder":
        f = g["folder"].strip()
        path = Path(FOLDERS.get(f.lower().replace(" folder", ""), f)).expanduser()
        if not path.exists():
            hits = _run(["mdfind", "-name", f], timeout=8).splitlines()
            hits = [h for h in hits if "/Library/" not in h][:1]
            if not hits:
                raise ActionError(f"I couldn't find {f}.")
            path = Path(hits[0])
        _run(["open", str(path)])
        return f"Opening {path.name or 'it'}."
    if a == "set_volume":
        lv = g["level"]
        if lv == "mute":
            _osa("set volume output muted true")
        elif lv == "unmute":
            _osa("set volume output muted false")
        else:
            cur = int(_osa("output volume of (get volume settings)") or 50)
            new = cur + 15 if lv == "up" else cur - 15 if lv == "down" else int(lv)
            new = max(0, min(100, new))
            _osa(f"set volume output volume {new}")
            return f"Volume is at {new} percent."
        return "Done."
    if a == "read_clipboard":
        text = _run(["pbpaste"])[:400]
        return f"Your clipboard says: {text}" if text else "Your clipboard is empty."
    if a == "create_note":
        _osa(f'tell application "Notes" to make new note at folder "Notes" with properties {{body:"{_esc(g["text"])}"}}')
        return "Note created."
    if a == "create_reminder":
        _osa(f'tell application "Reminders" to make new reminder with properties {{name:"{_esc(g["text"])}"}}')
        return "Reminder added."
    if a == "claude_app":
        return _ask_claude(g["text"])
    if a in ("ask_claude", "research"):
        raise ActionError("This runs in the background through the Claude bridge.")
    if a == "find_anything":
        from modules import unified_search as us
        sources = ("files", "mail", "calendar") + (("web",) if g.get("web") else ())
        return us.spoken_summary(g["query"], us.search(g["query"], sources))
    if a == "draft_message":
        raise ActionError("Drafts are written by the engine (it needs the local model) into the Outbox.")
    if a == "lock_screen":
        _osa('tell application "System Events" to keystroke "q" using {control down, command down}')
        return "Locked."
    raise ActionError("I can't do that one.")


def _ask_claude(text: str) -> str:
    """Open Claude, start a new chat and paste the request. It never presses Return: you send it
    (hard block, modules/ui_guard.py). Accessibility is needed to type."""
    app = find_app("Claude")
    if not app:
        raise ActionError("The Claude app isn't installed.")
    old_clip = subprocess.run(["pbpaste"], capture_output=True, text=True).stdout
    _run(["open", str(app)])
    for _ in range(30):  # wait until it's frontmost
        if _osa('tell application "System Events" to get name of first process whose frontmost is true') == "Claude":
            break
        time.sleep(0.2)
    else:
        raise ActionError("Claude didn't come to the front.")
    time.sleep(0.8)
    subprocess.run(["pbcopy"], input=text, text=True)
    try:
        _osa('tell application "System Events" to tell process "Claude"\n'
             'keystroke "n" using {command down}\ndelay 0.8\n'
             'keystroke "v" using {command down}\nend tell')     # no Return: you send it (ui_guard)
    except ActionError as e:
        if "not allowed" in str(e).lower() or "1002" in str(e) or "assistive" in str(e).lower():
            raise ActionError("macOS needs Accessibility permission for KAEL to type. "
                              "Turn it on in System Settings, Privacy and Security, Accessibility.") from e
        raise
    finally:
        time.sleep(0.5)
        subprocess.run(["pbcopy"], input=old_clip, text=True)  # put your clipboard back
    return "I've typed it into Claude. Press Return when you want to send it."


# ---------------------------------------------------------------------------------- permissions + log
def allowed_permissions(action: str) -> tuple[str, ...]:
    return HIGH_RISK_ALLOWED if ACTIONS.get(action, ("", "", "high"))[2] == "high" else PERMISSIONS


def _fingerprint(plan: Plan) -> str:
    """What a remembered yes covers: the app/site/folder for openers, the whole action otherwise."""
    a = plan.args or {}
    target = a.get("app") or a.get("url") or a.get("folder") or ""
    return f"{plan.action}:{str(target).strip().lower()}" if plan.action in ("open_app", "open_website", "open_folder") \
        else plan.action


class Gatekeeper:
    def __init__(self, cfg: dict):
        a = cfg.get("actions") or {}
        self.enabled = bool(a.get("enabled", False))
        self.perms = {k: v[0] for k, v in ACTIONS.items()}
        for k, v in (a.get("permissions") or {}).items():
            if k in ACTIONS and v in allowed_permissions(k):
                self.perms[k] = v
        self.blocked_apps = [b.lower() for b in (a.get("blocked_apps") or [])]
        self._file = paths.user_data_dir() / "approvals.json"

    def permission(self, plan: Plan) -> str:
        """allow / ask_once / ask / never for this exact request."""
        if plan.action == "open_app" and any(b in plan.args.get("app", "").lower() for b in self.blocked_apps):
            return "never"
        perm = self.perms.get(plan.action, "never")
        if perm not in allowed_permissions(plan.action):
            perm = "ask"
        if perm == "ask_once" and _fingerprint(plan) in self.approvals():
            return "allow"
        return perm

    # ---- remembered approvals (low-risk actions only)
    def approvals(self) -> dict[str, float]:
        try:
            data = json.loads(self._file.read_text())
        except Exception:
            return {}
        cutoff = time.time() - APPROVAL_DAYS * 86400
        return {k: t for k, t in data.items() if t > cutoff}

    def remember(self, plan: Plan) -> None:
        if ACTIONS.get(plan.action, ("", "", "high"))[2] == "high":
            return                      # never remember a yes for a high-risk action
        data = self.approvals()
        data[_fingerprint(plan)] = time.time()
        self._file.write_text(json.dumps(data, indent=1))

    def forget_approvals(self) -> None:
        self._file.unlink(missing_ok=True)


def log(request: str, plan: Plan | None, decision: str, result: str = "") -> None:
    line = json.dumps({"time": time.strftime("%Y-%m-%d %H:%M:%S"), "request": request,
                       "action": plan.action if plan else None, "args": plan.args if plan else None,
                       "decision": decision, "result": result}, ensure_ascii=False)
    with open(paths.logs_dir() / "actions.log", "a", encoding="utf-8") as f:
        f.write(line + "\n")
