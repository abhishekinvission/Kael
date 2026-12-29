"""Menu-bar app (rumps) plus a floating "listening" pill (native AppKit, no web view).

The menu-bar icon shows the state (idle / listening / thinking / speaking). The pill appears at
the top of the screen while you talk: a pulsing orb, then your words, then the answer.
Settings open in a separate small process (modules/settings_window.py) so its memory is only
used while that window is open.
"""
from __future__ import annotations

import math
import os
import subprocess
import sys
import threading
import time

import AppKit
import rumps
from Foundation import NSMakeRect, NSProcessInfo
from Quartz import CATransaction, CGAffineTransformMakeScale

from modules import login_item, paths
from modules.config import load_config, save_settings, settings_mtime
from modules.engine import Assistant, pretty_combo

SYMBOLS = {
    "starting": "hourglass",
    "idle": "waveform",
    "listening": "waveform.circle.fill",
    "thinking": "ellipsis.circle.fill",
    "speaking": "speaker.wave.2.fill",
    "error": "exclamationmark.triangle.fill",
    "paused": "pause.circle",
}
STATE_TITLES = {"paused": "Paused for your call", "listening": "Listening", "thinking": "Thinking", "speaking": "Speaking",
                "starting": "Starting", "error": "Needs attention", "idle": "Ready"}
ORB_COLORS = {  # r, g, b
    "listening": (0.25, 0.62, 1.00),
    "thinking": (0.62, 0.45, 1.00),
    "speaking": (0.20, 0.82, 0.55),
    "error": (1.00, 0.42, 0.35),
}


def _symbol(name: str):
    img = AppKit.NSImage.imageWithSystemSymbolName_accessibilityDescription_(name, None)
    if img is not None:
        cfg = AppKit.NSImageSymbolConfiguration.configurationWithPointSize_weight_(15, AppKit.NSFontWeightRegular)
        img = img.imageWithSymbolConfiguration_(cfg)
        img.setTemplate_(True)
    return img


def _shorten(text: str, n: int) -> str:
    text = " ".join(text.split())
    return text if len(text) <= n else text[: n - 1].rstrip() + "…"


