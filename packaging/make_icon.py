"""Draws the placeholder app icon (a glowing blue orb). Replace packaging/icons/voice-assistant.icns
with your own design and rebuild."""
import subprocess, sys, tempfile
from pathlib import Path
import AppKit
from Foundation import NSMakeRect

out = Path(sys.argv[1])
S = 1024
img = AppKit.NSImage.alloc().initWithSize_((S, S))
img.lockFocus()
# rounded-square background (macOS icon grid: 824 px body inside 1024)
bg = AppKit.NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(NSMakeRect(100, 100, 824, 824), 185, 185)
AppKit.NSGradient.alloc().initWithStartingColor_endingColor_(
    AppKit.NSColor.colorWithSRGBRed_green_blue_alpha_(0.09, 0.10, 0.16, 1),
    AppKit.NSColor.colorWithSRGBRed_green_blue_alpha_(0.02, 0.02, 0.05, 1)).drawInBezierPath_angle_(bg, -90)
# glow + orb
for r, a in ((330, 0.10), (290, 0.18), (255, 0.28)):
    AppKit.NSColor.colorWithSRGBRed_green_blue_alpha_(0.04, 0.52, 1, a).set()
    AppKit.NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(512 - r, 512 - r, 2 * r, 2 * r)).fill()
orb = AppKit.NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(512 - 220, 512 - 220, 440, 440))
AppKit.NSGradient.alloc().initWithColors_atLocations_colorSpace_(
    [AppKit.NSColor.colorWithSRGBRed_green_blue_alpha_(0.56, 0.83, 1, 1),
     AppKit.NSColor.colorWithSRGBRed_green_blue_alpha_(0.04, 0.52, 1, 1),
     AppKit.NSColor.colorWithSRGBRed_green_blue_alpha_(0.37, 0.17, 0.95, 1)],
    [0.0, 0.55, 1.0], AppKit.NSColorSpace.sRGBColorSpace()
).drawInBezierPath_relativeCenterPosition_(orb, (-0.35, 0.4))
img.unlockFocus()
rep = AppKit.NSBitmapImageRep.imageRepWithData_(img.TIFFRepresentation())
with tempfile.TemporaryDirectory() as d:
    png = Path(d) / "icon.png"
    rep.representationUsingType_properties_(AppKit.NSBitmapImageFileTypePNG, {}).writeToFile_atomically_(str(png), True)
    iconset = Path(d) / "icon.iconset"; iconset.mkdir()
    for size in (16, 32, 128, 256, 512):
        for scale in (1, 2):
            px = size * scale
            name = f"icon_{size}x{size}{'@2x' if scale == 2 else ''}.png"
            subprocess.run(["sips", "-z", str(px), str(px), str(png), "--out", str(iconset / name)], check=True, capture_output=True)
    subprocess.run(["iconutil", "-c", "icns", str(iconset), "-o", str(out)], check=True)
    subprocess.run(["cp", str(png), str(out.with_suffix(".png"))])
print("icon written:", out)
