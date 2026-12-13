"""The headset panel as a SteamVR overlay texture: a thread that owns an OpenGL context, the web panel client, and the laser.

Each new page frame from web_panel.WebPanel is written into a 1920 x 1080 RGBA texture and handed to SteamVR as a GL
texture (the same path GpuPanelWorker uses; a texture upload reports the laser from the top-left, see overlay.actions).
"""
import threading
import time
from PIL import Image

from web_panel import WebPanel

PAGE_W, PAGE_H = 1920, 1080
TICK_SECONDS = 0.004
RESTART_GAP_SECONDS = 3.0
MOUSE_KINDS = ('move', 'down', 'up')


def laser_fraction(x, y, width, height):
    """A SteamVR dashboard mouse position in pixels (origin top-left) as (fx, fy) fractions of the page, clamped to 0..1."""
    fx = min(1.0, max(0.0, float(x) / float(width)))
    fy = min(1.0, max(0.0, float(y) / float(height)))
    return fx, fy


class WebPanelView(threading.Thread):
    live_on_gpu = True
    backend = 'web'

    def __init__(self, api, vr, handle, panel_url, panel=None):
        super().__init__(name='airstint-web-panel', daemon=True)
        self.api, self.vr, self.handle = api, vr, handle
        self.panel = panel if panel is not None else WebPanel(panel_url)
        self.lock = threading.Lock()
        self._stop_event = threading.Event()
        self._state = (False, False, 60)     # dashboard_open, panel_visible, hmd_hz
        self.failed = False
        self.error = None
        self.frames = 0                       # textures uploaded
        self.restarts = 0
        self._reported_error = None
        self._frame_size = (PAGE_W, PAGE_H)
        self._reported_size = None

    # -- called by the bridge loop -----------------------------------------

    def set_state(self, dashboard_open, panel_visible, hmd_hz):
        with self.lock:
            self._state = (bool(dashboard_open), bool(panel_visible), hmd_hz)

    def laser(self, event_kind, x, y, width=PAGE_W, height=PAGE_H):
        if event_kind not in MOUSE_KINDS:
            return
        fx, fy = laser_fraction(x, y, width, height)
        with self.lock:
            frame_width, frame_height = self._frame_size
        # The host uses page-sized coordinates; translate from the actual
        # captured image before it scales fractions into browser pixels.
        fx *= frame_width / PAGE_W
        fy *= frame_height / PAGE_H
        self.panel.mouse(event_kind, fx, fy)

    def stop(self):
        self._stop_event.set()

    # -- thread ------------------------------------------------------------

    def run(self):
        ctx = gl_texture = None
        try:
            self.panel.start()
            import moderngl
            ctx = moderngl.create_standalone_context()
            gl_texture = ctx.texture((PAGE_W, PAGE_H), 4)
            texture = self.vr.Texture_t()
            texture.eType = self.vr.TextureType_OpenGL
            texture.eColorSpace = self.vr.ColorSpace_Gamma
            texture.handle = gl_texture.glo
            shown = None
            last_restart = -RESTART_GAP_SECONDS
            while not self._stop_event.is_set():
                with self.lock:
                    dashboard_open, panel_visible, hmd_hz = self._state
                self.panel.update(dashboard_open, panel_visible, hmd_hz)
                now = time.monotonic()
                if not self.panel.alive and now - last_restart >= RESTART_GAP_SECONDS:
                    last_restart = now
                    self.restarts += 1
                    self.panel.restart()
                error = self.panel.last_error
                if error and error != self._reported_error:
                    self._reported_error = error
                    print(f'Panel[web]: host said: {error}', flush=True)       # what used to be thrown away
                counter, image = self.panel.latest_frame()
                if image is not None and counter != shown:
                    frame_size = image.size
                    with self.lock:
                        self._frame_size = frame_size
                    if frame_size != (PAGE_W, PAGE_H):
                        if frame_size != self._reported_size:
                            print(f'Panel[web]: frame {frame_size[0]}x{frame_size[1]}; scaling to {PAGE_W}x{PAGE_H}', flush=True)
                            self._reported_size = frame_size
                        image = image.resize((PAGE_W, PAGE_H), Image.Resampling.BILINEAR)
                    else:
                        self._reported_size = None
                    # PIL's first row is the top of the page; the OpenGL texture's
                    # first row is the bottom. Keep SteamVR's panel upright.
                    gl_texture.write(image.transpose(Image.Transpose.FLIP_TOP_BOTTOM).tobytes())
                    ctx.finish()                   # the texture must be complete before SteamVR reads it
                    self.api.setOverlayTexture(self.handle, texture)
                    shown = counter
                    self.frames += 1
                self._stop_event.wait(TICK_SECONDS)
        except Exception as exc:
            self.failed = True
            self.error = exc
            print(f'Web panel view failed ({type(exc).__name__}: {exc}).', flush=True)
        finally:
            try:
                self.panel.close()
            except Exception:
                pass
            for obj in (gl_texture, ctx):
                try:
                    if obj is not None:
                        obj.release()
                except Exception:
                    pass
