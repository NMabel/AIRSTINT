"""The desktop panel drawn by the GPU, inside the Tk window.

A Win32 OpenGL surface is created on the Tk frame's own window and drawn with gpu_panel.GpuPanelRenderer - the same
renderer the SteamVR panel uses. The static picture (everything that changes only on a click or a setting) is drawn
with PIL on a helper thread; the moving parts are drawn by the GPU every frame, so the window runs at the monitor's
refresh rate. If any part of this cannot start, airstint_ui falls back to the original Tk canvas.
"""
import ctypes
import json
import sys
import threading
import time
import tkinter as tk
from ctypes import wintypes

import carbon_dashboard as cd
import pacing

LIVE_KEYS = ('angle', 'throttle', 'brake')


class WglSurface:
    """An OpenGL context attached to an existing window (Windows only)."""

    def __init__(self, hwnd):
        if sys.platform != 'win32':
            raise OSError('The GPU window needs Windows')
        self.user32, self.gdi32, self.gl = ctypes.windll.user32, ctypes.windll.gdi32, ctypes.windll.opengl32
        for function, restype, argtypes in (
                (self.user32.GetDC, wintypes.HDC, [wintypes.HWND]),
                (self.user32.ReleaseDC, ctypes.c_int, [wintypes.HWND, wintypes.HDC]),
                (self.gdi32.ChoosePixelFormat, ctypes.c_int, [wintypes.HDC, ctypes.c_void_p]),
                (self.gdi32.SetPixelFormat, wintypes.BOOL, [wintypes.HDC, ctypes.c_int, ctypes.c_void_p]),
                (self.gdi32.SwapBuffers, wintypes.BOOL, [wintypes.HDC]),
                (self.gl.wglCreateContext, ctypes.c_void_p, [wintypes.HDC]),
                (self.gl.wglMakeCurrent, wintypes.BOOL, [wintypes.HDC, ctypes.c_void_p]),
                (self.gl.wglDeleteContext, wintypes.BOOL, [ctypes.c_void_p]),
                (self.gl.wglGetProcAddress, ctypes.c_void_p, [ctypes.c_char_p])):
            function.restype, function.argtypes = restype, argtypes

        class PIXELFORMATDESCRIPTOR(ctypes.Structure):
            _fields_ = [('nSize', wintypes.WORD), ('nVersion', wintypes.WORD), ('dwFlags', wintypes.DWORD),
                        ('iPixelType', ctypes.c_ubyte), ('cColorBits', ctypes.c_ubyte),
                        ('cRedBits', ctypes.c_ubyte), ('cRedShift', ctypes.c_ubyte),
                        ('cGreenBits', ctypes.c_ubyte), ('cGreenShift', ctypes.c_ubyte),
                        ('cBlueBits', ctypes.c_ubyte), ('cBlueShift', ctypes.c_ubyte),
                        ('cAlphaBits', ctypes.c_ubyte), ('cAlphaShift', ctypes.c_ubyte),
                        ('cAccumBits', ctypes.c_ubyte), ('cAccumRedBits', ctypes.c_ubyte),
                        ('cAccumGreenBits', ctypes.c_ubyte), ('cAccumBlueBits', ctypes.c_ubyte),
                        ('cAccumAlphaBits', ctypes.c_ubyte), ('cDepthBits', ctypes.c_ubyte),
                        ('cStencilBits', ctypes.c_ubyte), ('cAuxBuffers', ctypes.c_ubyte),
                        ('iLayerType', ctypes.c_ubyte), ('bReserved', ctypes.c_ubyte),
                        ('dwLayerMask', wintypes.DWORD), ('dwVisibleMask', wintypes.DWORD),
                        ('dwDamageMask', wintypes.DWORD)]

        self.hwnd = hwnd
        self.hdc = self.user32.GetDC(hwnd)
        if not self.hdc:
            raise OSError('Could not get the window device context')
        pfd = PIXELFORMATDESCRIPTOR()
        pfd.nSize, pfd.nVersion = ctypes.sizeof(pfd), 1
        pfd.dwFlags = 0x00000004 | 0x00000020 | 0x00000001          # draw to window, OpenGL, double buffered
        pfd.iPixelType, pfd.cColorBits, pfd.cAlphaBits, pfd.cDepthBits = 0, 32, 8, 0
        fmt = self.gdi32.ChoosePixelFormat(self.hdc, ctypes.byref(pfd))
        if not fmt or not self.gdi32.SetPixelFormat(self.hdc, fmt, ctypes.byref(pfd)):
            raise OSError('No usable OpenGL pixel format for the window')
        self.context = self.gl.wglCreateContext(self.hdc)
        if not self.context:
            raise OSError('Could not create the OpenGL context')
        self.make_current()
        self.set_vsync(1)

    def make_current(self):
        if not self.gl.wglMakeCurrent(self.hdc, self.context):
            raise OSError('Could not activate the OpenGL context')

    def set_vsync(self, interval):
        address = self.gl.wglGetProcAddress(b'wglSwapIntervalEXT')
        if address:
            ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_int)(address)(interval)

    def swap(self):
        self.gdi32.SwapBuffers(self.hdc)

    def close(self):
        try:
            self.gl.wglMakeCurrent(None, None)
            self.gl.wglDeleteContext(self.context)
            self.user32.ReleaseDC(self.hwnd, self.hdc)
        except Exception:
            pass


