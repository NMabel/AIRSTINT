"""Between SteamVR and the game: what the controllers are doing -> what the wheel, the gamepad and the screen should do.

ActionInput.read() reports the six `in_*` actions per hand. This turns that into the inputs held (input_map.Decoder), runs them through the
active profile (input_map.Resolver) and hands the bridge one plain answer per frame. When none of the six actions is bound in SteamVR (the
user is still on the older binding) it says so, and the bridge carries on with the action list exactly as before.
"""
import time

import assign_page
import input_map as im

TURN_SHOWN = 0.18        # seconds a dial stays "pressed" on the 3D wheel after a step, long enough to be seen
DPAD = {'up': 'DPAD_UP', 'down': 'DPAD_DOWN', 'left': 'DPAD_LEFT', 'right': 'DPAD_RIGHT'}      # the wheel's hat as a gamepad's D-pad


# The racing wheel's hat switch takes one of nine values: 0 centred, then 1 north (up), going clockwise in eighths: 2 north-east ... 8 north-west
# (the order of HIDMaestro's HMHat). Opposite directions held together cancel out, like a real hat switch that cannot lean both ways.
HAT_NAMES = {(1, 0, 0, 0): 1, (1, 0, 1, 0): 2, (0, 0, 1, 0): 3, (0, 1, 1, 0): 4, (0, 1, 0, 0): 5, (0, 1, 0, 1): 6, (0, 0, 0, 1): 7, (1, 0, 0, 1): 8}


def hat_value(directions):
    """The wheel's hat position (0-8) for the D-pad directions held ('up', 'down', 'left', 'right')."""
    held = set(directions or ())
    up, down, left, right = ('up' in held), ('down' in held), ('left' in held), ('right' in held)
    if up and down:
        up = down = False
    if left and right:
        left = right = False
    return HAT_NAMES.get((int(up), int(down), int(right), int(left)), 0)


AXES = ('steer', 'throttle', 'brake', 'lx', 'ly', 'rx', 'ry')


def flips(store):
    """{'steer': bool, ... 'ry': bool}: which outputs are mirrored (Settings > Axes), from the profile store's tuning."""
    tuning = (store or {}).get('tuning') or {}
    return {axis: tuning.get('flip_' + axis, im.TUNING['flip_' + axis]) in (1, True) for axis in AXES}


def stick_deadzone(x, y, dead):
    """An analog thumbstick position with a round dead zone: nothing until the stick leaves a circle of radius `dead`, then it starts from zero
    there, so the full travel is still reached and a stick resting a little off centre sends a centred stick."""
    size = (x * x + y * y) ** .5
    if size <= dead or size == 0:
        return 0.0, 0.0
    scale = min(1.0, (size - dead) / (1.0 - dead)) / size
    return x * scale, y * scale


class Routed:
    def __init__(self, out, sticks, steer_toggle_bound, turn_totals=None, hold=None):
        self.wheel = sorted(out.wheel)              # Windows button numbers held
        self.xbox = set(out.xbox)                   # Xbox button names held
        self.hat = out.hat                          # D-pad directions held on the wheel (hat 1)
        self.hat2 = getattr(out, 'hat2', frozenset())                        # the second hat's directions
        self.parts = dict(out.parts)                # wheel control id -> 1.0, for the 3D wheel
        self.axes = dict(out.axes)                  # per stick: True = analog axes, False = directions
        self.sticks = sticks                        # {'left': (x, y), 'right': (x, y)}: the analog position when that stick is in axes mode, else (0, 0)
        self.events = set(out.events)               # once-only functions pressed this frame
        self.place = dict(out.place)                # {'left': held, 'right': held}
        self.steer_toggle = bool(out.steer_toggle)  # the steering toggle input is held
        self.steer_toggle_bound = steer_toggle_bound
        self.held = list(out.held)                  # inputs doing something, for the monitor
        self.inputs = frozenset()                   # every input being made this frame (set by the router)
        self.turns = dict(out.turns)
        self.hold = dict(hold or {'left': False, 'right': False})      # per hand: the wheel is held (the hold rules, not only SteamVR's grab)
        self.turn_totals = dict(turn_totals or {})   # dial id -> every step turned so far (+ right, - left), so the 3D dial can turn once per step, either way

    def hat_position(self):
        """The wheel's hat switch (0 centred, 1-8 clockwise from up) for the D-pad directions held."""
        return hat_value(self.hat)

    def hat2_position(self):
        """The second hat switch, the same way."""
        return hat_value(self.hat2)

    def gamepad_buttons(self):
        """Xbox buttons plus the wheel's D-pad as the gamepad's D-pad, as names bridge.BUTTON_CONSTANTS and DPAD_* understand."""
        return set(self.xbox) | {DPAD[d] for d in self.hat}


