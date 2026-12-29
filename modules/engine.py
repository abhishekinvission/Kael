"""The assistant engine: wake word / hotkey -> record -> transcribe -> route -> answer -> speak.

Used by both front ends (Terminal and the menu-bar app). Everything runs on background threads;
front ends read `state`, `last_transcript`, `last_answer`, `level`, `message` and `ready`.
"""
from __future__ import annotations

import re
import threading
import time
from typing import Callable

from modules.audio import MicError, Recorder, check_microphone, default_input_id, other_mic_users, play_chime
from modules.hotkey import PushToTalk, input_monitoring_status
from modules.llm import LocalLLM, OllamaNotRunning, masculine
from modules.memory import Memory
from modules.news import News, is_news_request
from modules import actions as mac
from modules import claude_bridge
from modules.router import Router
from modules.stt import STT
from modules.tts import TTS, split_sentences
from modules.ui_guard import Blocked
from modules.wakeword import WakeWord

STATES = ("starting", "idle", "listening", "thinking", "speaking", "error")


class Assistant:
    def __init__(self, cfg: dict, log: Callable[[str], None] = print):
        self.cfg = cfg
        self.log = log
        self.state = "starting"
        self.message = "Starting…"          # short status line for the UI
        self.last_transcript = ""
        self.last_language = ""
        self.last_answer = ""
        self.last_route = ""
        self.level = 0.0                      # mic level 0..1 while listening
        self.ready = threading.Event()
        self.busy = threading.Lock()
        self.pressed_at = 0.0
        self.tap_threshold = float(cfg["audio"]["tap_threshold_s"])
        self.recorder: Recorder | None = None
        self.stt: STT | None = None
        self.llm: LocalLLM | None = None
        self.router: Router | None = None
        self.tts: TTS | None = None
        self.wake: WakeWord | None = None
        self.hotkey: PushToTalk | None = None
        self.mic_name = ""
        self.hotkey_ok = True
        self._stopping = False
        self.in_conversation = False
        self.tasks: list = []      # background Claude tasks
        self.call_mode = False     # another app (Teams, Zoom…) is using the mic: KAEL stays silent
        self.call_app = ""
        self._pending: list = []   # announcements held back during a call
        phrases = (cfg.get("wakeword") or {}).get("strip_phrases") or []
        self._strip = re.compile(r"^[\W_]*(" + "|".join(re.escape(p) for p in phrases) + r")[\W_]*",
                                 re.IGNORECASE) if phrases else None

    # ---------------------------------------------------------------- lifecycle
    def start(self) -> None:
        """Load everything. Slow (a few seconds): call from a background thread in the UI."""
        cfg = self.cfg
        try:
            from modules import paths as _p
            build = (_p.project_root() / "BUILD_COMMIT")
            self.log(f"KAEL build {build.read_text().strip() if build.exists() else 'dev (not packaged)'}")
        except Exception:
            pass
        try:
            self.mic_name = check_microphone()
            self.log(f"Microphone: {self.mic_name}")
            self.recorder = Recorder(cfg)
            self.recorder.add_listener(self._meter)
            self.recorder.open()
        except MicError as e:
            self._fail(str(e))
            return
        self.tts = TTS(cfg)
        self.memory = Memory() if (cfg.get("memory") or {}).get("enabled", True) else None
        self.llm = LocalLLM(cfg)
        if self.memory:
            self.memory.enable_learning(self.llm, cfg, busy=lambda: self.state in ("listening", "thinking", "speaking", "starting"),
                                        log=self.log)
        self.router = Router(cfg, self.llm)
        self.gate = mac.Gatekeeper(cfg)
        self.news = News(cfg)
        from modules.outbox import Outbox
        self.outbox = Outbox()
        try:
            self.llm.check()
            self.llm.warm()
            if self.memory:
                self.memory.warm()
            self.log(f"Local model: {self.llm.model} (unloads after {self.llm.keep_alive} idle)")
        except OllamaNotRunning as e:
            self.log(f"⚠️  {e}")
            self.message = str(e)
        self.message = "Loading speech model…"
        self.stt = STT(cfg)
        self.log(f"Speech model ready in {self.stt.warm_up():.1f}s")

        self.hotkey = PushToTalk(cfg["hotkey"]["combo"], self.on_press, self.on_release)
        self.hotkey.start()
        self.hotkey_ok = input_monitoring_status() != "denied"
        if not self.hotkey_ok:
            self.log("⚠️  macOS is blocking the hotkey: allow Input Monitoring for this app.")
        ww = cfg.get("wakeword") or {}
        if ww.get("enabled"):
            try:
                self.wake = WakeWord(cfg, self.on_wake)
                self.recorder.add_listener(self.wake.feed)
                self.wake.start()
                self.log(f"Wake word: {self.wake.name} (threshold {self.wake.threshold})")
            except Exception as e:
                self.log(f"⚠️  Wake word is off: {e}")
        self.state = "idle"
        self.message = self.ready_hint()
        self.ready.set()
        threading.Thread(target=self._watchdog, daemon=True, name="audio-watchdog").start()
        threading.Thread(target=self._call_guard, daemon=True, name="call-guard").start()

    def _call_guard(self) -> None:
        """While another app uses the mic (a call), KAEL closes its own mic, stops listening for the
        wake word and doesn't speak. It resumes 3 s after the other app lets go of the mic."""
        quiet_since = None
        while not self._stopping:
            time.sleep(1.0)
            users = other_mic_users()
            if users and not self.call_mode:
                self._enter_call_mode(users[0])
                quiet_since = None
            elif not users and self.call_mode:
                quiet_since = quiet_since or time.monotonic()
                if time.monotonic() - quiet_since >= 3:
                    self._leave_call_mode()
                    quiet_since = None
            elif users:
                quiet_since = None

    def _enter_call_mode(self, app: str) -> None:
        self.call_mode, self.call_app = True, app
        self.log(f"📵 {app} is using the microphone: KAEL is paused (mic closed, no speaking)")
        if self.wake:
            self.wake.pause()
        if self.tts:
            self.tts.stop()
        self.recorder.stop("cancelled")
        self.recorder.close()
        self.state, self.message = "paused", f"Paused while {app} uses the mic"

    def _leave_call_mode(self) -> None:
        self.log(f"🎙  {self.call_app} released the microphone: KAEL is listening again")
        try:
            self.recorder.reopen()
        except Exception as e:
            self._fail(f"I couldn't reopen the microphone after the call ({e}).")
            return
        self.call_mode, self.call_app = False, ""
        if self.wake:
            self.wake.resume()
        self.state, self.message = "idle", self.ready_hint()
        pending, self._pending = self._pending, []
        for text, lang in pending:
            self.announce(text, lang)

    def _watchdog(self) -> None:
        """Keep the mic alive: after sleep/wake or a mic being plugged in or out, CoreAudio can stop
        sending audio to an open stream. If that happens, reopen it on the current default mic."""
        default = default_input_id()
        while not self._stopping:
            time.sleep(2.0)
            if self.call_mode:
                continue
            now = default_input_id()
            if now != default and now > 0 and not self.busy.locked():
                default = now
                self.recover_audio("default microphone changed")
            elif self.recorder.stalled():
                self.recover_audio("microphone stopped sending audio")
                default = default_input_id()

    def recover_audio(self, why: str = "") -> None:
        if self.busy.locked():
            self.recorder.stop("cancelled")  # end a recording that can't receive audio any more
        for attempt in range(5):
            try:
                name = self.recorder.reopen()
                self.mic_name = name
                if self.wake:
                    self.wake.resume()
                self.log(f"🔄 microphone reconnected ({why}): {name}")
                if self.state == "error":
                    self.state, self.message = "idle", self.ready_hint()
                return
            except Exception as e:
                self.log(f"⚠️  reconnecting the microphone failed ({e}); retrying")
                time.sleep(1.5 * (attempt + 1))
        self._fail("I lost the microphone. Check it's connected, then choose Restart from the menu.")

    def ready_hint(self) -> str:
        combo = pretty_combo(self.cfg["hotkey"]["combo"])
        phrase = (self.cfg.get("wakeword") or {}).get("phrase", "Hello Kael")
        return f'Say "{phrase}" or press {combo}' if self.wake else f"Press {combo} to talk"

    def stop(self) -> None:
        self._stopping = True
        if self.tts:
            self.tts.stop()
        if self.recorder:
            self.recorder.stop("cancelled")
        if self.hotkey:
            self.hotkey.stop()
        if self.wake:
            self.wake.stop()
        if self.recorder:
            self.recorder.close()

    def _fail(self, msg: str) -> None:
        self.state = "error"
        self.message = msg
        self.log(f"⚠️  {msg}")

    def _meter(self, pcm: bytes) -> None:
        if self.state == "listening":
            import numpy as np
            x = np.frombuffer(pcm, dtype=np.int16).astype(np.float32)
            rms = float(np.sqrt(np.mean(x * x)))
            self.level = 0.7 * self.level + 0.3 * min(1.0, rms / 4000.0)
        else:
            self.level *= 0.8

    def say_error(self, msg: str) -> None:
        self.log(f"⚠️  {msg}")
        self.message = msg
        try:
            self.tts.speak(msg.split(". ")[0] + ".", "en")
        except Exception:
            pass

    # ---------------------------------------------------------------- activation
    def on_wake(self, score: float):
        if self.call_mode or not self.ready.is_set() or not self.busy.acquire(blocking=False):
            return
        self.log(f"👂 wake word heard (score {score:.2f})")
        self._start(stop_on_silence=True, preroll=False)  # pre-roll would only hold the wake word

    def on_press(self):
        if not self.ready.is_set() or self.call_mode:
            return
        if self.tts.speaking.is_set():
            self.log("✋ interrupted")
            self.tts.stop()
            return
        if not self.busy.acquire(blocking=False):
            return  # already listening/thinking
        self.pressed_at = time.monotonic()
        self._start(stop_on_silence=False, preroll=True)  # while held, only release ends it

    def on_release(self):
        held = time.monotonic() - self.pressed_at
        if held >= self.tap_threshold:
            self.recorder.stop("released")
        else:
            self.recorder.enable_silence_stop()  # quick tap: listen until you stop talking

    def toggle_listen(self):
        """Menu item / UI button: start listening (stops by itself when you go quiet), or stop speech."""
        if not self.ready.is_set() or self.call_mode:
            return
        if self.tts.speaking.is_set():
            self.tts.stop()
            return
        if self.busy.acquire(blocking=False):
            self._start(stop_on_silence=True, preroll=False)

    def _start(self, stop_on_silence: bool, preroll: bool):
        try:
            self.recorder.begin(stop_on_silence=stop_on_silence, preroll=preroll)
        except MicError as e:
            self.busy.release()
            self.say_error(str(e))
            return
        self.state = "listening"
        self.message = "Listening…"
        self.stt.prime()  # wake the GPU up while you talk (hides a multi-second delay after idle)
        self.llm.warm()   # load the local model while you talk, so the answer isn't delayed
        if self.memory:
            self.memory.warm()
        threading.Thread(target=self._turn, daemon=True).start()

    # ---------------------------------------------------------------- a conversation
    def _turn(self):
        """One activation = a conversation: answer, then keep listening for follow-ups (no wake
        word needed) until you say stop or go quiet. The mic isn't recording while it speaks."""
        if self.wake:
            self.wake.pause()
        conv = self.cfg.get("conversation") or {}
        follow_ups = bool(conv.get("enabled", True))
        try:
            play_chime(self.cfg["audio"].get("chime", ""))
            first_turn = True
            while True:
                answered = self._one_exchange(first_turn)
                if not (follow_ups and answered and not self._stopping):
                    break
                # Follow-up: let the speaker's echo die away, then listen again without a wake word.
                time.sleep(float(conv.get("echo_gap_s", 0.35)))
                self.in_conversation = True
                self.recorder.begin(stop_on_silence=True, preroll=False,
                                    no_speech_s=float(conv.get("follow_up_timeout_s", 8)))
                self.state, self.message = "listening", "Listening for a follow-up…"
                self.stt.prime()
                first_turn = False
        except MicError as e:
            self.say_error(str(e))
        except OllamaNotRunning as e:
            self.say_error(str(e))
        except Exception as e:
            self.say_error(f"Something went wrong: {e}")
        finally:
            self.in_conversation = False
            self.state = "paused" if self.call_mode else "idle"
            if self.message in ("Thinking…", "Listening…", "Speaking…", "Listening for a follow-up…"):
                self.message = self.ready_hint()
            if self.wake:
                self.wake.resume()
            self.busy.release()

    def _one_exchange(self, first_turn: bool) -> bool:
        """Record one utterance and answer it. Returns True if the conversation should go on."""
        self.log("🎙  listening…" if first_turn else "🎙  listening for a follow-up…")
        rec = self.recorder.collect()
        t_end = time.perf_counter()
        held = rec.stop_reason == "released" and rec.seconds >= 0.5
        if rec.stop_reason == "cancelled":
            return False
        if not rec.had_speech and not held:
            if first_turn:
                self.message = "I didn't hear anything."
                self.log("   I didn't hear any speech. Try again.")
            else:
                self.log("   conversation ended (silence)")
            return False
        self.state = "thinking"
        self.message = "Thinking…"
        self.timings = {"t_end": t_end}
        tr = self.stt.transcribe(rec.audio)
        self.timings["stt"] = tr.seconds
        text = self._strip.sub("", tr.text).strip() if (self._strip and tr.text) else tr.text
        if not text:
            self.message = "I couldn't make that out."
            self.log("   I couldn't make that out.")
            return not first_turn  # in a conversation, give them another go
        if is_end_phrase(text, (self.cfg.get("conversation") or {}).get("end_phrases")):
            self.log(f"   conversation ended by you (“{text}”)")
            self.tts.speak("Okay." if tr.language == "en" else "ठीक है।", tr.language if tr.language == "en" else "hi")
            return False
        self.last_transcript, self.last_language, self.last_answer = text, tr.language, ""
        self.log(f"📝 [{tr.language}] {text}   (speech-to-text {tr.seconds:.2f}s)")
        if self.memory:
            cmd = self.memory.handle_command(text, tr.language)
            if cmd:
                return self._memory_command(cmd)
        if self.news and self.news.enabled and is_news_request(text):
            return self._answer_news(text, tr.language, t_end)
        t0 = time.perf_counter()
        r = self.router.route(text, tr.language)
        self.timings["route"] = time.perf_counter() - t0
        self.last_route = "Local (Qwen)" if r.route == "local_answer" else (r.provider or r.route)
        self.log(f"🧭 {r.route}{' → ' + r.provider if r.provider else ''}  ({r.reason})")
        if r.route == "pc_action":
            t0 = time.perf_counter()
            done = self._do_action(text, tr.language)
            self.timings["action_check"] = time.perf_counter() - t0
            if done is not None:
                return done
        return self._answer_locally(text, tr.language, t_end)

    def _record(self, request: str, plan, decision: str, result: str = "") -> None:
        """Action log on disk, plus the task history KAEL learns your habits from."""
        mac.log(request, plan, decision, result)
        if self.memory and plan is not None:
            self.memory.add_task(request, plan.action, plan.args, decision)

    def _do_action(self, text: str, lang: str) -> bool | None:
        """Run a permission-gated Mac action. None = it wasn't an action after all (answer instead)."""
        speak_lang = "hi" if lang == "hi" else "en"
        say = lambda en, hi: self.tts.speak(hi if speak_lang == "hi" else en, speak_lang)
        if mac.refuses(text):
            self._record(text, None, "refused_destructive")
            self.last_answer = "I can't delete or wipe files. That's a safety rule."
            say("I can't delete or wipe files or data, that's one of my safety rules. "
                "I can open the folder for you so you can do it yourself.",
                "मैं फाइलें या डेटा डिलीट नहीं कर सकता, यह मेरा सेफ्टी नियम है। "
                "चाहो तो मैं फोल्डर खोल देता हूँ, तुम खुद कर लेना।")
            return True
        from modules.ui_guard import refuses_request
        if refuses_request(text):
            self._record(text, None, "refused_hard_block")
            self.last_answer = "I never press submit, pay, post, delete or sign out for you."
            say("I never press submit, pay, post, delete or sign out for you, even if you ask. "
                "That one is always yours to press.",
                "सबमिट, पेमेंट, पोस्ट, डिलीट या साइन आउट मैं कभी नहीं दबाता, चाहे तुम कहो। यह बटन हमेशा तुम खुद दबाना।")
            return True
        if not self.gate.enabled:
            self._record(text, None, "actions_off")
            say("I need your permission for that. Turn on Allow Mac actions in the KAEL menu.",
                "इसके लिए मुझे अनुमति चाहिए। KAEL मेन्यू में Allow Mac actions चालू कीजिए।")
            return True
        plan = mac.understand(text, self.llm)
        if plan is None:
            self._record(text, None, "not_an_action")
            return None
        if plan.action == "find_anything":
            from modules.unified_search import wants_web
            if wants_web(text):
                plan.args["web"] = "yes"         # the web is searched only when you ask for it
        what = mac.describe(plan)
        perm = self.gate.permission(plan)
        self.log(f"🛠  {plan.action} {plan.args} → permission: {perm}")
        self.last_answer = what
        if perm == "never":
            self._record(text, plan, "refused_by_permission")
            say(f"I'm not allowed to {what}. You can change that in Settings.",
                f"मुझे यह करने की अनुमति नहीं है: {what}।")
            return True
        if perm in ("ask", "ask_once"):
            self.state, self.message = "speaking", "Speaking…"
            if perm == "ask_once":
                say(f"I'll {what}. Shall I go ahead? If you say yes, I won't ask again for this.",
                    f"मैं यह करूँगा: {what}। करूँ? हाँ कहोगे तो अगली बार नहीं पूछूँगा।")
            else:
                say(f"I'll {what}. Shall I go ahead?", f"मैं यह करूँगा: {what}। करूँ?")
            if not self._hear_yes():
                self._record(text, plan, "cancelled")
                say("Okay, cancelled.", "ठीक है, रद्द कर दिया।")
                return True
            if perm == "ask_once":
                self.gate.remember(plan)
        if plan.action in ("ask_claude", "research"):
            return self._start_claude_task(text, plan, lang)
        if plan.action == "draft_message":
            return self._draft_message(text, plan, lang)
        try:
            result = mac.execute(plan)
            self._record(text, plan, "done" if perm == "allow" else "confirmed_done", result)
            self.log(f"✅ {result}")
            self.last_answer = result
            self.state, self.message = "speaking", "Speaking…"
            say(result, "हो गया।")
        except Blocked as e:                             # hard block (ui_guard.py): never press it
            self._record(text, plan, "refused_hard_block", str(e))
            say(str(e), "यह बटन मैं कभी नहीं दबाता, तुम खुद दबाना।")
        except Exception as e:
            self._record(text, plan, "failed", str(e))
            self.log(f"⚠️  action failed: {e}")
            say(str(e), "माफ़ कीजिए, यह नहीं हो पाया।")
        return True

    # ---------------------------------------------------------------- Outbox
    def _draft_message(self, request: str, plan, lang: str) -> bool:
        """Write the email/message and put it in the Outbox. KAEL never sends it: you press Send there."""
        from modules import outbox
        self.state, self.message = "thinking", "Writing your draft…"
        g = plan.args
        subject, body = outbox.write_draft(self.llm, g["channel"], g["to"], g["text"])
        d = self.outbox.add(g["channel"], g["to"], body, subject, request=request)
        self._record(request, plan, "drafted_to_outbox", f"draft {d.id}")
        self.log(f"📤 draft {d.id} for {d.recipient} is waiting in the Outbox (not sent)")
        self.last_answer = f"Draft for {d.recipient} is in your Outbox."
        self.state, self.message = "speaking", "Speaking…"
        self.tts.speak(f"I wrote it to {d.recipient} and put it in your Outbox. Nothing is sent until you open "
                       "the KAEL menu, check it, and press Send." if lang != "hi" else
                       f"मैंने {d.recipient} के लिए लिख दिया है, यह आउटबॉक्स में है। जब तक तुम खुद Send नहीं दबाओगे, "
                       "कुछ नहीं जाएगा।", "hi" if lang == "hi" else "en")
        return True

    # ---------------------------------------------------------------- background Claude tasks
    def _start_claude_task(self, request: str, plan, lang: str) -> bool:
        kind = "research" if plan.action == "research" else "ask"
        task = claude_bridge.Task(kind, plan.args["text"], "hi" if lang == "hi" else "en")
        self.tasks.append(task)
        self._record(request, plan, "started_background")
        self.log(f"🚀 Claude {kind} task started: {task.request}")
        self.tts.speak("On it. I'll tell you when it's ready." if task.language == "en" else
                       "ठीक है, तैयार होते ही बताता हूँ।", task.language)
        claude_bridge.run_in_background(task, self._claude_done)
        return False  # end the conversation; the answer is announced when it arrives

    def _claude_done(self, task) -> None:
        secs = time.time() - task.started
        if task.status == "done":
            self.log(f"📬 Claude {task.kind} done in {secs:.0f}s, saved to {task.file}")
            self._record(task.request, None, "claude_done", str(task.file))
            msg = task.spoken or "It's ready. I saved the details in your KAEL Projects notes."
        else:
            self.log(f"⚠️  Claude {task.kind} failed after {secs:.0f}s: {task.error}")
            self._record(task.request, None, "claude_failed", task.error)
            msg = task.error
        self.announce(msg, task.language)

    def announce(self, text: str, lang: str = "en") -> None:
        """Speak something unprompted (a finished task) once KAEL isn't busy talking with you.
        During a call it waits until the call is over."""
        if self.call_mode:
            self._pending.append((text, lang))
            self.log("   (announcement held until your call ends)")
            return

        def go():
            with self.busy:
                if self.call_mode:
                    self._pending.append((text, lang))
                    return
                if self.wake:
                    self.wake.pause()
                try:
                    play_chime("/System/Library/Sounds/Glass.aiff")
                    self.state, self.message = "speaking", "Speaking…"
                    self.last_answer = text
                    self.tts.speak(text, lang)
                finally:
                    self.state = "idle"
                    self.message = self.ready_hint()
                    if self.wake:
                        self.wake.resume()
        threading.Thread(target=go, daemon=True).start()

    def _memory_command(self, cmd) -> bool:
        lang = "hi" if cmd.lang == "hi" else "en"
        if cmd.reply == "__CONFIRM_FORGET_ALL__":
            q = "क्या मैं आपकी सारी यादें मिटा दूँ? हाँ या ना बोलिए।" if lang == "hi" else \
                "Should I erase everything I remember about you? Say yes or no."
            self.tts.speak(q, lang)
            if self._hear_yes():
                self.memory.forget_everything()
                self.llm.history.clear()
                self.tts.speak("सब मिटा दिया।" if lang == "hi" else "Done. I've erased my memory.", lang)
                self.log("🧹 memory erased (you said yes)")
            else:
                self.tts.speak("ठीक है, कुछ नहीं मिटाया।" if lang == "hi" else "Okay, I kept everything.", lang)
            return True
        self.last_answer = cmd.reply
        self.log(f"🧠 memory: {cmd.reply}")
        self.state, self.message = "speaking", "Speaking…"
        self.tts.speak(cmd.reply, lang)
        return True

    def _hear_yes(self, timeout_s: float = 10) -> bool:
        """Listen once for a spoken yes (yes / haan / ok). Anything else or silence = no."""
        time.sleep(0.35)
        self.recorder.begin(stop_on_silence=True, preroll=False, no_speech_s=timeout_s)
        self.state, self.message = "listening", "Say yes or no…"
        rec = self.recorder.collect()
        if not rec.had_speech:
            return False
        said = self.stt.transcribe(rec.audio).text.lower()
        self.log(f"   you said: {said!r}")
        return bool(re.search(r"\b(yes|yeah|yep|ok|okay|sure|haan|han|ha|ji)\b|हाँ|हां|जी", said))

    def _answer_news(self, text: str, lang: str, t_end: float):
        """Headlines from free RSS feeds, read out by the local model."""
        self.state, self.message = "thinking", "Getting the news…"
        t0 = time.perf_counter()
        ctx, items = self.news.context(text, lang)
        self.log(f"📰 {len(items)} headlines in {time.perf_counter() - t0:.1f}s"
                 f" from {', '.join(sorted({i['source'] for i in items})) or 'no source (offline?)'}")
        if not items:
            msg = ("मैं अभी न्यूज़ साइट्स तक नहीं पहुँच पाया। इंटरनेट चेक करके फिर पूछना।" if lang == "hi" else
                   "I couldn't reach the news sites just now. Check the internet and ask me again.")
            self.last_answer = msg
            self.tts.speak(msg, "hi" if lang == "hi" else "en")
            return True
        # Hindi needs about twice the tokens of English for the same headlines
        return self._answer_locally(text, lang, t_end, extra_context=ctx, max_tokens=200 if lang == "en" else 400)

    def _answer_locally(self, text: str, lang: str, t_end: float, extra_context: str = "", max_tokens: int | None = None):
        first = {"t": None}
        shown: list[str] = []
        tm = getattr(self, "timings", None) or {"t_end": t_end}
        self.timings = tm

        def tokens():
            t0 = time.perf_counter()
            stable = self.memory.stable_context(text) if self.memory else ""
            ctx = self.memory.recall_context(text) if self.memory else ""
            ctx = "\n".join(c for c in (ctx, extra_context) if c)
            tm["memory_ctx"] = time.perf_counter() - t0
            t0 = time.perf_counter()
            for tok in self.llm.stream_answer(text, lang, ctx, max_tokens, stable_context=stable):
                if "llm_first_token" not in tm and tok.strip():
                    tm["llm_first_token"] = time.perf_counter() - t0
                shown.append(tok)
                self.last_answer = masculine("".join(shown).strip())
                yield tok

        def sentences():
            for s in split_sentences(tokens()):
                s = masculine(s)
                if first["t"] is None:
                    first["t"] = time.perf_counter() - t_end
                    tm["first_phrase_text"] = time.perf_counter() - t_end
                    self.state = "speaking"
                    self.message = "Speaking…"
                yield s

        t_llm = time.perf_counter()
        finished = self.tts.speak_stream(sentences(), lang)
        answer = masculine("".join(shown).strip())
        tm["llm_stats"] = dict(self.llm.last_stats)
        if self.tts.first_audio_at:
            tm["first_audio"] = self.tts.first_audio_at - t_end
            tm["tts_first"] = self.tts.first_synth_s
        tm["spoken_total"] = time.perf_counter() - t_end
        self.log("   ⏱  " + format_timings(tm))
        self.log(f"🤖 {answer}")
        if self.memory:
            self.memory.add_turn(text, answer, lang)
        if first["t"] is not None:
            self.log(f"   ⏱  answer ready {tm.get('first_audio', first['t']):.2f}s after you stopped talking"
                     f"{'' if finished else '  (interrupted)'}")
        return finished


