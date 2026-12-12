"""A desktop window for looking at the wheel model in 3D: turn it with the mouse, play its moving parts, see what each one is.

It exists so a model's buttons, dials and paddles can be checked without putting the headset on. The picture is drawn offscreen
by the GPU on its own thread (the same shader and the same rig_motion.Animator the headset wheel uses, so what moves here is what
moves there) and shown in an ordinary Tk window.

Three layers, so the maths can be tested without a GPU or a window:
    camera()/project()/pick()   pure maths
    Renderer                    the GPU thread
    Inspector                   the Tk window
"""
import math
import os
import struct
import threading
import time
from array import array
from collections import Counter

import mesh_render
import pacing
import rig_motion
import wheel_profile
from rig_motion import HIGHLIGHT, mat_mul, moving_parts, rotation_about

BACKGROUND = (0.17, 0.18, 0.20)          # mid grey: a black wheel must stand out against it
PICK_RADIUS = 34                    # pixels: how near the pointer must be to a control to name it
ZOOM_RANGE = (0.5, 6.0)
KIND_WORDS = {'button': 'button · pushes in', 'dpad': 'D-pad · pushes in', 'encoder': 'dial · turns', 'paddle': 'paddle · swings', 'none': 'not a control',
              'rev_led': 'rev light', 'status_led': 'status light'}
VIEWS = {'Front': (0.0, 0.0), 'Back': (180.0, 0.0), 'Left': (-90.0, 0.0), 'Right': (90.0, 0.0), 'Top': (0.0, 90.0), 'Angle': (-30.0, 20.0)}


def unnumbered_parts(controls):
    """Return the parts with button slots still missing Windows button numbers."""
    result = []
    for control in controls:
        kind = control.get('type') or wheel_profile.TYPE_OF_KIND.get(control['kind'])
        numbers = control.get('numbers') or {}
        missing = tuple(slot for slot in wheel_profile.SLOTS.get(kind, ()) if not numbers.get(slot))
        if missing:
            result.append((control, missing))
    return result


# The headset wheel is only ever seen from the front; here it is turned every way, so the light and the highlights follow the viewer
# (`view` is the direction to the camera in the model's own axes) and a soft head-on fill keeps the back readable.
_FRAGMENT = """
#version 330
uniform vec4 color; uniform vec3 light; uniform vec3 view; uniform float ambient; uniform int use_tex; uniform vec3 emit;
uniform sampler2D tex;
in vec3 nor; in vec2 uv;
out vec4 frag;
void main() {
    vec3 n = normalize(nor);
    if (!gl_FrontFacing) n = -n;
    vec4 base = color;
    if (use_tex == 1) base *= texture(tex, uv);
    vec3 v = normalize(view);
    float facing = max(dot(n, v), 0.0);
    float lit = max(dot(n, normalize(light)), 0.0) * 0.75 + facing * 0.35;
    float rim = pow(1.0 - facing, 3.0) * 0.14;
    float shine = pow(max(dot(n, normalize(normalize(light) + v)), 0.0), 24.0) * 0.22;
    vec3 rgb = base.rgb * (ambient + (1.0 - ambient) * min(lit, 1.0)) + vec3(rim + shine);
    frag = vec4(rgb + emit, 1.0);
}
"""


# ---------------------------------------------------------------------------------------------- pure maths
def scale_matrix(s):
    return [s, 0.0, 0.0, 0.0, 0.0, s, 0.0, 0.0, 0.0, 0.0, s, 0.0, 0.0, 0.0, 0.0, 1.0]


def rotation(yaw, pitch):
    """The model turned `yaw` degrees about its upright axis, then tipped `pitch` degrees towards the viewer (top comes forward)."""
    return mat_mul(rotation_about((1.0, 0.0, 0.0), pitch, (0.0, 0.0, 0.0)), rotation_about((0.0, 1.0, 0.0), yaw, (0.0, 0.0, 0.0)))


def camera(yaw, pitch, zoom, pan=(0.0, 0.0)):
    """Column-major matrix taking model points (wheel width = 1, +Z the front) to clip space."""
    turned = mat_mul(rig_motion.translation(pan[0], pan[1], 0.0), mat_mul(scale_matrix(zoom), rotation(yaw, pitch)))
    return mat_mul(list(mesh_render._perspective_ortho(mesh_render.EYE)), turned)


def in_model(yaw, pitch, direction):
    """A direction fixed to the viewer, expressed in the turned model's own axes."""
    r = rotation(yaw, pitch)
    return tuple(sum(r[i * 4 + k] * direction[k] for k in range(3)) for i in range(3))


def light_in_model(yaw, pitch):
    """The fixed studio light in the model's axes, so the light stays put while the model turns."""
    return in_model(yaw, pitch, mesh_render.LIGHT)


def project(matrix, point, size):
    """(x, y, depth) in pixels from the top-left of a size x size picture; smaller depth is nearer the viewer."""
    x, y, z = point
    cx = matrix[0] * x + matrix[4] * y + matrix[8] * z + matrix[12]
    cy = matrix[1] * x + matrix[5] * y + matrix[9] * z + matrix[13]
    cw = matrix[3] * x + matrix[7] * y + matrix[11] * z + matrix[15]
    if cw <= 1e-6:
        return None
    return (cx / cw * 0.5 + 0.5) * size, (1.0 - (cy / cw * 0.5 + 0.5)) * size, cw


def pick(controls, matrix, size, x, y, radius=PICK_RADIUS):
    """The id of the control under the pointer: the nearest one within `radius` pixels, the one closer to the viewer winning a near tie."""
    best, best_key = None, None
    for control in controls:
        spot = project(matrix, control['pivot'], size)
        if spot is None:
            continue
        distance = math.hypot(spot[0] - x, spot[1] - y)
        if distance > radius:
            continue
        key = (round(distance / 8), spot[2])
        if best_key is None or key < best_key:
            best, best_key = control['id'], key
    return best


