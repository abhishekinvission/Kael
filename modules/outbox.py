"""Outbox: every email or message KAEL writes waits here until you press Send yourself.

KAEL (voice, the local model, Claude Code through the MCP server) can only ADD drafts. Sending happens
in exactly one place, Outbox.send(), and it needs a SendPress: an object only the menu-bar Outbox's
Send button creates, after you have seen the whole draft in a dialog and clicked Send. Nothing else in
KAEL creates a SendPress (tests/test_outbox.py checks that), so no spoken words, model output or
tool call can send anything.

Email goes out through Apple Mail, iMessage through Messages, both on this Mac (no paid service).
If a recipient has no address KAEL can find in Contacts, Send opens the draft in Mail for you to finish.
Drafts are kept in outbox.db in KAEL's data folder.
"""
from __future__ import annotations

import re
import sqlite3
import subprocess
import threading
import time
from dataclasses import dataclass

from modules import paths

_SCHEMA = """CREATE TABLE IF NOT EXISTS drafts (id INTEGER PRIMARY KEY, created REAL NOT NULL,
    channel TEXT NOT NULL, recipient TEXT NOT NULL, subject TEXT, body TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'waiting', sent REAL, result TEXT, request TEXT)"""
CHANNELS = ("email", "imessage")
_EMAIL_RX = re.compile(r"^[\w.+-]+@[\w-]+(\.[\w-]+)+$")
_PHONE_RX = re.compile(r"^\+?[\d\s-]{7,16}$")


@dataclass
class Draft:
    id: int
    created: float
    channel: str
    recipient: str
    subject: str
    body: str
    status: str            # waiting | sent | opened_in_mail | discarded | failed
    result: str = ""


class SendPress:
    """Proof that a person pressed Send on this exact draft. Made only by the Outbox UI (ui.py),
    after showing the full draft and getting a click on its Send button."""
    __slots__ = ("draft_id", "pressed_at")

    def __init__(self, draft_id: int):
        self.draft_id = draft_id
        self.pressed_at = time.time()


class Outbox:
    def __init__(self, db_path=None):
        self.path = db_path or (paths.user_data_dir() / "outbox.db")
        self._lock = threading.Lock()
        self.db = sqlite3.connect(str(self.path), check_same_thread=False)
        self.db.execute(_SCHEMA)
        self.db.commit()

    # ------------------------------------------------------------------ drafts (anyone in KAEL may add)
    def add(self, channel: str, recipient: str, body: str, subject: str = "", request: str = "") -> Draft:
        if channel not in CHANNELS:
            raise ValueError(f"unknown channel {channel!r}")
        recipient, body = (recipient or "").strip()[:200], (body or "").strip()[:5000]
        if not recipient or not body:
            raise ValueError("a draft needs a recipient and some text")
        with self._lock:
            cur = self.db.execute("INSERT INTO drafts(created, channel, recipient, subject, body, request) "
                                  "VALUES (?,?,?,?,?,?)", (time.time(), channel, recipient, (subject or "")[:200],
                                                           body, (request or "")[:500]))
            self.db.commit()
        return self.get(cur.lastrowid)

    def get(self, draft_id: int) -> Draft | None:
        with self._lock:
            r = self.db.execute("SELECT id, created, channel, recipient, subject, body, status, result "
                                "FROM drafts WHERE id=?", (draft_id,)).fetchone()
        return Draft(*r[:7], r[7] or "") if r else None

    def waiting(self) -> list[Draft]:
        with self._lock:
            rows = self.db.execute("SELECT id, created, channel, recipient, subject, body, status, result "
                                   "FROM drafts WHERE status='waiting' ORDER BY created DESC").fetchall()
        return [Draft(*r[:7], r[7] or "") for r in rows]

    def discard(self, draft_id: int) -> None:
        self._set(draft_id, "discarded", "")

    def _set(self, draft_id: int, status: str, result: str) -> None:
        with self._lock:
            self.db.execute("UPDATE drafts SET status=?, result=?, sent=? WHERE id=?",
                            (status, result[:300], time.time(), draft_id))
            self.db.commit()

    # ------------------------------------------------------------------ sending (only with a SendPress)
    def send(self, draft_id: int, press: SendPress) -> str:
        """Send one draft. Refuses unless `press` is a SendPress for this very draft, made in the last minute."""
        if not isinstance(press, SendPress) or press.draft_id != draft_id or time.time() - press.pressed_at > 60:
            raise PermissionError("Only your press on Send in the Outbox can send a draft.")
        d = self.get(draft_id)
        if d is None or d.status != "waiting":
            raise ValueError("That draft isn't waiting in the Outbox any more.")
        try:
            if d.channel == "email":
                status, result = _send_email(d)
            else:
                status, result = _send_imessage(d)
        except Exception as e:
            status, result = "failed", str(e)
        self._set(draft_id, status, result)
        return result


