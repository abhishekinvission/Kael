import time, resource, sys, torch, soundfile as sf, warnings; warnings.filterwarnings("ignore")
sys.path.insert(0, "dhvaani")
from texts import EN, HI, HIN
import torchaudio
def _load(path, *a, **k):
    x, sr = sf.read(path, dtype="float32", always_2d=True)
    return torch.from_numpy(x.T.copy()), sr
torchaudio.load = _load
torchaudio.save = lambda path, wav, sample_rate=24000, **k: sf.write(path, wav.squeeze(0).numpy() if wav.dim() > 1 else wav.numpy(), sample_rate)
from transformers import AutoModel
dev = "mps" if torch.backends.mps.is_available() else "cpu"
t = time.time()
try:
    model = AutoModel.from_pretrained("dhvaani", trust_remote_code=True).to(dev).eval()
except Exception as e:
    print("mps failed, cpu:", e); dev = "cpu"; model = AutoModel.from_pretrained("dhvaani", trust_remote_code=True).eval()
print("load", round(time.time() - t, 1), dev)
ref, ref_text = "out/parler_hi.wav", HI
for steps in (8, 16):
    for name, text in [("en", EN), ("hi", HI), ("hinglish", HIN)]:
        if name == "hi": continue   # the reference itself says HI
        t = time.time()
        a = model.synthesize(text=text, prompt_wav=ref, prompt_text=ref_text, num_step=steps)
        dt = time.time() - t; sf.write(f"out/dhvaani{steps}_{name}.wav", a, model.sampling_rate)
        print(steps, name, f"{dt:.1f}s for {len(a)/model.sampling_rate:.1f}s audio")
print("peak RSS GB", round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 2**30, 2))
