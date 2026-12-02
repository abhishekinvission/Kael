"""Time-to-first-spoken-phrase for the local model, English vs Hindi/Hinglish.
usage: .venv/bin/python scripts/bench_llm.py [model]"""
import os, sys, time, statistics
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from modules.config import load_config
from modules.llm import LocalLLM
from modules.tts import split_sentences

QS = [("en", "What is the capital of Italy?"), ("en", "Give me one tip to sleep better."),
      ("en", "How many legs does a spider have?"), ("en", "Why is the sky blue?"),
      ("en", "Suggest a quick healthy breakfast."),
      ("hi", "आज मुझे थोड़ा थकान लग रही है, क्या करूँ?"), ("hi", "भारत की राजधानी क्या है?"),
      ("hi", "मुझे एक अच्छी किताब सुझाओ।"), ("hi", "Mujhe kal subah jaldi uthna hai, koi tip do."),
      ("hi", "Chai ya coffee, kya better hai?")]
cfg = load_config()
if len(sys.argv) > 1:
    cfg["llm"]["local_model"] = sys.argv[1]
llm = LocalLLM(cfg); llm.check()
t = time.time(); llm.client.generate(model=llm.model, prompt="", keep_alive="10m", options={"num_ctx": llm.options["num_ctx"]})
print(f"model {llm.model}: load {time.time()-t:.1f}s")
res = {"en": [], "hi": []}
for lang, q in QS:
    llm.history.clear()
    t = time.time(); first = None; parts = []
    for s in split_sentences(llm.stream_answer(q, lang)):
        if first is None: first = time.time() - t
        parts.append(s)
    res[lang].append(first)
    print(f"[{lang}] first {first:.2f}s total {time.time()-t:.2f}s | {q} -> {' '.join(parts)[:90]}")
for lang in res:
    print(f"{lang}: median first phrase {statistics.median(res[lang]):.2f}s, worst {max(res[lang]):.2f}s")
os.system("ollama ps | tail -n +2")
