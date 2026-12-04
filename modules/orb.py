"""KAEL's on-screen orb: a cyan holographic globe. Glowing wireframe rings turn in 3D around a small
inner gyroscope, with shimmering data specks, faint scan lines and drifting bokeh. There is no solid sphere.

Built entirely from Core Animation layers (shape layers in 3D, particle emitters and a few pre-drawn
images), so the GPU does the drawing and Python only nudges a few numbers about 12 times a second.

States: listening (follows your voice), thinking (the globe spins up, the core pulses), speaking
(follows KAEL's own voice, the core flares), paused/error (dims). It fades out when KAEL goes idle,
and every animation stops while it is hidden.
"""
from __future__ import annotations

import math
import time

import AppKit
import Quartz
from Foundation import NSMakeRect

W, H = 300, 330          # panel size
ORB_Y = 196              # globe centre, from the bottom of the panel
R = 92                   # globe radius
CYAN = (0.38, 0.88, 1.0)
BLUE = (0.16, 0.52, 1.0)
ICE = (0.86, 0.97, 1.0)


def _cg(r, g, b, a=1.0):
    return Quartz.CGColorCreateSRGB(r, g, b, a)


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
    return _np_image(np.stack([np.interp(d, rs, [c[i] for _, c in stops]) for i in range(4)], axis=2))


def _sprite(w, h, soft=True):
    """A small glowing dot (w == h) or a short data dash (w > h) for the particle emitters."""
    import numpy as np
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    dx = np.clip(np.abs(xx - (w - 1) / 2) - (w - h) / 2, 0, None) / (h / 2)
    dy = np.abs(yy - (h - 1) / 2) / (h / 2)
    d = np.hypot(dx, dy)
    a = np.clip(1 - d, 0, 1) ** (1.6 if soft else 0.6)
    return _np_image(np.dstack([np.ones((h, w, 3), np.float32), a]))


def _scanlines_image(px):
    """Faint horizontal latitude lines inside a circle, brighter towards the rim (a hologram shell)."""
    import numpy as np
    yy, xx = np.mgrid[0:px, 0:px].astype(np.float32)
    c = (px - 1) / 2
    d = np.hypot(xx - c, yy - c) / (px / 2)
    lines = (np.sin(yy * math.pi / 4.0) > 0.86).astype(np.float32)
    shell = np.clip(d, 0, 1) ** 2.5 * 0.55 + 0.08
    edge = np.clip((1 - d) * px / 3, 0, 1)
    a = lines * shell * edge * 0.28
    rgb = np.ones((px, px, 3), np.float32) * np.array(CYAN, np.float32)
    return _np_image(np.dstack([rgb, a]))


def _full(layer):
    """Make a layer cover the panel, with its pivot at the globe's centre (so rotations stay centred)."""
    layer.setAnchorPoint_((0.5, ORB_Y / H))
    layer.setFrame_(((0, 0), (W, H)))
    return layer


def _image_layer(img, size):
    L = Quartz.CALayer.layer()
    L.setBounds_(((0, 0), (size, size)))
    L.setContents_(img)
    L.setContentsGravity_(Quartz.kCAGravityResizeAspect)
    return L


def _spin(layer, key, turns, period):
    a = Quartz.CABasicAnimation.animationWithKeyPath_(key)
    a.setFromValue_(0.0)
    a.setToValue_(2 * math.pi * turns)
    a.setDuration_(period)
    a.setRepeatCount_(1e9)
    layer.addAnimation_forKey_(a, "spin")


