#!/bin/zsh
# Installs the DhVaani Hindi/Hinglish voice (free, Apache-2.0, ARTPARK-IISc) for KAEL.
# It needs PyTorch, which KAEL.app leaves out, so it gets its own small Python environment in
#   ~/Library/Application Support/KAEL/dhvaani/
# and KAEL talks to it through a helper process (modules/dhvaani_worker.py).
# Needs: uv (brew install uv) and a Hugging Face login that has accepted the model's terms
# (https://huggingface.co/ARTPARK-IISc/DhVaani-0.5). Everything runs offline after this.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
HOME_DIR="$HOME/Library/Application Support/KAEL/dhvaani"
LOCAL_COPY="$ROOT/training/tts-eval/dhvaani"          # model folder from the voice tests, if present
mkdir -p "$HOME_DIR/hf"

echo "› Python environment"
[[ -x "$HOME_DIR/venv/bin/python" ]] || uv venv --python 3.11 "$HOME_DIR/venv"
uv pip install --python "$HOME_DIR/venv/bin/python" \
  torch==2.15.0 torchaudio==2.11.1 numpy==2.4.6 soundfile==0.14.0 safetensors==0.8.0 einops==0.8.2 \
  vocos==0.1.0 encodec==0.1.1 scipy==1.17.1 pydub==0.25.1 tensorboard==2.22.0 huggingface_hub

echo "› Model"
if [[ ! -f "$HOME_DIR/model/model.safetensors" ]]; then
  if [[ -f "$LOCAL_COPY/model.safetensors" ]]; then
    rsync -a --exclude samples --exclude .cache "$LOCAL_COPY/" "$HOME_DIR/model/"
  else
    HF_HOME="$HOME/.cache/huggingface" "$HOME_DIR/venv/bin/python" -c \
      "from huggingface_hub import snapshot_download as s; s('ARTPARK-IISc/DhVaani-0.5', local_dir='$HOME_DIR/model')"
  fi
fi

echo "› Vocoder (charactr/vocos-mel-24khz, MIT)"
HF_HOME="$HOME_DIR/hf" "$HOME_DIR/venv/bin/python" -c \
  "from huggingface_hub import snapshot_download as s; s('charactr/vocos-mel-24khz')" >/dev/null

echo "› Reference voice"
cp "$ROOT/assets/dhvaani/ref.wav" "$HOME_DIR/ref.wav"
cp "$ROOT/assets/dhvaani/ref.txt" "$HOME_DIR/ref.txt"

echo "› Test"
printf '%s\n' '{"text": "नमस्ते, मैं तैयार हूँ।"}' | HF_HUB_OFFLINE=1 \
  "$HOME_DIR/venv/bin/python" "$ROOT/modules/dhvaani_worker.py" "$HOME_DIR" 2>/dev/null | head -c 40 | head -1
echo "✓ DhVaani ready in $HOME_DIR"
