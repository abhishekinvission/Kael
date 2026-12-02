"""Global push-to-talk hotkey with pynput.

macOS permission: the app that runs this (Terminal, or later Voice Assistant.app) needs
Input Monitoring (System Settings > Privacy & Security > Input Monitoring).
pynput only *listens* (a listen-only event tap), which needs Input Monitoring, not Accessibility.
pynput still logs "This process is not trusted!" when Accessibility is off; that warning is
misleading for listen-only use, so it is silenced and Input Monitoring is checked instead.
"""
from __future__ import annotations

import ctypes
import logging
import threading
from typing import Callable

from pynput import keyboard


logging.getLogger("pynput").setLevel(logging.ERROR)


def input_monitoring_status() -> str:
    """'granted', 'denied' or 'undecided' for this process (as macOS sees it)."""
    try:
        iokit = ctypes.cdll.LoadLibrary("/System/Library/Frameworks/IOKit.framework/IOKit")
        iokit.IOHIDCheckAccess.restype = ctypes.c_int
        iokit.IOHIDCheckAccess.argtypes = [ctypes.c_int]
        return {0: "granted", 1: "denied", 2: "undecided"}.get(iokit.IOHIDCheckAccess(1), "unknown")
    except Exception:
        return "unknown"


def _parse_combo(combo: str) -> set:
    return set(keyboard.HotKey.parse(combo))


def _normalize(key):
    # Treat left/right variants of modifiers as the same key.
    aliases = {
        keyboard.Key.alt_l: keyboard.Key.alt, keyboard.Key.alt_r: keyboard.Key.alt,
        keyboard.Key.cmd_l: keyboard.Key.cmd, keyboard.Key.cmd_r: keyboard.Key.cmd,
        keyboard.Key.ctrl_l: keyboard.Key.ctrl, keyboard.Key.ctrl_r: keyboard.Key.ctrl,
        keyboard.Key.shift_l: keyboard.Key.shift, keyboard.Key.shift_r: keyboard.Key.shift,
    }
    key = aliases.get(key, key)
    if isinstance(key, keyboard.Key):
        key = key.value  # HotKey.parse gives KeyCode(vk) for keys like space; compare like with like
    if isinstance(key, keyboard.KeyCode):
        if key.char and key.char.isalnum():
            return ("char", key.char.lower())
        if key.vk is not None:
            return ("vk", key.vk)
        return ("char", key.char)
    return key


class PushToTalk:
    """Calls on_press() when the whole combo goes down, on_release() when any of it comes up."""

    def __init__(self, combo: str, on_press: Callable[[], None], on_release: Callable[[], None]):
        self.combo = {_normalize(k) for k in _parse_combo(combo)}
        self.on_press = on_press
        self.on_release = on_release
        self._down: set = set()
        self._active = False
        self._lock = threading.Lock()
        self._listener: keyboard.Listener | None = None

    def _press(self, key):
        k = _normalize(key)
        with self._lock:
            self._down.add(k)
            fire = not self._active and self.combo.issubset(self._down)
            if fire:
                self._active = True
        if fire:
            self.on_press()

    def _release(self, key):
        k = _normalize(key)
        with self._lock:
            self._down.discard(k)
            fire = self._active and k in self.combo
            if fire:
                self._active = False
        if fire:
            self.on_release()

    def start(self) -> None:
        self._listener = keyboard.Listener(on_press=self._press, on_release=self._release)
        self._listener.start()
        self._listener.wait()

    def is_trusted(self) -> bool:
        """False when macOS is blocking key events (Input Monitoring not granted)."""
        return input_monitoring_status() != "denied" and bool(self._listener and self._listener.is_alive())

    def stop(self) -> None:
        if self._listener:
            self._listener.stop()
