from mlx_lm import load, generate
from mlx_lm.sample_utils import make_sampler
SYS = "You are KAEL, a warm, male voice assistant and friend. Keep replies to 1-3 short spoken sentences."
Q = ["क्या तुम आज बिज़ी हो?", "मुझे पढ़ाई में मन नहीं लग रहा", "I feel lazy today, any tips?", "bhai weekend pe kya karein"]
for name, adapter in [("base", None), ("trained", "adapters/q8_200")]:
    m, t = load("mlx-community/Qwen3-8B-4bit", adapter_path=adapter)
    print("==", name)
    for q in Q:
        p = t.apply_chat_template([{"role": "system", "content": SYS}, {"role": "user", "content": q}], add_generation_prompt=True, tokenize=False, enable_thinking=False)
        print(" ", q, "->", generate(m, t, p, max_tokens=90, sampler=make_sampler(temp=0.0)).strip().replace("\n", " "))
