"""Ask KAEL's brain a few questions (no mic, no speaker) to check personality, memory and offline honesty.
usage: .venv/bin/python scripts/demo_brain.py [model]"""
import os, sys, tempfile, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from modules.config import load_config
from modules.llm import LocalLLM
from modules.memory import Memory
from modules.tts import split_sentences
cfg = load_config()
if len(sys.argv) > 1: cfg["llm"]["local_model"] = sys.argv[1]
llm = LocalLLM(cfg); mem = Memory(os.path.join(tempfile.mkdtemp(), "demo.db"))
llm.client.generate(model=llm.model, prompt="", keep_alive="10m", options={"num_ctx": llm.options["num_ctx"]})
def ask(text, lang="en"):
    cmd = mem.handle_command(text, lang)
    if cmd: print(f"YOU: {text}\nKAEL (memory): {cmd.reply}\n"); return
    t = time.time(); first = None; out = []
    for s in split_sentences(llm.stream_answer(text, lang, mem.context_for(text))):
        first = first or time.time() - t; out.append(s)
    ans = " ".join(out); mem.add_turn(text, ans, lang)
    print(f"YOU: {text}\nKAEL ({first:.1f}s to first phrase): {ans}\n")
ask("My name is Sam")
ask("Remember that I am a product designer and I love masala chai")
ask("Hey, I'm feeling a bit stressed about a client deadline. Any advice?")
ask("What's my name and what do I do?")
ask("What's the latest news today?")
ask("What day is it today?")
ask("यार आज मूड थोड़ा खराब है, कुछ बात करो", "hi")
ask("Chai ya coffee, tum kya suggest karoge?", "hi")
