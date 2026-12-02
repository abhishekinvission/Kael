"""KAEL's on-screen orb: a golden energy sphere with orbit rings, glowing particles and rising embers.

Built entirely from Core Animation layers (gradients, shape layers and particle emitters), so the
GPU draws it and Python only nudges a few numbers about 12 times a second.

States: listening (follows your voice), thinking (rings spin up, core pulses), speaking (follows
KAEL's own voice), paused/error (dims). It fades out when KAEL goes idle.
"""
from __future__ import annotations

import math
import time

import AppKit
import Quartz
from Foundation import NSMakeRect

W, H = 300, 330          # panel size
ORB_Y = 196              # orb centre, from the bottom of the panel
GOLD = (1.0, 0.70, 0.25)
AMBER = (1.0, 0.52, 0.12)
CORE = (1.0, 0.96, 0.82)


def _cg(r, g, b, a=1.0):
    return Quartz.CGColorCreateSRGB(r, g, b, a)


def _dot_image(size: int = 24, soft: bool = True):
    """A small glowing dot used by the particle emitters."""
    img = AppKit.NSImage.alloc().initWithSize_((size, size))
    img.lockFocus()
    grad = AppKit.NSGradient.alloc().initWithColors_atLocations_colorSpace_(
        [AppKit.NSColor.colorWithSRGBRed_green_blue_alpha_(1, 1, 1, 1),
         AppKit.NSColor.colorWithSRGBRed_green_blue_alpha_(1, 1, 1, 0.35 if soft else 0.9),
         AppKit.NSColor.colorWithSRGBRed_green_blue_alpha_(1, 1, 1, 0)],
        [0.0, 0.35 if soft else 0.6, 1.0], AppKit.NSColorSpace.sRGBColorSpace())
    grad.drawInRect_relativeCenterPosition_(NSMakeRect(0, 0, size, size), (0, 0))
    img.unlockFocus()
    return img.CGImageForProposedRect_context_hints_(None, None, None)[0]


def _np_image(rgba):
    """CGImage from a float RGBA array (0..1, straight alpha)."""
    import numpy as np
    h, w = rgba.shape[:2]
    a = np.clip(rgba[..., 3:4], 0, 1)
    pre = np.concatenate([np.clip(rgba[..., :3], 0, 1) * a, a], axis=2)
    data = (pre * 255 + 0.5).astype(np.uint8).tobytes()
    provider = Quartz.CGDataProviderCreateWithCFData(data)
    return Quartz.CGImageCreate(w, h, 8, 32, w * 4, Quartz.CGColorSpaceCreateWithName(Quartz.kCGColorSpaceSRGB),
                                Quartz.kCGImageAlphaPremultipliedLast, provider, None, True,
                                Quartz.kCGRenderingIntentDefault)


def _glow_image(px, stops):
    """Soft radial glow. stops: [(radius 0..1, (r, g, b, a)), ...]"""
    import numpy as np
    yy, xx = np.mgrid[0:px, 0:px].astype(np.float32)
    d = np.hypot(xx - (px - 1) / 2, yy - (px - 1) / 2) / (px / 2)
    rs = [r for r, _ in stops]
    out = np.stack([np.interp(d, rs, [c[i] for _, c in stops]) for i in range(4)], axis=2)
    return _np_image(out)


def _plasma_image(px, seed=7):
    """Molten-gold surface texture: layered smooth noise mapped to a fire palette (square, seamless enough to spin)."""
    import numpy as np
    from scipy.ndimage import gaussian_filter, zoom
    rng = np.random.default_rng(seed)
    n = np.zeros((px, px), np.float32)
    for octave, amp in ((6, 1.0), (12, 0.5), (24, 0.28), (48, 0.14)):
        g = rng.standard_normal((octave, octave)).astype(np.float32)
        n += amp * zoom(g, px / octave, order=3)[:px, :px]
    n = gaussian_filter(n, 1.2)
    n = (n - n.min()) / (n.max() - n.min())
    bands = 0.5 + 0.5 * np.sin(n * 14.0)                    # swirling filaments
    t = np.clip(0.55 * n + 0.45 * bands ** 3, 0, 1)
    pal_t = [0.0, 0.35, 0.65, 0.85, 1.0]
    pal = [(0.78, 0.30, 0.03), (0.95, 0.46, 0.08), (1.0, 0.64, 0.18), (1.0, 0.82, 0.42), (1.0, 0.96, 0.80)]
    rgb = np.stack([np.interp(t, pal_t, [c[i] for c in pal]) for i in range(3)], axis=2)
    return _np_image(np.concatenate([rgb, np.ones((px, px, 1), np.float32)], axis=2))


