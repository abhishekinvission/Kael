import sys, torch, soundfile as sf, warnings; warnings.filterwarnings("ignore")
import torchaudio
torchaudio.load = lambda p, *a, **k: (lambda x: (torch.from_numpy(x[0].T.copy()), x[1]))(sf.read(p, dtype="float32", always_2d=True))
torchaudio.save = lambda path, wav, sample_rate=24000, **k: sf.write(path, wav.squeeze(0).numpy(), sample_rate)
from texts import HI, EN
from en2deva import convert
from transformers import AutoModel
m = AutoModel.from_pretrained("dhvaani", trust_remote_code=True).to("mps").eval()
S = [EN, "Good morning! You have three meetings and a dentist appointment today.", "The weather is clear tonight, take a light jacket.",
     "I set a timer for twenty minutes. Your laptop battery is at fifteen percent.", "Should I play some music while you work on the presentation?",
     "Your flight to Mumbai leaves on Saturday morning at seven thirty.", "I couldn't find that file, but I can open your Documents folder."]
for i, t in enumerate(S):
    print(convert(t))
    for tag, txt in (("plain", t), ("fixed", convert(t))):
        a = m.synthesize(text=txt, prompt_wav="out/parler_hi.wav", prompt_text=HI, num_step=8); sf.write(f"out/p3_{i}_{tag}.wav", a, m.sampling_rate)
