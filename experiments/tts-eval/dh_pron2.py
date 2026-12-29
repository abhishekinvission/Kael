import sys, torch, soundfile as sf, warnings; warnings.filterwarnings("ignore")
sys.path.insert(0, "dhvaani")
import torchaudio
torchaudio.load = lambda p, *a, **k: (lambda x: (torch.from_numpy(x[0].T.copy()), x[1]))(sf.read(p, dtype="float32", always_2d=True))
torchaudio.save = lambda path, wav, sample_rate=24000, **k: sf.write(path, wav.squeeze(0).numpy(), sample_rate)
from texts import HI, EN, HIN
from en2deva import convert
from transformers import AutoModel
m = AutoModel.from_pretrained("dhvaani", trust_remote_code=True).to("mps").eval()
S = [EN, "Your meeting with George is at four, and the gym closes at nine.", "I opened Chrome and YouTube for you.",
     "The weather is clear tonight, take a light jacket.", "Good morning! You have three meetings and a dentist appointment today."]
for i, t in enumerate(S):
    for tag, txt in (("plain", t), ("fixed", convert(t))):
        a = m.synthesize(text=txt, prompt_wav="out/parler_hi.wav", prompt_text=HI, num_step=8); sf.write(f"out/p2_{i}_{tag}.wav", a, m.sampling_rate)
print("ok")
