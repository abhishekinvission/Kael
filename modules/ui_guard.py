"""Hard block: when KAEL clicks or types on your Mac, it never presses Submit, Pay, Post, Delete or
Sign out (or Send, Buy, Log out and the like), in any app or website, even if you ask it to.

This is not a permission you can change in Settings. Every bit of UI scripting KAEL runs goes through
check_script() first, and a spoken request to do one of these things is refused by refuses_request().
You can always press those buttons yourself.
"""
from __future__ import annotations

import re


class Blocked(RuntimeError):
    """Raised when an action would press a forbidden button or key."""


# Button / link labels KAEL must never press (English and Hindi).
_LABELS = (r"submit|pay|payment|pay now|buy|buy now|purchase|checkout|check out|place order|order now|confirm order|"
           r"transfer|post|publish|tweet|share now|send|send now|reply all|delete|remove|erase|trash|move to bin|"
           r"sign out|signout|sign off|log out|logout|log off|"
           r"सबमिट|जमा करें|भुगतान|पे करें|खरीदें|ऑर्डर करें|पोस्ट|भेजें|भेजो|डिलीट|हटाएँ|हटाएं|मिटाएँ|मिटाएं|साइन आउट|लॉग आउट")
_LABEL_RX = re.compile(rf"(^|[^\w])({_LABELS})([^\w]|$)", re.IGNORECASE)

# Keys that submit or send whatever is focused: Return / Enter (key codes 36 and 76), Cmd+Return, Cmd+Delete.
_KEY_RX = re.compile(r"key\s+code\s+(36|76|51|117)\b|keystroke\s+(return|enter)\b|"
                     r"keystroke\s+\(?\s*ASCII\s+character\s+(3|13)\b", re.IGNORECASE)
_CLICK_RX = re.compile(r"\b(click|perform action \"AXPress\" of)\b[^\n]*?\"([^\"]+)\"", re.IGNORECASE)


def blocked_label(label: str) -> bool:
    """True if a button/link with this text must never be pressed by KAEL."""
    return bool(_LABEL_RX.search(label or ""))


def check_click(label: str) -> None:
    if blocked_label(label):
        raise Blocked(f"I never press “{label.strip()}” for you. That one is always yours to press.")


def check_script(script: str) -> None:
    """Refuse UI scripting (AppleScript / System Events) that would submit, pay, post, delete or sign out."""
    if _KEY_RX.search(script or ""):
        raise Blocked("I don't press Return or Enter to send or submit anything. You press it yourself.")
    for m in _CLICK_RX.finditer(script or ""):
        check_click(m.group(2))
    if re.search(r'keystroke\s+"q"\s+using\s+\{[^}]*shift down[^}]*command down|'
                 r'keystroke\s+"q"\s+using\s+\{[^}]*command down[^}]*shift down', script or "", re.IGNORECASE):
        raise Blocked("I never sign you out of your Mac.")


# Spoken requests to do one of these things for you ("submit the form", "pay the bill", "log me out").
_ASK_RX = re.compile(
    r"^\W*(please\s+|can you\s+|could you\s+|kael\W+)?((click|press|tap|hit)\s+(on\s+)?(the\s+)?)?"
    r"(submit|pay|buy|purchase|checkout|place (the |my |an )?order|post|publish|tweet|delete|sign (me )?out|log (me )?out|"
    r"logout|sign off)\b"
    r"|\b(click|press|tap|hit)\s+(on\s+)?(the\s+)?(submit|pay|buy|post|publish|delete|send|sign out|log ?out)\b"
    r"|(सबमिट|भुगतान|पेमेंट|पोस्ट|डिलीट|साइन आउट|लॉग आउट)\s*(कर|करो|कर दो|करें|कीजिए)"
    r"|\b(submit|pay|payment|post|delete|sign out|log ?out)\s+(kar|karo|kar do|kardo)\b", re.IGNORECASE)


def refuses_request(text: str) -> bool:
    return bool(_ASK_RX.search(text or ""))
