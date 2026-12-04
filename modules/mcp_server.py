"""KAEL's own tools as an MCP server, so the signed-in Claude Code on this Mac can use them.

Run by Claude Code over stdio (see scripts/connect_claude_code.sh). A small hand-written MCP server:
JSON-RPC 2.0, one message per line, no extra packages. (The idea of exposing an assistant's tools this way
came from the Friday demo, ideas only.)

Tools (everything stays on this Mac except news, which reads public RSS feeds):
- kael_memory_search  past conversations and facts related to a question (read-only)
- kael_known_facts    everything KAEL knows about the user (read-only)
- kael_news           fresh headlines for a topic
- kael_recent_actions the Mac actions KAEL did recently and how they ended (read-only)
- kael_mac_action     open an app / website / folder or search the web, only if KAEL's own permission
                      for that action is "allow" (or a remembered yes). Everything else is refused here,
                      because only KAEL can ask you out loud. Claude Code also asks you before any tool runs.
"""
from __future__ import annotations

import json
import sys
import time

PROTOCOL = "2025-06-18"
OPEN_ACTIONS = ("open_app", "open_website", "web_search", "open_folder")

TOOLS = [
    {"name": "kael_memory_search",
     "description": "Search KAEL's memory of past voice conversations with the user (by meaning and by words). "
                    "Returns related past exchanges and relevant facts about the user.",
     "inputSchema": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]}},
    {"name": "kael_known_facts",
     "description": "List the facts KAEL knows about the user (things they told it or it learned from conversations).",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "kael_news",
     "description": "Fresh news headlines from free public RSS feeds. Topics: india, world, markets, ipo, tech, "
                    "sports, hindi.",
     "inputSchema": {"type": "object", "properties": {"topic": {"type": "string",
                     "enum": ["india", "world", "markets", "ipo", "tech", "sports", "hindi"]}}, "required": ["topic"]}},
    {"name": "kael_recent_actions",
     "description": "The Mac actions KAEL was asked to do recently (last 7 days) and how each ended.",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "kael_mac_action",
     "description": "Ask KAEL to open an app, a website or a folder, or search the web in the browser. Only works "
                    "for actions the user has set to Allow in KAEL; anything else is refused.",
     "inputSchema": {"type": "object", "properties": {
         "action": {"type": "string", "enum": list(OPEN_ACTIONS)},
         "app": {"type": "string"}, "url": {"type": "string"}, "query": {"type": "string"}, "folder": {"type": "string"}},
         "required": ["action"]}},
]


class Kael:
    def __init__(self):
        from modules.config import load_config
        self.cfg = load_config()
        self._memory = None

    def memory(self):
        if self._memory is None:
            from modules.memory import Memory
            m = Memory()
            m.embed_model = (self.cfg.get("memory") or {}).get("embed_model", "qwen3-embedding:0.6b")
            try:
                import ollama
                m._client = ollama.Client(host=self.cfg["llm"].get("host", "http://127.0.0.1:11434"), timeout=20)
                m._embed_loaded = lambda: True          # loading takes a few seconds here; that's fine
            except Exception:
                m.embed_model = None
            self._memory = m
        return self._memory

    def call(self, name: str, a: dict) -> str:
        if name == "kael_memory_search":
            m = self.memory()
            q = str(a.get("query", ""))[:500]
            past = m.search(q, k=5, skip_recent_s=0)
            facts = m.relevant_facts(q)
            lines = ["Facts:"] + [f"- {v}" for _, v in facts] + ["Related past conversations:"]
            lines += [f"- {time.strftime('%d %b %Y', time.localtime(ts))}: user said \"{u}\"; KAEL replied \"{r}\""
                      for ts, u, r in past] or ["- none found"]
            return "\n".join(lines)
        if name == "kael_known_facts":
            facts = [f for f in self.memory().all_facts() if not f["blocked"]]
            return "\n".join(f"- {f['text']} ({'learned' if f['learned'] else 'told by the user'}, {f['when']})"
                             for f in facts) or "KAEL doesn't know anything about the user yet."
        if name == "kael_news":
            from modules.news import News
            items = News(self.cfg).headlines(str(a.get("topic", "india")))
            return "\n".join(f"- [{i['source']}] {i['title']}" for i in items) or "Couldn't reach the news feeds."
        if name == "kael_recent_actions":
            m = self.memory()
            with m._lock:
                rows = m.db.execute("SELECT ts, request, action, target, outcome FROM tasks WHERE ts > ? "
                                    "ORDER BY ts DESC LIMIT 30", (time.time() - 7 * 86400,)).fetchall()
            return "\n".join(f"- {time.strftime('%d %b %H:%M', time.localtime(ts))}: \"{req}\" -> {act} {tgt} ({out})"
                             for ts, req, act, tgt, out in rows) or "No actions in the last 7 days."
        if name == "kael_mac_action":
            from modules import actions as mac
            action = a.get("action")
            if action not in OPEN_ACTIONS:
                return "Refused: only opening apps, websites, folders and web searches are available here."
            plan = mac.Plan(action, {k: str(v) for k, v in a.items() if k in ("app", "url", "query", "folder") and v})
            gate = mac.Gatekeeper(self.cfg)
            if not gate.enabled:
                return "Refused: Mac actions are switched off in KAEL (Settings > Privacy & Actions)."
            perm = gate.permission(plan)
            if perm != "allow":
                mac.log("(from Claude Code)", plan, f"refused_mcp_{perm}")
                return (f"Refused: KAEL's permission for this action is '{perm}'. Only KAEL can ask the user out loud; "
                        "ask them to say it to KAEL instead.")
            result = mac.execute(plan)
            mac.log("(from Claude Code)", plan, "done_mcp", result)
            return result
        raise ValueError(f"unknown tool {name}")


def main() -> None:
    out = sys.stdout
    sys.stdout = sys.stderr                     # library prints must never corrupt the protocol stream
    kael = None
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            continue
        mid, method = msg.get("id"), msg.get("method")
        if mid is None:                          # notifications (e.g. notifications/initialized)
            continue
        try:
            if method == "initialize":
                result = {"protocolVersion": msg.get("params", {}).get("protocolVersion", PROTOCOL),
                          "capabilities": {"tools": {}},
                          "serverInfo": {"name": "kael", "version": "0.1.0"},
                          "instructions": "Tools from KAEL, the user's private voice assistant on this Mac."}
            elif method == "ping":
                result = {}
            elif method == "tools/list":
                result = {"tools": TOOLS}
            elif method == "tools/call":
                p = msg.get("params") or {}
                kael = kael or Kael()
                try:
                    text, err = kael.call(p.get("name", ""), p.get("arguments") or {}), False
                except Exception as e:
                    text, err = f"Error: {e}", True
                result = {"content": [{"type": "text", "text": text}], "isError": err}
            else:
                raise LookupError(method)
            reply = {"jsonrpc": "2.0", "id": mid, "result": result}
        except LookupError:
            reply = {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"Method not found: {method}"}}
        out.write(json.dumps(reply, ensure_ascii=False) + "\n")
        out.flush()


if __name__ == "__main__":
    import os
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    main()
