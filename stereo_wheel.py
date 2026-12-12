"""The wheel as a real 3D object inside SteamVR, without a driver: a stereo "window" overlay.

Every frame the user's wheel model is drawn twice, once from each eye's real position, through the rectangle of a square
overlay quad (an off-axis projection). SteamVR shows the left half of the texture to the left eye and the right half to the
right eye (VROverlayFlags_SideBySide_Parallel), so the wheel has true depth and parallax. The quad turns to face the head
from any direction (a billboard that keeps its sides level with the horizon) while the wheel keeps its own place and
direction in the room, so it can be seen from every side. See spike_stereo_overlay.py for the experiments behind this.

Measured facts this relies on (see HANDOFF.md):
  * the quad SteamVR draws takes its shape from the picture of one eye times the texel aspect: keep the texel aspect at 1
    and give each eye a picture with the window's own aspect (here square);
  * the laser hit-test shape is NOT the drawn shape.

Everything that needs a GPU runs on one worker thread that owns its own OpenGL context, so the headset loop never waits.
"""
import math
import struct
import threading
import time

import mesh_render
import pacing
import rig_motion

EYE_PIXELS = 1152           # width and height of each eye's picture
MIN_WINDOW = 1.2            # the window is never smaller than this many wheel diameters
MAX_WINDOW = 3.0            # ...nor larger than this (a huge window spends the picture's pixels on empty space)
CLOSEST_EYE = 0.40          # metres: the window leaves room for the model seen this close (near parts look larger)
MARGIN = 1.05
UP = (0.0, 1.0, 0.0)


# ---------------------------------------------------------------------------------------------- pure maths (unit tested)
def cross(a, b):
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def mat_mul(a, b):
    """Column-major 4x4 product a*b."""
    return [sum(a[k * 4 + r] * b[c * 4 + k] for k in range(4)) for c in range(4) for r in range(4)]


def scale(s):
    return [s, 0, 0, 0, 0, s, 0, 0, 0, 0, s, 0, 0, 0, 0, 1]


def rotate_z(deg):
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    return [c, s, 0, 0, -s, c, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]


def translate(x, y, z):
    return [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, x, y, z, 1]


def frustum(l, r, b, t, n, f):
    return [2 * n / (r - l), 0, 0, 0, 0, 2 * n / (t - b), 0, 0, (r + l) / (r - l), (t + b) / (t - b), -(f + n) / (f - n), -1,
            0, 0, -2 * f * n / (f - n), 0]


def off_axis(eye, half_w, half_h, near=0.05, far=6.0):
    """Projection*view for an eye at `eye` (window-local metres: x right, y up, z towards the viewer) looking through the
    window [-half_w, half_w] x [-half_h, half_h] lying in the plane z = 0."""
    ex, ey, ez = eye
    ez = max(ez, 0.05)
    k = near / ez
    proj = frustum((-half_w - ex) * k, (half_w - ex) * k, (-half_h - ey) * k, (half_h - ey) * k, near, far)
    return mat_mul(proj, translate(-ex, -ey, -ez))


def billboard_frame(centre, head, last_right=(1.0, 0.0, 0.0)):
    """(right, up, normal, right_to_keep) of a window at `centre` facing a head at `head`, with its sides level with the horizon.

    Straight above or below there is no horizon, so the previous `right` is kept. Returns None if the head is on the centre."""
    d = [head[i] - centre[i] for i in range(3)]
    length = math.sqrt(dot(d, d))
    if length < .05:
        return None
    normal = [v / length for v in d]
    side = cross(UP, normal)
    side_length = math.sqrt(dot(side, side))
    right = [v / side_length for v in side] if side_length > .02 else list(last_right)
    return right, cross(normal, right), normal, right


def to_window(point, centre, frame):
    """A world point in window coordinates (x right, y up, z towards the viewer)."""
    right, up, normal = frame
    d = [point[i] - centre[i] for i in range(3)]
    return (dot(d, right), dot(d, up), dot(d, normal))


def orientation(wheel_axes, frame):
    """Column-major 4x4 that carries the wheel's own axes (right, up, normal in the room) into the window's frame."""
    right, up, normal = frame
    out = []
    for axis in wheel_axes:
        out += [dot(axis, right), dot(axis, up), dot(axis, normal), 0.0]
    return out + [0.0, 0.0, 0.0, 1.0]


def window_size(diameter, radius=0.5):
    """Side of the square window in metres, so the model never touches its edge whichever side it is seen from.

    radius is how far the model reaches from its middle with the wheel's width = 1 (a plain disc is 0.5; a wheel with a long hub
    reaches further). A part that sticks out toward the eye looks bigger by distance / (distance - how far it sticks out), so
    that is allowed for at CLOSEST_EYE."""
    reach = radius * diameter
    room = max(1.0 - reach / CLOSEST_EYE, 0.35)
    side = 2.0 * reach / room * MARGIN
    return min(max(side, diameter * MIN_WINDOW), diameter * MAX_WINDOW)


