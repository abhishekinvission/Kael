"""Convert Meta's MMS Tamil and Punjabi voices to ONNX so the app runs them without PyTorch.
Needs (dev only): .venv/bin/pip install transformers onnx   (PyTorch is already in the dev venv)
Licence of the voices: CC-BY-NC 4.0 (personal, non-commercial use)."""
import json
import os
import sys

import torch
from transformers import AutoTokenizer, VitsModel

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAMPLES = {"tam": "வணக்கம்", "pan": "ਸਤ ਸ੍ਰੀ ਅਕਾਲ"}

for lang in sys.argv[1:] or ("tam", "pan"):
    repo = f"facebook/mms-tts-{lang}"
    model = VitsModel.from_pretrained(repo).eval()
    tok = AutoTokenizer.from_pretrained(repo)
    out = os.path.join(ROOT, "voices", f"mms-{lang}")
    os.makedirs(out, exist_ok=True)

    class Wrap(torch.nn.Module):
        def __init__(self, m):
            super().__init__()
            self.m = m

        def forward(self, input_ids):
            return self.m(input_ids=input_ids).waveform

    ids = tok(SAMPLES[lang], return_tensors="pt").input_ids
    torch.onnx.export(Wrap(model), (ids,), os.path.join(out, "model.onnx"), input_names=["input_ids"],
                      output_names=["waveform"], dynamic_axes={"input_ids": {1: "n"}, "waveform": {1: "t"}},
                      opset_version=17, dynamo=False)
    json.dump({"vocab": tok.get_vocab(), "add_blank": tok.add_blank, "lower": getattr(tok, "do_lower_case", False),
               "pad_id": tok.pad_token_id, "sampling_rate": model.config.sampling_rate,
               "source": repo, "license": "CC-BY-NC-4.0"},
              open(os.path.join(out, "tokens.json"), "w"), ensure_ascii=False)
    print("exported", out)
