import time, resource, torch, soundfile as sf, warnings; warnings.filterwarnings("ignore")
from texts import EN, HI, HIN
from parler_tts import ParlerTTSForConditionalGeneration
from transformers import AutoTokenizer
dev = "mps" if torch.backends.mps.is_available() else "cpu"
R = "ai4bharat/indic-parler-tts"
t = time.time()
model = ParlerTTSForConditionalGeneration.from_pretrained(R, torch_dtype=torch.float32).to(dev)
tok = AutoTokenizer.from_pretrained(R); dtok = AutoTokenizer.from_pretrained(model.config.text_encoder._name_or_path)
print("load", round(time.time() - t, 1))
desc = {"en": "Rohit speaks in a calm, warm, conversational tone at a moderate pace with a close, clear recording and no background noise.",
        "hi": "Rohit speaks in a calm, warm, friendly conversational tone at a moderate pace with a close, clear recording and no background noise."}
for name, text, d in [("en", EN, desc["en"]), ("hi", HI, desc["hi"]), ("hinglish", HIN, desc["hi"])]:
    torch.manual_seed(0)
    di = dtok(d, return_tensors="pt").to(dev); pi = tok(text, return_tensors="pt").to(dev)
    t = time.time()
    gen = model.generate(input_ids=di.input_ids, attention_mask=di.attention_mask, prompt_input_ids=pi.input_ids, prompt_attention_mask=pi.attention_mask)
    a = gen.cpu().numpy().squeeze(); dt = time.time() - t
    sf.write(f"out/parler_{name}.wav", a, model.config.sampling_rate); print(name, f"{dt:.1f}s for {len(a)/model.config.sampling_rate:.1f}s audio")
print("peak RSS GB", round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 2**30, 2))