_DRAFT_PROMPT = """Write a short {kind} from the user to {to}. What it should say, in the user's words: {text}
Write it as the user, first person, friendly and clear, in the same language the user used (Hindi in Devanagari if they spoke Hindi).
No placeholders like [Name]; no signature line. Answer as JSON: {{"subject": "...", "body": "..."}}{subject_note}"""


def write_draft(llm, channel: str, to: str, text: str) -> tuple[str, str]:
    """(subject, body) written by the local model. Falls back to the user's own words if it fails."""
    import json
    kind = "email" if channel == "email" else "text message"
    prompt = _DRAFT_PROMPT.format(kind=kind, to=to, text=text,
                                  subject_note="" if channel == "email" else " (subject empty for a text message)")
    try:
        r = llm.client.generate(model=llm.model, prompt=prompt, format="json", think=False, keep_alive=llm.keep_alive,
                                options={"temperature": 0.3, "num_predict": 300, "num_ctx": llm.options["num_ctx"]})
        d = json.loads(r.response)
        body = str(d.get("body") or "").strip()
        if body:
            return (str(d.get("subject") or "").strip() if channel == "email" else ""), body
    except Exception:
        pass
    return ("" if channel != "email" else text[:60]), text


# ---------------------------------------------------------------------------------- Mail / Messages
def _osa(script: str, timeout: float = 20) -> str:
    r = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=timeout)
    if r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout).strip()[:200])
    return r.stdout.strip()


def _q(s: str) -> str:
    return s.replace("\\", "\\\\").replace('"', '\\"')


def lookup_address(name: str, kind: str = "email") -> str | None:
    """Email address (or phone) for a name in Contacts, if exactly one person matches."""
    if (kind == "email" and _EMAIL_RX.match(name)) or (kind == "phone" and _PHONE_RX.match(name)):
        return name
    prop = "emails" if kind == "email" else "phones"
    try:
        out = _osa(f'tell application "Contacts" to get value of first {prop[:-1]} of '
                   f'(every person whose name contains "{_q(name)}")', timeout=8)
    except Exception:
        return None
    vals = [v.strip() for v in out.split(",") if v.strip() and v.strip() != "missing value"]
    return vals[0] if len(vals) == 1 else None


def _send_email(d: Draft) -> tuple[str, str]:
    addr = lookup_address(d.recipient, "email")
    visible = "false" if addr else "true"
    script = (f'tell application "Mail"\n'
              f'set m to make new outgoing message with properties {{subject:"{_q(d.subject)}", '
              f'content:"{_q(d.body)}", visible:{visible}}}\n')
    if addr:
        script += f'tell m to make new to recipient at end of to recipients with properties {{address:"{_q(addr)}"}}\n'
        script += 'send m\n'
    else:
        script += 'activate\n'
    script += 'end tell'
    _osa(script)
    if addr:
        return "sent", f"Email sent to {addr}."
    return "opened_in_mail", (f"I couldn't find one email address for {d.recipient}, so the email is open in Mail: "
                              "add the address and press Send there.")


def _send_imessage(d: Draft) -> tuple[str, str]:
    to = lookup_address(d.recipient, "phone") or (d.recipient if _EMAIL_RX.match(d.recipient) else None)
    if not to:
        raise RuntimeError(f"I couldn't find one phone number or Apple ID for {d.recipient}.")
    _osa(f'tell application "Messages" to send "{_q(d.body)}" to participant "{_q(to)}" of '
         f'(1st account whose service type = iMessage)')
    return "sent", f"Message sent to {d.recipient}."
