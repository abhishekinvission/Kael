import time, sys, torch, soundfile as sf, warnings; warnings.filterwarnings("ignore")
sys.path.insert(0, "dhvaani")
import torchaudio
torchaudio.load = lambda p, *a, **k: (lambda x: (torch.from_numpy(x[0].T.copy()), x[1]))(sf.read(p, dtype="float32", always_2d=True))
torchaudio.save = lambda path, wav, sample_rate=24000, **k: sf.write(path, wav.squeeze(0).numpy(), sample_rate)
from texts import HI, HIN
from transformers import AutoModel
m = AutoModel.from_pretrained("dhvaani", trust_remote_code=True).to("mps").eval()
short = "भाई, तुम्हारी मीटिंग पाँच बजे है।"
m.synthesize(text=short, prompt_wav="out/parler_hi.wav", prompt_text=HI, num_step=8)   # warm-up
for steps in (4, 8, 16):
    for txt in (short, HIN):
        t = time.time(); a = m.synthesize(text=txt, prompt_wav="out/parler_hi.wav", prompt_text=HI, num_step=steps)
        print(steps, f"{time.time()-t:.2f}s for {len(a)/m.sampling_rate:.1f}s audio")
        if steps == 8 and txt == HIN: sf.write("out/dhvaani8_hinglish.wav", a, m.sampling_rate)
from texts import EN
for steps in (8, 4):
    for name, txt in [("en", EN), ("hi", HI), ("hinglish", HIN)]:
        a = m.synthesize(text=txt, prompt_wav="out/parler_hi.wav", prompt_text=HI, num_step=steps)
        sf.write(f"out/dh{steps}_{name}.wav", a, m.sampling_rate)
print("saved")