def matrix34(vr, right, up, normal, centre):
    transform = vr.HmdMatrix34_t()
    for i in range(3):
        for j, axis in enumerate((right, up, normal)):
            transform.m[i][j] = axis[i]
        transform.m[i][3] = centre[i]
    return transform


# ---------------------------------------------------------------------------------------------- the GPU part
# The same lighting as the 3D inspector: the room's light and the viewer are fixed in the room, so `light` and `view` are handed over
# in the model's own axes every frame (the wheel turns under a steady light instead of carrying it round). shade 0 = the plain texture.
_FRAGMENT = """
#version 330
uniform vec4 color; uniform vec3 light; uniform vec3 view; uniform float ambient; uniform float shade; uniform int use_tex; uniform vec3 emit;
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
    vec3 shaded = base.rgb * (ambient + (1.0 - ambient) * min(lit, 1.0)) + vec3(rim + shine);
    frag = vec4(mix(base.rgb, shaded, shade) + emit, 1.0);
}
"""


def model_directions(model, light=None, view=(0.0, 0.0, 1.0)):
    """The room light and the viewing direction (both given in the window's frame) in the wheel model's own axes."""
    light = light or mesh_render.LIGHT
    axes = [model[k * 4:k * 4 + 3] for k in range(3)]            # the model's x, y, z as they lie in the window's frame (scaled)
    def inside(direction):
        out = []
        for axis in axes:
            length = math.sqrt(sum(a * a for a in axis)) or 1.0
            out.append(sum(a * d for a, d in zip(axis, direction)) / length)
        return tuple(out)
    return inside(light), inside(view)