def describe(control):
    """One line for a person: 'Left button 2 — button · pushes in'."""
    if not control:
        return ''
    return f"{control.get('label') or control['id']}  —  {KIND_WORDS.get(control['kind'], control['kind'])}"


def play(animator, mode, chosen, t):
    """Sets what the animator should show at time t: everything in turn ('all'), one control over and over ('one'), or rest."""
    if mode == 'all':
        rig_motion.demo(animator, t)
        return
    animator.target, animator.rev = {}, 0.0
    control = animator.controls.get(chosen) if mode == 'one' else None
    if control is None:
        animator.turn_target = {}
        return
    kind = control['kind']
    if kind in ('button', 'dpad', 'paddle', 'status_led'):
        if 0.9 <= t % 1.5:                     # at rest most of the time, then a short press: no doubt which pose is which
            animator.press(chosen, 1.0)
    elif kind == 'encoder':
        animator.turn_target = {chosen: math.sin(t * 1.6) * 4}
    elif kind == 'rev_led':
        animator.rev = abs((t % 2.0) - 1.0)


# ---------------------------------------------------------------------------------------------- the GPU thread
def _interleave(part):
    count = len(part.positions) // 3
    data = array('f', bytes(count * 8 * 4))
    pos, nor, uv = array('f', part.positions), array('f', part.normals), array('f', part.uvs)
    for k in range(3):
        data[k::8] = pos[k::3]
        data[3 + k::8] = nor[k::3]
    for k in range(2):
        data[6 + k::8] = uv[k::2]
    return data.tobytes()


