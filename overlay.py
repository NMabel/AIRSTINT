"""SteamVR compositor surfaces for AIRSTINT."""
import ctypes
from pathlib import Path
import sys
import math
import time
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont
from wheel_mesh import render_wheel
import json
import copy
import threading
import panel_ui
import pacing
import carbon_dashboard as cd
from carbon_dashboard import (WIDTH as DASHBOARD_WIDTH, HEIGHT as DASHBOARD_HEIGHT, button_at, render_panel,
                              dashboard_icon)

WHEEL_ANGLE_EPSILON = .02        # degrees; finer than anything visible, so the wheel moves smoothly
OLD_PANEL_WIDTH = 1600         # the panel's width before the 16:9 layout
CLOSED_DASHBOARD_INTERVAL = .5   # keep the hidden panel roughly fresh so it never opens stale

SIZE = 512
def font(size):
    try: return ImageFont.truetype('arial.ttf', size)
    except OSError: return ImageFont.load_default()

def wheel_image(angle):
    return render_wheel(angle, SIZE)

def dashboard_icon_image():
    """Use the approved driver badge for the SteamVR dashboard tab."""
    badge = dashboard_icon()
    if badge is not None:
        return badge
    return Image.new('RGBA', (SIZE, SIZE), (4, 5, 6, 255))

