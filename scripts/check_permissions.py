"""Show which macOS permissions this Terminal session has for the voice assistant.

Run:  .venv/bin/python scripts/check_permissions.py           (check only)
      .venv/bin/python scripts/check_permissions.py --prompt  (also ask macOS to show the permission prompts)
"""
import ctypes
import os
import subprocess
import sys

PROMPT = "--prompt" in sys.argv


def accessibility() -> bool:
    from ApplicationServices import AXIsProcessTrustedWithOptions, kAXTrustedCheckOptionPrompt
    return bool(AXIsProcessTrustedWithOptions({kAXTrustedCheckOptionPrompt: PROMPT}))


def input_monitoring() -> str:
    iokit = ctypes.cdll.LoadLibrary("/System/Library/Frameworks/IOKit.framework/IOKit")
    iokit.IOHIDCheckAccess.restype = ctypes.c_int
    iokit.IOHIDCheckAccess.argtypes = [ctypes.c_int]
    LISTEN_EVENT = 1
    if PROMPT:
        iokit.IOHIDRequestAccess.argtypes = [ctypes.c_int]
        iokit.IOHIDRequestAccess(LISTEN_EVENT)
    return {0: "granted", 1: "DENIED", 2: "not decided yet"}.get(iokit.IOHIDCheckAccess(LISTEN_EVENT), "unknown")


def parent_app() -> str:
    pid = os.getppid()
    for _ in range(10):
        out = subprocess.run(["ps", "-o", "ppid=,comm=", "-p", str(pid)], capture_output=True, text=True).stdout.strip()
        if not out:
            break
        ppid, comm = out.split(None, 1)
        if ".app/" in comm:
            return comm.split(".app/")[0].split("/")[-1] + ".app"
        pid = int(ppid)
    return "unknown"


print(f"Running inside:   {parent_app()}")
print(f"Python binary:    {os.path.realpath(sys.executable)}")
print(f"Accessibility:    {'granted' if accessibility() else 'NOT granted'}")
print(f"Input Monitoring: {input_monitoring()}")
