#!/bin/zsh
# Builds "KAEL.app" with Briefcase, ad-hoc signs it, and installs it in /Applications.
# Re-run this after every code change:  ./packaging/build_app.sh
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
STAGE="$ROOT/build_app"                 # Briefcase project, generated fresh each time
PKG="$STAGE/src/kael"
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
cp -R "$ROOT/models/silero" "$PKG/models/silero"                      # Silero VAD (MIT)
find "$PKG" -name "__pycache__" -prune -exec rm -rf {} +
# Which commit this build came from (shown in the log at start-up; "-dirty" if there were uncommitted changes)
echo "$(git -C "$ROOT" rev-parse --short HEAD)$(git -C "$ROOT" diff --quiet HEAD -- modules main.py config.yaml assets || echo -dirty)" > "$PKG/BUILD_COMMIT"
cp "$ROOT/packaging/icons/kael.icns" "$STAGE/icons/kael.icns"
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
mkdir -p "$ROOT/packaging/wheels"
for spec in rumps==0.4.0 proxy_tools==0.1.0; do
  ls "$ROOT/packaging/wheels/${spec%%==*}"-*.whl >/dev/null 2>&1 ||
    "$ROOT/.venv-build/bin/python" -m pip wheel -q --no-deps -w "$ROOT/packaging/wheels" "$spec"
done
# kokoro-onnx 0.6.1 says it needs Python < 3.14 but works on 3.14 (tested 4 Dec), so its wheel is
# repacked once with that limit removed.
if ! ls "$ROOT"/packaging/wheels/kokoro_onnx-*.whl >/dev/null 2>&1; then
  KW="$(mktemp -d)"
  "$ROOT/.venv-build/bin/python" -m pip install -q wheel
  "$ROOT/.venv-build/bin/python" -m pip download -q kokoro-onnx==0.6.1 --no-deps --python-version 3.13 --only-binary=:all: -d "$KW"
  "$ROOT/.venv-build/bin/python" -m wheel unpack -d "$KW" "$KW"/kokoro_onnx-0.6.1-*.whl
  sed -i '' 's/^Requires-Python: <3.14,>=3.10/Requires-Python: >=3.10/' "$KW"/kokoro_onnx-0.6.1/*.dist-info/METADATA
  "$ROOT/.venv-build/bin/python" -m wheel pack -d "$ROOT/packaging/wheels" "$KW/kokoro_onnx-0.6.1"
fi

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
project_name = "kael"
bundle = "local.kael"
version = "0.1.0"
license = "LicenseRef-Personal-Use"

[tool.briefcase.app.kael]
formal_name = "KAEL"
description = "KAEL: a private voice assistant. Say Hello Kael or use push-to-talk."
sources = ["src/kael"]
icon = "icons/kael"
requirement_installer_args = ["--no-deps"]
requires = [
$REQS
]
permission.microphone = "KAEL listens for “Hello Kael” and your questions. Audio stays on this Mac and is never saved."

[tool.briefcase.app.kael.macOS]
universal_build = false
min_os_version = "14.0"   # mlx and onnxruntime need macOS 14+
info."LSUIElement" = true
info."NSAppleEventsUsageDescription" = "KAEL asks before it controls other apps (for example to create a note), and only when you have turned on Mac actions."
EOF
[[ -f "$STAGE/LICENSE" ]] || echo "Personal use." > "$STAGE/LICENSE"

cd "$STAGE"
echo "› Creating / updating the app (first run downloads Python and the packages)"
if [[ ! -d "$STAGE/build/kael/macos/app" ]]; then
  "$BRIEFCASE" create macOS app --no-input
else
  "$BRIEFCASE" update macOS app -r --no-input
fi
echo "› Building (Briefcase ad-hoc signs the app as part of the build)"
"$BRIEFCASE" build macOS app --no-input

APP="$(find "$STAGE/build/kael/macos/app" -maxdepth 1 -name '*.app' | head -1)"
echo "› Installing to /Applications"
pkill -f "/Applications/KAEL.app/Contents/MacOS/" 2>/dev/null || true
pkill -f "/Applications/Voice Assistant.app/Contents/MacOS/" 2>/dev/null || true
rm -rf "/Applications/KAEL.app" "/Applications/Voice Assistant.app"   # the old name is replaced by KAEL
ditto "$APP" "/Applications/KAEL.app"
if ! codesign --verify --deep --strict "/Applications/KAEL.app" 2>/dev/null; then
  echo "› Ad-hoc signing"
  codesign --force --deep --sign - "/Applications/KAEL.app"
fi
codesign -dv "/Applications/KAEL.app" 2>&1 | grep -E "Signature|Identifier"
du -sh "/Applications/KAEL.app"
# Unregister the build copy so macOS always opens the installed one (same bundle id).
/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister -u "$APP" >/dev/null 2>&1 || true
# Point "Open at Login" at the renamed app if it was on.
PLIST="$HOME/Library/LaunchAgents/local.voiceassistant.login.plist"
[[ -f "$PLIST" ]] && /usr/bin/sed -i '' 's|/Applications/Voice Assistant.app|/Applications/KAEL.app|' "$PLIST"
echo "Done. Open it from Applications, or: open '/Applications/KAEL.app'"