# ---------------------------------------------------------------------------------------- pill
class Pill:
    WIDTH, HEIGHT = 420, 64

    def __init__(self):
        style = AppKit.NSWindowStyleMaskBorderless | AppKit.NSWindowStyleMaskNonactivatingPanel
        self.panel = AppKit.NSPanel.alloc().initWithContentRect_styleMask_backing_defer_(
            NSMakeRect(0, 0, self.WIDTH, self.HEIGHT), style, AppKit.NSBackingStoreBuffered, False)
        p = self.panel
        p.setLevel_(AppKit.NSStatusWindowLevel)
        p.setOpaque_(False)
        p.setBackgroundColor_(AppKit.NSColor.clearColor())
        p.setHasShadow_(True)
        p.setIgnoresMouseEvents_(True)
        p.setHidesOnDeactivate_(False)
        p.setCollectionBehavior_(AppKit.NSWindowCollectionBehaviorCanJoinAllSpaces
                                 | AppKit.NSWindowCollectionBehaviorFullScreenAuxiliary
                                 | AppKit.NSWindowCollectionBehaviorStationary)
        p.setAppearance_(AppKit.NSAppearance.appearanceNamed_(AppKit.NSAppearanceNameDarkAqua))

        fx = AppKit.NSVisualEffectView.alloc().initWithFrame_(NSMakeRect(0, 0, self.WIDTH, self.HEIGHT))
        fx.setMaterial_(AppKit.NSVisualEffectMaterialHUDWindow)
        fx.setBlendingMode_(AppKit.NSVisualEffectBlendingModeBehindWindow)
        fx.setState_(AppKit.NSVisualEffectStateActive)
        fx.setWantsLayer_(True)
        fx.layer().setCornerRadius_(self.HEIGHT / 2)
        fx.layer().setMasksToBounds_(True)
        p.setContentView_(fx)

        # Orb: a glowing circle whose size follows your voice.
        self.orb = AppKit.NSView.alloc().initWithFrame_(NSMakeRect(16, 16, 32, 32))
        self.orb.setWantsLayer_(True)
        self.orb.layer().setCornerRadius_(16)
        self.orb.layer().setShadowOpacity_(0.9)
        self.orb.layer().setShadowRadius_(8)
        self.orb.layer().setShadowOffset_((0, 0))
        fx.addSubview_(self.orb)

        self.title = self._label(NSMakeRect(62, 36, self.WIDTH - 80, 16), 11, AppKit.NSFontWeightSemibold,
                                 AppKit.NSColor.secondaryLabelColor())
        self.text = self._label(NSMakeRect(62, 10, self.WIDTH - 80, 26), 14, AppKit.NSFontWeightMedium,
                                AppKit.NSColor.labelColor())
        fx.addSubview_(self.title)
        fx.addSubview_(self.text)
        self.visible = False
        self._hide_at = 0.0
        self._state = ""

    @staticmethod
    def _label(frame, size, weight, color):
        l = AppKit.NSTextField.labelWithString_("")
        l.setFrame_(frame)
        l.setFont_(AppKit.NSFont.systemFontOfSize_weight_(size, weight))
        l.setTextColor_(color)
        l.setLineBreakMode_(AppKit.NSLineBreakByTruncatingTail)
        return l

    def _place(self):
        screen = AppKit.NSScreen.mainScreen()
        vf = screen.visibleFrame()
        x = vf.origin.x + (vf.size.width - self.WIDTH) / 2
        y = vf.origin.y + vf.size.height - self.HEIGHT - 10
        self.panel.setFrameOrigin_((x, y))

    def show(self):
        if not self.visible:
            self._place()
            self.panel.setAlphaValue_(0.0)
            self.panel.orderFrontRegardless()
            self.panel.animator().setAlphaValue_(1.0)
            self.visible = True

    def hide(self):
        if self.visible:
            self.panel.animator().setAlphaValue_(0.0)
            self.visible = False

    def update(self, state: str, title: str, text: str, level: float):
        now = time.monotonic()
        if state in ("listening", "thinking", "speaking", "error"):
            self._hide_at = now + (6.0 if state == "error" else 2.5)
            self.show()
        elif self.visible and now > self._hide_at:
            self.hide()
        if not self.visible:
            return
        self.title.setStringValue_(title)
        self.text.setStringValue_(text)
        r, g, b = ORB_COLORS.get(state, ORB_COLORS["speaking"] if self._state == "speaking" else (0.6, 0.6, 0.65))
        color = AppKit.NSColor.colorWithSRGBRed_green_blue_alpha_(r, g, b, 1.0).CGColor()
        CATransaction.begin()
        CATransaction.setAnimationDuration_(0.12)
        layer = self.orb.layer()
        layer.setBackgroundColor_(color)
        layer.setShadowColor_(color)
        if state == "listening":
            scale = 0.75 + 0.6 * min(1.0, level * 2.5)
        elif state in ("thinking", "speaking"):
            scale = 0.85 + 0.12 * (0.5 + 0.5 * math.sin(now * (4 if state == "thinking" else 7)))
        else:
            scale = 0.8
        layer.setAffineTransform_(CGAffineTransformMakeScale(scale, scale))
        CATransaction.commit()
        self._state = state


