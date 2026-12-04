#!/bin/zsh
# Lets the Claude Code on this Mac use KAEL's tools (memory search, facts, news, recent actions, safe Mac
# actions) through MCP. Undo with:  claude mcp remove kael --scope user
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DATA="$HOME/Library/Application Support/KAEL"
APP="/Applications/KAEL.app/Contents"
mkdir -p "$DATA"
LAUNCHER="$DATA/kael-mcp.sh"
if [[ -x "$APP/Frameworks/Python.framework/Versions/3.14/bin/python3" ]]; then
  cat > "$LAUNCHER" <<EOS
#!/bin/zsh
# Starts KAEL's MCP server with the Python inside KAEL.app (written by connect_claude_code.sh)
export PYTHONPATH="$APP/Resources/app/kael:$APP/Resources/app_packages"
cd "\$HOME"
exec "$APP/Frameworks/Python.framework/Versions/3.14/bin/python3" -m modules.mcp_server
EOS
else
  cat > "$LAUNCHER" <<EOS
#!/bin/zsh
cd "$ROOT"
exec "$ROOT/.venv/bin/python" -m modules.mcp_server
EOS
fi
chmod +x "$LAUNCHER"
CLAUDE="$(command -v claude || echo "$HOME/.local/bin/claude")"
"$CLAUDE" mcp remove kael --scope user >/dev/null 2>&1 || true
"$CLAUDE" mcp add kael --scope user -- "$LAUNCHER"
echo "✓ Claude Code can now use KAEL's tools (server: kael)."
