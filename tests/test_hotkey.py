"""Hotkey combo logic, driven directly (no macOS permission needed)."""
from pynput.keyboard import Key, KeyCode
from modules.hotkey import PushToTalk

def test_combo_press_release():
    ev = []
    h = PushToTalk("<alt>+<space>", lambda: ev.append("down"), lambda: ev.append("up"))
    h._press(Key.alt_l); h._press(Key.space); h._press(Key.space)  # key repeat must not refire
    h._release(Key.space); h._release(Key.alt_l)
    assert ev == ["down", "up"]

def test_partial_combo_does_nothing():
    ev = []
    h = PushToTalk("<alt>+<space>", lambda: ev.append("down"), lambda: ev.append("up"))
    h._press(Key.space); h._release(Key.space); h._press(Key.alt_r); h._release(Key.alt_r)
    assert ev == []

def test_custom_combo():
    ev = []
    h = PushToTalk("<cmd>+<shift>+j", lambda: ev.append("down"), lambda: ev.append("up"))
    h._press(Key.cmd); h._press(Key.shift); h._press(KeyCode.from_char("J"))
    h._release(Key.shift)
    assert ev == ["down", "up"]
