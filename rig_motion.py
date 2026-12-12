"""Turns a wheel rig (see rig.py) plus "how much is each control being used" into the transform and glow of every moving part.

Pure maths and a small state machine, no GPU: the 3D window asks `Animator.parts(...)` once per frame and draws what comes back.
Everything is in the fitted model's units (the wheel's width = 1.0, +Z towards the driver); travel distances are written in
millimetres of a real wheel and converted with the size the wheel is shown at.
"""
import math

IDENTITY = [1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0]

PRESS_SECONDS = 0.05        # a press reaches full depth in about this long
RELEASE_SECONDS = 0.10      # and comes back in about this long
FLASH_SECONDS = 0.30        # a button's grey flash fades over this long after it is pressed


def mat_mul(a, b):
    """Column-major 4x4 product a*b."""
    return [sum(a[k * 4 + r] * b[c * 4 + k] for k in range(4)) for c in range(4) for r in range(4)]


def translation(x, y, z):
    return [1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, x, y, z, 1.0]


def rotation_about(axis, degrees, point):
    """Turn by `degrees` about the line through `point` along `axis`."""
    length = math.sqrt(sum(v * v for v in axis)) or 1.0
    x, y, z = (v / length for v in axis)
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    t = 1 - c
    r = [t * x * x + c, t * x * y + s * z, t * x * z - s * y, 0.0,
         t * x * y - s * z, t * y * y + c, t * y * z + s * x, 0.0,
         t * x * z + s * y, t * y * z - s * x, t * z * z + c, 0.0,
         0.0, 0.0, 0.0, 1.0]
    px, py, pz = point
    return mat_mul(translation(px, py, pz), mat_mul(r, translation(-px, -py, -pz)))


def is_identity(matrix):
    return all(abs(a - b) < 1e-9 for a, b in zip(matrix, IDENTITY))


def part_transform(control, amount, metres_per_unit):
    """The 4x4 that moves a control's parts when it is `amount` (0..1, or turns for an encoder) pressed. Identity at rest."""
    motion = control['motion']
    kind = motion.get('type')
    if kind == 'push' and amount > 0:
        d = motion.get('travel_mm', 1.5) / 1000.0 / metres_per_unit * amount
        axis = motion.get('axis', (0.0, 0.0, -1.0))
        length = math.sqrt(sum(v * v for v in axis)) or 1.0
        return translation(*(v / length * d for v in axis))
    if kind == 'swing' and amount > 0:
        return rotation_about(motion['axis'], motion.get('degrees', 10.0) * amount, motion['pivot'])
    if kind == 'pull' and amount > 0:                  # no hinge known: slide towards the driver
        d = motion.get('travel_mm', 8.0) / 1000.0 / metres_per_unit * amount
        return translation(0.0, 0.0, d)
    if kind == 'twist' and amount:
        return rotation_about(motion.get('axis', (0.0, 0.0, 1.0)), motion.get('degrees', 15.0) * amount, control['pivot'])
    return IDENTITY


