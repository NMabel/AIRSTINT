"""SteamVR compositor surfaces for AIRSTINT."""
import ctypes
from pathlib import Path
import sys
import math
import time
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont
import builtin_wheels
import pacing
import brand_art

DASHBOARD_WIDTH, DASHBOARD_HEIGHT = 1920, 1080           # the panel is the 16:9 web page

WHEEL_ANGLE_EPSILON = .02        # degrees; finer than anything visible, so the wheel moves smoothly
OLD_PANEL_WIDTH = 1600         # the panel's width before the 16:9 layout
DASHBOARD_SIZE_MULTIPLIER = 2.0  # twice the previous startup width, checked in the headset
CLOSED_DASHBOARD_INTERVAL = .5   # keep the hidden panel roughly fresh so it never opens stale

SIZE = 512
def font(size):
    try: return ImageFont.truetype('arial.ttf', size)
    except OSError: return ImageFont.load_default()

def wheel_image(angle, style='airstint'):
    return builtin_wheels.render(style, angle, SIZE)

def dashboard_icon_image():
    """Use the approved driver badge for the SteamVR dashboard tab."""
    badge = brand_art.dashboard_icon()
    if badge is not None:
        return badge
    return Image.new('RGBA', (SIZE, SIZE), (4, 5, 6, 255))

def splash_image():
    """The start-up logo: the badge and wordmark on a soft dark card, so it reads against any scene."""
    width, height = 1024, 480
    card = Image.new('RGBA', (width, height), (0, 0, 0, 0))
    ImageDraw.Draw(card).rounded_rectangle((8, 8, width - 9, height - 9), radius=44, fill=(4, 5, 6, 232),
                                           outline=(58, 64, 74, 255), width=3)
    badge = brand_art.assets().get('badge')
    mark = brand_art.assets().get('wordmark')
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


def recenter_image(lamps):
    return brand_art.recenter_image(lamps)


class Overlay:
    """The wheel in the world and the dashboard panel. The panel is the web page itself (web_panel_view.WebPanelView): a browser window
    off-screen draws it and its frames become the dashboard's texture; the laser goes to the page as mouse moves and clicks."""
    def __init__(self, vr, center, right, up, width=.52, opacity=1.0, hmd_hz=pacing.DEFAULT_HZ, wheel_rate='full', panel_rate='full', panel_url=''):
        self.vr, self.api = vr, vr.VROverlay()
        self.worker = None
        self.width = width                      # metres across, so the hand markers know where the wheel's rim is
        self.visible_checked, self.visible_cached = -10.0, False
        self.set_rates(hmd_hz, wheel_rate, panel_rate)
        self.wheel = self.dashboard = self.thumbnail = None
        self.wheel_picture = None       # the user's own wheel (RGBA) or None for the built-in one
        self.angle = 0.0
        self.last_wheel = None
        self.wheel_style = None
        self.recenter_notice = None
        self.recenter_lamps = 0
        self.recenter_notice_failed = False
        self.laser_position = None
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
            from web_panel_view import WebPanelView
            self.worker = WebPanelView(self.api, self.vr, self.dashboard, panel_url)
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
                self.api.setOverlayWidthInMeters(self.dashboard, current * DASHBOARD_WIDTH / OLD_PANEL_WIDTH * DASHBOARD_SIZE_MULTIPLIER)
        except Exception as exc:                                  # a nicety: never stop the panel for it
            print(f'Panel: could not keep the text size ({type(exc).__name__}: {exc})', flush=True)

    def _panel_on_screen(self):
        """Ask SteamVR whether our own panel is showing (checked at most 4 times a second)."""
        now = time.monotonic()
        if now - self.visible_checked >= .25:
            self.visible_checked = now
            try: self.visible_cached = bool(self.api.isOverlayVisible(self.dashboard))
            except Exception: self.visible_cached = False
        return self.visible_cached

    def set_rates(self, hmd_hz, wheel_rate, panel_rate):
        """The wheel follows the headset's refresh rate, or 30 Hz when capped. The panel page is captured at min(headset Hz, 60) (panel_protocol)."""
        self.hmd_hz, self.wheel_rate, self.panel_rate = hmd_hz, wheel_rate, panel_rate
        self.wheel_gate = pacing.Throttle(pacing.interval_for(hmd_hz, wheel_rate))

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
        """Move the wheel and tell the panel whether anyone is looking at it. The page draws itself (it is fed by the app, not by this loop).

        view: {'s': settings, ...} from the bridge; only the wheel's visibility is read here."""
        visible = bool(view['s'].get('wheel_visible', True))
        style = view['s'].get('wheel_style', 'airstint')
        if style != self.wheel_style:
            self.wheel_style = style
            self.last_wheel = None
        if visible and self.wheel_gate.due():
            if self.last_wheel is None:
                self.upload(self.wheel, self.wheel_picture if self.wheel_picture is not None else wheel_image(0, style))
                self.last_wheel = 0
            if abs(angle - self.angle) >= WHEEL_ANGLE_EPSILON:
                self.apply_transform(angle)
        if self.worker.failed:
            print(f'Panel: {self.worker.error}', flush=True)
        self.worker.set_state(dashboard_open, self._panel_on_screen(), self.hmd_hz)

    def take_stats(self):
        """One line about the panel since the last call (written to the log every few seconds)."""
        w = self.worker
        if not w: return ''
        return f'Panel[{w.backend}]: frames shown {w.frames}, host restarts {w.restarts}, panel visible {self.visible_cached}' + (f', FAILED: {w.error}' if w.failed else '')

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
        """Laser events since last time go to the page as mouse moves and clicks; the page sends its own commands to the app. Always empty:
        nothing the laser does is a bridge action any more (the app forwards the page's commands to the bridge)."""
        event = self.vr.VREvent_t()
        kinds = {getattr(self.vr, 'VREvent_MouseMove', -1): 'move', getattr(self.vr, 'VREvent_MouseButtonDown', -2): 'down', getattr(self.vr, 'VREvent_MouseButtonUp', -3): 'up'}
        while self.api.pollNextOverlayEvent(self.dashboard, event)[0]:
            kind = kinds.get(event.eventType)
            if kind:
                if kind == 'move' or self.laser_position is None:
                    self.laser_position = (event.data.mouse.x, event.data.mouse.y)
                self.worker.laser(kind, *self.laser_position)
        return []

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

