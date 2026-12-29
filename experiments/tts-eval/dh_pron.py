import time, sys, torch, soundfile as sf, warnings; warnings.filterwarnings("ignore")
sys.path.insert(0, "dhvaani")
import torchaudio
torchaudio.load = lambda p, *a, **k: (lambda x: (torch.from_numpy(x[0].T.copy()), x[1]))(sf.read(p, dtype="float32", always_2d=True))
torchaudio.save = lambda path, wav, sample_rate=24000, **k: sf.write(path, wav.squeeze(0).numpy(), sample_rate)
from texts import HI
from transformers import AutoModel
m = AutoModel.from_pretrained("dhvaani", trust_remote_code=True).to("mps").eval()
tests = {
  "a_plain": "Want me to set a reminder for the gym?",
  "b_respell": "Want me to set a reminder for the jim?",
  "c_deva_word": "Want me to set a reminder for the जिम?",
  "d_deva_all": "वॉन्ट मी टू सेट अ रिमाइंडर फॉर द जिम?",
  "e_hinglish": "जिम जाने का टाइम हो गया है, मैं तुम्हें रिमाइंडर भेज दूँगा।",
}
for k, t in tests.items():
    a = m.synthesize(text=t, prompt_wav="out/parler_hi.wav", prompt_text=HI, num_step=8); sf.write(f"out/pron_{k}.wav", a, m.sampling_rate)
print("ok")