class Renderer(threading.Thread):
    """Draws the newest requested view and keeps the newest finished picture. All GL objects live on this thread."""

    def __init__(self, clock=time.perf_counter, hwnd=None):
        super().__init__(name='airstint-wheel-viewer', daemon=True)
        self._clock = clock
        self._hwnd = hwnd                      # a Tk window to draw into; without one (or if it cannot be used) it makes pictures
        self.mode = 'starting'                 # 'window' or 'image' once the GPU is up
        self._lock = threading.Lock()
        self._wake = threading.Event()
        self._state = {'mesh': None, 'rig': None, 'rev': -1, 'yaw': -30.0, 'pitch': 20.0, 'zoom': 1.0, 'size': 640,
                       'mode': 'rest', 'chosen': None, 'metres': 0.3, 'hz': 60.0, 'vsync': True, 'view': (640, 640)}
        self._frame = None                    # (PIL image, serial)
        self.serial = 0
        self.error = ''
        self.busy = False
        self._quit = False

    def update(self, **fields):
        with self._lock:
            self._state.update(fields)
        self._wake.set()

    def frame(self):
        with self._lock:
            return self._frame

    def stop(self):
        self._quit = True
        self._wake.set()

    def run(self):
        surface, ctx = None, None
        try:
            import moderngl
            from PIL import Image
            if self._hwnd:                                   # straight into the window: no copy back, no picture to convert, vsync'd
                try:
                    from gl_view import WglSurface
                    surface = WglSurface(self._hwnd)
                    ctx = moderngl.create_context(require=330)
                    self.mode = 'window'
                except Exception as exc:
                    print(f'3D view: GPU window unavailable ({type(exc).__name__}: {exc}); using pictures.', flush=True)
                    if surface is not None:
                        surface.close()
                    surface, ctx = None, None
            if ctx is None:
                ctx = moderngl.create_standalone_context()
                self.mode = 'image'
        except Exception as exc:
            self.error = f'3D view unavailable ({type(exc).__name__})'
            self.mode = 'image'
            return
        program = ctx.program(vertex_shader=mesh_render._VERTEX, fragment_shader=_FRAGMENT)
        program['ambient'].value = 0.5
        program['tex'].value = 0
        parts, objects, targets, target_size = [], [], [], None
        shown_rev, animator, started, last = None, rig_motion.Animator(None), self._clock(), self._clock()
        playing, shown_rig = None, None
        pacer = pacing.FramePacer(1 / 60)
        last_swap, cost, refresh, synced = None, 0.004, 1 / 60, True
        try:
            while not self._quit:
                # Late latching: the display takes a picture at its next refresh, so wait until just before it and only then read where the
                # mouse has turned the wheel to. Reading right after the last refresh and idling in the swap makes every move show a frame late.
                if surface is not None and synced and last_swap is not None and self._clock() - last_swap < 0.1:
                    now = self._clock()
                    next_refresh = last_swap + max(1, math.ceil((now - last_swap) / refresh)) * refresh
                    due = next_refresh - cost * 1.5 - 0.0025
                    if due > now:
                        time.sleep(due - now)
                self._wake.clear()                      # anything asked for from here on triggers another picture
                with self._lock:
                    st = dict(self._state)
                sampled = self._clock()
                if surface is not None:
                    surface.make_current()
                if st['rev'] != shown_rev:
                    self.busy = True
                    for obj in objects:
                        obj.release()
                    parts, objects = [], []
                    if st['mesh'] is not None:
                        for part in st['mesh'].parts:
                            vbo, ibo = ctx.buffer(_interleave(part)), ctx.buffer(part.indices.tobytes())
                            vao = ctx.vertex_array(program, [(vbo, '3f 3f 2f', 'in_pos', 'in_nor', 'in_uv')], ibo)
                            texture = mesh_render._upload(ctx, part.image) if part.image is not None else None
                            parts.append((vao, part.color, texture))
                            objects += [vbo, ibo, vao] + ([texture] if texture is not None else [])
                    animator, shown_rig = rig_motion.Animator(st['rig']), st['rig']
                    shown_rev, started = st['rev'], self._clock()
                    self.busy = False
                elif st['rig'] is not shown_rig:                # a profile edit: same model, parts now behave differently
                    animator, shown_rig = rig_motion.Animator(st['rig']), st['rig']
                if surface is not None:
                    width, height = max(64, int(st['view'][0])), max(64, int(st['view'][1]))
                    size = max(64, min(int(st['size']), width, height))
                    wanted = (width, height)
                else:
                    size = max(64, int(st['size']))
                    wanted = (size, size)
                    width = height = size
                if wanted != target_size:
                    for obj in targets:
                        obj.release()
                    msaa = ctx.framebuffer([ctx.renderbuffer(wanted, samples=4)], ctx.depth_renderbuffer(wanted, samples=4))
                    out = None if surface is not None else ctx.framebuffer([ctx.renderbuffer(wanted, components=3)])
                    targets, target_size = [msaa] + ([out] if out is not None else []), wanted
                now = self._clock()
                if (st['mode'], st['chosen']) != playing:           # a newly chosen part starts its loop from rest
                    playing, started = (st['mode'], st['chosen']), now
                moving = {}
                if animator.controls and st['mesh'] is not None:
                    play(animator, st['mode'], st['chosen'], now - started)
                    animator.step(min(now - last, 0.1))
                    moving = moving_parts(animator, st['mesh'], st['metres'], st['chosen'])
                last = now
                base = camera(st['yaw'], st['pitch'], st['zoom'])
                msaa.use()
                ctx.clear(*BACKGROUND, 1.0)
                ctx.viewport = ((width - size) // 2, (height - size) // 2, size, size)      # the square view sits in the middle of the window
                ctx.enable(moderngl.DEPTH_TEST)
                ctx.disable(moderngl.CULL_FACE)
                program['light'].value = light_in_model(st['yaw'], st['pitch'])
                program['view'].value = in_model(st['yaw'], st['pitch'], (0.0, 0.0, 1.0))
                packed = struct.pack('16f', *base)
                for number, (vao, color, texture) in enumerate(parts):
                    matrix, emit = moving.get(number, (None, None))
                    program['mvp'].write(struct.pack('16f', *mat_mul(base, matrix)) if matrix is not None else packed)
                    program['emit'].value = tuple(emit) if emit else (0.0, 0.0, 0.0)
                    program['color'].value = tuple(color)
                    if texture is not None:
                        texture.use(0)
                        program['use_tex'].value = 1
                    else:
                        program['use_tex'].value = 0
                    vao.render()
                animating = (st['mode'] != 'rest' or any(v > 0.001 for v in animator.amount.values())
                             or any(v > 0.01 for v in animator.flash.values()) or any(abs(v) > 0.01 for v in animator.turns.values()))
                if surface is not None:
                    ctx.copy_framebuffer(ctx.screen, msaa)
                    cost = 0.8 * cost + 0.2 * (self._clock() - sampled)
                    surface.swap()                                  # waits for the display's next refresh: that is the pacing
                    last_swap = self._clock()
                    with self._lock:
                        self.serial += 1
                    hz = pacing.clamp_hz(st['hz'])
                    refresh = 1.0 / pacing.clamp_hz(st.get('monitor', hz))
                    synced = bool(st.get('vsync', True))
                    if animating:
                        if not synced:
                            pacer.set_interval(1.0 / hz)
                            pacer.wait()                            # performance mode: fewer pictures
                    else:
                        self._wake.wait(0.25)                       # still: repaint when asked, and now and then in case Tk wiped the window
                    continue
                ctx.copy_framebuffer(out, msaa)
                image = Image.frombytes('RGB', (size, size), out.read(components=3)).transpose(Image.FLIP_TOP_BOTTOM)
                with self._lock:
                    self.serial += 1
                    self._frame = (image, self.serial)
                if animating:
                    pacer.set_interval(1.0 / pacing.clamp_hz(st['hz']))
                    pacer.wait()                        # the monitor's own rate, or 30 Hz in performance mode
                else:
                    self._wake.wait()                   # still picture: sleep until something changes
        except Exception as exc:                # never take the app down for a preview
            self.error = f'3D view stopped ({type(exc).__name__}: {exc})'
            print(self.error, flush=True)
        finally:
            try:
                if surface is not None:
                    try: surface.make_current()
                    except OSError: pass                       # the window is already gone
                for obj in objects + targets:
                    try: obj.release()
                    except Exception: pass
                try: ctx.release()
                except Exception: pass
            finally:
                if surface is not None:
                    surface.close()


# ---------------------------------------------------------------------------------------------- the window
# True while the inspector window has the keyboard focus. The launcher's own panel waits for the display on the very same thread that handles
# the inspector's mouse, so while you are looking around here it draws only now and then (see airstint_ui.Panel.draw_gpu).
FOCUSED = False
class Inspector:
    """The Tk window. `model` is the launcher's WheelModel (fitted mesh, rig, real_diameter, rev, name)."""

    BG, PANEL, TEXT, DIM, ACCENT = '#090a0d', '#12141a', '#e8eaf0', '#8a90a0', '#2a6ad0'

    def __init__(self, root, model, scale_percent=lambda: 100.0, highlight=lambda _part: False):
        import tkinter as tk
        from PIL import ImageTk
        self.tk, self.photo_factory = tk, ImageTk.PhotoImage
        self.model, self.scale_percent = model, scale_percent
        self.highlight = highlight
        self.sent_highlight = None
        self.yaw, self.pitch, self.zoom = VIEWS['Angle'][0], VIEWS['Angle'][1], 1.0
        self.mode, self.chosen, self.hovered = 'rest', None, None
        self.drag = None
        self.seen_rev, self.seen_rig_rev, self.shown_serial, self.photo, self.size = None, None, 0, None, 640
        self.seen_view = (640, 640)
        self.controls = []

        window = self.window = tk.Toplevel(root)
        window.title('AIRSTINT · Inspect 3D')
        window.configure(background=self.BG)
        window.geometry('1440x810')
        window.minsize(960, 700)
        window.protocol('WM_DELETE_WINDOW', self.close)
        # the 3D view is drawn by the GPU straight into this frame (a bar above it holds the rate button: a GPU surface would paint over a button laid on it)
        self.stage = tk.Frame(window, background=self.BG)
        self.bar = tk.Frame(self.stage, background=self.PANEL)
        self.bar.pack(side='top', fill='x')
        self.view_label = tk.Frame(self.stage, background=self.BG, borderwidth=0, cursor='fleur')
        self.view_label.pack(side='top', fill='both', expand=True)
        self.view_label.update_idletasks()
        self.renderer = Renderer(hwnd=self.view_label.winfo_id() if not os.environ.get('AIRSTINT_NO_GPU_VIEW') else None)
        self.renderer.start()
        self.picture_label = None
        side = tk.Frame(window, background=self.PANEL, width=360)
        side.pack(side='right', fill='y')
        side.pack_propagate(False)
        self.title = tk.Label(side, text='', background=self.PANEL, foreground=self.TEXT, font=('Segoe UI Semibold', 12), anchor='w', wraplength=270, justify='left')
        self.title.pack(fill='x', padx=14, pady=(14, 0))
        self.summary = tk.Label(side, text='', background=self.PANEL, foreground=self.DIM, font=('Segoe UI', 9), anchor='w', wraplength=270, justify='left')
        self.summary.pack(fill='x', padx=14, pady=(2, 10))
        buttons = tk.Frame(side, background=self.PANEL)
        buttons.pack(fill='x', padx=10)
        self.play_all = self._button(buttons, 'Play all parts', self.toggle_all)
        self.play_all.pack(fill='x', pady=2)
        self._button(buttons, 'Stop', self.rest).pack(fill='x', pady=2)
        views = tk.Frame(side, background=self.PANEL)
        views.pack(fill='x', padx=10, pady=(8, 4))
        for n, name in enumerate(VIEWS):
            self._button(views, name, lambda v=name: self.view(v)).grid(row=n // 3, column=n % 3, sticky='ew', padx=2, pady=2)
        for column in range(3):
            views.columnconfigure(column, weight=1)
        tabs = tk.Frame(side, background=self.PANEL)
        tabs.pack(fill='x', padx=10, pady=(8, 4))
        self.tabs = {name: self._button(tabs, name, lambda tab=name: self._show_tab(tab))
                     for name in ('Parts', 'Health')}
        for button in self.tabs.values():
            button.pack(side='left', fill='x', expand=True, padx=2)
        self.tab = 'Parts'
        self.parts_body = tk.Frame(side, background=self.PANEL)
        tk.Label(self.parts_body, text='Moving parts', background=self.PANEL, foreground=self.DIM,
                 font=('Segoe UI', 10), anchor='w').pack(fill='x', padx=14, pady=(6, 2))
        holder = tk.Frame(self.parts_body, background=self.PANEL)
        holder.pack(fill='both', expand=True, padx=10, pady=(0, 6))
        scroll = tk.Scrollbar(holder)
        scroll.pack(side='right', fill='y')
        self.listbox = tk.Listbox(holder, background='#0c0e12', foreground=self.TEXT, selectbackground=self.ACCENT, selectforeground='#ffffff',
                                  highlightthickness=0, borderwidth=0, activestyle='none', font=('Segoe UI', 10), yscrollcommand=scroll.set, exportselection=False)
        self.listbox.pack(side='left', fill='both', expand=True)
        scroll.config(command=self.listbox.yview)
        self.listbox.bind('<<ListboxSelect>>', self._list_pick)
        self._build_editor(self.parts_body)
        self._build_health(side)
        self.info = tk.Label(side, text='', background=self.PANEL, foreground=self.TEXT, font=('Segoe UI', 10), anchor='w', wraplength=270, justify='left', height=2)
        self.info.pack(fill='x', padx=14, pady=(0, 4))
        tk.Label(side, text='Drag: turn   ·   Wheel: zoom   ·   Click a part: play it', background=self.PANEL, foreground=self.DIM, font=('Segoe UI', 8), anchor='w').pack(fill='x', padx=14, pady=(0, 10))
        self._show_tab('Parts')

        self.stage.pack(side='left', fill='both', expand=True)
        self._bind_view(self.view_label)
        self.monitor_hz = pacing.monitor_refresh_hz()
        self.performance = False
        self.rate_button = tk.Button(self.bar, command=self.toggle_rate, background='#1d212b', foreground=self.TEXT, activebackground='#2a3040', activeforeground=self.TEXT,
                                     relief='flat', borderwidth=0, highlightthickness=1, highlightbackground='#2f3542', font=('Segoe UI Semibold', 9), padx=10, pady=3, cursor='hand2')
        self.rate_button.pack(side='left', padx=8, pady=6)                  # top left corner of the 3D view
        self._rate_changed()
        self.alive = True
        self._tick()

    def _bind_view(self, widget):
        widget.bind('<ButtonPress-1>', self._press)
        widget.bind('<B1-Motion>', self._drag)
        widget.bind('<ButtonRelease-1>', self._release)
        widget.bind('<Motion>', self._hover)
        widget.bind('<Leave>', lambda e: self._set_hover(None))
        widget.bind('<MouseWheel>', self._wheel)
        widget.bind('<Expose>', lambda e: self.renderer.update())             # Tk may have wiped the window: paint it again

    def _use_pictures(self):
        """The GPU window could not start: show the 3D view as pictures in a label instead (slower, but it works everywhere)."""
        self.view_label.pack_forget()
        self.picture_label = self.tk.Label(self.stage, background=self.BG, borderwidth=0, cursor='fleur')
        self.picture_label.pack(side='top', fill='both', expand=True)
        self._bind_view(self.picture_label)
        self.view_label = self.picture_label
        self.shown_serial = 0

    def _build_health(self, side):
        tk = self.tk
        box = self.health_body = tk.Frame(side, background=self.PANEL)
        self.health_counts = tk.Label(box, background=self.PANEL, foreground=self.TEXT, font=('Segoe UI', 10),
                                      anchor='w', justify='left', wraplength=320)
        self.health_counts.pack(fill='x', padx=14, pady=(8, 12))
        self.health_missing = tk.Label(box, background=self.PANEL, foreground=self.DIM, font=('Segoe UI', 10), anchor='w')
        self.health_missing.pack(fill='x', padx=14)
        holder = tk.Frame(box, background=self.PANEL)
        holder.pack(fill='both', expand=True, padx=14, pady=6)
        scroll = tk.Scrollbar(holder)
        scroll.pack(side='right', fill='y')
        self.health_list = tk.Listbox(holder, background='#0c0e12', foreground=self.TEXT, selectbackground=self.ACCENT,
                                      highlightthickness=0, borderwidth=0, exportselection=False, yscrollcommand=scroll.set)
        self.health_list.pack(side='left', fill='both', expand=True)
        scroll.config(command=self.health_list.yview)
        self.health_list.bind('<<ListboxSelect>>', self._health_pick)
        self.map_next = self._button(box, 'Map next part', self._map_next)
        self.map_next.pack(fill='x', padx=14, pady=(2, 8))
        self.glow = tk.BooleanVar(master=self.window, value=False)
        tk.Checkbutton(box, text='Glow on the 3D wheel in VR', variable=self.glow, command=self._update_highlight,
                       background=self.PANEL, foreground=self.TEXT, activebackground=self.PANEL,
                       activeforeground=self.TEXT, selectcolor='#0c0e12', anchor='w').pack(fill='x', padx=14)

    def _update_highlight(self):
        chosen = self.chosen if self.tab == 'Health' and self.glow.get() else None
        if chosen != self.sent_highlight and self.highlight(chosen):
            self.sent_highlight = chosen

    def _show_tab(self, name):
        self.tab = name
        self.parts_body.pack_forget()
        self.health_body.pack_forget()
        body = self.parts_body if name == 'Parts' else self.health_body
        body.pack(fill='both', expand=True, before=self.info)
        for tab, button in self.tabs.items():
            button.config(state='disabled' if tab == name else 'normal')
        self._update_highlight()

    def _fill_health(self):
        labels = {'button': 'Buttons', 'paddle': 'Paddles', 'encoder': 'Dials', 'dpad': 'D-pads',
                  'rev_led': 'Rev lights', 'status_led': 'Status lights'}
        counts = Counter(control['kind'] for control in self.controls)
        lines = [f'{label}  {counts[kind]}' for kind, label in labels.items() if counts[kind]]
        self.health_counts.config(text='Found in this model\n' + ('\n'.join(lines) or 'No named controls found'))
        self.missing_numbers = unnumbered_parts(self.controls)
        self.health_missing.config(text=f'{len(self.missing_numbers)} parts missing button numbers' if self.missing_numbers
                                   else 'No missing button numbers' if self.controls else 'Load a model with named parts to check its button numbers')
        self.health_list.delete(0, 'end')
        for control, missing in self.missing_numbers:
            names = ', '.join(wheel_profile.SLOT_WORDS[slot] for slot in missing)
            self.health_list.insert('end', f"  {control.get('label') or control['id']} · {names}")
        self.map_next.config(state='normal' if self.missing_numbers else 'disabled')

    def _health_pick(self, _event):
        selected = self.health_list.curselection()
        if selected:
            control, _ = self.missing_numbers[selected[0]]
            self._choose(control['id'])

    def _map_next(self):
        if not self.missing_numbers:
            return
        selected = self.health_list.curselection()
        control, _ = self.missing_numbers[selected[0] if selected else 0]
        self._show_tab('Parts')
        self._choose(control['id'])

    # ----- the profile editor: name, type and Windows button numbers of the chosen part
    def _build_editor(self, side):
        tk = self.tk
        box = self.editor = tk.Frame(side, background=self.PANEL)
        self.editor_note = tk.Label(box, text='Click a part to name it, set its type and its Windows button numbers.', background=self.PANEL, foreground=self.DIM,
                                    font=('Segoe UI', 9), anchor='w', wraplength=270, justify='left')
        self.editor_note.pack(fill='x', pady=(2, 2))
        self.editor_fields = tk.Frame(box, background=self.PANEL)
        self.editor_busy = False
        self.name_var, self.type_var = tk.StringVar(), tk.StringVar()
        self.number_vars = {slot: tk.StringVar() for slot in wheel_profile.SLOT_WORDS}
        row = tk.Frame(self.editor_fields, background=self.PANEL)
        row.pack(fill='x', pady=1)
        tk.Label(row, text='Name', width=10, anchor='w', background=self.PANEL, foreground=self.DIM, font=('Segoe UI', 9)).pack(side='left')
        self.name_entry = self._entry(row, self.name_var)
        self.name_entry.pack(side='left', fill='x', expand=True)
        row = tk.Frame(self.editor_fields, background=self.PANEL)
        row.pack(fill='x', pady=1)
        tk.Label(row, text='Type', width=10, anchor='w', background=self.PANEL, foreground=self.DIM, font=('Segoe UI', 9)).pack(side='left')
        words = [wheel_profile.TYPE_WORDS[t] for t in wheel_profile.TYPES]
        self.type_menu = tk.OptionMenu(row, self.type_var, *words, command=lambda _w: self._commit())
        self.type_menu.config(background='#1b1f29', foreground=self.TEXT, activebackground='#263042', activeforeground='#ffffff', relief='flat', borderwidth=0,
                              highlightthickness=0, font=('Segoe UI', 10), anchor='w')
        self.type_menu['menu'].config(background='#1b1f29', foreground=self.TEXT, activebackground=self.ACCENT, activeforeground='#ffffff', font=('Segoe UI', 10))
        self.type_menu.pack(side='left', fill='x', expand=True)
        self.number_rows = {}
        for slot, word in wheel_profile.SLOT_WORDS.items():
            row = tk.Frame(self.editor_fields, background=self.PANEL)
            tk.Label(row, text=word, width=10, anchor='w', background=self.PANEL, foreground=self.DIM, font=('Segoe UI', 9)).pack(side='left')
            self._entry(row, self.number_vars[slot], width=6).pack(side='left')
            tk.Label(row, text='button number', background=self.PANEL, foreground=self.DIM, font=('Segoe UI', 8)).pack(side='left', padx=(6, 0))
            self.number_rows[slot] = row
        # how the part moves: travel or degrees, which way, and where the hinge sits (the preview plays the part with these)
        self.motion_box = tk.Frame(self.editor_fields, background=self.PANEL)
        tk.Label(self.motion_box, text='Movement (the preview plays it as you change it)', background=self.PANEL, foreground=self.DIM, font=('Segoe UI', 8), anchor='w').pack(fill='x')
        self.travel_var, self.degrees_var, self.flip_var = tk.StringVar(), tk.StringVar(), tk.IntVar()
        self.pivot_vars = [tk.StringVar() for _ in range(3)]
        self.motion_rows = {}
        row = tk.Frame(self.motion_box, background=self.PANEL)
        tk.Label(row, text='Travel', width=10, anchor='w', background=self.PANEL, foreground=self.DIM, font=('Segoe UI', 9)).pack(side='left')
        self._entry(row, self.travel_var, width=6).pack(side='left')
        tk.Label(row, text='mm', background=self.PANEL, foreground=self.DIM, font=('Segoe UI', 8)).pack(side='left', padx=(6, 0))
        self.motion_rows['travel'] = row
        row = tk.Frame(self.motion_box, background=self.PANEL)
        self.degrees_label = tk.Label(row, text='Swing', width=10, anchor='w', background=self.PANEL, foreground=self.DIM, font=('Segoe UI', 9))
        self.degrees_label.pack(side='left')
        self._entry(row, self.degrees_var, width=6).pack(side='left')
        tk.Label(row, text='degrees', background=self.PANEL, foreground=self.DIM, font=('Segoe UI', 8)).pack(side='left', padx=(6, 0))
        self.motion_rows['degrees'] = row
        row = tk.Frame(self.motion_box, background=self.PANEL)
        tk.Checkbutton(row, text='Move the other way', variable=self.flip_var, command=self._commit, background=self.PANEL, foreground=self.TEXT, selectcolor='#0c0e12',
                       activebackground=self.PANEL, activeforeground=self.TEXT, font=('Segoe UI', 9), anchor='w', highlightthickness=0, borderwidth=0).pack(side='left')
        self.motion_rows['flip'] = row
        for i, word in enumerate(('Hinge right', 'Hinge up', 'Hinge forward')):
            row = tk.Frame(self.motion_box, background=self.PANEL)
            tk.Label(row, text=word, width=10, anchor='w', background=self.PANEL, foreground=self.DIM, font=('Segoe UI', 9)).pack(side='left')
            self._entry(row, self.pivot_vars[i], width=6).pack(side='left')
            tk.Label(row, text='mm', background=self.PANEL, foreground=self.DIM, font=('Segoe UI', 8)).pack(side='left', padx=(4, 4))
            for sign, step in (('-', -0.5), ('+', 0.5)):
                self._button(row, sign, lambda k=i, d=step: self._nudge(k, d)).pack(side='left', padx=1)
            self.motion_rows[f'pivot{i}'] = row
        self._button(self.motion_box, 'Default movement', self._reset_motion).pack(fill='x', pady=(4, 0))
        self.editor_warning = tk.Label(self.editor_fields, text='', background=self.PANEL, foreground='#e0a040', font=('Segoe UI', 9), anchor='w', wraplength=270, justify='left')
        self.editor_warning.pack(fill='x', pady=(2, 0))
        self._button(self.editor_fields, 'Back to default', self._reset_control).pack(fill='x', pady=(4, 0))
        box.pack(fill='x', padx=14, pady=(0, 4))

    def _entry(self, parent, variable, width=None):
        entry = self.tk.Entry(parent, textvariable=variable, background='#0c0e12', foreground=self.TEXT, insertbackground=self.TEXT, relief='flat',
                              highlightthickness=1, highlightbackground='#262b36', highlightcolor=self.ACCENT, font=('Segoe UI', 10), **({'width': width} if width else {}))
        entry.bind('<Return>', lambda _e: self._commit())
        entry.bind('<FocusOut>', lambda _e: self._commit())
        return entry

    def _fill_editor(self):
        """Shows the chosen part's profile in the editor (or the hint when nothing is chosen)."""
        control = next((c for c in self.controls if c['id'] == self.chosen), None)
        if control is None:
            self.editor_fields.pack_forget()
            self.editor_note.pack(fill='x', pady=(2, 2))
            return
        self.editor_note.pack_forget()
        self.editor_fields.pack(fill='x')
        kind_type = control.get('type') or wheel_profile.TYPE_OF_KIND.get(control['kind'], 'button')
        self.editor_busy = True
        self.name_var.set(control.get('label') or control['id'])
        self.type_var.set(wheel_profile.TYPE_WORDS.get(kind_type, kind_type))
        for row in self.number_rows.values():
            row.pack_forget()
        for slot in wheel_profile.SLOTS.get(kind_type, ()):
            value = (control.get('numbers') or {}).get(slot)
            self.number_vars[slot].set('' if value is None else str(value))
            self.number_rows[slot].pack(fill='x', pady=1, before=self.editor_warning)
        motion = control.get('motion') or {}
        kind = motion.get('type')
        self.motion_box.pack_forget()
        for row in self.motion_rows.values():
            row.pack_forget()
        if kind in ('push', 'pull', 'swing', 'twist'):
            self.motion_box.pack(fill='x', pady=(6, 0), before=self.editor_warning)
            shown = ['travel'] if kind in ('push', 'pull') else ['degrees', 'pivot0', 'pivot1', 'pivot2']
            self.degrees_label.config(text='Swing' if kind == 'swing' else 'Turn per step')
            if kind in ('push', 'pull'):
                self.travel_var.set(f"{abs(motion.get('travel_mm', 0.0)):g}")
            else:
                self.degrees_var.set(f"{abs(motion.get('degrees', 0.0)):g}")
                offset = (control.get('motion_override') or {}).get('pivot_offset') or [0.0, 0.0, 0.0]
                for var, value in zip(self.pivot_vars, offset):
                    var.set(f'{value * self._metres() * 1000.0:.1f}')
            self.flip_var.set(1 if (control.get('motion_override') or {}).get('flip') else 0)
            for name in shown + ['flip']:
                self.motion_rows[name].pack(fill='x', pady=1, before=self.motion_box.winfo_children()[-1])
        self.editor_busy = False
        clash = wheel_profile.clashes({'controls': self.controls}, control['id'])
        self.editor_warning.config(text=('Also used by: ' + ', '.join(f'{label} ({n})' for n, label in clash)) if clash
                                   else ('A D-pad is sent as one POV hat, not as button numbers.' if kind_type == 'dpad' else ''))

    def _commit(self):
        """Saves what is typed in the editor for the chosen part."""
        if self.editor_busy or not self.chosen:
            return
        control = next((c for c in self.controls if c['id'] == self.chosen), None)
        if control is None:
            return
        words = {v: k for k, v in wheel_profile.TYPE_WORDS.items()}
        kind_type = words.get(self.type_var.get(), control.get('type'))
        numbers = {}
        for slot in wheel_profile.SLOTS.get(kind_type, ()):
            text = self.number_vars[slot].get().strip()
            numbers[slot] = int(text) if text.isdigit() else None
        name = self.name_var.get().strip()
        motion = self._read_motion(control) if kind_type == control.get('type') else {}       # a new type starts with that type's own movement
        if ((name or control['id']) == (control.get('label') or control['id']) and kind_type == control.get('type') and numbers == (control.get('numbers') or {})
                and motion == (control.get('motion_override') or {})):
            return                                           # nothing changed (focus just left a field)
        if self.model.edit_control(self.chosen, name=name or None, type=kind_type, numbers=numbers, motion=motion) is None:
            self.editor_warning.config(text='Could not save this change.')

    def _metres(self):
        """The wheel's real width in metres at the size it is shown, which turns the model's units into millimetres."""
        return (self.model.real_diameter or 0.3) * float(self.scale_percent()) / 100.0

    def _read_motion(self, control):
        """The movement tuning typed in the editor, as wheel_profile.clean_motion keeps it: only what differs from the part's own movement."""
        motion = control.get('motion') or {}
        kind = motion.get('type')
        tuned = dict(control.get('motion_override') or {})
        if kind not in ('push', 'pull', 'swing', 'twist'):
            return tuned

        def number(variable):
            try:
                return float(variable.get().strip().replace(',', '.'))
            except ValueError:
                return None
        if kind in ('push', 'pull'):
            value = number(self.travel_var)
            if value is not None and abs(abs(value) - abs(motion.get('travel_mm', 0.0))) > 0.005:
                tuned['travel_mm'] = abs(value)
        else:
            value = number(self.degrees_var)
            if value is not None and abs(abs(value) - abs(motion.get('degrees', 0.0))) > 0.005:
                tuned['degrees'] = abs(value)
            typed = [number(v) for v in self.pivot_vars]
            if None not in typed:
                units = [round(mm / 1000.0 / self._metres(), 5) for mm in typed]
                before = tuned.get('pivot_offset') or [0.0, 0.0, 0.0]
                if any(abs(a - b) > 1e-4 for a, b in zip(units, before)):
                    tuned['pivot_offset'] = units
        if self.flip_var.get():
            tuned['flip'] = True
        else:
            tuned.pop('flip', None)
        return wheel_profile.clean_motion(tuned, kind)

    def _nudge(self, index, millimetres):
        try:
            now = float(self.pivot_vars[index].get().strip().replace(',', '.'))
        except ValueError:
            now = 0.0
        self.pivot_vars[index].set(f'{now + millimetres:.1f}')
        self._commit()

    def _reset_motion(self):
        if self.chosen:
            self.model.edit_control(self.chosen, motion={})

    def _reset_control(self):
        if self.chosen:
            self.model.edit_control(self.chosen, reset=True)

    def _button(self, parent, text, command):
        return self.tk.Button(parent, text=text, command=command, background='#1b1f29', foreground=self.TEXT, activebackground='#263042', activeforeground='#ffffff',
                              relief='flat', borderwidth=0, font=('Segoe UI', 10), padx=8, pady=5, cursor='hand2')

    # ----- what the buttons do
    def toggle_all(self):
        self.mode = 'rest' if self.mode == 'all' else 'all'
        self._choose(None, keep_mode=True)

    def rest(self):
        self.mode = 'rest'
        self._choose(None, keep_mode=True)

    def view(self, name):
        self.yaw, self.pitch = VIEWS[name]
        self.zoom = 1.0
        self._push()

    def _choose(self, control_id, keep_mode=False):
        self.chosen = control_id
        self._update_highlight()
        if not keep_mode:
            self.mode = 'one' if control_id else 'rest'
        self.listbox.selection_clear(0, 'end')
        ids = [c['id'] for c in self.controls]
        if control_id in ids:
            self.listbox.selection_set(ids.index(control_id))
            self.listbox.see(ids.index(control_id))
        self.play_all.config(text='Stop playing all' if self.mode == 'all' else 'Play all parts')
        self._fill_editor()
        self._say()
        self._push()

    def _list_pick(self, _event):
        picked = self.listbox.curselection()
        if picked:
            self._choose(self.controls[picked[0]]['id'])

    def _say(self):
        by_id = {c['id']: c for c in self.controls}
        control = by_id.get(self.hovered) or by_id.get(self.chosen)
        if control:
            self.info.config(text=describe(control) + f"\n{len(control['parts'])} moving piece{'s' if len(control['parts']) != 1 else ''}")
        elif self.renderer.error:
            self.info.config(text=self.renderer.error)
        else:
            self.info.config(text='' if self.controls else 'This model has no named moving parts.\nSee docs/wheel-model-naming.md')

    # ----- the mouse
    def _matrix(self):
        return camera(self.yaw, self.pitch, self.zoom)

    def _local(self, event):
        """Pointer position inside the square picture, which is centred in the label."""
        return (event.x - (self.view_label.winfo_width() - self.size) / 2, event.y - (self.view_label.winfo_height() - self.size) / 2)

    def _press(self, event):
        self.drag = (event.x, event.y, self.yaw, self.pitch, False)

    def _drag(self, event):
        if not self.drag:
            return
        x, y, yaw, pitch, _ = self.drag
        if abs(event.x - x) + abs(event.y - y) > 3:
            self.drag = (x, y, yaw, pitch, True)
            self.yaw = yaw + (event.x - x) * 0.45
            self.pitch = max(-89.0, min(89.0, pitch + (event.y - y) * 0.45))
            self._push()

    def _release(self, event):
        moved = self.drag and self.drag[4]
        self.drag = None
        if not moved:                                   # a click, not a drag: play what is under the pointer
            x, y = self._local(event)
            self._choose(pick(self.controls, self._matrix(), self.size, x, y))

    def _hover(self, event):
        if self.drag:
            return
        x, y = self._local(event)
        self._set_hover(pick(self.controls, self._matrix(), self.size, x, y))

    def _set_hover(self, control_id):
        if control_id != self.hovered:
            self.hovered = control_id
            self._say()

    def _wheel(self, event):
        self.zoom = max(ZOOM_RANGE[0], min(ZOOM_RANGE[1], self.zoom * (1.12 if event.delta > 0 else 1 / 1.12)))
        self._push()

    # ----- keeping the picture current
    def _push(self):
        self.renderer.update(yaw=self.yaw, pitch=self.pitch, zoom=self.zoom, mode=self.mode, chosen=self.chosen, size=self.size, view=self.seen_view)

    def _fill_list(self, wheel_rig):
        self.controls = sorted((wheel_rig or {}).get('controls', []), key=lambda c: (c['kind'], c['id']))
        self.listbox.delete(0, 'end')
        for control in self.controls:
            number = ' / '.join(str(n) for n in (control.get('numbers') or {}).values() if n)
            self.listbox.insert('end', f"  {control.get('label') or control['id']}   ·   {KIND_WORDS.get(control['kind'], control['kind']).split(' · ')[0]}" + (f'   ·   {number}' if number else ''))
        self._fill_health()

    def _tick(self):
        global FOCUSED
        if not self.alive:
            return
        try:
            focus = self.window.focus_displayof()
            FOCUSED = focus is not None and str(focus).startswith(str(self.window))
        except Exception:
            FOCUSED = False
        model = self.model
        if model.rev != self.seen_rev:                  # another file, or the same one turned/flipped
            self.seen_rev = model.rev
            mesh, wheel_rig = model.fitted, model.rig
            self.seen_rig_rev = model.rig_rev
            self._fill_list(wheel_rig)
            self.chosen, self.hovered = None, None
            self._update_highlight()
            self._fill_editor()
            self.mode = 'rest' if self.mode == 'one' else self.mode
            headline, detail, _bad = model.status()
            self.title.config(text=headline if mesh is not None else 'No wheel model loaded')
            import rig as rigmod
            self.summary.config(text=(detail + '\n' + rigmod.summary(wheel_rig)) if (mesh is not None and wheel_rig) else (detail if mesh is not None else 'Choose a .glb or .obj on the Wheel page.'))
            metres = (model.real_diameter or 0.3) * float(self.scale_percent()) / 100.0
            self.renderer.update(mesh=mesh, rig=wheel_rig, rev=model.rev, metres=metres)
            self._say()
            self._push()
        elif model.rig_rev != self.seen_rig_rev:           # a profile edit: keep the chosen part and what it is doing
            self.seen_rig_rev = model.rig_rev
            self._fill_list(model.rig)
            self.renderer.update(rig=model.rig)
            self._choose(self.chosen if any(c['id'] == self.chosen for c in self.controls) else None, keep_mode=True)
        if self.renderer.mode == 'image' and self.picture_label is None:
            self._use_pictures()
        gpu = self.renderer.mode == 'window'
        width, height = self.view_label.winfo_width(), self.view_label.winfo_height()
        side = max(200, min(2400 if gpu else 1000, width, height))
        if abs(side - self.size) > 8 or (gpu and (width, height) != self.seen_view):
            self.size, self.seen_view = side, (width, height)
            self._push()
        frame = self.renderer.frame() if not gpu else None
        if frame and frame[1] != self.shown_serial:
            self.shown_serial = frame[1]
            self.photo = self.photo_factory(frame[0])
            self.view_label.config(image=self.photo)
        elif self.renderer.error and not frame:
            self._say()
        self.window.after(max(1, int(500 / self.hz())), self._tick)        # polls twice per picture so none waits

    def toggle_rate(self):
        self.performance = not self.performance
        self._rate_changed()

    def hz(self):
        return pacing.effective_hz(self.monitor_hz, '30' if self.performance else 'full')

    def _rate_changed(self):
        self.rate_button.config(text=f'{self.hz():g} Hz' + ('  ·  performance' if self.performance else ''))
        self.renderer.update(hz=self.hz(), vsync=not self.performance, monitor=self.monitor_hz)

    def lift(self):
        self.window.deiconify()
        self.window.lift()
        self.window.focus_force()

    def close(self):
        global FOCUSED
        FOCUSED = False
        self.alive = False
        if self.sent_highlight is not None:
            self.highlight(None)
        self.renderer.stop()
        if self.renderer.is_alive():
            self.renderer.join(timeout=1.0)                 # it draws into the window: let it finish before the window goes
        try:
            self.window.destroy()
        except Exception:
            pass
