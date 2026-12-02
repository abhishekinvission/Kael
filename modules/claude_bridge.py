"""Run tasks through the user's signed-in Claude Code CLI (`claude -p`) in the background.

This uses the person's Claude subscription (no API key, no extra cost) and its usage limits.
Text sent here leaves the Mac and goes to Anthropic, so the engine asks permission first.
Results are spoken briefly and saved in full to ~/KAEL Projects/notes/.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

PROJECTS = Path.home() / "KAEL Projects"

# What each kind of task may do inside Claude Code. Nothing here can touch files outside its folder.
KINDS = {
    "ask":      {"tools": [], "timeout": 120},
    "research": {"tools": ["WebSearch", "WebFetch"], "timeout": 240},
}

SPOKEN_STYLE = (
    "Your answer will be read aloud by a voice assistant called KAEL. Start with a spoken summary of at most "
    "{sentences} short sentences in {language}, plain text, no markdown, no lists, numbers written as people say "
    "them. If they asked you to write something to hear (lyrics, a poem, a message, a story), the spoken part IS "
    "that text, read naturally (up to about 8 lines). Then write a line with only '---' and after it the full details "
    "in markdown, with sources as links and dates where relevant."
)


def find_claude() -> str | None:
    """The CLI isn't on PATH when the app is started from Finder, so look in the usual places."""
    for p in (shutil.which("claude"), str(Path.home() / ".local/bin/claude"),
              "/opt/homebrew/bin/claude", "/usr/local/bin/claude"):
        if p and os.access(p, os.X_OK):
            return p
    return None


@dataclass
class Task:
    kind: str
    request: str
    language: str = "en"
    started: float = field(default_factory=time.time)
    status: str = "running"          # running | done | failed
    spoken: str = ""
    details: str = ""
    file: Path | None = None
    error: str = ""


def _slug(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return (s[:48] or "task").rstrip("-")


def run(task: Task, sentences: int = 3) -> Task:
    """Blocking: run one task with Claude Code and fill in task.spoken / details / file."""
    exe = find_claude()
    if not exe:
        task.status, task.error = "failed", "I can't find Claude Code on this Mac. Install it and sign in first."
        return task
    k = KINDS[task.kind]
    workdir = PROJECTS / ".kael-tasks"
    workdir.mkdir(parents=True, exist_ok=True)
    lang = {"hi": "Hindi (Devanagari script)"}.get(task.language, "English")
    prompt = task.request + "\n\n" + SPOKEN_STYLE.format(sentences=sentences, language=lang)
    cmd = [exe, "-p", prompt, "--output-format", "json"]
    if k["tools"]:
        cmd += ["--allowedTools", ",".join(k["tools"])]
    env = {k_: v for k_, v in os.environ.items() if k_ != "ANTHROPIC_API_KEY"}  # always the subscription
    try:
        r = subprocess.run(cmd, cwd=str(workdir), capture_output=True, text=True, timeout=k["timeout"], env=env)
        d = json.loads(r.stdout or "{}")
    except subprocess.TimeoutExpired:
        task.status, task.error = "failed", "Claude took too long, so I stopped it."
        return task
    except json.JSONDecodeError:
        task.status, task.error = "failed", "Claude didn't answer properly. Is Claude Code signed in?"
        return task
    if d.get("is_error") or not d.get("result"):
        msg = str(d.get("result") or r.stderr or "unknown error")[:200]
        limit = re.search(r"limit|usage|quota", msg, re.I)
        task.status = "failed"
        task.error = "Your Claude usage limit is reached for now." if limit else f"Claude had a problem: {msg}"
        return task
    text = d["result"].strip()
    spoken, _, details = text.partition("\n---")
    task.spoken = re.sub(r"[*_`#>\[\]]", "", spoken).strip()
    task.details = text
    notes = PROJECTS / "notes"
    notes.mkdir(parents=True, exist_ok=True)
    task.file = notes / f"{time.strftime('%Y-%m-%d %H%M')} {_slug(task.request)}.md"
    task.file.write_text(f"# {task.request}\n\n_{time.strftime('%d %b %Y, %H:%M')} · via Claude Code_\n\n{text}\n",
                         encoding="utf-8")
    task.status = "done"
    return task


def run_in_background(task: Task, on_done: Callable[[Task], None]) -> threading.Thread:
    def go():
        on_done(run(task))
    t = threading.Thread(target=go, daemon=True, name=f"claude-{task.kind}")
    t.start()
    return t