class Animator:
    """Smooth per-control state. `press(id, value)` sets what a control is being asked to do; `step(dt)` moves towards it."""

    def __init__(self, rig):
        self.controls = {c['id']: c for c in (rig or {}).get('controls', [])}
        self.target = {}                      # id -> 0..1 wanted
        self.amount = {}                      # id -> 0..1 shown
        self.flash = {}                       # id -> 0..1 glow of a pressed button
        self.turns = {}                       # encoder id -> accumulated steps (shown)
        self.turn_target = {}
        self.rev = 0.0                        # 0..1 share of the rev range
        self.led_on, self.led_gain = True, 1.0     # the rev lights: shown at all, and how strongly they glow (1.0 = as the model's colour)

    def press(self, control_id, value=1.0):
        if control_id in self.controls:
            self.target[control_id] = max(0.0, min(1.0, float(value)))

    def tap(self, control_id):
        """A press too short to see (a game that only reports 'pressed'): it still shows for one beat."""
        if control_id in self.controls:
            self.target[control_id] = 1.0
            self.amount[control_id] = max(self.amount.get(control_id, 0.0), 0.5)

    def turn(self, control_id, steps):
        if control_id in self.controls:
            self.turn_target[control_id] = self.turn_target.get(control_id, 0.0) + steps

    def step(self, dt):
        for control_id, control in self.controls.items():
            want = self.target.get(control_id, 0.0)
            now = self.amount.get(control_id, 0.0)
            rate = dt / (PRESS_SECONDS if want > now else RELEASE_SECONDS)
            now = min(want, now + rate) if want > now else max(want, now - rate)
            self.amount[control_id] = now
            if control['kind'] in ('button', 'dpad'):
                glow = self.flash.get(control_id, 0.0)
                self.flash[control_id] = max(now, glow - dt / FLASH_SECONDS) if want > 0 or glow > 0 else 0.0
            if control['kind'] == 'encoder':
                shown = self.turns.get(control_id, 0.0)
                goal = self.turn_target.get(control_id, 0.0)
                self.turns[control_id] = goal if abs(goal - shown) < 0.01 else shown + (goal - shown) * min(1.0, dt * 18)

    def parts(self, mesh, metres_per_unit):
        """{part index: (matrix or None, emission rgb or None)} for every part that is not at rest."""
        out = {}
        for control_id, control in self.controls.items():
            kind = control['kind']
            if kind in ('button', 'dpad', 'paddle'):
                amount = self.amount.get(control_id, 0.0)
                matrix = part_transform(control, amount, metres_per_unit)
                glow = self.flash.get(control_id, 0.0) if kind in ('button', 'dpad') else 0.0
                if is_identity(matrix) and glow <= 0.01:
                    continue
                flash = control['motion'].get('flash', (0.65, 0.65, 0.68))
                emit = tuple(v * glow * 0.6 for v in flash) if glow > 0.01 else None
                for index in control['parts']:
                    out[index] = (None if is_identity(matrix) else matrix, emit)
            elif kind == 'encoder':
                matrix = part_transform(control, self.turns.get(control_id, 0.0), metres_per_unit)
                if not is_identity(matrix):
                    for index in control['parts']:
                        out[index] = (matrix, None)
            elif kind in ('rev_led', 'status_led'):
                gain = self.led_gain if kind == 'rev_led' else 1.0
                level = self._light(control, mesh) if kind == 'status_led' or self.led_on else 0.0
                if level > 0.01 and gain > 0.0:
                    for index in control['parts']:
                        color = mesh.parts[index].color
                        out[index] = (None, tuple(min(2.0, c * 1.15 * gain) * level for c in color[:3]))
        return out

    def _light(self, control, mesh):
        if control['kind'] == 'status_led':
            return self.amount.get(control['id'], 0.0)
        return 1.0 if self.rev >= control.get('fraction', 1.0) - 1e-6 else 0.0


def demo(animator, t):
    """Plays every control in turn so a new model's moving parts can be checked by eye. t is seconds since the demo started."""
    ids = sorted(animator.controls, key=lambda i: (animator.controls[i]['kind'], i))
    movers = [i for i in ids if animator.controls[i]['kind'] in ('button', 'dpad', 'paddle')]
    encoders = [i for i in ids if animator.controls[i]['kind'] == 'encoder']
    animator.target = {}
    slot = 0.55
    if movers:
        index = int(t / slot) % (len(movers) + 3)
        if index < len(movers) and (t / slot) % 1.0 < 0.65:
            animator.press(movers[index], 1.0)
    cycle = 4.0
    animator.rev = abs(((t % cycle) / cycle) * 2 - 1)         # up and down the rev range
    for i in encoders:
        animator.turn_target[i] = math.sin(t * 1.3) * 4
    for i in animator.controls:
        if animator.controls[i]['kind'] == 'status_led':
            animator.target[i] = 1.0 if int(t * 2) % 2 == 0 else 0.0


HIGHLIGHT = (0.10, 0.28, 0.55)      # glow added to the chosen control so it can be told apart


def moving_parts(animator, mesh, metres_per_unit, chosen):
    """What Animator.parts gives, plus a glow on the chosen control's moving parts."""
    moving = animator.parts(mesh, metres_per_unit)
    control = animator.controls.get(chosen)
    if control:
        for index in control['parts']:
            matrix, emit = moving.get(index, (None, None))
            emit = tuple(min(1.0, (emit[k] if emit else 0.0) + HIGHLIGHT[k]) for k in range(3))
            moving[index] = (matrix, emit)
    return moving
