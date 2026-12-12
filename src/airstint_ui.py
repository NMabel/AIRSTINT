"""AIRSTINT desktop window.

The window shows the very same panel as the SteamVR dashboard (see carbon_dashboard.py), scaled
to fit. The mouse does what the laser does, through the same pressable rectangles, so nothing
can look or behave differently between the two places.
"""
import json
import sys
import math
import time
import pacing
import tkinter as tk
from pathlib import Path

from PIL import Image, ImageTk

import carbon_dashboard
import slipstream_ui

# How the window can be drawn. Both modules offer WIDTH, HEIGHT, render_panel(model) and button_at(x, y, hits, flip).
LAYOUTS = {'carbon': carbon_dashboard, 'slipstream': slipstream_ui}

BG = '#040506'
SURFACE = '#0A0B0D'
CARD = '#111317'
PANEL = '#191C21'
RAISED = '#23272E'
LINE = '#262A31'
LINE2 = '#3A404A'
DIM = '#7E8692'
SILVER = '#AEB7C4'
WHITE = '#F1F3F6'
GO = '#3CDB82'

BUTTON_OPTIONS = ('None', 'A', 'B', 'X', 'Y', 'LB', 'RB', 'Start', 'Back')
BUTTON_FIELDS = ('left_a', 'left_b', 'right_a', 'right_b')

# The panel is 16:9 (1920 x 1080). At 1600 x 900 it is shown at 83 %, which keeps its smallest text readable.
DEFAULT_SIZE = (1600, 900)
MINIMUM_SIZE = (1280, 720)
FRAME_MS = 50  # fallback only; the real cadence comes from the monitor and the Desktop window rate setting


def inspector_focused():
    """True while the 3D wheel inspector has the focus (the module is only there if the user opened it)."""
    import sys
    return bool(getattr(sys.modules.get('wheel_viewer'), 'FOCUSED', False))


class _Control:
    """Stands in for the old Start and Stop buttons so the launcher can still enable and disable them."""

    def __init__(self, state='normal'):
        self.state = state

    def config(self, **options):
        self.state = options.get('state', self.state)

    configure = config