def splash_image():
    """The start-up logo: the badge and wordmark on a soft dark card, so it reads against any scene."""
    width, height = 1024, 480
    card = Image.new('RGBA', (width, height), (0, 0, 0, 0))
    ImageDraw.Draw(card).rounded_rectangle((8, 8, width - 9, height - 9), radius=44, fill=(4, 5, 6, 232),
                                           outline=(58, 64, 74, 255), width=3)
    badge = cd._assets().get('badge')
    mark = cd._assets().get('wordmark')
    if badge is not None:
        badge = badge.copy()
        badge.thumbnail((250, 250), Image.Resampling.LANCZOS)
        card.alpha_composite(badge, (70, (height - badge.height) // 2))
    if mark is not None:
        mark = mark.copy()
        mark.thumbnail((560, 200), Image.Resampling.LANCZOS)
        card.alpha_composite(mark, (width - 70 - mark.width, (height - mark.height) // 2))
    elif badge is None:
        ImageDraw.Draw(card).text((width // 2 - 120, height // 2 - 20), 'AIRSTINT', font=font(48), fill=(241, 243, 246))
    return card


SPLASH_SECONDS = 5.0            # the whole start-up show; the wheel appears when it ends
SPLASH_FADE_IN = .2
SPLASH_FADE_OUT = (4.3, 5.0)    # (static fallback card only) dissolves into the scene at the end


def splash_alpha(elapsed):
    """Opacity of the splash card: a short fade in, then a smooth dissolve at the end of the motion."""
    def smooth(p):
        p = min(1., max(0., p))
        return p * p * p * (p * (p * 6 - 15) + 10)
    return smooth(elapsed / SPLASH_FADE_IN) * (1. - smooth((elapsed - SPLASH_FADE_OUT[0]) / (SPLASH_FADE_OUT[1] - SPLASH_FADE_OUT[0])))


class _SplashOverlay:
    """Shared plumbing: a head-locked overlay in front of the eyes."""
    def __init__(self, vr, width, key='airstint.splash', label='AIRSTINT'):
        self.vr, self.api = vr, vr.VROverlay()
        self.handle = self.api.createOverlay(key, label)
        self.alpha = None
        transform = vr.HmdMatrix34_t()
        for i in range(3): transform.m[i][i] = 1.0
        transform.m[1][3] = -.04
        transform.m[2][3] = -1.3
        self.api.setOverlayWidthInMeters(self.handle, width)
        self.api.setOverlayTransformTrackedDeviceRelative(self.handle, vr.k_unTrackedDeviceIndex_Hmd, transform)

    def set_alpha(self, alpha):
        alpha = max(0., min(1., float(alpha)))
        if self.alpha is None or abs(alpha - self.alpha) >= .004:
            self.api.setOverlayAlpha(self.handle, alpha)
            self.alpha = alpha

    def close(self):
        if self.handle is not None:
            try: self.api.destroyOverlay(self.handle)
            except Exception: pass
            self.handle = None


SLIDE_DISTANCE = .42             # metres below its resting place that the logo starts and ends
SLIDE_IN = .8                    # seconds to rise into place
SLIDE_OUT = (4.1, 5.0)           # when it sinks back down; the motion's own fade-out runs over the same time


def splash_offset(elapsed):
    """Vertical offset (metres, negative = below centre): rises from the bottom to the middle, holds, then sinks again."""
    rise = min(1., max(0., elapsed / SLIDE_IN))
    rise = 1 - (1 - rise) ** 3                                   # ease out: arrives gently
    sink = min(1., max(0., (elapsed - SLIDE_OUT[0]) / (SLIDE_OUT[1] - SLIDE_OUT[0])))
    sink = sink ** 3                                              # ease in: leaves gently
    return -SLIDE_DISTANCE * ((1 - rise) + sink)


def splash_fade_in(elapsed):
    p = min(1., max(0., elapsed / .5))
    return p * p * (3 - 2 * p)


SPLASH_RECOLOUR = (2.4, 3.2)        # seconds: the logo turns from black and white to blue in this window
MOTION_REST = 1.6                   # the approved motion is at rest from ~1.55 s until its fade-out at 2.1 s; it is paused here...
MOTION_FADE = 2.1                   # ...(identical picture) until the show's exit starts, when its own 0.9 s fade-out plays
MOTION_EXIT = SLIDE_OUT[0]
STINT_BLUE = '#347EBC'              # the lighter blue of the Cobalt emblem; the STINT half of the wordmark uses it
LOGO_BOX = (190, 200, 1090, 520)    # the emblem and wordmark inside a 1280 x 720 frame
WIPE_LEAN = .5                      # the wipe front tilts: bottom-left leads, like the emblem's own diagonal
WIPE_FEATHER = 60


def _smooth(p):
    p = min(1., max(0., p))
    return p * p * p * (p * (p * 6 - 15) + 10)


def splash_state(elapsed):
    """(motion frame 0-359, recolour wipe 0-1) for a moment in the 5 s show. The approved motion plays its entrance,
    rests on its finished pose while the logo morphs to blue, and plays its fade-out at the end."""
    motion_time = min(elapsed, MOTION_REST) if elapsed < MOTION_EXIT else MOTION_FADE + (elapsed - MOTION_EXIT)
    start, end = SPLASH_RECOLOUR
    wipe = _smooth((elapsed - start) / (end - start))
    return min(359, max(0, int(motion_time * 120))), round(wipe * 90) / 90


def render_splash(motion, motion_index, wipe, size=(1280, 720)):
    """One transparent frame: black emblem and white wordmark at wipe 0, blue emblem and blue STINT at wipe 1, and a
    soft diagonal light wipe sweeping left to right across the whole logo in between."""
    elapsed = motion_index / 120.0
    if wipe <= 0:
        return motion.render_frame(elapsed, size, palette='obsidian', transparent=True, pullback=False)
    blue = motion.render_frame(elapsed, size, palette='cobalt', transparent=True, pullback=False, stint=STINT_BLUE)
    if wipe >= 1:
        return blue
    black = motion.render_frame(elapsed, size, palette='obsidian', transparent=True, pullback=False)
    box = LOGO_BOX
    width, height = box[2] - box[0], box[3] - box[1]
    middle = size[1] / 2
    # u = x + LEAN * (middle - y) is constant along the wipe front; the logo spans u from low to high.
    low = box[0] + WIPE_LEAN * (middle - box[3]) - WIPE_FEATHER
    high = box[2] + WIPE_LEAN * (middle - box[1]) + WIPE_FEATHER
    edge = low + (high - low) * wipe

    def front(u):    # polygon of everything left of the line u = const, in region coordinates
        x_top = u - WIPE_LEAN * (middle - box[1]) - box[0]
        x_bottom = u - WIPE_LEAN * (middle - box[3]) - box[0]
        return [(-width, 0), (x_top, 0), (x_bottom, height), (-width, height)]

    reveal = Image.new('L', (width, height), 0)
    ImageDraw.Draw(reveal).polygon(front(edge), fill=255)
    reveal = reveal.filter(ImageFilter.GaussianBlur(WIPE_FEATHER / 2.5))
    mixed = Image.composite(blue.crop(box), black.crop(box), reveal)
    # A narrow bright band rides the wipe edge, limited to where the logo actually is.
    band = Image.new('L', (width, height), 0)
    ImageDraw.Draw(band).polygon(front(edge + 6), fill=150)
    ImageDraw.Draw(band).polygon(front(edge - 6), fill=0)
    band = band.filter(ImageFilter.GaussianBlur(9))
    glow = Image.new('RGBA', (width, height), (235, 242, 255, 255))
    glow.putalpha(ImageChops.multiply(band, mixed.getchannel('A')))
    mixed.alpha_composite(glow)
    black.paste(mixed, box[:2])
    return black


def splash_frame(motion, elapsed, size=(1280, 720)):
    """The frame for a moment in the show (see splash_state)."""
    return render_splash(motion, *splash_state(elapsed), size)


def splash_motion(elapsed):
    """(seconds into the approved motion, recolour wipe 0-1) for a moment in the show, as continuous values."""
    elapsed = float(elapsed)
    motion_time = min(elapsed, MOTION_REST) if elapsed < MOTION_EXIT else MOTION_FADE + (elapsed - MOTION_EXIT)
    start, end = SPLASH_RECOLOUR
    return motion_time, _smooth((elapsed - start) / (end - start))


class AnimatedSplash(_SplashOverlay):
    """The start-up show in front of the eyes: transparent background, black emblem and white wordmark rising in from
    the bottom, morphing to the blue emblem and a blue STINT, then sinking back down while fading out.

    Everything is drawn on the GPU (gpu_splash.SplashRenderer) once per bridge loop, so it moves at the headset's
    refresh rate with continuous time; drawing a frame costs well under a millisecond. The texture is premultiplied
    (see the overlay flag) and goes to SteamVR directly: streaming pictures through SetOverlayRaw strobes. The
    OpenGL context lives on the calling thread (the bridge's start-up loop), which also owns the timing."""
    frame_size = (1920, 1080)
    width = 1.0                    # metres; the emblem and wordmark fill about 70 % of it
    rest = (0., -.04, -1.3)        # resting place relative to the eyes: centred, a touch low, 1.3 m ahead

    def __init__(self, vr):
        import moderngl
        import brand_motion
        from gpu_splash import SplashRenderer
        super().__init__(vr, self.width)
        self.api.setOverlayFlag(self.handle, vr.VROverlayFlags_IsPremultiplied, True)
        self.ctx = moderngl.create_standalone_context()
        self.renderer = SplashRenderer(self.ctx, brand_motion, self.frame_size)
        self.texture_t = vr.Texture_t()
        self.texture_t.eType = vr.TextureType_OpenGL
        self.texture_t.eColorSpace = vr.ColorSpace_Gamma
        self.offset = None
        self._place(splash_offset(0))
        self._draw(0.)
        self.set_alpha(0.0)
        self.api.showOverlay(self.handle)

    def _place(self, offset):
        transform = self.vr.HmdMatrix34_t()
        for i in range(3): transform.m[i][i] = 1.0
        transform.m[0][3], transform.m[1][3], transform.m[2][3] = self.rest[0], self.rest[1] + offset, self.rest[2]
        self.api.setOverlayTransformTrackedDeviceRelative(self.handle, self.vr.k_unTrackedDeviceIndex_Hmd, transform)
        self.offset = offset

    def _draw(self, elapsed):
        self.texture_t.handle = self.renderer.render(*splash_motion(elapsed))
        self.ctx.finish()                  # the compositor reads the texture right away; it must be complete
        self.api.setOverlayTexture(self.handle, self.texture_t)

    def update(self, elapsed):
        self._draw(elapsed)
        offset = splash_offset(elapsed)
        if abs(offset - self.offset) >= .0001:
            self._place(offset)
        self.set_alpha(splash_fade_in(elapsed))

    def close(self):
        super().close()
        for item in (getattr(self, 'renderer', None), getattr(self, 'ctx', None)):
            try: item.release()
            except Exception: pass


class StaticSplash(_SplashOverlay):
    """Fallback when the GPU path or the animation frames are unavailable: the logo card, fading in and out."""
    def __init__(self, vr):
        super().__init__(vr, .9)
        image = splash_image()
        raw = image.tobytes()
        self.api.setOverlayRaw(self.handle, (ctypes.c_ubyte * len(raw)).from_buffer_copy(raw), image.width, image.height, 4)
        self.set_alpha(0.0)
        self.api.showOverlay(self.handle)

    def update(self, elapsed):
        self.set_alpha(splash_alpha(elapsed))


def Splash(vr):
    """The start-up logo: the animation when it can be played, otherwise the static card."""
    try:
        return AnimatedSplash(vr)
    except Exception as exc:
        print(f'Start-up animation unavailable ({type(exc).__name__}: {exc}); showing the static logo.', flush=True)
        return StaticSplash(vr)


_STAT_KEYS = ('submitted', 'drawn', 'draw_ms', 'draw_max', 'upload_ms', 'upload_max', 'failed')


def _new_stats():
    return {k: (0 if k in ('submitted', 'drawn', 'failed') else 0.0) for k in _STAT_KEYS}


class GpuPanelWorker(threading.Thread):
    """Shows the dashboard panel with the GPU. This thread owns the OpenGL context (contexts are per-thread).

    The static picture (everything that only changes on a click or a setting) is drawn with PIL on a helper thread
    and uploaded to a texture when it changes. The moving parts - pedal bars, ring, wheel, numbers - are drawn here
    every frame by gpu_panel.GpuPanelRenderer into a texture that SteamVR reads directly. A live frame costs well
    under a millisecond, so the panel runs at the panel rate; the control loop never waits for any of it.
    """
    live_on_gpu = True
    backend = 'gpu'

    def __init__(self, api, vr, handle):
        super().__init__(name='airstint-gpu', daemon=True)
        self.api, self.vr, self.handle = api, vr, handle
        self.lock = threading.Lock()
        self.wake = threading.Event()          # something for the GPU thread to do
        self.draw_wake = threading.Event()     # a new static picture was requested
        self.pending = None
        self.static_frame = None
        self.revision = 0
        self.spec, self.spec_dirty = None, False
        self.stopping = self.failed = False
        self.error = None
        self.hits = []
        self.frames = 0
        self.stats = _new_stats()
        self.renderer_name = ''
        self.drawer = threading.Thread(target=self._draw_loop, name='airstint-static', daemon=True)

    def submit(self, model, spec=None):
        with self.lock:
            self.revision += 1
            self.pending = (self.revision, model, spec)
            self.spec, self.spec_dirty = spec, False
            self.stats['submitted'] += 1
        self.draw_wake.set()

    def set_live(self, spec):
        with self.lock:
            if spec != self.spec:
                self.spec, self.spec_dirty = spec, True
                self.wake.set()

    def stop(self):
        self.stopping = True
        self.wake.set()
        self.draw_wake.set()

    def join(self, timeout=None):
        super().join(timeout)
        if self.drawer.is_alive():
            self.drawer.join(timeout)

    def _draw_loop(self):
        while True:
            self.draw_wake.wait()
            if self.stopping: return
            self.draw_wake.clear()
            with self.lock:
                request, self.pending = self.pending, None
            if request is None: continue
            revision, model, spec = request
            began = time.perf_counter()
            try:
                frame = render_panel(model, layer='static')
            except Exception as exc:
                self.error = exc
                self.stats['failed'] += 1
                print(f'Panel draw error: {type(exc).__name__}: {exc}', flush=True)
                continue
            took = (time.perf_counter() - began) * 1000
            with self.lock:
                self.static_frame = (revision, frame, spec)
                self.stats['drawn'] += 1
                self.stats['draw_ms'] += took
                self.stats['draw_max'] = max(self.stats['draw_max'], took)
            self.wake.set()

    def run(self):
        renderer = ctx = None
        try:
            import moderngl
            from gpu_panel import GpuPanelRenderer
            ctx = moderngl.create_standalone_context()
            renderer = GpuPanelRenderer(ctx)
            self.renderer_name = ctx.info.get('GL_RENDERER', 'OpenGL')
            texture = self.vr.Texture_t()
            texture.eType = self.vr.TextureType_OpenGL
            texture.eColorSpace = self.vr.ColorSpace_Gamma
        except Exception as exc:
            self.failed = True
            print(f'Panel: GPU renderer unavailable ({type(exc).__name__}: {exc}); using the slower CPU path.', flush=True)
            return
        print(f'Panel: GPU renderer on {self.renderer_name}.', flush=True)
        self.drawer.start()
        prewarmed = False
        displayed_revision = -1
        frame_count = checked_at = 0
        try:
            while True:
                self.wake.wait()
                if self.stopping: return
                self.wake.clear()
                with self.lock:
                    static, self.static_frame = self.static_frame, None
                    revision = self.revision
                    spec, dirty, self.spec_dirty = self.spec, self.spec_dirty, False
                if static is None and (not dirty or displayed_revision != revision): continue
                began = time.perf_counter()
                if static is not None:
                    displayed_revision, frame, frame_spec = static
                    renderer.set_static(frame[0])
                    if displayed_revision != revision:
                        spec = frame_spec
                if renderer.static is None: continue
                glo = renderer.render_to_texture(spec)
                frame_count += 1
                if spec and (renderer.sprites_created != checked_at or frame_count % 30 == 0):
                    checked_at = renderer.sprites_created
                    wrong = renderer.verify_pedals(spec)
                    if wrong:
                        # A pedal column drew wrongly (once seen in the headset as digit-like garbage). Say what it was,
                        # rebuild every sprite and draw again; if it is still wrong, give up on the GPU path.
                        self.stats['healed'] = self.stats.get('healed', 0) + 1
                        print(f'Panel: bad pedal frame ({len(wrong)} cells, first {wrong[:3]}; GL error {ctx.error}); '
                              f'rebuilding the GPU sprites.', flush=True)
                        renderer.release_sprites()
                        glo = renderer.render_to_texture(spec)
                        checked_at = renderer.sprites_created
                        wrong = renderer.verify_pedals(spec)
                        if wrong:
                            raise RuntimeError(f'pedal bars still wrong after rebuilding sprites: {wrong[:3]}')
                ctx.finish()                       # the texture must be complete before SteamVR reads it
                texture.handle = glo
                self.api.setOverlayTexture(self.handle, texture)
                renderer.mark_submitted()
                if static is not None:
                    self.hits = frame[1]
                took = (time.perf_counter() - began) * 1000
                with self.lock:
                    self.stats['upload_ms'] += took
                    self.stats['upload_max'] = max(self.stats['upload_max'], took)
                self.frames += 1
                self.error = None
                if not prewarmed:   # after the first picture is up, so the build does not delay it
                    prewarmed = True
                    threading.Thread(target=cd.prewarm_live, kwargs={'pause': .003}, name='airstint-prewarm', daemon=True).start()
        except Exception as exc:
            self.failed = True
            self.error = exc
            print(f'Panel: GPU renderer failed ({type(exc).__name__}: {exc}); switching to the CPU path.', flush=True)
        finally:
            try:
                renderer.release()
                ctx.release()
            except Exception:
                pass


class PanelWorker(threading.Thread):
    """CPU fallback: draws the whole panel with PIL and hands SteamVR the bytes (the original, slower path).

    Runs off the control loop so a redraw never delays steering; only the newest request is kept.
    """
    live_on_gpu = False
    backend = 'cpu'
    failed = False

    def __init__(self, upload, handle):
        super().__init__(name='airstint-panel', daemon=True)
        self.upload, self.handle = upload, handle
        self.wake = threading.Event()
        self.lock = threading.Lock()
        self.pending = None
        self.stopping = False
        self.hits = []
        self.error = None
        self.frames = 0
        self.stats = _new_stats()

    def submit(self, model, spec=None):
        with self.lock:
            self.pending = model
            self.stats['submitted'] += 1
        self.wake.set()

    def set_live(self, spec):
        pass  # live values are part of the model on this path

    def stop(self):
        self.stopping = True
        self.wake.set()

    def run(self):
        while True:
            self.wake.wait()
            if self.stopping: return
            self.wake.clear()
            with self.lock:
                model, self.pending = self.pending, None
            if model is None: continue
            began = time.perf_counter()
            try:
                image, hits = render_panel(model)
                drawn = time.perf_counter()
                self.upload(self.handle, image)
                done = time.perf_counter()
                with self.lock:
                    self.stats['drawn'] += 1
                    self.stats['draw_ms'] += (drawn - began) * 1000
                    self.stats['draw_max'] = max(self.stats['draw_max'], (drawn - began) * 1000)
                    self.stats['upload_ms'] += (done - drawn) * 1000
                    self.stats['upload_max'] = max(self.stats['upload_max'], (done - drawn) * 1000)
                self.hits = hits
                self.frames += 1
                self.error = None
            except Exception as exc:  # a bad frame must not end the thread; the next state redraws it
                self.error = exc
                self.stats['failed'] += 1
                print(f'Panel error: {type(exc).__name__}: {exc}', flush=True)

def recenter_image(lamps):
    panel = cd._transparent_panel((840, 420))
    panel.d.rounded_rectangle((5, 5, 834, 414), radius=34, fill=(12, 14, 18, 247), outline=cd.LINE, width=2)
    panel.led(58, 59, 'stop')
    panel.lbl(81, 59, 'Recentering', 22, cd.STOP)
    panel.text(46, 126, 'Keep looking ahead', 58, cd.WHITE, 'title')
    for index in range(5):
        x = 48 + index * 150
        panel.d.rounded_rectangle((x, 192, x + 132, 264), radius=14,
                                  fill=cd.STOP if index < lamps else '#25292F')
    panel.num(48, 333, lamps, 78, cd.WHITE, unit='s')
    panel.text(184, 315, 'The wheel appears where you are looking.', 27, cd.SILVER)
    panel.text(184, 355, 'Open the dashboard to cancel on Drive.', 24, cd.DIM)
    return panel.img


class Overlay:
    def __init__(self, vr, center, right, up, width=.52, opacity=1.0, hmd_hz=pacing.DEFAULT_HZ, wheel_rate='full', panel_rate='full', gpu=True):
        self.vr, self.api = vr, vr.VROverlay()
        self.worker = None
        self.width = width                      # metres across, so the hand markers know where the wheel's rim is
        self.calls = self.passed = self.stats_frames = 0
        self.visible_checked, self.visible_cached = -10.0, False
        self.stats_at = time.perf_counter()
        self.set_rates(hmd_hz, wheel_rate, panel_rate)
        self.wheel = self.dashboard = self.thumbnail = None
        self.last_wheel = None
        self.wheel_picture = None       # the user's own wheel (RGBA) or None for the built-in one
        self.angle = 0.0
        self.last_dashboard = None
        self.recenter_notice = None
        self.recenter_lamps = 0
        self.recenter_notice_failed = False
        self.ui = panel_ui.new_ui()
        self.hovered = self.pressed = None
        try:
            self.wheel = self.api.createOverlay('airstint.wheel', 'AIRSTINT Wheel')
            self.dashboard, self.thumbnail = self.api.createDashboardOverlay('airstint.dashboard', 'AIRSTINT')
            self.api.setOverlayWidthInMeters(self.wheel, width)
            self.api.setOverlayAlpha(self.wheel, opacity)
            self.api.setOverlayInputMethod(self.dashboard, vr.VROverlayInputMethod_Mouse)
            scale = vr.HmdVector2_t()
            scale.v[0], scale.v[1] = DASHBOARD_WIDTH, DASHBOARD_HEIGHT
            self.api.setOverlayMouseScale(self.dashboard, scale)
            self._keep_panel_text_size()
            self.place(center, right, up)
            self.upload(self.thumbnail, dashboard_icon_image())
            self.worker = GpuPanelWorker(self.api, self.vr, self.dashboard) if gpu else PanelWorker(self.upload, self.dashboard)
            self.worker.start()
            self.api.showOverlay(self.wheel)
        except Exception:
            self.close()
            raise

    def _keep_panel_text_size(self):
        """The panel became wider (1600 -> 1920 px) at the same height-to-width shape of a 16:9 screen. SteamVR keeps the dashboard overlay's
        width, so the same text would be a fifth smaller in the headset: widen the overlay by the same fifth, once, so it reads as before."""
        try:
            current = self.api.getOverlayWidthInMeters(self.dashboard)
            current = current[-1] if isinstance(current, tuple) else current
            if isinstance(current, (int, float)) and current > 0:
                self.api.setOverlayWidthInMeters(self.dashboard, current * DASHBOARD_WIDTH / OLD_PANEL_WIDTH)
        except Exception as exc:                                  # a nicety: never stop the panel for it
            print(f'Panel: could not keep the text size ({type(exc).__name__}: {exc})', flush=True)

    def _fall_back_to_cpu(self):
        """The GPU renderer could not start or died: show the panel with the slower CPU path instead of freezing it."""
        self.worker.stop()
        self.worker = PanelWorker(self.upload, self.dashboard)
        self.worker.start()
        self.last_dashboard = None

    def _panel_on_screen(self):
        """Ask SteamVR whether our own panel is showing (checked at most 4 times a second)."""
        now = time.monotonic()
        if now - self.visible_checked >= .25:
            self.visible_checked = now
            try: self.visible_cached = bool(self.api.isOverlayVisible(self.dashboard))
            except Exception: self.visible_cached = False
        return self.visible_cached

    def set_rates(self, hmd_hz, wheel_rate, panel_rate):
        """Wheel and panel follow the headset's refresh rate, or 30 Hz when capped (each one separately)."""
        self.hmd_hz, self.wheel_rate, self.panel_rate = hmd_hz, wheel_rate, panel_rate
        self.wheel_gate = pacing.Throttle(pacing.interval_for(hmd_hz, wheel_rate))
        self.panel_gate = pacing.Throttle(pacing.interval_for(hmd_hz, panel_rate))
        self.closed_gate = pacing.Throttle(CLOSED_DASHBOARD_INTERVAL)

    def place(self, center, right, up):
        self.center, self.right, self.up = tuple(center), tuple(right), tuple(up)
        self.apply_transform(self.angle)

    def apply_transform(self, angle):
        self.angle = angle
        c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
        right = [self.right[i]*c + self.up[i]*s for i in range(3)]
        up = [-self.right[i]*s + self.up[i]*c for i in range(3)]
        normal = [right[1]*up[2]-right[2]*up[1], right[2]*up[0]-right[0]*up[2], right[0]*up[1]-right[1]*up[0]]
        transform = self.vr.HmdMatrix34_t()
        for i in range(3):
            for j, vector in enumerate((right, up, normal)):
                transform.m[i][j] = vector[i]
            transform.m[i][3] = self.center[i]
        self.api.setOverlayTransformAbsolute(self.wheel, self.vr.TrackingUniverseStanding, transform)

    def upload(self, handle, image):
        raw = image.tobytes()
        buffer = ctypes.create_string_buffer(raw, len(raw))
        self.api.setOverlayRaw(handle, buffer, image.width, image.height, 4)

    def render(self, angle, view, throttle=0., brake=0., dashboard_open=True):
        """Move the wheel and, when something changed, hand the dashboard panel to the worker.

        view: {'s': settings, 'paused', 'tracking', 'output', 'msg', 'saved', 'slots'} from the bridge.
        """
        settings = view['s']
        panel_ui.remember_feel(self.ui, settings)
        visible = bool(settings.get('wheel_visible', True))
        if visible and self.wheel_gate.due():
            if self.last_wheel is None:
                self.upload(self.wheel, self.wheel_picture if self.wheel_picture is not None else wheel_image(0))
                self.last_wheel = 0
            if abs(angle - self.angle) >= WHEEL_ANGLE_EPSILON:
                self.apply_transform(angle)
        if self.worker.failed:
            self._fall_back_to_cpu()
        self.calls += 1
        system_dashboard_open = dashboard_open
        dashboard_open = dashboard_open or self._panel_on_screen()
        gate = self.panel_gate if dashboard_open else self.closed_gate
        if not gate.due(): return
        self.passed += 1
        live_page = self.ui['page'] in ('drive', 'feel') and dashboard_open
        tracking = tuple(view.get('tracking') or (False, False))
        paused = bool(view.get('paused'))
        recenter_pending = bool(view.get('recenter_pending'))
        levels = tuple(view.get('assign_levels') or ()) if self.ui['page'] == 'buttons' else ()
        gpu_live = self.worker.live_on_gpu
        live = (round(float(angle)), round(float(throttle), 2), round(float(brake), 2)) if not gpu_live and live_page else None
        state = (view.get('model_rev'), view.get('model_diameter'), view.get('rig_demo'), json.dumps(settings, sort_keys=True), bool(view.get('paused')), tuple(view.get('tracking') or ()),
                 view.get('output'), view.get('msg'), bool(view.get('saved')), json.dumps(view.get('bound') or {}, sort_keys=True), tuple(sorted(self.ui.items())),
                 self.hovered, self.pressed, live, levels, bool(view.get('assign_live')), tuple(view.get('slots') or ()),
                 system_dashboard_open, recenter_pending, view.get('hmd_hz'), view.get('desktop_hz'))
        if state == self.last_dashboard and not (gpu_live and dashboard_open): return
        spec = cd.live_spec({'ui': self.ui, 's': settings, 'angle': angle, 'throttle': throttle, 'brake': brake,
                                               'run': True, 'ctx': 'vr', 'dashboard_open': system_dashboard_open,
                                               'tracking': tracking, 'paused': paused, 'recenter_pending': recenter_pending}) if gpu_live else None
        if state == self.last_dashboard:
            self.worker.set_live(spec)
            return
        self.last_dashboard = state
        self.worker.submit({'s': copy.deepcopy(settings), 'ui': dict(self.ui), 'ctx': 'vr', 'run': True,
                            'dashboard_open': system_dashboard_open, 'paused': paused, 'recenter_pending': recenter_pending,
                            'tracking': view.get('tracking') or (False, False), 'output': view.get('output'),
                            'msg': view.get('msg') or '', 'angle': float(angle), 'throttle': float(throttle),
                            'brake': float(brake), 'hovered': self.hovered, 'pressed': self.pressed,
                            'saved': bool(view.get('saved')), 'bound': dict(view.get('bound') or {}),
                            'model_preview': view.get('model_preview'), 'model_diameter': view.get('model_diameter'), 'model_controls': view.get('model_controls'), 'rig_demo': view.get('rig_demo'), 'model_status': view.get('model_status'),
                            'slots': list(view.get('slots') or []), 'status': view.get('status'),
                            'assign': view.get('assign'), 'assign_live': bool(view.get('assign_live')), 'assign_levels': levels,
                            'hmd_hz': view.get('hmd_hz'), 'desktop_hz': view.get('desktop_hz')}, spec)

    def take_stats(self):
        """One line describing the panel pipeline since the last call (written to the log every few seconds)."""
        now = time.perf_counter()
        w = self.worker
        if not w: return ''
        with w.lock:
            s, w.stats = w.stats, _new_stats()
        calls, passed, self.calls, self.passed = self.calls, self.passed, 0, 0
        span, self.stats_at = now - self.stats_at, now
        uploaded = max(0, w.frames - self.stats_frames)
        self.stats_frames = w.frames
        draw = s['draw_ms'] / s['drawn'] if s['drawn'] else 0.0
        up = s['upload_ms'] / uploaded if uploaded else 0.0
        return (f'Panel[{w.backend}] {span:.1f}s: render calls {calls}, passed gate {passed}, submitted {s["submitted"]}, drawn {s["drawn"]} '
                f'(avg {draw:.1f} ms, max {s["draw_max"]:.0f}), uploaded {uploaded} = {uploaded / span:.1f}/s (avg {up:.1f} ms, max {s["upload_max"]:.0f}), failed {s["failed"]}, panel visible {self.visible_cached}')

    @property
    def hits(self):
        return self.worker.hits if self.worker else []

    def set_wheel_picture(self, image):
        """Show the user's own wheel (or the built-in one for None). It is uploaded on the next wheel frame."""
        self.wheel_picture = image
        self.last_wheel = None

    def set_width(self, width):
        self.width = width
        self.api.setOverlayWidthInMeters(self.wheel, width)

    def set_opacity(self, opacity):
        self.api.setOverlayAlpha(self.wheel, max(.05, min(1., float(opacity))))

    def set_visible(self, visible):
        visible = bool(visible)
        if visible == getattr(self, 'wheel_visible', None): return
        (self.api.showOverlay if visible else self.api.hideOverlay)(self.wheel)
        self.wheel_visible = visible

    def actions(self):
        """Laser clicks since last time. Page changes stay here; everything else goes to the bridge."""
        event = self.vr.VREvent_t()
        result = []
        while self.api.pollNextOverlayEvent(self.dashboard, event)[0]:
            # Measured on SteamVR: a panel uploaded as bytes reports the laser from the bottom-left, a panel uploaded as a
            # GPU texture (see GpuPanelWorker) from the top-left. Picking the wrong one mirrors every hover and click.
            action = button_at(event.data.mouse.x, event.data.mouse.y, self.hits, flip=not self.worker.live_on_gpu)
            if event.eventType == getattr(self.vr, 'VREvent_MouseMove', -1):
                self.hovered = action
            elif event.eventType == getattr(self.vr, 'VREvent_MouseButtonDown', -2):
                self.pressed = action
            elif event.eventType == self.vr.VREvent_MouseButtonUp:
                self.pressed = None
                if action:
                    if panel_ui.apply_ui(self.ui, action):
                        self.hovered = None
                    else:
                        result.append(action)
        return result

    def dashboard_visible(self):
        return self.api.isDashboardVisible()

    def show_recenter_countdown(self, lamps):
        if lamps == self.recenter_lamps or self.recenter_notice_failed:
            return
        try:
            if lamps:
                if self.recenter_notice is None:
                    self.recenter_notice = _SplashOverlay(self.vr, .76, 'airstint.recenter', 'AIRSTINT recenter countdown')
                self.upload(self.recenter_notice.handle, recenter_image(lamps))
                if not self.recenter_lamps:
                    self.api.showOverlay(self.recenter_notice.handle)
            elif self.recenter_notice:
                self.api.hideOverlay(self.recenter_notice.handle)
            self.recenter_lamps = lamps
        except Exception as exc:
            if self.recenter_notice:
                self.recenter_notice.close()
                self.recenter_notice = None
            self.recenter_notice_failed = True
            print(f'Recenter notice unavailable: {exc}', flush=True)

    def close(self):
        if self.recenter_notice:
            self.recenter_notice.close()
            self.recenter_notice = None
        if self.worker:
            self.worker.stop()
            self.worker.join(1.0)
            self.worker = None
        # Destroying the main dashboard destroys its thumbnail as well.
        for handle in (self.dashboard, self.wheel):
            if handle is not None:
                try: self.api.destroyOverlay(handle)
                except Exception: pass
        self.dashboard = self.wheel = None

