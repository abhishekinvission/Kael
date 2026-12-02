"""KAEL's long-term memory: a small SQLite database on this device only.

- facts: things about you (name, likes, preferences) that are always given to the model
- turns: past conversations, searchable with SQLite full-text search (no extra model needed)

Nothing leaves the device. "What do you remember about me?", "remember that …" and
"forget …" are handled by `handle_command` before the question reaches the model.
"""
from __future__ import annotations

import re
import sqlite3
import threading
import time
from dataclasses import dataclass

from modules import paths

_SCHEMA = """
CREATE TABLE IF NOT EXISTS facts (id INTEGER PRIMARY KEY, key TEXT, value TEXT NOT NULL,
                                  created REAL NOT NULL, updated REAL NOT NULL);
CREATE UNIQUE INDEX IF NOT EXISTS facts_key ON facts(key) WHERE key IS NOT NULL;
CREATE TABLE IF NOT EXISTS turns (id INTEGER PRIMARY KEY, ts REAL NOT NULL, lang TEXT,
                                  user_text TEXT NOT NULL, assistant_text TEXT NOT NULL);
CREATE VIRTUAL TABLE IF NOT EXISTS turns_fts USING fts5(user_text, assistant_text,
                                  content='turns', content_rowid='id', tokenize='unicode61');
CREATE TRIGGER IF NOT EXISTS turns_ai AFTER INSERT ON turns BEGIN
  INSERT INTO turns_fts(rowid, user_text, assistant_text) VALUES (new.id, new.user_text, new.assistant_text);
END;
CREATE TRIGGER IF NOT EXISTS turns_ad AFTER DELETE ON turns BEGIN
  INSERT INTO turns_fts(turns_fts, rowid, user_text, assistant_text) VALUES ('delete', old.id, old.user_text, old.assistant_text);
END;
"""

# Words too common to help find a past conversation.
_STOP = set("""a an the is are was were be to of in on at for and or but i you me my your it this that what
how why when where who do does did can could would should will please tell about kya hai hain ka ki ke
mein main mujhe tum aap ko se ye yeh wo kaise kyun""".split())


@dataclass
class Command:
    reply: str
    lang: str = "en"