class StaticDrawer(threading.Thread):
    """Draws the static layer off the Tk thread; the newest request wins."""

    def __init__(self):
        super().__init__(name='airstint-desktop-static', daemon=True)
        self.wake, self.lock = threading.Event(), threading.Lock()
        self.pending = self.result = None
        self.stopping = False
        self.error = None

    def submit(self, model):
        with self.lock:
            self.pending = model
        self.wake.set()

    def take(self):
        with self.lock:
            result, self.result = self.result, None
        return result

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
            try:
                patches = {}
                image, hits = cd.render_panel(model, layer='static', hover_patches=patches)
                frame = image, hits, patches
            except Exception as exc:
                if str(exc) != str(self.error):
                    print(f'Window: static panel draw failed ({type(exc).__name__}: {exc})', flush=True)
                self.error = exc
                continue
            with self.lock:
                self.result = frame


def split_live(model):
    """(model without the live values, live values) - the static picture must not depend on the moving parts."""
    live = {key: model.get(key, 0.) for key in LIVE_KEYS}
    static = {key: value for key, value in model.items() if key not in LIVE_KEYS}
    return static, live


class GlPanelView:
    """Drives one GPU-drawn Tk frame. `app` supplies panel_model(hovered, pressed) and live_values()."""

    def __init__(self, app, parent, width=1280, height=800):
        import moderngl
        from gpu_panel import GpuPanelRenderer
        self.app = app
        # OpenGL owns every pixel. Tk can repaint a Frame at idle after a cursor change.
        self.frame = tk.Frame(parent, background='', highlightthickness=0, borderwidth=0, cursor='arrow',
                              width=width, height=height)
        self.frame.pack(fill='both', expand=True)
        self.frame.update_idletasks()
        self.surface = WglSurface(self.frame.winfo_id())
        try:
            self.ctx = moderngl.create_context(require=330)
            self.renderer = GpuPanelRenderer(self.ctx, smooth=True)
        except Exception:
            self.surface.close()
            raise
        self.drawer = StaticDrawer()
        self.drawer.start()
        self.static_signature = None
        self.spec = None
        self.last_size = None
        self.last_patch = None
        self.dirty = True
        self.gpu_name = self.ctx.info.get('GL_RENDERER', 'OpenGL')
        self.layout = (1.0, 0, 0)            # scale, origin x, origin y of the panel inside the window
        self.hits = []
        self.hover_patches = {}
        self.frames = 0
        self.stats_at, self.stats_frames = time.perf_counter(), 0

    # ----- called once per tick by the host --------------------------------------------------------

    def draw(self, hovered, pressed, force=False):
        model = self.app.panel_model(hovered, pressed)
        static_model, live = split_live(model)
        live = self.app.live_values(live)
        if model['ui'].get('welcome_step') == 3:
            static_model.update(throttle=round(live['throttle'], 2), brake=round(live['brake'], 2))
        if hovered in self.hover_patches:
            static_model['hovered'] = None
        signature = json.dumps(static_model, sort_keys=True, default=str)
        if signature != self.static_signature:
            self.static_signature = signature
            self.drawer.submit(static_model)
        fresh = self.drawer.take()
        if fresh is not None:
            image, self.hits, self.hover_patches = fresh
            self.surface.make_current()
            self.renderer.set_static(image)
            self.dirty = True
        if self.renderer.static is None:
            return False
        if not self.frame.winfo_viewable():      # minimised or hidden: nothing to show
            return False
        spec = cd.live_spec({**model, **live})
        width, height = max(2, self.frame.winfo_width()), max(2, self.frame.winfo_height())
        patch = self.hover_patches.get(hovered)
        if (not force and not self.dirty and spec == self.spec
                and self.last_size == (width, height) and patch is self.last_patch):
            return False
        self.surface.make_current()
        x, y, scale = self.renderer.render_to_window(spec, width, height, hover_patch=patch)
        self.layout = (scale, x, y)
        self.surface.swap()
        self.spec, self.last_size, self.last_patch = spec, (width, height), patch
        self.dirty = False
        self.frames += 1
        return True

    def fps(self):
        now = time.perf_counter()
        span = now - self.stats_at
        if span < 1.0:
            return None
        rate = (self.frames - self.stats_frames) / span
        self.stats_at, self.stats_frames = now, self.frames
        return rate

    def close(self):
        self.drawer.stop()
        try:
            self.surface.make_current()
            self.renderer.release()
        except Exception:
            pass
        self.surface.close()
        try:
            self.frame.destroy()
        except tk.TclError:
            pass
