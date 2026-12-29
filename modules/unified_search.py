"""One search across your mail, calendar and files on this Mac, plus the web when you ask for it.

Everything here is free and local:
- files and Apple Mail messages: Spotlight (mdfind), the index macOS already keeps
- calendar: the Calendar app (AppleScript), events from 30 days ago to 90 days ahead
- web (only when the request asks for it): DuckDuckGo's plain HTML results page, no account or key
All sources run at the same time, each with its own time limit, so one slow source can't hold up the rest.
Nothing is sent anywhere except the web query, and only when you asked to search the web.
"""
from __future__ import annotations

import concurrent.futures as cf
import html
import os
import re
import subprocess
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path

HOME = Path.home()
FILE_FOLDERS = ("Documents", "Desktop", "Downloads", "Pictures", "Movies", "Music", "KAEL Projects")


@dataclass
class Hit:
    source: str        # files | mail | calendar | web
    title: str
    detail: str = ""
    when: float = 0.0  # unix time, 0 if unknown
    ref: str = ""      # path, URL or message file


def _mdfind(args: list[str], timeout: float) -> list[str]:
    try:
        r = subprocess.run(["mdfind", *args], capture_output=True, text=True, timeout=timeout)
        return [l for l in r.stdout.splitlines() if l.strip()]
    except subprocess.TimeoutExpired:
        return []


def _mdls(path: str, keys: list[str]) -> dict:
    try:
        r = subprocess.run(["mdls", *sum((["-name", k] for k in keys), []), "-raw", path],
                           capture_output=True, text=True, timeout=2)
    except subprocess.TimeoutExpired:
        return {}
    vals = r.stdout.split("\x00")
    out = {}
    for k, v in zip(keys, vals):
        v = v.strip()
        if v and v != "(null)":
            out[k] = re.sub(r'^\(\s*"?|"?\s*\)$', "", v).replace('"', "").strip()
    return out


def search_files(query: str, timeout: float = 5, limit: int = 5) -> list[Hit]:
    # Your own folders only (searching all of ~ also walks Library caches and takes several seconds).
    roots = [HOME / d for d in FILE_FOLDERS if (HOME / d).is_dir()]
    paths = _mdfind(sum((["-onlyin", str(r)] for r in roots), []) + [query], timeout)
    skip = ("/Library/", "/node_modules/", "/.git/", "/.venv", "/site-packages/", "/build/")
    paths = [p for p in paths if not any(x in p for x in skip) and "/." not in p][:200]
    hits = []
    for p in paths:
        try:
            mtime = os.path.getmtime(p)
        except OSError:
            continue
        hits.append(Hit("files", Path(p).name, str(Path(p).parent).replace(str(HOME), "~"), mtime, p))
    hits.sort(key=lambda h: -h.when)
    return hits[:limit]


def search_mail(query: str, timeout: float = 5, limit: int = 5) -> list[Hit]:
    mail_dir = HOME / "Library" / "Mail"
    q = query.replace('"', " ")
    paths = _mdfind(["-onlyin", str(mail_dir),
                     f'kMDItemContentType == "com.apple.mail.emlx" && '
                     f'(kMDItemSubject == "*{q}*"cd || kMDItemTextContent == "*{q}*"cd || kMDItemAuthors == "*{q}*"cd)'],
                    timeout)[:20]
    hits = []
    for p in paths:
        m = _mdls(p, ["kMDItemSubject", "kMDItemAuthors", "kMDItemContentCreationDate"])
        when = 0.0
        if m.get("kMDItemContentCreationDate"):
            try:
                when = time.mktime(time.strptime(m["kMDItemContentCreationDate"][:19], "%Y-%m-%d %H:%M:%S"))
            except ValueError:
                pass
        hits.append(Hit("mail", m.get("kMDItemSubject", "(no subject)"), "from " + m.get("kMDItemAuthors", "?"), when, p))
    hits.sort(key=lambda h: -h.when)
    return hits[:limit]