class Memory:
    def __init__(self, db_path=None):
        self.path = db_path or (paths.user_data_dir() / "kael_memory.db")
        self._lock = threading.Lock()
        self.db = sqlite3.connect(str(self.path), check_same_thread=False)
        self.db.executescript(_SCHEMA)
        self.db.commit()

    # ------------------------------------------------------------------ facts
    def set_fact(self, value: str, key: str | None = None) -> None:
        now = time.time()
        value = value.strip().rstrip(".।")
        with self._lock:
            if key:
                self.db.execute("INSERT INTO facts(key, value, created, updated) VALUES (?,?,?,?) "
                                "ON CONFLICT(key) WHERE key IS NOT NULL DO UPDATE SET value=excluded.value, updated=excluded.updated",
                                (key, value, now, now))
            elif not self.db.execute("SELECT 1 FROM facts WHERE lower(value)=lower(?)", (value,)).fetchone():
                self.db.execute("INSERT INTO facts(key, value, created, updated) VALUES (NULL,?,?,?)", (value, now, now))
            self.db.commit()

    def facts(self) -> list[tuple[str | None, str]]:
        with self._lock:
            return self.db.execute("SELECT key, value FROM facts ORDER BY key IS NULL, updated").fetchall()

    def name(self) -> str | None:
        with self._lock:
            row = self.db.execute("SELECT value FROM facts WHERE key='name'").fetchone()
        return row[0] if row else None

    def forget(self, text: str) -> int:
        """Delete facts that contain any meaningful word of `text`. Returns how many."""
        words = [w for w in re.findall(r"\w+", text.lower()) if w not in _STOP and len(w) > 2]
        if not words:
            return 0
        removed = 0
        with self._lock:
            for key, value in self.db.execute("SELECT key, value FROM facts").fetchall():
                if any(w in value.lower() or (key and w in key) for w in words):
                    self.db.execute("DELETE FROM facts WHERE value=?", (value,))
                    removed += 1
            self.db.commit()
        return removed

    def forget_everything(self) -> None:
        with self._lock:
            self.db.executescript("DELETE FROM facts; DELETE FROM turns;")
            self.db.commit()

    # ------------------------------------------------------------------ conversations
    def add_turn(self, user_text: str, assistant_text: str, lang: str) -> None:
        if not assistant_text.strip():
            return
        with self._lock:
            self.db.execute("INSERT INTO turns(ts, lang, user_text, assistant_text) VALUES (?,?,?,?)",
                            (time.time(), lang, user_text, assistant_text))
            self.db.commit()

    def search(self, text: str, k: int = 3, skip_recent_s: float = 120) -> list[tuple[float, str, str]]:
        """Past exchanges related to `text` (older than a couple of minutes, so it's real memory,
        not the conversation already in the model's context)."""
        words = [w for w in re.findall(r"\w+", text.lower()) if w not in _STOP and len(w) > 2][:8]
        if not words:
            return []
        q = " OR ".join(f'"{w}"' for w in words)
        with self._lock:
            try:
                return self.db.execute(
                    "SELECT t.ts, t.user_text, t.assistant_text FROM turns_fts f JOIN turns t ON t.id=f.rowid "
                    "WHERE turns_fts MATCH ? AND t.ts < ? ORDER BY bm25(turns_fts) LIMIT ?",
                    (q, time.time() - skip_recent_s, k)).fetchall()
            except sqlite3.OperationalError:
                return []

    def turn_count(self) -> int:
        with self._lock:
            return self.db.execute("SELECT count(*) FROM turns").fetchone()[0]

    # ------------------------------------------------------------------ prompt
    def context_for(self, text: str) -> str:
        """Text added to the system prompt: who you are, and related past chats."""
        lines = []
        facts = self.facts()
        if facts:
            lines.append("What you know about the user (from earlier conversations):")
            lines += [f"- {('Name: ' + v) if k == 'name' else v}" for k, v in facts[:20]]
        past = self.search(text)
        if past:
            lines.append("Related things you talked about before:")
            for ts, u, a in past:
                when = time.strftime("%d %b", time.localtime(ts))
                lines.append(f"- {when}: they said \"{u[:140]}\"; you replied \"{a[:160]}\"")
        return "\n".join(lines)

    # ------------------------------------------------------------------ spoken commands
    def handle_command(self, text: str, lang: str) -> Command | None:
        t = text.strip()
        low = t.lower().strip(" .!?।")
        hi = lang == "hi"

        m = re.match(r"^(?:my name is|call me|i am called|mera naam)\s+(.+?)(?:\s+hai)?$", low)
        if m or (m := re.match(r"^मेरा नाम\s+(.+?)\s*(?:है)?$", t.strip(" .!?।"))):
            name = m.group(1).strip().title()
            self.set_fact(name, key="name")
            return Command(f"नमस्ते {name}! मैं याद रखूँगा।" if hi else f"Nice to meet you, {name}. I'll remember that.", lang)

        m = re.match(r"^(?:please\s+)?remember(?: that)?\s+(.+)$", low) or \
            re.match(r"^(?:yaad rakhna|yaad rakho)\s+(?:ki\s+)?(.+)$", low) or \
            re.match(r"^याद रखना\s+(?:कि\s+)?(.+)$", t.strip(" .!?।"))
        if m:
            self.set_fact(m.group(1))
            return Command("ठीक है, याद रखूँगा।" if hi else "Got it, I'll remember that.", lang)

        if re.match(r"^(what do you (know|remember) about me|what do you remember|tumhe mere baare mein kya yaad hai|"
                    r"tum mere baare mein kya jaante ho)$", low) or re.match(r"^तुम्हें मेरे बारे में क्या याद है", t):
            facts = self.facts()
            if not facts:
                return Command("अभी तक मुझे आपके बारे में कुछ याद नहीं है।" if hi else
                               "Nothing yet. Tell me things like your name and I'll remember them.", lang)
            items = [("your name is " + v) if k == "name" else v for k, v in facts[:8]]
            return Command(("मुझे याद है: " if hi else "Here's what I remember: ") + "; ".join(items) + ".", lang)

        if re.match(r"^(forget everything|delete (all )?(my )?memory|sab bhool jao|सब भूल जाओ)$", low):
            return Command("__CONFIRM_FORGET_ALL__", lang)   # the engine asks for a spoken yes first

        m = re.match(r"^(?:please\s+)?forget(?: that| about)?\s+(.+)$", low) or re.match(r"^bhool jao\s+(.+)$", low)
        if m:
            n = self.forget(m.group(1))
            if hi:
                return Command("ठीक है, भूल गया।" if n else "मुझे उसके बारे में कुछ याद नहीं था।", lang)
            return Command("Done, I've forgotten that." if n else "I didn't have anything saved about that.", lang)
        return None
