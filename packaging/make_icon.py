"""Draws KAEL's app icon: a glass orb holding a spiral galaxy, on a deep-space rounded square.
Procedural (numpy), so it can be re-rendered at any size. Replace packaging/icons/kael.icns with your own art
if you like, and rebuild.

usage: .venv/bin/python packaging/make_icon.py packaging/icons/kael.icns
"""
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from scipy.ndimage import gaussian_filter

S = 1024
rng = np.random.default_rng(42)
yy, xx = np.mgrid[0:S, 0:S].astype(np.float32)


def squircle_mask(size=S, body=824, radius=0.2237):
    """macOS icon body (824 of 1024) with continuous-corner rounding, anti-aliased."""
    off = (size - body) / 2
    r = body * radius
    x = np.clip(np.abs(xx - size / 2) - (body / 2 - r), 0, None)
    y = np.clip(np.abs(yy - size / 2) - (body / 2 - r), 0, None)
    d = (x ** 2.6 + y ** 2.6) ** (1 / 2.6) - r      # smooth (squircle-like) corners
    return np.clip(0.5 - d, 0, 1)


def splat(img, xs, ys, cols, weights):
    xi, yi = np.clip(xs.astype(int), 0, S - 1), np.clip(ys.astype(int), 0, S - 1)
    for c in range(3):
        np.add.at(img[..., c], (yi, xi), cols[:, c] * weights)


img = np.zeros((S, S, 3), np.float32)
cx, cy, R = S / 2, S / 2 + 6, 318.0

# deep-space background with a faint purple nebula
r_bg = np.hypot(xx - cx, yy - cy) / (S / 2)
img += np.stack([0.020, 0.018, 0.055]) * (1.4 - r_bg)[..., None].clip(0, 1.4)
for (bx, by, rad, col, amp) in [(300, 330, 260, (0.35, 0.10, 0.55), 0.55), (760, 700, 300, (0.05, 0.22, 0.55), 0.5),
                                (720, 260, 200, (0.55, 0.08, 0.40), 0.35)]:
    g = np.exp(-((xx - bx) ** 2 + (yy - by) ** 2) / (2 * rad ** 2))
    img += np.array(col)[None, None] * (g * amp)[..., None] * 0.35

# background stars
n = 900
sx, sy = rng.uniform(80, S - 80, n), rng.uniform(80, S - 80, n)
far = np.hypot(sx - cx, sy - cy) > R + 20
stars = np.zeros_like(img)
splat(stars, sx[far], sy[far], np.ones((far.sum(), 3)) * np.array([0.85, 0.9, 1.0]), rng.uniform(0.3, 1.6, far.sum()))
img += gaussian_filter(stars, (0.7, 0.7, 0)) * 1.6

# the galaxy: two logarithmic arms plus a bulge, tilted like a disc seen at an angle
galaxy = np.zeros_like(img)
N = 60000
arm = rng.integers(0, 2, N)
t = rng.gamma(2.0, 0.55, N)                      # distance along the arm
theta = t * 2.6 + arm * np.pi + rng.normal(0, 0.28, N)
rad = 18 + 92 * t + rng.normal(0, 10 + 6 * t, N)
gx, gy = rad * np.cos(theta), rad * np.sin(theta)
tilt, rot = 0.62, -0.5
px = gx * np.cos(rot) - gy * tilt * np.sin(rot)
py = gx * np.sin(rot) + gy * tilt * np.cos(rot)
dist = np.clip(rad / 300, 0, 1)
cols = np.stack([0.35 + 0.55 * (1 - dist) ** 2, 0.45 + 0.35 * (1 - dist) ** 2, 1.0 - 0.05 * dist], 1)
cols = np.where((rng.random(N) < 0.18)[:, None], np.array([1.0, 0.45, 0.85]), cols)   # magenta star-forming knots
splat(galaxy, cx + px, cy + py, cols, rng.uniform(0.04, 0.18, N) * (1.15 - dist))
galaxy = gaussian_filter(galaxy, (1.0, 1.0, 0)) * 5 + gaussian_filter(galaxy, (7, 7, 0)) * 16
core = np.exp(-((xx - cx) ** 2 + ((yy - cy) / 0.8) ** 2) / (2 * 18 ** 2))
galaxy += np.array([1.0, 0.86, 0.62])[None, None] * (core * 2.2)[..., None]
glow = np.exp(-((xx - cx) ** 2 + (yy - cy) ** 2) / (2 * 120 ** 2))
galaxy += np.array([0.35, 0.25, 0.9])[None, None] * (glow * 0.55)[..., None]

# glass orb: the galaxy sits inside a sphere with a dark rim, a soft blue rim light and a highlight
d = np.hypot(xx - cx, yy - cy)
inside = np.clip(R - d + 0.5, 0, 1)
orb_shade = 0.22 + 0.78 * np.clip(1 - (d / R) ** 6, 0, 1)
img = img * (1 - inside[..., None]) + (galaxy * orb_shade[..., None] + np.array([0.02, 0.02, 0.07])) * inside[..., None]
rim = np.exp(-((d - R) ** 2) / (2 * 5.0 ** 2))
img += np.array([0.35, 0.55, 1.0])[None, None] * (rim * 0.9)[..., None]
outer = np.exp(-np.clip(d - R, 0, None) / 38) * (d > R)
img += np.array([0.20, 0.25, 0.75])[None, None] * (outer * 0.35)[..., None]
hl = np.exp(-(((xx - (cx - 120)) / 150) ** 2 + ((yy - (cy - 175)) / 70) ** 2)) * inside
img += (hl * 0.16)[..., None]

# tone map, gamma, mask
img = 1 - np.exp(-img * 1.15)
img = np.clip(img, 0, 1) ** (1 / 1.1)
alpha = squircle_mask()
rgba = np.dstack([img * alpha[..., None], alpha])            # premultiplied for AppKit
rgba8 = (np.clip(rgba, 0, 1) * 255).astype(np.uint8)

out = Path(sys.argv[1])
out.parent.mkdir(parents=True, exist_ok=True)
import AppKit  # noqa: E402

rep = AppKit.NSBitmapImageRep.alloc().initWithBitmapDataPlanes_pixelsWide_pixelsHigh_bitsPerSample_samplesPerPixel_hasAlpha_isPlanar_colorSpaceName_bytesPerRow_bitsPerPixel_(
    None, S, S, 8, 4, True, False, AppKit.NSDeviceRGBColorSpace, S * 4, 32)
buf = rep.bitmapData()
buf[:] = rgba8.tobytes()
png = out.with_suffix(".png")
rep.representationUsingType_properties_(AppKit.NSBitmapImageFileTypePNG, {}).writeToFile_atomically_(str(png), True)
with tempfile.TemporaryDirectory() as d:
    iconset = Path(d) / "icon.iconset"
    iconset.mkdir()
    for size in (16, 32, 128, 256, 512):
        for scale in (1, 2):
            px = size * scale
            name = f"icon_{size}x{size}{'@2x' if scale == 2 else ''}.png"
            subprocess.run(["sips", "-z", str(px), str(px), str(png), "--out", str(iconset / name)],
                           check=True, capture_output=True)
    subprocess.run(["iconutil", "-c", "icns", str(iconset), "-o", str(out)], check=True)
print("icon written:", out, "and", png)