TOUCH_PARTS = ('pad', 'grip', 'a', 'b', 'stick', 'trigger')
LEVELS = 28         # pad force and grip force of each hand: [L pad, L grip, R pad, R grip], each hand's touches in TOUCH_PARTS order (left six, right six), whether each hand holds the wheel, then the five finger curls of the left and the right hand


def live_levels(inputs, hold=None):
    """What the Touch and press page draws live: the pad and grip force of each hand (0..1, to 2 places) and whether each of six parts is touched.
    Raw, before the touch delay: it shows what the controller feels, so the delay and the hard-press levels can be tuned against it."""
    inputs = inputs or {}
    hands = [inputs.get(side) or {} for side in im.SIDES]
    force = [min(1.0, max(0.0, round(float(h.get(name) or 0.0), 2))) for h in hands for name in ('pad_force', 'grip_force')]
    touch = [1 if h.get(f'{part}_touch') else 0 for h in hands for part in TOUCH_PARTS]
    curls = []
    for h in hands:
        values = h.get('curl') or [0.0] * 5
        curls += [min(1.0, max(0.0, round(float(v), 2))) for v in (list(values) + [0.0] * 5)[:5]]
    return force + touch + [1 if (hold or {}).get(side) else 0 for side in im.SIDES] + curls


class InputRouter:
    def __init__(self, clock=time.monotonic):
        self.decoder = im.Decoder()
        self.holder = im.Holder()
        self._clock = clock
        self._resolver = None
        self._key = None
        self._turned = {}                           # dial -> when it stops showing as turned
        self._totals = {}                           # dial -> steps turned so far; never reset, the 3D dial follows the difference

    def reset(self):
        self._resolver, self._key = None, None
        self.decoder = im.Decoder()
        self.holder.forget()
        self._turned.clear()

    @staticmethod
    def usable(state):
        """True when SteamVR has at least one of the six `in_*` actions bound: only then do the profiles drive anything."""
        return bool(state) and any((state.get('inputs_bound') or {}).values())

    def route(self, state, settings, rig):
        """A Routed for this frame, or None while the older action list should be used."""
        if not self.usable(state):
            if self._resolver is not None:
                self.reset()
            return None
        store = settings.get('input_profiles')
        if not store:
            return None
        key = (id(store), id(rig))
        if key != self._key:                        # a different profile, or a different wheel: start clean (nothing stays latched)
            self._key = key
            self._resolver = im.Resolver(assign_page.active(store), rig)
        pressed = self.decoder.update(state.get('inputs'), store.get('tuning'))
        seen = frozenset(pressed)                   # every input the controllers are making, bound or not (press to bind reads these)
        out = self._resolver.update(pressed)
        legacy = {side: bool((state.get(side) or (False, False, 0.0))[1]) for side in im.SIDES}
        hold = self.holder.update(state.get('inputs'), self.decoder.touched, store.get('hold'), store.get('tuning'),
                                  bool((state.get('inputs_bound') or {}).get('in_grip_force')), legacy)
        now = self._clock()
        for control, steps in out.turns.items():
            self._turned[control] = now + TURN_SHOWN
            self._totals[control] = self._totals.get(control, 0) + steps
        for control, until in list(self._turned.items()):
            if now < until:
                out.parts[control] = 1.0
            else:
                del self._turned[control]
        sticks = {}
        dead = (store.get('tuning') or {}).get('stick_dead', im.TUNING['stick_dead'])
        dead = max(0.0, min(.5, float(dead))) if isinstance(dead, (int, float)) and not isinstance(dead, bool) else im.TUNING['stick_dead']
        for side in im.SIDES:
            stick = tuple((state.get('inputs') or {}).get(side, {}).get('stick') or (0.0, 0.0)) if out.axes[side] else (0.0, 0.0)
            sticks[side] = stick_deadzone(stick[0], stick[1], dead)
        routed = Routed(out, sticks, 'steer_toggle' in self._resolver.functions_bound(), self._totals, hold)
        routed.inputs = seen
        return routed

    def forget(self):
        """Lets go of everything held (controls stopped, paused...)."""
        if self._resolver is not None:
            self._resolver.forget()