class PanelHost:
    """The panel inside the window. Preferred: a GPU-drawn surface (gl_view.GlPanelView) that runs at the monitor's
    refresh rate. Fallback: the original Tk canvas fed with PIL images, used when the GPU surface cannot start or
    keeps failing. Mouse handling is the same for both."""

    FAILURES_BEFORE_FALLBACK = 3

    def __init__(self, app, parent):
        self.app, self.parent = app, parent
        self.hits, self.hovered, self.pressed = [], None, None
        self.photo, self.signature = None, None
        self.scale, self.origin = 1.0, (0, 0)
        self.image_item = None
        self.failures = 0
        self.monitor_hz = pacing.monitor_refresh_hz()
        self.timer = None
        self.urgent = False
        self.last_present = 0.0
        self.view = None
        self.mode = 'canvas'
        self.gpu_parked = False          # True while Slipstream is shown: it is drawn on the canvas, the GPU view waits
        if getattr(app, 'gpu_window', True) and self.layout() == 'carbon':
            try:
                from gl_view import GlPanelView
                self.view = GlPanelView(app, parent, *DEFAULT_SIZE)
                self.widget, self.mode = self.view.frame, 'gpu'
                print(f'Window: GPU panel on {self.view.gpu_name}, monitor {self.monitor_hz:.0f} Hz.', flush=True)
            except Exception as exc:
                self.view = None
                print(f'Window: GPU panel unavailable ({type(exc).__name__}: {exc}); using the Tk canvas.', flush=True)
        elif getattr(app, 'gpu_window', True):
            self.gpu_parked = True       # Slipstream at start: the GPU view starts if the window is switched to Carbon Dash
        if self.view is None:
            self._make_canvas()
        self._bind()
        self._bind_keys()
        self.tick()

    def _bind_keys(self):
        """Ctrl K and typing for the Slipstream command palette (bound once, on the window, so it works whichever widget has focus)."""
        try:
            self.parent.winfo_toplevel().bind('<Key>', self._key, add='+')
        except (AttributeError, tk.TclError):
            pass

    def _key(self, event):
        if self.layout() != 'slipstream' or self.mode != 'canvas':
            return None
        import slipstream_palette
        took = slipstream_palette.key(self.app.ui, self.app.panel_action, event.keysym, event.char, ctrl=bool(event.state & 4))
        if took:
            self.signature = None
            self.request_frame()
            return 'break'
        return None

    def _make_canvas(self):
        self.widget = tk.Canvas(self.parent, background=BG, highlightthickness=0, borderwidth=0, cursor='arrow')
        self.widget.pack(fill='both', expand=True)
        self.canvas = self.widget
        self.mode, self.image_item, self.signature = 'canvas', None, None

    def _bind(self):
        for event, handler in (('<Configure>', self._resized), ('<Motion>', self._moved), ('<Leave>', self._left), ('<MouseWheel>', self._scrolled),
                               ('<ButtonPress-1>', self._down), ('<ButtonRelease-1>', self._up), ('<Expose>', self._resized), ('<Map>', self._resized)):
            self.widget.bind(event, handler)

    def _fall_back(self, reason):
        print(f'Window: GPU panel stopped ({reason}); switching to the Tk canvas.', flush=True)
        if self.view is not None:
            self.view.close()
            self.view = None
        self._make_canvas()
        self._bind()

    def layout(self):
        """Which layout the window shows: the desktop_layout setting (Carbon Dash unless Slipstream is chosen)."""
        try:
            value = self.app.vars['desktop_layout'].get()
        except (AttributeError, KeyError, tk.TclError):
            return 'carbon'
        return value if value in LAYOUTS else 'carbon'

    @property
    def renderer(self):
        return LAYOUTS['slipstream'] if self.mode == 'canvas' and self.layout() == 'slipstream' else LAYOUTS['carbon']

    def _switch_layout(self):
        """Slipstream is drawn on the Tk canvas; Carbon Dash prefers the GPU view. Move between them when the setting changes."""
        wanted = self.layout()
        if wanted == 'slipstream' and self.view is not None:
            self.view.close()
            self.view = None
            self.gpu_parked = True
            self._make_canvas()
            self._bind()
            print('Window: Slipstream layout (canvas).', flush=True)
        elif wanted == 'carbon' and self.gpu_parked and self.view is None:
            self.gpu_parked = False
            try:
                from gl_view import GlPanelView
                self.widget.destroy()
                self.view = GlPanelView(self.app, self.parent, *DEFAULT_SIZE)
                self.widget, self.mode = self.view.frame, 'gpu'
            except Exception as exc:
                self.view = None
                print(f'Window: GPU panel unavailable ({type(exc).__name__}: {exc}); using the Tk canvas.', flush=True)
                self._make_canvas()
            self._bind()
        self.hits, self.hovered, self.pressed, self.signature = [], None, None, None

    def _to_panel(self, x, y):
        return (x - self.origin[0]) / self.scale, (y - self.origin[1]) / self.scale

    def _target(self, event):
        px, py = self._to_panel(event.x, event.y)
        renderer = self.renderer
        if not (0 <= px <= renderer.WIDTH and 0 <= py <= renderer.HEIGHT):
            return None
        return renderer.button_at(px, py, self.hits, flip=False)

    def request_frame(self):
        if self.urgent or self.app.closing:
            return
        if self.timer is not None:
            self.widget.after_cancel(self.timer)
        self.urgent = True
        remaining = self.frame_ms() - (time.perf_counter() - self.last_present) * 1000
        self.timer = self.widget.after(max(0, math.ceil(remaining)), self.tick)

    def _resized(self, event):
        self.signature = None
        self.request_frame()

    def _scrolled(self, event):
        """Scroll over the wheel model to zoom it (desktop only: the headset never scrolls)."""
        if self._target(event) == 'orbit:drag' or self.pressed == 'orbit:drag':
            self.app.panel_action('orbit:zoom:1' if event.delta > 0 else 'orbit:zoom:-1')
            self.signature = None
            self.request_frame()

    def _drag(self, event):
        """Dragging over the wheel model turns it: whole pixels of movement go to the panel as orbit:turn:<dx>:<dy>."""
        last = getattr(self, 'drag_from', None)
        if last is None:
            return
        dx, dy = int((event.x - last[0]) / self.scale), int((event.y - last[1]) / self.scale)
        if abs(dx) < 2 and abs(dy) < 2:
            return
        self.drag_from = (last[0] + dx * self.scale, last[1] + dy * self.scale)
        self.app.panel_action(f'orbit:turn:{dx}:{dy}')
        self.signature = None
        self.request_frame()

    def _moved(self, event):
        if self.pressed == 'orbit:drag' and event.state & 0x100:
            self._drag(event)
            return
        target = self._target(event)
        if target != self.hovered:
            self.hovered = target
            self.request_frame()
            self.widget.configure(cursor='hand2' if target else 'arrow')

    def _left(self, event):
        self.hovered = self.pressed = None
        self.request_frame()
        self.widget.configure(cursor='arrow')

    def _down(self, event):
        self.pressed = self._target(event)
        self.drag_from = (event.x, event.y) if self.pressed == 'orbit:drag' else None
        self.request_frame()

    def _up(self, event):
        target = self._target(event)
        pressed, self.pressed = self.pressed, None
        self.request_frame()
        if target and target == pressed:
            self.app.panel_action(target)
            self.signature = None

    def tick(self):
        app = self.app
        self.timer, self.urgent = None, False
        started = time.perf_counter()
        try:
            if not app.closing and not self._visible():
                self.signature = None                    # nobody is looking (hidden for the web window, or minimized): draw nothing, redraw on show
                self.timer = self.widget.after(100, self.tick)
                return
        except tk.TclError:
            return
        try:
            if not app.closing:
                if self.draw():
                    self.last_present = started
                self.failures = 0
        except Exception as exc:  # A drawing slip must never take the controls down with it.
            self.failures += 1
            app.status.set(f'Panel drawing problem | {type(exc).__name__}: {exc}')
            if self.view is not None and self.failures >= self.FAILURES_BEFORE_FALLBACK:
                try:
                    self._fall_back(f'{type(exc).__name__}: {exc}')
                except Exception:
                    pass
        try:
            delay = self.frame_ms() - (time.perf_counter() - started) * 1000
            self.timer = self.widget.after(max(1, math.ceil(delay)), self.tick)
        except tk.TclError:
            pass

    def _visible(self):
        return bool(self.app.root.winfo_viewable())

    def rate(self):
        try:
            return self.app.dashboard_settings.get('desktop_rate', 'full')
        except Exception:
            return 'full'

    def frame_ms(self):
        if self.mode == 'gpu' and inspector_focused():
            return 250
        return 1000 / pacing.effective_hz(self.monitor_hz, self.rate())

    def draw(self):
        layout = self.layout()
        if (layout == 'slipstream' and self.view is not None) or (layout == 'carbon' and self.gpu_parked):
            self._switch_layout()
        if self.view is None:
            return self.draw_canvas()
        presented = self.view.draw(self.hovered, self.pressed, force=self.signature is None)
        if presented:
            self.signature = True
        self.hits = self.view.hits
        self.scale, x, y = self.view.layout
        self.origin = (x, y)
        return presented

    def draw_canvas(self):
        canvas = self.canvas
        model = self.app.panel_model(self.hovered, self.pressed)
        width, height = max(2, canvas.winfo_width()), max(2, canvas.winfo_height())
        renderer = self.renderer
        signature = (renderer.__name__, json.dumps(model, sort_keys=True, default=str), width, height)
        if signature == self.signature:
            return
        self.signature = signature
        image, self.hits = renderer.render_panel(model)
        self.scale = min(width / renderer.WIDTH, height / renderer.HEIGHT)
        shown = (max(1, int(renderer.WIDTH * self.scale)), max(1, int(renderer.HEIGHT * self.scale)))
        self.origin = ((width - shown[0]) // 2, (height - shown[1]) // 2)
        if shown != (renderer.WIDTH, renderer.HEIGHT):
            image = image.resize(shown, Image.Resampling.BILINEAR)
        self.photo = ImageTk.PhotoImage(image.convert('RGB'))
        # Update the one image item in place. Deleting and recreating it blanks the canvas for a frame (flicker).
        if self.image_item is None or not canvas.type(self.image_item):
            canvas.delete('all')
            self.image_item = canvas.create_image(self.origin[0], self.origin[1], image=self.photo, anchor='nw')
        else:
            canvas.itemconfigure(self.image_item, image=self.photo)
            canvas.coords(self.image_item, self.origin[0], self.origin[1])
        return True

    def close(self):
        if self.view is not None:
            self.view.close()
            self.view = None


def build_ui(app):
    root = app.root
    root.title('AIRSTINT')
    root.geometry('%dx%d' % DEFAULT_SIZE)
    root.minsize(*MINIMUM_SIZE)
    root.configure(background=BG)
    root.protocol('WM_DELETE_WINDOW', app.close)

    try:
        assets = Path(getattr(sys, '_MEIPASS', None) or Path(__file__).resolve().parent.parent) / 'assets' / 'branding' / 'airstint'
        icon = Image.open(assets / 'app-icon.png').convert('RGBA').resize((48, 48), Image.Resampling.LANCZOS)
        app.icon_photo = ImageTk.PhotoImage(icon)
        root.iconphoto(True, app.icon_photo)
    except OSError:
        app.icon_photo = None

    # The launcher still reads and writes these. The panel shows the same facts in its own way.
    app.start_button, app.stop_button = _Control(), _Control('disabled')
    app.monitor_status = tk.StringVar(master=root, value='Start controls to see live readings.')
    app.monitor_values = tk.StringVar(master=root, value='Steering: —    Throttle: —    Brake: —')
    app.monitor_buttons = tk.StringVar(master=root, value='Grip: —    Buttons: —')
    app.xinput_labels = [tk.StringVar(master=root, value=f'Slot {i + 1}: checking...') for i in range(4)]

    app.panel_host = PanelHost(app, root)

    app._save_after = None
    app._loading_settings = False
    for var in app.vars.values():
        var.trace_add('write', app.schedule_save)