def _ring(radius, color, alpha, width, glow=True, dash=None):
    """A circle of the given radius drawn as a bright line with a soft halo. Returns one plain layer."""
    holder = Quartz.CALayer.layer()
    size = 2 * radius + 12
    holder.setBounds_(((0, 0), (size, size)))
    path = Quartz.CGPathCreateWithEllipseInRect(((6, 6), (2 * radius, 2 * radius)), None)
    strokes = [(width * 7.0, alpha * 0.10), (width * 3.4, alpha * 0.26), (width * 1.6, alpha * 0.6), (width * 0.8, min(1.0, alpha * 1.2))] if glow else [(width, alpha)]
    for w, a in strokes:
        s = Quartz.CAShapeLayer.layer()
        s.setFrame_(((0, 0), (size, size)))
        s.setPath_(path)
        s.setFillColor_(None)
        s.setStrokeColor_(_cg(*color, a))
        s.setLineWidth_(w)
        if dash:
            s.setLineDashPattern_(dash)
        holder.addSublayer_(s)
    holder.setShouldRasterize_(True)          # draw the strokes once; the GPU then only moves the bitmap in 3D
    holder.setRasterizationScale_(2.0)
    return holder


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
        root.setBackgroundColor_(_cg(0.004, 0.010, 0.018, 0.95))     # deep space, a touch blue
        root.setBorderWidth_(0.6)
        root.setBorderColor_(_cg(*CYAN, 0.16))
        p.setContentView_(view)
        self.root = root
        cx, cy = W / 2, ORB_Y

        # --- drifting bokeh across the whole panel (behind everything)
        self.bokeh = self._emitter(W / 2, H / 2, (W, H), [
            self._cell("bokeh", _sprite(32, 32), birth=6, life=6.0, vel=6, vel_range=5, lat=0, spread=2 * math.pi,
                       scale=0.3, scale_range=0.2, color=CYAN, alpha=0.7, alpha_speed=-0.09),
            self._cell("mote", _sprite(16, 16), birth=10, life=4.0, vel=8, vel_range=6, lat=0, spread=2 * math.pi,
                       scale=0.14, scale_range=0.08, color=BLUE, alpha=0.8, alpha_speed=-0.2)],
            shape=Quartz.kCAEmitterLayerRectangle, mode=Quartz.kCAEmitterLayerSurface)
        root.addSublayer_(self.bokeh)

        # --- soft glow behind the globe
        self.glow = _image_layer(_glow_image(256, [(0.0, (*CYAN, 0.42)), (0.45, (*BLUE, 0.24)), (0.75, (*BLUE, 0.08)),
                                                   (1.0, (*BLUE, 0.0))]), 300)
        self.glow.setPosition_((cx, cy))
        self.glow.setCompositingFilter_("screenBlendMode")
        root.addSublayer_(self.glow)

        # --- hologram shell: faint scan lines and shimmering data specks inside the globe
        self.scan = _image_layer(_scanlines_image(256), 2 * R)
        self.scan.setPosition_((cx, cy))
        root.addSublayer_(self.scan)
        self.data = self._emitter(cx, cy, (2 * R - 14, 2 * R - 14), [
            self._cell("dash", _sprite(30, 6, soft=False), birth=110, life=1.6, vel=10, vel_range=6, lat=0, spread=0.15,
                       scale=0.22, scale_range=0.12, color=CYAN, alpha=0.9, alpha_speed=-0.55),
            self._cell("speck", _sprite(12, 12, soft=False), birth=60, life=1.2, vel=4, vel_range=4, lat=0,
                       spread=2 * math.pi, scale=0.18, scale_range=0.1, color=ICE, alpha=1.0, alpha_speed=-0.8)],
            shape=Quartz.kCAEmitterLayerCircle, mode=Quartz.kCAEmitterLayerSurface)
        root.addSublayer_(self.data)

        # --- 3D stage: the globe of meridian rings and the inner gyroscope
        stage = Quartz.CALayer.layer()
        stage.setFrame_(((0, 0), (W, H)))
        persp = Quartz.CATransform3DIdentity
        persp.m34 = -1.0 / 1500
        stage.setSublayerTransform_(persp)
        root.addSublayer_(stage)
        self.stage = stage
        self.spinners = []        # layers whose spin speed follows the state

        globe = _full(Quartz.CATransformLayer.layer())          # turns around its vertical axis
        tilt = _full(Quartz.CATransformLayer.layer())           # leans the axis a little
        tilt.setTransform_(Quartz.CATransform3DMakeRotation(0.20, 0, 0, 1))
        tilt.addSublayer_(globe)
        stage.addSublayer_(tilt)
        for k, (alpha, width) in enumerate([(1.0, 2.0), (0.6, 1.2), (0.9, 1.7), (0.5, 1.1)]):
            ring = _ring(R, CYAN, alpha, width)
            ring.setPosition_((cx, cy))
            ring.setTransform_(Quartz.CATransform3DMakeRotation(k * math.pi / 4, 0, 1, 0))
            globe.addSublayer_(ring)
        equator = _ring(R, BLUE, 0.55, 0.9, dash=[1.5, 3.5])
        equator.setPosition_((cx, cy))
        equator.setTransform_(Quartz.CATransform3DMakeRotation(math.pi / 2, 1, 0, 0))
        globe.addSublayer_(equator)
        _spin(globe, "transform.rotation.y", 1, 14.0)
        self.spinners.append(globe)

        # inner gyroscope: two small rings at odd angles, turning both ways
        for k, (rx, ry, period, radius) in enumerate([(1.1, 0.3, 6.0, 30), (0.4, 1.2, 8.5, 22)]):
            g = _full(Quartz.CATransformLayer.layer())
            t = Quartz.CATransform3DMakeRotation(rx, 1, 0, 0)
            t = Quartz.CATransform3DRotate(t, ry, 0, 1, 0)
            g.setTransform_(t)
            ring = _ring(radius, CYAN, 0.75, 1.0)
            ring.setPosition_((cx, cy))
            g.addSublayer_(ring)
            stage.addSublayer_(g)
            _spin(ring, "transform.rotation.y", -1 if k == 0 else 1, period)
            self.spinners.append(ring)

        self.outline = _ring(R + 1, ICE, 0.35, 0.8)          # the silhouette stays round while the rings turn
        self.outline.setPosition_((cx, cy))
        root.addSublayer_(self.outline)

        # core: a soft point of light (no solid disc) that flares with KAEL's voice
        self.core = _image_layer(_glow_image(128, [(0.0, (1, 1, 1, 0.95)), (0.12, (*ICE, 0.7)), (0.4, (*CYAN, 0.22)),
                                                   (1.0, (*BLUE, 0.0))]), 90)
        self.core.setPosition_((cx, cy))
        self.core.setCompositingFilter_("screenBlendMode")
        root.addSublayer_(self.core)

        for layer in (self.stage, self.data):            # scale around the globe's centre, not the panel's
            _full(layer)

        # --- words under the globe
        self.title = self._text(NSMakeRect(16, 64, W - 32, 16), 11, AppKit.NSFontWeightSemibold, (0.55, 0.9, 1.0, 0.9))
        self.text = self._text(NSMakeRect(18, 16, W - 36, 44), 13.5, AppKit.NSFontWeightMedium, (0.93, 0.98, 1.0, 0.96))
        self.text.setMaximumNumberOfLines_(2)
        view.addSubview_(self.title)
        view.addSubview_(self.text)
        self.visible = False
        self._hide_at = 0.0
        self._level = 0.0
        self._speed = 1.0
        self._gen = 0
        self._last_text = None

    # ------------------------------------------------------------------ builders
    @staticmethod
    def _cell(name, img, birth, life, vel, vel_range, lat, spread, scale, scale_range, color, alpha, alpha_speed):
        c = Quartz.CAEmitterCell.emitterCell()
        c.setName_(name)
        c.setContents_(img)
        c.setBirthRate_(birth)
        c.setLifetime_(life)
        c.setLifetimeRange_(life * 0.4)
        c.setVelocity_(vel)
        c.setVelocityRange_(vel_range)
        c.setEmissionLongitude_(lat)
        c.setEmissionRange_(spread)
        c.setScale_(scale)
        c.setScaleRange_(scale_range)
        c.setColor_(_cg(*color, alpha))
        c.setAlphaRange_(0.4)
        c.setAlphaSpeed_(alpha_speed)
        return c

    @staticmethod
    def _emitter(x, y, size, cells, shape, mode):
        e = Quartz.CAEmitterLayer.layer()
        e.setFrame_(((0, 0), (W, H)))
        e.setEmitterPosition_((x, y))
        e.setEmitterSize_(size)
        e.setEmitterShape_(shape)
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
        for e in (self.bokeh, self.data):
            e.setBirthRate_(1.0 if on else 0.0)

    def show(self):
        if not self.visible:
            self._gen += 1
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

            def fade(ctx):                     # blocks given to AppKit must return None
                ctx.setDuration_(0.35)
                self.panel.animator().setAlphaValue_(0.0)

            def done():
                if not self.visible and gen == self._gen:     # not shown again during the fade
                    self.panel.orderOut_(None)
                    self._run(False)
                    self._last_text = None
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
        if (title, text) != self._last_text:          # re-render text only when it changes
            self._last_text = (title, text)
            self.title.setStringValue_(title.upper() if title else "")
            self.text.setStringValue_(text)
        self._level += (min(1.0, level) - self._level) * 0.45            # smooth the meter
        lv = self._level
        if state == "listening":
            scale, glow, core, data, speed = 0.94 + 0.16 * lv, 0.55 + 0.45 * lv, 0.45 + 0.4 * lv, 0.6 + 1.6 * lv, 1.0
        elif state == "speaking":
            scale, glow, core, data, speed = 0.97 + 0.10 * lv, 0.65 + 0.35 * lv, 0.6 + 0.9 * lv, 0.8 + 1.2 * lv, 1.4
        elif state == "thinking":
            pulse = 0.5 + 0.5 * math.sin(now * 5.0)
            scale, glow, core, data, speed = 0.95 + 0.03 * pulse, 0.5 + 0.3 * pulse, 0.5 + 0.5 * pulse, 1.6, 3.5
        else:  # paused, error
            scale, glow, core, data, speed = 0.9, 0.2, 0.25, 0.1, 0.3
        Quartz.CATransaction.begin()
        Quartz.CATransaction.setAnimationDuration_(0.09)
        s = Quartz.CATransform3DMakeScale(scale, scale, 1)
        for layer in (self.scan, self.outline, self.stage, self.data):
            layer.setTransform_(s)
        self.glow.setOpacity_(glow)
        self.glow.setTransform_(Quartz.CATransform3DMakeScale(0.85 + 0.3 * glow, 0.85 + 0.3 * glow, 1))
        c = 0.7 + 0.8 * core
        self.core.setTransform_(Quartz.CATransform3DMakeScale(c, c, 1))
        self.core.setOpacity_(min(1.0, 0.5 + 0.5 * core))
        self.data.setBirthRate_(data)
        if speed != self._speed:
            t = Quartz.CACurrentMediaTime()
            for layer in self.spinners:                  # change speed without anything jumping
                layer.setTimeOffset_(layer.convertTime_fromLayer_(t, None))
                layer.setBeginTime_(t)
                layer.setSpeed_(speed)
            self._speed = speed
        self.root.setOpacity_(0.55 if state in ("paused", "error") else 1.0)
        Quartz.CATransaction.commit()