def format_timings(tm: dict) -> str:
    """One log line with where the time went (seconds after you stopped talking)."""
    st = tm.get("llm_stats") or {}
    parts = [f"{k} {tm[k]:.2f}" for k in ("stt", "route", "action_check", "memory_ctx", "llm_first_token", "first_phrase_text",
                                          "tts_first", "first_audio") if isinstance(tm.get(k), (int, float))]
    if st:
        parts.append(f"prompt {st.get('prompt_tokens', 0)} tok in {st.get('prompt_s', 0):.2f}, "
                     f"load {st.get('load_s', 0):.2f}, {st.get('gen_tokens', 0)} tok at {st.get('tok_s', 0):.0f}/s")
    return " | ".join(parts)


DEFAULT_END_PHRASES = [
    "stop", "stop listening", "that's all", "that is all", "thank you", "thanks", "goodbye", "bye",
    "nothing", "never mind", "bas", "bas karo", "ruk jao", "rehne do", "बस", "बस करो", "रुक जाओ",
    "रहने दो", "धन्यवाद", "शुक्रिया", "ठीक है बस",
]


def is_end_phrase(text: str, phrases=None) -> bool:
    """True when the whole utterance is just a way of ending the conversation."""
    t = re.sub(r"[^\w\s\u0900-\u097F']|[\u0964\u0965]", " ", text.lower()).strip()
    t = re.sub(r"\s+", " ", t)
    t = re.sub(r"^(okay|ok|hello kael|hey kael|kael) ", "", t)
    return t in set(p.lower() for p in (phrases or DEFAULT_END_PHRASES))


def pretty_combo(combo: str) -> str:
    """'<alt>+<space>' -> '⌥ Space'."""
    mods = {"<alt>": "⌥", "<cmd>": "⌘", "<ctrl>": "⌃", "<shift>": "⇧"}
    keys = {"<space>": "Space", "<enter>": "Return", "<tab>": "Tab", "<esc>": "Esc"}
    parts = combo.split("+")
    m = "".join(mods[p] for p in parts if p in mods)
    k = " ".join(keys.get(p, p.strip("<>").upper()) for p in parts if p not in mods)
    return f"{m} {k}".strip()