# ---------------------------------------------------------------------------------------- menu bar
class MenuBarApp(rumps.App):
    def __init__(self):
        super().__init__("KAEL", title=None, quit_button=None, template=True)
        self.cfg = load_config()
        self.log_lines: list[str] = []
        self.assistant = Assistant(self.cfg, log=self._log)
        self._settings_mtime = settings_mtime()
        self._settings_proc: subprocess.Popen | None = None
        self._icon_state = None
        self.pill = None

        self.status_item = rumps.MenuItem("Starting…")
        self.heard_item = rumps.MenuItem("Heard: —")
        self.answer_item = rumps.MenuItem("Answer: —")
        self.talk_item = rumps.MenuItem("Talk Now", callback=self.talk)
        ww = bool((self.cfg.get("wakeword") or {}).get("enabled"))
        phrase = (self.cfg.get("wakeword") or {}).get("phrase", "Hello Kael")
        self.wake_item = rumps.MenuItem(f'Listen for "{phrase}"', callback=self.toggle_wake)
        self.wake_item.state = ww
        from modules.llm import resolve_model
        self.provider_item = rumps.MenuItem(f"Brain: {resolve_model(self.cfg['llm'])} (on this Mac)")
        self.tasks_item = rumps.MenuItem("No background tasks")
        self.projects_item = rumps.MenuItem("Open KAEL Projects", callback=self.open_projects)
        self.outbox_item = rumps.MenuItem("Outbox: empty")
        self._outbox_ids: tuple = ()
        self.actions_item = rumps.MenuItem("Allow Mac actions", callback=self.toggle_actions)
        self.actions_item.state = bool((self.cfg.get("actions") or {}).get("enabled"))
        self.login_menu = rumps.MenuItem("Open at Login", callback=self.toggle_login)
        self.login_menu.state = login_item.is_enabled()
        self.settings_item = rumps.MenuItem("Settings…", callback=self.open_settings, key=",")
        self.quit_item = rumps.MenuItem("Quit KAEL", callback=self.quit, key="q")
        self.menu = [self.status_item, None, self.heard_item, self.answer_item, None,
                     self.talk_item, self.wake_item, self.actions_item, self.provider_item, None,
                     self.tasks_item, self.outbox_item, self.projects_item, None,
                     self.login_menu, self.settings_item, self.quit_item]
        for item in (self.status_item, self.heard_item, self.answer_item, self.provider_item, self.tasks_item):
            item.set_callback(None)
        self.timer = rumps.Timer(self.tick, 0.08)
        self.timer.start()
        self.slow_timer = rumps.Timer(self.slow_tick, 1.0)
        self.slow_timer.start()
        threading.Thread(target=self.assistant.start, daemon=True, name="engine-start").start()
        if login_item.app_bundle_path() is None:
            self.login_menu.title = "Open at Login (only in the installed app)"
            self.login_menu.set_callback(None)
        rumps.events.on_sleep.register(self._on_sleep)
        rumps.events.on_wake.register(self._on_wake)

    def _on_sleep(self):
        self._log("💤 Mac is going to sleep")
        if self.assistant.tts:
            self.assistant.tts.stop()
        if self.assistant.recorder and self.assistant.busy.locked():
            self.assistant.recorder.stop("cancelled")

    def _on_wake(self):
        # The mic stream usually dies during sleep: reconnect it so the wake word works right away.
        self._log("☀️  Mac woke up: reconnecting the microphone")
        if self.assistant.ready.is_set():
            threading.Thread(target=self.assistant.recover_audio, args=("Mac woke from sleep",), daemon=True).start()

    def toggle_login(self, item):
        if item.state:
            login_item.disable()
        else:
            login_item.enable()
        item.state = login_item.is_enabled()

    def _log(self, msg: str):
        print(msg, flush=True)
        # The installed app has no Terminal, so keep a small log file. What you said and the
        # answers are only written when debug is on (privacy).
        try:
            if not self.cfg.get("debug") and msg.lstrip().startswith(("📝", "🤖")):
                msg = msg.split(" ", 1)[0] + " (hidden; turn on debug to log text)"
            log = paths.logs_dir() / "assistant.log"
            if log.exists() and log.stat().st_size > 1_000_000:
                log.replace(log.with_suffix(".log.1"))
            with open(log, "a", encoding="utf-8") as f:
                f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg + "\n")
        except Exception:
            pass

    # --------------------------------------------------------------- ui loop (main thread)
    def tick(self, _):
        a = self.assistant
        if self.pill is None:
            AppKit.NSApp.setActivationPolicy_(AppKit.NSApplicationActivationPolicyAccessory)
            from modules.orb import OrbOverlay
            self.pill = OrbOverlay()
        state = a.state
        if state != self._icon_state:
            btn = self._nsapp.nsstatusitem.button()
            img = _symbol(SYMBOLS.get(state, "waveform"))
            if img is not None:
                btn.setImage_(img)
                btn.setTitle_("")
            else:
                btn.setTitle_("◉")
            self._icon_state = state
        if state == "listening":
            text = "Anything else? Say “stop” to end." if a.in_conversation else "Go ahead, I'm listening…"
        elif state == "thinking":
            text = f"“{a.last_transcript}”" if a.last_transcript else "Thinking…"
        elif state == "speaking":
            text = a.last_answer or "…"
        elif state == "error":
            text = a.message
        else:
            text = a.last_answer or a.message
        level = a.tts.current_level() if (state == "speaking" and a.tts) else a.level
        self.pill.update(state, STATE_TITLES.get(state, ""), _shorten(text, 90), level)

    def slow_tick(self, _):
        a = self.assistant
        self.status_item.title = _shorten(
            f"{STATE_TITLES.get(a.state, '')} · {a.message}" if a.state in ("idle", "error", "starting", "paused") else
            STATE_TITLES.get(a.state, ""), 60)
        self.heard_item.title = "Heard: " + (_shorten(a.last_transcript, 48) if a.last_transcript else "—")
        self.answer_item.title = "Answer: " + (_shorten(a.last_answer, 48) if a.last_answer else "—")
        if a.last_route:
            self.provider_item.title = f"Last answer by: {a.last_route}"
        running = [t for t in getattr(a, "tasks", []) if t.status == "running"]
        self.tasks_item.title = (f"Claude is working on: {_shorten(running[-1].request, 36)}"
                                 + (f" (+{len(running) - 1} more)" if len(running) > 1 else "")) if running \
            else "No background tasks"
        self._refresh_outbox()
        # Settings window saved something: restart the engine so it takes effect.
        m = settings_mtime()
        if m != self._settings_mtime and a.state in ("idle", "error"):
            self._settings_mtime = m
            self.restart()

    # --------------------------------------------------------------- Outbox (the only place anything is sent)
    def _refresh_outbox(self):
        box = getattr(self.assistant, "outbox", None)
        drafts = box.waiting() if box else []
        ids = tuple(d.id for d in drafts)
        if ids == self._outbox_ids:
            return
        self._outbox_ids = ids
        if self.outbox_item._menu is not None:
            self.outbox_item.clear()
        self.outbox_item.title = f"Outbox: {len(drafts)} waiting for you" if drafts else "Outbox: empty"
        for d in drafts:
            kind = "Email" if d.channel == "email" else "Message"
            item = rumps.MenuItem(f"{kind} to {_shorten(d.recipient, 24)}: {_shorten(d.body, 36)}",
                                  callback=lambda _, i=d.id: self.review_draft(i))
            self.outbox_item.add(item)

    def review_draft(self, draft_id: int):
        """Show the whole draft. Only a click on Send here sends it (KAEL itself can't)."""
        from modules.outbox import SendPress
        box = self.assistant.outbox
        d = box.get(draft_id)
        if d is None or d.status != "waiting":
            return
        kind = "Email" if d.channel == "email" else "iMessage"
        AppKit.NSApp.activateIgnoringOtherApps_(True)       # bring the dialog to the front
        text = f"To: {d.recipient}\n" + (f"Subject: {d.subject}\n" if d.subject else "") + f"\n{d.body}"
        choice = rumps.alert(title=f"{kind} written by KAEL — not sent yet", message=text,
                             ok="Send", cancel="Not now", other="Discard")
        if choice == 1:                                     # the Send button
            try:
                result = box.send(d.id, SendPress(d.id))
            except Exception as e:
                result = f"Not sent: {e}"
            self._log(f"📤 Outbox draft {d.id}: {result}")
            rumps.notification("KAEL Outbox", "", result)
        elif choice == -1:                                  # Discard
            box.discard(d.id)
            self._log(f"🗑  Outbox draft {d.id} discarded")
        self._outbox_ids = ()                               # rebuild the menu
        self._refresh_outbox()

    # --------------------------------------------------------------- actions
    def talk(self, _):
        self.assistant.toggle_listen()

    def open_projects(self, _):
        from modules.claude_bridge import PROJECTS
        PROJECTS.mkdir(parents=True, exist_ok=True)
        subprocess.Popen(["open", str(PROJECTS)])

    def toggle_actions(self, item):
        item.state = not item.state
        save_settings({"actions": {"enabled": bool(item.state)}})

    def toggle_wake(self, item):
        item.state = not item.state
        save_settings({"wakeword": {"enabled": bool(item.state)}})

    def open_settings(self, _):
        if self._settings_proc and self._settings_proc.poll() is None:
            return  # already open
        self._settings_proc = subprocess.Popen(paths.self_command("--settings"))

    def restart(self):
        self._log("Settings changed: restarting the assistant…")
        self.assistant.stop()
        cmd = paths.self_command(*[a for a in sys.argv[1:] if a.startswith("--")])
        os.execv(cmd[0], cmd)

    def quit(self, _):
        self.assistant.stop()
        if self._settings_proc and self._settings_proc.poll() is None:
            self._settings_proc.terminate()
        rumps.quit_application()


def run_menubar() -> int:
    # Keep macOS from napping the app: timers and the GPU stay responsive while it waits for you.
    global _activity
    _activity = NSProcessInfo.processInfo().beginActivityWithOptions_reason_(
        0x00FFFFFF | 0xFF00000000, "Voice assistant is listening")
    MenuBarApp().run()
    return 0