def search_calendar(query: str, timeout: float = 6, limit: int = 5) -> list[Hit]:
    q = query.replace("\\", " ").replace('"', " ")
    script = f'''set out to ""
set t0 to (current date) - (30 * days)
set t1 to (current date) + (90 * days)
tell application "Calendar"
  repeat with c in calendars
    try
      set evs to (every event of c whose start date > t0 and start date < t1 and summary contains "{q}")
      repeat with e in evs
        set out to out & (summary of e) & "\\t" & ((start date of e) as «class isot» as string) & "\\t" & (name of c) & linefeed
      end repeat
    end try
  end repeat
end tell
return out'''
    try:
        r = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return []
    hits = []
    for line in r.stdout.splitlines():
        parts = line.split("\t")
        if len(parts) == 3:
            try:
                when = time.mktime(time.strptime(parts[1][:19], "%Y-%m-%dT%H:%M:%S"))
            except ValueError:
                when = 0.0
            hits.append(Hit("calendar", parts[0], parts[2], when))
    now = time.time()
    hits.sort(key=lambda h: abs(h.when - now))          # the nearest events first
    return hits[:limit]


def search_web(query: str, timeout: float = 5, limit: int = 5) -> list[Hit]:
    """DuckDuckGo Lite (plain HTML, free, no key). Only called when you ask to search the web."""
    url = "https://lite.duckduckgo.com/lite/?q=" + urllib.parse.quote(query)
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)"})
    try:
        import certifi
        import ssl
        ctx = ssl.create_default_context(cafile=certifi.where())   # python.org Python has no root certificates
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as r:
            page = r.read(400_000).decode("utf-8", "ignore")
    except Exception:
        return []
    hits = []
    for m in re.finditer(r"<a[^>]*href=[\"']([^\"']+)[\"'][^>]*class=[\"']result-link[\"'][^>]*>(.*?)</a>"
                         r"|<a[^>]*class=[\"']result-link[\"'][^>]*href=[\"']([^\"']+)[\"'][^>]*>(.*?)</a>", page, re.S):
        link = html.unescape(m.group(1) or m.group(3))
        title = re.sub(r"<[^>]+>", "", html.unescape(m.group(2) or m.group(4))).strip()
        target = urllib.parse.parse_qs(urllib.parse.urlparse(link).query).get("uddg", [link])[0]
        if target.startswith("//"):
            target = "https:" + target
        if title and target.startswith("http"):
            hits.append(Hit("web", title, urllib.parse.urlparse(target).netloc, 0.0, target))
        if len(hits) >= limit:
            break
    return hits


SOURCES = {"files": search_files, "mail": search_mail, "calendar": search_calendar, "web": search_web}
_WEB_RX = re.compile(r"\b(web|online|internet|google)\b|इंटरनेट|ऑनलाइन|वेब", re.I)


def wants_web(text: str) -> bool:
    return bool(_WEB_RX.search(text or ""))


def search(query: str, sources=("files", "mail", "calendar"), timeout: float = 6) -> dict[str, list[Hit]]:
    """Run the sources in parallel. A source that fails or runs out of time gives an empty list."""
    out: dict[str, list[Hit]] = {s: [] for s in sources}
    with cf.ThreadPoolExecutor(max_workers=len(sources)) as ex:
        futs = {ex.submit(SOURCES[s], query): s for s in sources}
        done, _ = cf.wait(futs, timeout=timeout + 1)
        for f in done:
            try:
                out[futs[f]] = f.result()
            except Exception:
                pass
    return out


def spoken_summary(query: str, results: dict[str, list[Hit]], lang: str = "en") -> str:
    names = {"files": "files", "mail": "emails", "calendar": "calendar events", "web": "web results"}
    found = {k: v for k, v in results.items() if v}
    if not found:
        return (f"मुझे “{query}” कहीं नहीं मिला।" if lang == "hi" else
                f"I didn't find anything for “{query}” in your {', '.join(names[k] for k in results)}.")
    parts = []
    for k, v in found.items():
        top = v[0]
        when = time.strftime(" on %d %B", time.localtime(top.when)) if top.when else ""
        parts.append(f"{len(v)} {names[k]}, like “{top.title}”{when}")
    return "I found " + "; ".join(parts) + "."
