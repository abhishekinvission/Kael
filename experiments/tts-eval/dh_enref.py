import torch, soundfile as sf, warnings; warnings.filterwarnings("ignore")
import torchaudio
torchaudio.load = lambda p, *a, **k: (lambda x: (torch.from_numpy(x[0].T.copy()), x[1]))(sf.read(p, dtype="float32", always_2d=True))
torchaudio.save = lambda path, wav, sample_rate=24000, **k: sf.write(path, wav.squeeze(0).numpy(), sample_rate)
from texts import EN
from transformers import AutoModel
m = AutoModel.from_pretrained("dhvaani", trust_remote_code=True).to("mps").eval()
T = "Your dentist appointment is at four, and you should leave by three. George called, and the gym closes at nine."
for tag, ref in (("parler", "out/parler_en.wav"), ("chatter", "out/chatterbox_en.wav")):
    a = m.synthesize(text=T, prompt_wav=ref, prompt_text=EN, num_step=8); sf.write(f"out/q_{tag}.wav", a, m.sampling_rate)
print("ok")