class _Window:
    """Offscreen target (left|right eye pictures side by side) and the model's GPU buffers. Lives on the worker thread."""

    def __init__(self, ctx, mesh, eye_pixels):
        import moderngl
        self.ctx, self.moderngl = ctx, moderngl
        self.eye = eye_pixels
        self.program = ctx.program(vertex_shader=mesh_render._VERTEX, fragment_shader=_FRAGMENT)
        self.program['light'].value = mesh_render.LIGHT
        self.program['view'].value = (0.0, 0.0, 1.0)
        self.program['shade'].value = 1.0
        self.program['ambient'].value = mesh_render.AMBIENT
        self.program['tex'].value = 0
        self.parts, self.objects = [], []
        for part in mesh.parts:
            data = bytearray()
            pos, nor, uv = part.positions, part.normals, part.uvs
            for i in range(len(pos) // 3):
                data += struct.pack('8f', pos[i * 3], pos[i * 3 + 1], pos[i * 3 + 2], nor[i * 3], nor[i * 3 + 1], nor[i * 3 + 2],
                                    uv[i * 2], uv[i * 2 + 1])
            vbo, ibo = ctx.buffer(bytes(data)), ctx.buffer(part.indices.tobytes())
            vao = ctx.vertex_array(self.program, [(vbo, '3f 3f 2f', 'in_pos', 'in_nor', 'in_uv')], ibo)
            texture = mesh_render._upload(ctx, part.image) if part.image is not None else None
            self.parts.append((vao, part.color, texture))
            self.objects += [vbo, ibo, vao] + ([texture] if texture is not None else [])
        size = (eye_pixels * 2, eye_pixels)
        self.target = ctx.texture(size, 4)
        self.target.filter = (moderngl.LINEAR, moderngl.LINEAR)
        self.out = ctx.framebuffer([self.target])
        self.msaa = ctx.framebuffer([ctx.renderbuffer(size, samples=4)], ctx.depth_renderbuffer(size, samples=4))
        self.objects += [self.target, self.out, self.msaa]

    def draw(self, eyes, model, half, moving=None, shading='lit'):
        """moving: {part index: (matrix in model space or None, emission rgb or None)} for parts that are not at rest."""
        moving = moving or {}
        ctx, mgl = self.ctx, self.moderngl
        self.msaa.use()
        self.msaa.viewport = (0, 0, self.eye * 2, self.eye)
        light, view = model_directions(model)
        self.program['light'].value = light
        self.program['view'].value = view
        self.program['shade'].value = 0.0 if shading == 'flat' else 1.0
        ctx.clear(0.0, 0.0, 0.0, 0.0)
        ctx.enable(mgl.DEPTH_TEST)
        ctx.disable(mgl.CULL_FACE)
        ctx.disable(mgl.BLEND)
        for index, eye in enumerate(eyes):
            self.msaa.viewport = (index * self.eye, 0, self.eye, self.eye)
            base = mat_mul(off_axis(eye, half, half), model)
            self.program['mvp'].write(struct.pack('16f', *base))
            moved = False
            for number, (vao, color, texture) in enumerate(self.parts):
                shift = moving.get(number)
                if shift is not None:
                    matrix, emit = shift
                    self.program['mvp'].write(struct.pack('16f', *(mat_mul(base, matrix) if matrix is not None else base)))
                    self.program['emit'].value = tuple(emit) if emit else (0.0, 0.0, 0.0)
                    moved = True
                elif moved:
                    self.program['mvp'].write(struct.pack('16f', *base))
                    self.program['emit'].value = (0.0, 0.0, 0.0)
                    moved = False
                self.program['color'].value = tuple(color)
                if texture is not None:
                    texture.use(0)
                    self.program['use_tex'].value = 1
                else:
                    self.program['use_tex'].value = 0
                vao.render()
        ctx.copy_framebuffer(self.out, self.msaa)
        ctx.finish()          # SteamVR reads the texture next: it must be complete
        return self.target.glo

    def release(self):
        for obj in self.objects:
            try:
                obj.release()
            except Exception:
                pass
        self.objects, self.parts = [], []


class StereoWheelWorker:
    """Owns the stereo overlay and the thread that draws it. The bridge calls update() every frame (cheap); the thread does the rest."""

    def __init__(self, vr, system, hmd_hz=90.0):
        self.vr, self.system = vr, system
        self.api = vr.VROverlay()
        self.handle = self.api.createOverlay('airstint.wheel3d', 'AIRSTINT Wheel 3D')
        self.api.setOverlayFlag(self.handle, vr.VROverlayFlags_SideBySide_Parallel, True)
        self.api.setOverlayFlag(self.handle, vr.VROverlayFlags_IsPremultiplied, True)
        self.lock = threading.Lock()
        self.state = {'active': False, 'mesh': None, 'mesh_rev': -1, 'centre': (0, 1, -1), 'right': (1, 0, 0), 'up': (0, 1, 0),
                      'angle': 0.0, 'rig': None, 'demo': False, 'inputs': {}, 'turns': None, 'rev': 0.0, 'diameter': .4, 'opacity': 1.0, 'hz': float(hmd_hz), 'rate': 'full'}
        self.frames = 0
        self.failed = False
        self.error = None
        self.backend = 'stereo window'
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name='airstint-wheel3d', daemon=True)

    @property
    def ready(self):
        """True once the first stereo picture has been handed to SteamVR (until then the flat wheel stays visible)."""
        return self.frames > 0 and not self.failed

    def start(self):
        self._thread.start()

    def update(self, **fields):
        with self.lock:
            self.state.update(fields)
            self.state['sample'] = self.state.get('sample', 0) + 1

    def stop(self):
        self._stop.set()
        self._thread.join(timeout=2.0)
        try:
            self.api.destroyOverlay(self.handle)
        except Exception:
            pass

    # ----- worker thread -------------------------------------------------------------------------------------------
    def _run(self):
        import moderngl
        vr, api, system, handle = self.vr, self.api, self.system, self.handle
        window, mesh_rev, shown, last = None, -1, False, {}
        animator, demo_start, clock = rig_motion.Animator(None), None, time.perf_counter()
        seen_turns = {}                                           # dial id -> the step count already shown
        ctx = None
        try:
            ctx = moderngl.create_standalone_context()
            try:
                vsync = float(system.getFloatTrackedDeviceProperty(vr.k_unTrackedDeviceIndex_Hmd, vr.Prop_SecondsFromVsyncToPhotons_Float)[0])
            except Exception:
                vsync = .011
            offsets = []
            for eye in (vr.Eye_Left, vr.Eye_Right):
                m = system.getEyeToHeadTransform(eye).m
                offsets.append((m[0][3], m[1][3], m[2][3]))
            poses = (vr.TrackedDevicePose_t * vr.k_unMaxTrackedDeviceCount)()
            texture = vr.Texture_t()
            texture.eType = vr.TextureType_OpenGL
            texture.eColorSpace = vr.ColorSpace_Gamma
            pacer = pacing.FramePacer(1.0 / 90)
            face_right = [1.0, 0.0, 0.0]
            previous_submit = previous_sample = None
            intervals = []
            reused = skipped = 0
            while not self._stop.is_set():
                with self.lock:
                    st = dict(self.state)
                if not st['active'] or st['mesh'] is None:
                    if shown:
                        api.hideOverlay(handle)
                        shown = False
                    previous_submit = previous_sample = None
                    intervals.clear()
                    reused = skipped = 0
                    time.sleep(.03)
                    continue
                if st['mesh_rev'] != mesh_rev:
                    if window is not None:
                        window.release()
                    window = _Window(ctx, st['mesh'], EYE_PIXELS)
                    mesh_rev = st['mesh_rev']
                    animator = rig_motion.Animator(st['rig'])
                hz = pacing.clamp_hz(st['hz'])
                pacer.set_interval(pacing.interval_for(hz, st['rate']))
                size = window_size(st['diameter'], getattr(st['mesh'], 'radius', None) or 0.5)
                if last.get('size') != size:
                    api.setOverlayWidthInMeters(handle, size)
                    last['size'] = size
                if last.get('opacity') != st['opacity']:
                    api.setOverlayAlpha(handle, st['opacity'])
                    last['opacity'] = st['opacity']
                # where the eyes are going to be when this picture is shown
                system.getDeviceToAbsoluteTrackingPose(vr.TrackingUniverseStanding, 1.5 / hz + vsync, poses)
                head = poses[vr.k_unTrackedDeviceIndex_Hmd]
                if not head.bPoseIsValid:
                    pacer.wait()
                    continue
                h = head.mDeviceToAbsoluteTracking.m
                eyes = [[h[i][0] * t[0] + h[i][1] * t[1] + h[i][2] * t[2] + h[i][3] for i in range(3)] for t in offsets]
                centre = st['centre']
                middle = [(eyes[0][i] + eyes[1][i]) / 2 for i in range(3)]
                frame = billboard_frame(centre, middle, face_right)
                if frame is None:
                    pacer.wait()
                    continue
                right, up, normal, face_right = frame
                wheel_axes = (st['right'], st['up'], cross(st['right'], st['up']))
                model = mat_mul(orientation(wheel_axes, (right, up, normal)), mat_mul(rotate_z(st['angle']), scale(st['diameter'])))
                local = [to_window(e, centre, (right, up, normal)) for e in eyes]
                now = time.perf_counter()
                if animator.controls:
                    if st['demo']:
                        demo_start = demo_start if demo_start is not None else now
                        rig_motion.demo(animator, now - demo_start)
                    else:
                        if demo_start is not None:
                            demo_start = None
                            animator.target, animator.turn_target, animator.rev = {}, {}, 0.0
                        animator.rev = st['rev']
                        animator.led_on, animator.led_gain = bool(st.get('rev_lights', True)), float(st.get('rev_glow', 100.0)) / 100.0
                        held = st['inputs'] or {}
                        for control_id in animator.controls:
                            value = held.get(control_id, 0.0)
                            if animator.controls[control_id]['kind'] == 'encoder':
                                totals = st.get('turns')
                                if totals is not None:                     # assign-by-wheel: turn the dial by every step, in the direction it was turned
                                    total = totals.get(control_id, 0)
                                    delta = total - seen_turns.get(control_id, total)
                                    seen_turns[control_id] = total
                                    if delta:
                                        animator.turn(control_id, delta)
                                    continue
                                if value and not animator.target.get(control_id):
                                    animator.turn(control_id, 1)           # an encoder clicks round one notch per press
                            animator.press(control_id, value)
                    animator.step(min(now - clock, .1))
                    moving = rig_motion.moving_parts(animator, st['mesh'], st['diameter'], st.get('highlight'))
                else:
                    moving = None
                clock = now
                texture.handle = window.draw(local, model, size / 2, moving, st.get('shading', 'lit'))
                api.setOverlayTransformAbsolute(handle, vr.TrackingUniverseStanding, matrix34(vr, right, up, normal, centre))
                api.setOverlayTexture(handle, texture)
                if not shown:
                    api.showOverlay(handle)
                    shown = True
                self.frames += 1
                submitted = time.perf_counter()
                if previous_submit is not None:
                    intervals.append(submitted - previous_submit)
                    advance = st['sample'] - previous_sample
                    reused += int(advance == 0)
                    skipped += max(0, advance - 1)
                else:
                    report_start = submitted
                previous_submit, previous_sample = submitted, st['sample']
                if submitted - report_start >= 5 and intervals:
                    try:
                        flat = api.isOverlayVisible(api.findOverlay('airstint.wheel'))
                        visibility = f'flat={bool(flat)} stereo={bool(api.isOverlayVisible(handle))}'
                    except Exception:
                        visibility = 'visibility unavailable'
                    rate = len(intervals) / sum(intervals)
                    print(f'\n3D wheel: {rate:.1f} submissions/s, longest gap {1000*max(intervals):.1f} ms'
                          f' | reused input frames={reused}, skipped={skipped} | {visibility}', flush=True)
                    report_start = submitted
                    intervals.clear()
                    reused = skipped = 0
                pacer.wait()
        except Exception as exc:       # the bridge notices `failed` and goes back to the flat wheel
            self.error, self.failed = exc, True
            print(f'3D wheel stopped ({type(exc).__name__}): {exc}', flush=True)
        finally:
            try:
                api.hideOverlay(handle)
            except Exception:
                pass
            if window is not None:
                window.release()
            if ctx is not None:
                ctx.release()
