#!/bin/zsh
# Downloads KAEL's voices and wake-word models into voices/ and models/ (not stored in git).
# Male voices only. Re-run safely: finished files are skipped, broken downloads resume.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
mkdir -p "$ROOT/voices" "$ROOT/models"
export SSL_CERT_FILE="$("$ROOT/.venv/bin/python" -c 'import certifi; print(certifi.where())')"

HF="https://huggingface.co/rhasspy/piper-voices/resolve/main"
for spec in en/en_US/john/medium/en_US-john-medium en/en_US/joe/medium/en_US-joe-medium \
            hi/hi_IN/pratham/medium/hi_IN-pratham-medium hi/hi_IN/rohan/medium/hi_IN-rohan-medium \
            te/te_IN/venkatesh/medium/te_IN-venkatesh-medium; do
  name="${spec:t}"
  for ext in onnx onnx.json; do
    [[ -s "$ROOT/voices/$name.$ext" ]] && continue
    echo "› $name.$ext"
    curl -sSL --retry 8 --retry-all-errors -C - -o "$ROOT/voices/$name.$ext" "$HF/$spec.$ext"
  done
done

# English: Kokoro-82M (Apache-2.0), voice am_michael. Chosen by ear on 4 Dec.
KO="https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0"
mkdir -p "$ROOT/voices/kokoro"
for f in kokoro-v1.0.fp16.onnx voices-v1.0.bin; do
  [[ -s "$ROOT/voices/kokoro/$f" ]] && continue
  echo "› $f"
  curl -sSL --retry 8 --retry-all-errors -C - -o "$ROOT/voices/kokoro/$f" "$KO/$f"
done
# Hindi/Hinglish voice DhVaani needs its own Python + PyTorch: run scripts/setup_dhvaani.sh

# Tamil and Punjabi: Meta MMS voices (CC-BY-NC 4.0, personal use), converted to ONNX.
if [[ ! -s "$ROOT/voices/mms-tam/model.onnx" || ! -s "$ROOT/voices/mms-pan/model.onnx" ]]; then
  echo "› Tamil and Punjabi voices (needs: .venv/bin/pip install transformers onnx)"
  "$ROOT/.venv/bin/python" "$ROOT/scripts/export_mms_voices.py"
fi

# Silero VAD (MIT): end-of-speech detection
mkdir -p "$ROOT/models/silero"
[[ -s "$ROOT/models/silero/silero_vad.onnx" ]] || curl -sSL --retry 8 -o "$ROOT/models/silero/silero_vad.onnx" \
  "https://github.com/snakers4/silero-vad/raw/master/src/silero_vad/data/silero_vad.onnx"

# openWakeWord's shared audio-feature models ("Hello Kael" itself ships in assets/wakeword/)
"$ROOT/.venv/bin/python" - <<EOF
import openwakeword, openwakeword.utils as u
for m in openwakeword.FEATURE_MODELS.values():
    u.download_file(m["download_url"].replace(".tflite", ".onnx"), "$ROOT/models/openwakeword")
EOF
echo "Done."