def _shade_image(px):
    """Lighting over the sphere: hot centre, warm limb, dark edge, soft highlight top-left, clean round edge."""
    import numpy as np
    yy, xx = np.mgrid[0:px, 0:px].astype(np.float32)
    c = (px - 1) / 2
    d = np.hypot(xx - c, yy - c) / (px / 2)
    mu = np.sqrt(np.clip(1 - d ** 2, 0, 1))                  # 1 at centre, 0 at the edge
    edge = np.clip((1 - d) * px / 2.5, 0, 1)                 # anti-aliased rim
    rgba = np.zeros((px, px, 4), np.float32)
    # dark limb (multiply-ish via black with alpha), then white-hot centre
    limb = np.clip(1 - mu, 0, 1) ** 1.6
    rgba[..., :3] = 0.08 * np.array([1.0, 0.35, 0.05])
    rgba[..., 3] = limb * 0.55 * edge
    hot = np.exp(-(d / 0.5) ** 2)
    hl = np.exp(-(((xx - c * 0.72) / (px * 0.16)) ** 2 + ((yy - c * 0.62) / (px * 0.10)) ** 2))   # y is top-down here
    fresnel = np.exp(-((d - 0.95) / 0.06) ** 2) * 0.55     # thin glowing rim, like light through a gas shell
    add = np.clip(hot * 0.95 + hl * 0.35 + fresnel, 0, 1)
    col = np.array([1.0, 0.97, 0.86])
    a = rgba[..., 3]
    out_a = add + a * (1 - add)
    rgba[..., :3] = (col * add[..., None] + rgba[..., :3] * (a * (1 - add))[..., None]) / np.maximum(out_a, 1e-6)[..., None]
    rgba[..., 3] = out_a * edge
    return _np_image(rgba)


def _image_layer(img, size):
    L = Quartz.CALayer.layer()
    L.setBounds_(((0, 0), (size, size)))
    L.setContents_(img)
    L.setContentsGravity_(Quartz.kCAGravityResizeAspect)
    return L


def _centered(layer, cx, cy):
    b = layer.bounds()
    layer.setPosition_((cx, cy))
    return layer


