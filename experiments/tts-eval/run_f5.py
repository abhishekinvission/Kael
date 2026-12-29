import time, resource, torch, numpy as np, soundfile as sf, warnings; warnings.filterwarnings("ignore")
from texts import EN, HI, HIN
import torchaudio
def _load(path, *a, **k):
    x, sr = sf.read(path, dtype="float32", always_2d=True)
    return torch.from_numpy(x.T.copy()), sr
torchaudio.load = _load
from safetensors.torch import load_file
from f5_tts.infer.utils_infer import infer_process, load_model, load_vocoder, preprocess_ref_audio_text
from f5_tts.model import DiT
dev = "mps" if torch.backends.mps.is_available() else "cpu"
t = time.time()
voc = load_vocoder(vocoder_name="vocos", is_local=False, device=dev)
ema = load_model(DiT, dict(dim=1024, depth=22, heads=16, ff_mult=2, text_dim=512, conv_layers=4),
                 mel_spec_type="vocos", vocab_file="indicf5/checkpoints/vocab.txt", device=dev)
sd = load_file("indicf5/model.safetensors")
sd = {k[len("ema_model._orig_mod."):]: v for k, v in sd.items() if k.startswith("ema_model._orig_mod.")}
missing, unexpected = ema.load_state_dict(sd, strict=False); print("missing", len(missing), "unexpected", len(unexpected))
ema.to(dev); print("load", round(time.time() - t, 1), dev)
ref_audio, ref_text = preprocess_ref_audio_text("out/parler_hi.wav", HI)
for name, text in [("en", EN), ("hinglish", HIN), ("hinglish_again", HIN)]:
    t = time.time()
    a, sr, _ = infer_process(ref_audio, ref_text, text, ema, voc, mel_spec_type="vocos", speed=1.0, device=dev)
    dt = time.time() - t; sf.write(f"out/indicf5_{name}.wav", a, sr); print(name, f"{dt:.1f}s for {len(a)/sr:.1f}s audio")
print("peak RSS GB", round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 2**30, 2))
