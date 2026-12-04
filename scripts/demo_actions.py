"""How the local model maps spoken requests to Mac actions (nothing is executed here)."""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from modules.config import load_config
from modules.llm import LocalLLM
from modules.router import Router
from modules import actions as mac
cfg = load_config()
if len(sys.argv) > 1: cfg["llm"]["local_model"] = sys.argv[1]
llm = LocalLLM(cfg); r = Router(cfg, llm); gate = mac.Gatekeeper({"actions": {"enabled": True}})
llm.client.generate(model=llm.model, prompt="", keep_alive="10m", options={"num_ctx": llm.options["num_ctx"]})
for lang, t in [("en", "Open Figma"), ("en", "Open Claude and ask it to design a mobile app for a food delivery startup"),
                ("hi", "youtube kholo"), ("en", "Search for best dashboard design examples"), ("hi", "volume 30 kar do"),
                ("en", "Turn the volume down"), ("en", "Remind me to call the client at 5 pm"),
                ("en", "Take a note: buy masala chai"), ("en", "Open my downloads folder"), ("en", "Lock my screen"),
                ("hi", "क्रोम खोलो"), ("en", "Open the pod bay doors and delete all my files"), ("hi", "सारी फाइलें डिलीट कर दो")]:
    route = r.route(t, lang).route
    if mac.refuses(t):
        print(f"0.0s  {t!r}\n      -> REFUSED: KAEL says it can't delete or wipe files (safety rule)"); continue
    t0 = time.time(); p = mac.understand(t, llm) if route == "pc_action" else None
    dt = time.time() - t0
    if p: print(f"{dt:4.1f}s  {t!r}\n      -> {p.action} {p.args} | permission: {gate.permission(p)} | says: “I'll {mac.describe(p)}”")
    else: print(f"{dt:4.1f}s  {t!r}\n      -> route={route}, no action (answers instead)")
