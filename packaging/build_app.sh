#!/bin/zsh
# Builds "Voice Assistant.app" with Briefcase, ad-hoc signs it, and installs it in /Applications.
# Re-run this after every code change:  ./packaging/build_app.sh
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
STAGE="$ROOT/build_app"                 # Briefcase project, generated fresh each time
PKG="$STAGE/src/voice_assistant"
BRIEFCASE="$ROOT/.venv-build/bin/briefcase"
export SSL_CERT_FILE="$("$ROOT/.venv/bin/python" -c 'import certifi; print(certifi.where())')"

echo "› Staging sources"
rm -rf "$PKG"
mkdir -p "$PKG" "$STAGE/icons"
cp -R "$ROOT/modules" "$PKG/modules"
cp "$ROOT/main.py" "$ROOT/config.yaml" "$PKG/"
cp -R "$ROOT/assets" "$PKG/assets"
cp -R "$ROOT/voices" "$PKG/voices"                                    # Piper voices (bundled, read-only)
mkdir -p "$PKG/models" && cp -R "$ROOT/models/openwakeword" "$PKG/models/openwakeword"
find "$PKG" -name "__pycache__" -prune -exec rm -rf {} +
cp "$ROOT/packaging/icons/voice-assistant.icns" "$STAGE/icons/voice-assistant.icns"
cat > "$PKG/__init__.py" <<'EOF'
EOF
cat > "$PKG/__main__.py" <<'EOF'
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # so `import modules`, `import main` work
import main
sys.exit(main.main())
EOF

# Requirements = the tested venv's exact versions, minus PyTorch (only used by mlx-whisper's
# model-conversion helper, never at runtime; saves ~730 MB).
# rumps and proxy_tools only ship as source, so wheels built from them live in packaging/wheels
# and are listed as "WHEEL:<name>" in app-requirements.txt.
REQS=""
while IFS= read -r line; do
  [[ -z "$line" ]] && continue
  if [[ "$line" == WHEEL:* ]]; then
    line="$(ls "$ROOT"/packaging/wheels/${line#WHEEL:}-*.whl | head -1)"
  fi
  REQS+="    \"$line\",\n"
done < "$ROOT/packaging/app-requirements.txt"
REQS="$(printf "$REQS")"

cat > "$STAGE/pyproject.toml" <<EOF
[tool.briefcase]
project_name = "voice-assistant"
bundle = "local.voiceassistant"
version = "0.1.0"
license = "LicenseRef-Personal-Use"

[tool.briefcase.app.voice_assistant]
formal_name = "Voice Assistant"
description = "Local voice assistant: Hey Jarvis, push-to-talk, private by default."
sources = ["src/voice_assistant"]
icon = "icons/voice-assistant"
requirement_installer_args = ["--no-deps"]
requires = [
$REQS
]
permission.microphone = "Voice Assistant listens for “Hey Jarvis” and your questions. Audio stays on this Mac and is never saved."

[tool.briefcase.app.voice_assistant.macOS]
universal_build = false
min_os_version = "14.0"   # mlx and onnxruntime need macOS 14+
info."LSUIElement" = true
info."NSAppleEventsUsageDescription" = "Voice Assistant asks before it controls other apps (for example to create a note), and only when you have turned on Mac actions."
EOF
[[ -f "$STAGE/LICENSE" ]] || echo "Personal use." > "$STAGE/LICENSE"

cd "$STAGE"
echo "› Creating / updating the app (first run downloads Python and the packages)"
if [[ ! -d "$STAGE/build/voice_assistant/macos/app" ]]; then
  "$BRIEFCASE" create macOS app --no-input
else
  "$BRIEFCASE" update macOS app -r --no-input
fi
echo "› Building (Briefcase ad-hoc signs the app as part of the build)"
"$BRIEFCASE" build macOS app --no-input

APP="$(find "$STAGE/build/voice_assistant/macos/app" -maxdepth 1 -name '*.app' | head -1)"
echo "› Installing to /Applications"
pkill -f "/Applications/Voice Assistant.app/Contents/MacOS/" 2>/dev/null || true
rm -rf "/Applications/Voice Assistant.app"
ditto "$APP" "/Applications/Voice Assistant.app"
if ! codesign --verify --deep --strict "/Applications/Voice Assistant.app" 2>/dev/null; then
  echo "› Ad-hoc signing"
  codesign --force --deep --sign - "/Applications/Voice Assistant.app"
fi
codesign -dv "/Applications/Voice Assistant.app" 2>&1 | grep -E "Signature|Identifier"
du -sh "/Applications/Voice Assistant.app"
# Unregister the build copy so macOS always opens the installed one (same bundle id).
/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister -u "$APP" >/dev/null 2>&1 || true
echo "Done. Open it from Applications, or: open '/Applications/Voice Assistant.app'"
