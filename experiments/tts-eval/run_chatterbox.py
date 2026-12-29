import time, resource, torch, soundfile as sf
from texts import EN, HI, HIN
_tl = torch.load
torch.load = lambda *a, **k: _tl(*a, **{**k, "map_location": torch.device("cpu")})
import perth
if perth.PerthImplicitWatermarker is None: perth.PerthImplicitWatermarker = perth.DummyWatermarker
from chatterbox.mtl_tts import ChatterboxMultilingualTTS
dev = torch.device("mps" if torch.backends.mps.is_available() else "cpu")
t = time.time(); m = ChatterboxMultilingualTTS.from_pretrained(dev); print("load", round(time.time()-t,1))
REF = "../tts/ab/"
for name, text, lang, ref in [("en", EN, "en", REF+"EN Kokoro am_onyx.wav"), ("hi", HI, "hi", REF+"HI Kokoro hm_omega.wav"), ("hinglish", HIN, "hi", REF+"HI Kokoro hm_omega.wav")]:
    t = time.time(); wav = m.generate(text, language_id=lang, audio_prompt_path=ref, cfg_weight=0.5, exaggeration=0.5)
    dt = time.time()-t; a = wav.squeeze().cpu().numpy(); sf.write(f"out/chatterbox_{name}.wav", a, m.sr)
    print(name, f"{dt:.1f}s for {len(a)/m.sr:.1f}s audio")
print("peak RSS GB", round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/2**30,2))