class OrbOverlay:
    def __init__(self):
        style = AppKit.NSWindowStyleMaskBorderless | AppKit.NSWindowStyleMaskNonactivatingPanel
        p = AppKit.NSPanel.alloc().initWithContentRect_styleMask_backing_defer_(
            NSMakeRect(0, 0, W, H), style, AppKit.NSBackingStoreBuffered, False)
        p.setLevel_(AppKit.NSStatusWindowLevel)
        p.setOpaque_(False)
        p.setBackgroundColor_(AppKit.NSColor.clearColor())
        p.setHasShadow_(False)          # a shadow is recomputed every frame for animated windows: costly
        p.setIgnoresMouseEvents_(True)
        p.setHidesOnDeactivate_(False)
        p.setCollectionBehavior_(AppKit.NSWindowCollectionBehaviorCanJoinAllSpaces
                                 | AppKit.NSWindowCollectionBehaviorFullScreenAuxiliary
                                 | AppKit.NSWindowCollectionBehaviorStationary)
        self.panel = p
        view = AppKit.NSView.alloc().initWithFrame_(NSMakeRect(0, 0, W, H))
        view.setWantsLayer_(True)
        root = view.layer()
        root.setCornerRadius_(32)
        root.setMasksToBounds_(True)
        root.setBackgroundColor_(_cg(0.015, 0.012, 0.010, 0.94))     # deep space black, a touch warm
        root.setBorderWidth_(0.6)
        root.setBorderColor_(_cg(1.0, 0.75, 0.35, 0.18))
        p.setContentView_(view)
        self.root = root
        cx, cy = W / 2, ORB_Y

        # --- rising embers (behind everything)
        self.embers = self._emitter(cx, 30, (W, 10), [self._cell(
            "ember", birth=10, life=4.5, vel=26, vel_range=14, lat=math.pi / 2, spread=0.5, scale=0.10,
            scale_range=0.06, color=AMBER, alpha_speed=-0.20, y_acc=6)])
        root.addSublayer_(self.embers)

        # --- outer glow
        self.glow = _centered(_image_layer(_glow_image(256, [(0.0, (*GOLD, 0.6)), (0.3, (*GOLD, 0.42)), (0.6, (*AMBER, 0.16)),
                                                             (1.0, (*AMBER, 0.0))]), 260), cx, cy)
        self.glow.setCompositingFilter_("screenBlendMode")
        root.addSublayer_(self.glow)

        # --- particle cloud and "data specks" around the sphere
        self.cloud = self._emitter(cx, cy, (150, 150), [
            self._cell("dust", birth=160, life=2.6, vel=14, vel_range=10, lat=0, spread=2 * math.pi, scale=0.06,
                       scale_range=0.04, color=GOLD, alpha_speed=-0.35, spin=0.6),
            self._cell("speck", birth=40, life=1.4, vel=30, vel_range=20, lat=0, spread=2 * math.pi, scale=0.035,
                       scale_range=0.02, color=CORE, alpha_speed=-0.7, soft=False)],
            shape=Quartz.kCAEmitterLayerCircle, mode=Quartz.kCAEmitterLayerOutline)
        root.addSublayer_(self.cloud)

        # --- orbit rings, tilted like the rings of a gyroscope. Each ring is drawn twice: its far half behind
        # the sphere and its near half in front, so the sphere sits inside the rings.
        self.rings = []
        ring_specs = [(1.15, 0.25, 190, 9.0, 0.55), (1.25, -0.55, 168, 13.0, 0.40), (0.35, 1.2, 205, 17.0, 0.30)]
        front_holders = []
        for i, (tilt_x, tilt_y, size, period, alpha) in enumerate(ring_specs):
            t = Quartz.CATransform3DIdentity
            t.m34 = -1.0 / 600
            t = Quartz.CATransform3DRotate(t, tilt_x, 1, 0, 0)
            t = Quartz.CATransform3DRotate(t, tilt_y, 0, 1, 0)
            near = self._near_angle(t)
            for front in (False, True):
                holder = Quartz.CATransformLayer.layer()
                holder.setFrame_(((0, 0), (W, H)))
                holder.setSublayerTransform_(t)
                half = Quartz.CALayer.layer()               # holds the ring, clipped to one half of its plane
                half.setBounds_(((0, 0), (size + 20, size + 20)))
                half.setPosition_((cx, cy))
                mask = Quartz.CALayer.layer()
                mask.setBackgroundColor_(_cg(1, 1, 1, 1))
                mask.setAnchorPoint_((0.5, 0.0))
                mask.setBounds_(((0, 0), (3 * size, 2 * size)))
                mask.setPosition_(((size + 20) / 2, (size + 20) / 2))
                mask.setTransform_(Quartz.CATransform3DMakeRotation(near - math.pi / 2 + (0 if front else math.pi), 0, 0, 1))
                half.setMask_(mask)
                ring = Quartz.CAShapeLayer.layer()
                ring.setBounds_(((0, 0), (size, size)))
                ring.setPosition_(((size + 20) / 2, (size + 20) / 2))
                ring.setPath_(Quartz.CGPathCreateWithEllipseInRect(((0, 0), (size, size)), None))
                ring.setFillColor_(None)
                ring.setStrokeColor_(_cg(*GOLD, alpha * (1.0 if front else 0.6)))
                ring.setLineWidth_(0.9 if front else 0.7)
                ring.setLineDashPattern_([2, 3] if i == 2 else None)
                spin = Quartz.CABasicAnimation.animationWithKeyPath_("transform.rotation.z")
                spin.setFromValue_(0.0)
                spin.setToValue_(2 * math.pi * (1 if i % 2 == 0 else -1))
                spin.setDuration_(period)
                spin.setRepeatCount_(1e9)
                ring.addAnimation_forKey_(spin, "spin")
                half.addSublayer_(ring)
                holder.addSublayer_(half)
                if front:
                    front_holders.append(holder)
                else:
                    root.addSublayer_(holder)
                self.rings.append(ring)

        # --- the sphere: a slowly turning molten-gold surface under fixed lighting, then a hot core
        SPH = 132
        self.sphere = Quartz.CALayer.layer()
        self.sphere.setBounds_(((0, 0), (SPH, SPH)))
        self.sphere.setPosition_((cx, cy))
        self.sphere.setCornerRadius_(SPH / 2)
        self.sphere.setMasksToBounds_(True)
        surface = _image_layer(_plasma_image(256), SPH * 1.45)   # bigger than the sphere so corners never show
        surface.setPosition_((SPH / 2, SPH / 2))
        turn = Quartz.CABasicAnimation.animationWithKeyPath_("transform.rotation.z")
        turn.setFromValue_(0.0)
        turn.setToValue_(-2 * math.pi)
        turn.setDuration_(40.0)
        turn.setRepeatCount_(1e9)
        surface.addAnimation_forKey_(turn, "turn")
        self.surface = surface
        self.sphere.addSublayer_(surface)
        shade = _image_layer(_shade_image(264), SPH)
        shade.setPosition_((SPH / 2, SPH / 2))
        self.sphere.addSublayer_(shade)
        root.addSublayer_(self.sphere)
        self.core = _centered(_image_layer(_glow_image(128, [(0.0, (1, 1, 1, 0.95)), (0.35, (*CORE, 0.6)),
                                                             (1.0, (*GOLD, 0.0))]), 70), cx, cy)
        self.core.setCompositingFilter_("screenBlendMode")
        root.addSublayer_(self.core)
        for holder in front_holders:
            root.addSublayer_(holder)

        # --- words under the orb
        self.title = self._text(NSMakeRect(16, 64, W - 32, 16), 11, AppKit.NSFontWeightSemibold, (1, 0.78, 0.45, 0.85))
        self.text = self._text(NSMakeRect(18, 16, W - 36, 44), 13.5, AppKit.NSFontWeightMedium, (1, 0.97, 0.92, 0.96))
        self.text.setMaximumNumberOfLines_(2)
        view.addSubview_(self.title)
        view.addSubview_(self.text)
        self.visible = False
        self._hide_at = 0.0
        self._level = 0.0

    # ------------------------------------------------------------------ builders
    @staticmethod
    def _near_angle(t) -> float:
        """Direction (in the ring's own plane) of the point that ends up closest to the viewer."""
        best, best_z = 0.0, -1e9
        for k in range(72):
            a = k * math.pi / 36
            x, y = math.cos(a), math.sin(a)
            z = x * t.m13 + y * t.m23 + t.m43            # Core Animation multiplies row vectors: p * M
            w = x * t.m14 + y * t.m24 + t.m44
            if z / w > best_z:
                best, best_z = a, z / w
        return best
    def _cell(self, name, birth, life, vel, vel_range, lat, spread, scale, scale_range, color, alpha_speed,
              spin=0.0, y_acc=0.0, soft=True):
        c = Quartz.CAEmitterCell.emitterCell()
        c.setName_(name)
        c.setContents_(_dot_image(24, soft))
        c.setBirthRate_(birth)
        c.setLifetime_(life)
        c.setLifetimeRange_(life * 0.4)
        c.setVelocity_(vel)
        c.setVelocityRange_(vel_range)
        c.setEmissionLongitude_(lat)
        c.setEmissionRange_(spread)
        c.setScale_(scale)
        c.setScaleRange_(scale_range)
        c.setColor_(_cg(*color, 1.0))
        c.setAlphaSpeed_(alpha_speed)
        c.setSpin_(spin)
        c.setYAcceleration_(y_acc)
        return c

    def _emitter(self, x, y, size, cells, shape=None, mode=None):
        e = Quartz.CAEmitterLayer.layer()
        e.setFrame_(((0, 0), (W, H)))
        e.setEmitterPosition_((x, y))
        e.setEmitterSize_(size)
        e.setEmitterShape_(shape or Quartz.kCAEmitterLayerLine)
        if mode:
            e.setEmitterMode_(mode)
        e.setRenderMode_(Quartz.kCAEmitterLayerAdditive)
        e.setEmitterCells_(cells)
        return e

    @staticmethod
    def _text(frame, size, weight, rgba):
        t = AppKit.NSTextField.labelWithString_("")
        t.setFrame_(frame)
        t.setAlignment_(AppKit.NSTextAlignmentCenter)
        t.setFont_(AppKit.NSFont.systemFontOfSize_weight_(size, weight))
        t.setTextColor_(AppKit.NSColor.colorWithSRGBRed_green_blue_alpha_(*rgba))
        t.setLineBreakMode_(AppKit.NSLineBreakByWordWrapping)
        t.cell().setWraps_(True)
        t.cell().setTruncatesLastVisibleLine_(True)
        t.setUsesSingleLineMode_(False)
        return t

    # ------------------------------------------------------------------ show / hide
    def _place(self):
        vf = AppKit.NSScreen.mainScreen().visibleFrame()
        self.panel.setFrameOrigin_((vf.origin.x + (vf.size.width - W) / 2, vf.origin.y + vf.size.height - H - 14))

    def _run(self, on: bool):
        """Pause every animation and particle while hidden, so the orb costs nothing when KAEL is idle."""
        self.root.setSpeed_(1.0 if on else 0.0)
        for e in (self.embers, self.cloud):
            e.setBirthRate_(1.0 if on else 0.0)

    def show(self):
        if not self.visible:
            self._gen = getattr(self, "_gen", 0) + 1
            self._place()
            self._run(True)
            self.panel.setAlphaValue_(0.0)
            self.panel.orderFrontRegardless()
            self.panel.animator().setAlphaValue_(1.0)
            self.visible = True

    def hide(self):
        if self.visible:
            self.visible = False
            gen = self._gen

            def done():
                if not self.visible and gen == self._gen:     # not shown again during the fade
                    self.panel.orderOut_(None)
                    self._run(False)
                    self._last_text = None
            def fade(ctx):
                ctx.setDuration_(0.35)
                self.panel.animator().setAlphaValue_(0.0)
            AppKit.NSAnimationContext.runAnimationGroup_completionHandler_(fade, done)

    # ------------------------------------------------------------------ live update (~12 times a second)
    def update(self, state: str, title: str, text: str, level: float):
        now = time.monotonic()
        if state in ("listening", "thinking", "speaking", "error", "paused"):
            self._hide_at = now + (6.0 if state in ("error", "paused") else 2.5)
            self.show()
        elif self.visible and now > self._hide_at:
            self.hide()
        if not self.visible:
            return
        if (title, text) != getattr(self, "_last_text", None):     # re-render text only when it changes
            self._last_text = (title, text)
            self.title.setStringValue_(title.upper() if title else "")
            self.text.setStringValue_(text)
        self._level += (min(1.0, level) - self._level) * 0.45            # smooth the meter
        lv = self._level
        Quartz.CATransaction.begin()
        Quartz.CATransaction.setAnimationDuration_(0.09)
        if state == "listening":
            scale, glow, dust, ring_speed = 0.92 + 0.38 * lv, 0.55 + 0.45 * lv, 50 + 330 * lv, 1.0
        elif state == "speaking":
            scale, glow, dust, ring_speed = 0.95 + 0.30 * lv, 0.60 + 0.40 * lv, 70 + 280 * lv, 1.3
        elif state == "thinking":
            pulse = 0.5 + 0.5 * math.sin(now * 5.0)
            scale, glow, dust, ring_speed = 0.9 + 0.06 * pulse, 0.45 + 0.25 * pulse, 200, 3.2
        else:  # paused, error
            scale, glow, dust, ring_speed = 0.82, 0.18, 10, 0.3
        for layer in (self.sphere, self.core):
            layer.setTransform_(Quartz.CATransform3DMakeScale(scale, scale, 1))
        self.glow.setTransform_(Quartz.CATransform3DMakeScale(0.85 + 0.35 * glow, 0.85 + 0.35 * glow, 1))
        self.glow.setOpacity_(glow)
        self.core.setOpacity_(0.75 + 0.25 * glow)
        self.cloud.setValue_forKeyPath_(dust, "emitterCells.dust.birthRate")
        self.cloud.setValue_forKeyPath_(20 + dust * 0.25, "emitterCells.speck.birthRate")
        self.cloud.setEmitterSize_((150 * scale, 150 * scale))
        if ring_speed != getattr(self, "_ring_speed", 1.0):
            t = Quartz.CACurrentMediaTime()
            for r in self.rings + [self.surface]:      # change speed without anything jumping
                r.setTimeOffset_(r.convertTime_fromLayer_(t, None))
                r.setBeginTime_(t)
                r.setSpeed_(ring_speed)
            self._ring_speed = ring_speed
        self.root.setOpacity_(0.55 if state in ("paused", "error") else 1.0)
        Quartz.CATransaction.commit()
