"""What each Index controller input does, chosen from the wheel's side (the Buttons > Assign page in the v5 mock).

This module is the data model and the runtime, with no SteamVR, no window and no game output in it:

    inputs      the controller inputs a person can use (13 for each Index controller: presses, touches, directions and hard presses), and Decoder: what SteamVR reports -> inputs held
    profile     {'name', 'layers': [{input: binding}, {input: binding}], 'shift': input or None, 'stick_start': {'left': mode, 'right': mode}}
                binding = {'control': wheel control id or None, 'slot': 'press' | 'cw' | 'ccw' | 'push' | 'up'..., 'mode': 'hold' | 'toggle',
                           'xbox': 'A' | ... | None, 'function': one of FUNCTIONS or None}
    functions   things that are not wheel buttons but can sit on any input: switch a stick between its four directions and its analog
                axes (live, while held or toggled), and show / hide the wheel
    store       every profile, and which one loads at start (the "set as default" key)
    Resolver    frame by frame: the inputs held now -> wheel button numbers, hat directions, Xbox buttons, parts to animate, dial steps

Layer 0 is normal. Layer 1 is used while the profile's `shift` input is held, so a few inputs can do twice the work. (The grip is NOT
used for this: it is held all the time while steering.) A binding is chosen when its input goes down, so letting go of the shift
input in the middle of a press never leaves a button stuck.

Wheel button numbers come from the rig (see wheel_profile.py: each control carries `numbers`), so the same profile follows a model
whose parts are numbered differently.
"""
import json
import os
import tempfile
import time

from input_sources import GAMEPAD_BUTTONS

VERSION = 1
SIDES = ('left', 'right')
FINGERS = ('thumb', 'index', 'middle', 'ring', 'pinky')     # SteamVR's finger curl: 0 straight .. 1 fully curled, from the Index controller's finger sensors
NAMES = ('a', 'b', 'trigger_click', 'stick_click', 'stick_up', 'stick_down', 'stick_left', 'stick_right',
         'pad_press', 'pad_up', 'pad_down', 'pad_left', 'pad_right',
         'a_touch', 'b_touch', 'trigger_touch', 'stick_touch', 'pad_touch', 'pad_hard', 'grip_touch', 'grip_hard',
         'pad_slide_up', 'pad_slide_down', 'pad_slide_left', 'pad_slide_right',
         'pad_touch_up', 'pad_touch_down', 'pad_touch_left', 'pad_touch_right',
         'grip_tap', 'thumb_curl', 'index_curl', 'middle_curl', 'ring_curl', 'pinky_curl', 'thumb_hard', 'index_hard', 'middle_hard', 'ring_hard', 'pinky_hard')
INPUTS = tuple(f'{side}_{name}' for side in SIDES for name in NAMES)
# What SteamVR is asked for (see actions.json): six actions, each bound on both hands and read per hand. The stick and pad send their
# position, and the directions are worked out here, so a stick can have its click AND four directions (SteamVR allows one mode per input).
RAW = {'in_a': 'boolean', 'in_b': 'boolean', 'in_trigger_click': 'boolean', 'in_stick_click': 'boolean', 'in_stick': 'vector2', 'in_pad_click': 'boolean', 'in_pad': 'vector2',
       'in_a_touch': 'boolean', 'in_b_touch': 'boolean', 'in_trigger_touch': 'boolean', 'in_stick_touch': 'boolean', 'in_pad_touch': 'boolean', 'in_pad_force': 'vector1',
       'in_grip_touch': 'boolean', 'in_grip_force': 'vector1'}
ACTIONS = tuple(RAW)
TILT_ON, TILT_OFF = 0.65, 0.45                            # stick pushed this far counts as a direction; it lets go below the second number
TOUCH_ZONE_ON, TOUCH_ZONE_OFF = 0.35, 0.25                 # a thumb resting this far from the pad's centre is 'touching' that direction (it lets go nearer the centre)
PAD_CENTRE = 0.35                                         # a pad press this close to the middle is the plain press
FIXED = frozenset()                                       # inputs that cannot be assigned (none now: a stick is either directions or analog axes, see FUNCTIONS)
STICK_MODES = ('directions', 'axes')
# A touch counts once the finger has rested this many milliseconds (0 = instantly); a hard press is the pad or grip pushed past this fraction of its force.
TUNING = {'touch_delay_ms': 50, 'pad_hard': 0.6, 'grip_hard': 0.8, 'slide_step': 0.2, 'hold_squeeze': 0.02, 'hold_release_ms': 0,
          'tap_ms': 250, 'hard_settle_ms': 0, 'stick_dead': 0.05,      # stick_dead: how far an analog thumbstick must move before the game sees anything
          **{key: 0 for key in ('flip_steer', 'flip_throttle', 'flip_brake', 'flip_lx', 'flip_rx')}, 'flip_ly': 1, 'flip_ry': 1,       # 1 = that axis is mirrored on the way out (a stick pushed up reads up in joy.cpl)
          **{f'{finger}_curl': 0.5 for finger in FINGERS}, **{f'{finger}_hard': 0.85 for finger in FINGERS}}      # each finger: a curl level and its own harder level
TUNING_STEPS = {'touch_delay_ms': (0, 10, 20, 30, 50, 75, 100, 150, 200, 300, 500),
                'pad_hard': tuple(round(.3 + .05 * n, 2) for n in range(14)), 'grip_hard': tuple(round(.05 + .05 * n, 2) for n in range(19)),
                'slide_step': (0.08, 0.1, 0.12, 0.15, 0.2, 0.25, 0.3, 0.4, 0.5, 0.6),
                'stick_dead': (0.0, 0.02, 0.03, 0.05, 0.08, 0.1, 0.15, 0.2, 0.25, 0.3),
                **{key: (0, 1) for key in ('flip_steer', 'flip_throttle', 'flip_brake', 'flip_lx', 'flip_ly', 'flip_rx', 'flip_ry')},
                'hold_squeeze': (0.02, 0.05, 0.1, 0.15, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8), 'hold_release_ms': (0, 25, 50, 100, 150, 200, 300, 500),
                'tap_ms': (10, 20, 30, 50, 75, 100, 150, 200, 250, 300, 400, 500), 'hard_settle_ms': (0, 20, 40, 60, 80, 100, 150),
                **{f'{finger}_{kind}': tuple(round(.1 + .05 * n, 2) for n in range(18)) for finger in FINGERS for kind in ('curl', 'hard')}}      # slide_step: how far a thumb travels (the pad is 2 wide) for one dial step
TAP_LET_GO = 0.5                                          # a tap ends when the squeeze falls to half of its strongest level, not when the last of it fades
TAP_ON = 0.1                                              # a grip tap holds its button this long, so a game or joy.cpl polling the wheel cannot miss it
SLIDE_ON, SLIDE_OFF, SLIDE_QUEUE = 0.04, 0.04, 6          # a slide step is a button held 40 ms with 40 ms between steps, so a game polling the wheel sees every one
SLIDE_QUIET = 0.25                                        # a resting-thumb touch on the pad stays silent this long after the last slide step
SLIDE_KEYS = ('pad_slide_up', 'pad_slide_down', 'pad_slide_left', 'pad_slide_right')
PULSE_KEYS = SLIDE_KEYS + ('grip_tap',)                   # inputs that are a short press each time something happens (a slide step, a quick hard squeeze)
TOUCHES = {'a_touch': ('a',), 'b_touch': ('b',), 'trigger_touch': ('trigger_click',),
           'stick_touch': ('stick_click', 'stick_up', 'stick_down', 'stick_left', 'stick_right'),
           'pad_touch': ('pad_press', 'pad_up', 'pad_down', 'pad_left', 'pad_right', 'pad_hard'), 'grip_touch': ('grip_hard',)}   # touch -> what else on that part silences it
HYSTERESIS = 0.85                                         # a hard press lets go below this share of its threshold
# What holds the wheel, per hand: a list of combos; the wheel is held while ANY combo is true, and a combo is true while ALL its conditions are.
# 'squeeze' is the grip pushed past tuning['hold_squeeze'] (SteamVR's own grab at the default 2 %); the others are a touch sensor, after the touch delay.
HOLD_CONDITIONS = ('squeeze', 'grip_touch', 'pad_touch', 'stick_touch', 'a_touch', 'b_touch', 'trigger_touch')
HOLD_COMBOS = 3
HOLD_DEFAULT = {'left': [['squeeze']], 'right': [['squeeze']]}


def clean_hold(value):
    """Each hand 1..3 combos of known conditions (in a fixed order, no repeats); anything unusable gives the default (the grip squeeze)."""
    out = {}
    for side in SIDES:
        combos = []
        for combo in ((value or {}).get(side) if isinstance(value, dict) else None) or []:
            if isinstance(combo, list):
                combos.append([c for c in HOLD_CONDITIONS if c in combo])
        combos = combos[:HOLD_COMBOS]
        out[side] = combos if combos else [list(c) for c in HOLD_DEFAULT[side]]
    return out


def hold_toggle(hold, side, combo, condition):
    """The hold rules with one condition switched on or off in one combo (a new, empty combo is allowed so one can be built up)."""
    new = clean_hold(hold)
    if condition in HOLD_CONDITIONS and 0 <= combo < len(new[side]):
        c = new[side][combo]
        new[side][combo] = [x for x in HOLD_CONDITIONS if (x in c) != (x == condition)]
    return new


def hold_add(hold, side):
    new = clean_hold(hold)
    if len(new[side]) < HOLD_COMBOS:
        new[side].append([])
    return new


def hold_remove(hold, side, combo):
    new = clean_hold(hold)
    if len(new[side]) > 1 and 0 <= combo < len(new[side]):
        del new[side][combo]
    return new


def hold_words(combos):
    """'grip squeeze + pad touch  or  grip touch' for a message."""
    word = {'squeeze': 'grip squeeze'}
    shown = [combo for combo in combos if combo] or [[]]
    return '  or  '.join(' + '.join(word.get(c, c.replace('_', ' ')) for c in combo) or 'nothing yet' for combo in shown)


class Holder:
    """Decides, for each hand, whether the wheel is held: the hold rules against what the controller reports.

    update() gets the raw read, the touches that count (Decoder.touched), the rules and tuning, whether SteamVR reports grip force at all
    (`force_bound`; if not, 'squeeze' falls back to SteamVR's own grab, `legacy_grab`). Returns {'left': bool, 'right': bool}."""

    def __init__(self, clock=time.monotonic):
        self._clock = clock
        self._squeezed = {side: False for side in SIDES}
        self._last_true = {side: -1e9 for side in SIDES}
        self._held = {side: False for side in SIDES}

    def update(self, raw, touched, rules, tuning, force_bound, legacy_grab):
        tuning = {**TUNING, **(tuning or {})}
        rules = clean_hold(rules)
        now = self._clock()
        out = {}
        for side in SIDES:
            level = float((((raw or {}).get(side)) or {}).get('grip_force') or 0.0)
            limit = tuning['hold_squeeze']
            if force_bound:
                self._squeezed[side] = level >= limit or (self._squeezed[side] and level >= limit / 2)      # lets go at half, as SteamVR's grab does
            else:
                self._squeezed[side] = bool((legacy_grab or {}).get(side))
            def holds(condition):
                return self._squeezed[side] if condition == 'squeeze' else f'{side}_{condition}' in touched
            now_true = any(combo and all(holds(c) for c in combo) for combo in rules[side])
            if now_true:
                self._last_true[side] = now
            self._held[side] = now_true or (self._held[side] and now - self._last_true[side] < tuning['hold_release_ms'] / 1000.0)
            out[side] = self._held[side]
        return out

    def forget(self):
        for side in SIDES:
            self._squeezed[side] = self._held[side] = False
            self._last_true[side] = -1e9



def clean_tuning(value):
    """Every tuning number present and one of the allowed steps (the nearest, for anything else)."""
    out = {}
    for name, steps in TUNING_STEPS.items():
        v = (value or {}).get(name) if isinstance(value, dict) else None
        v = v if isinstance(v, (int, float)) and not isinstance(v, bool) else TUNING[name]
        out[name] = min(steps, key=lambda s: abs(s - v))
    return out


def step_tuning(tuning, name, direction):
    """The tuning with one number moved a step up (+1) or down (-1); unchanged at the ends."""
    steps = TUNING_STEPS[name]
    now = min(range(len(steps)), key=lambda i: abs(steps[i] - tuning[name]))
    new = dict(tuning)
    new[name] = steps[max(0, min(len(steps) - 1, now + direction))]
    return new
FUNCTIONS = {'stick_left_axes': ('Left stick: analog axes', 'LA'), 'stick_right_axes': ('Right stick: analog axes', 'RA'),
             'wheel_toggle': ('Show / hide wheel', 'WT'), 'steer_toggle': ('Steering toggle', 'ST'), 'place_wheel': ('Place wheel', 'PW')}
STICK_FUNCTIONS = {'stick_left_axes': 'left', 'stick_right_axes': 'right'}
# Extra Windows buttons for what has no wheel control of its own (a resting grip, a hard squeeze, each finger's curl): 'extra_13' sends wheel button 13 while its
# input is held. They skip the numbers the RS50 uses (1-12 and 22-30). joy.cpl lists buttons 1-32 only; the rest still reach a game.
EXTRA_NUMBERS = tuple(range(13, 22)) + (31, 32) + tuple(range(33, 48))
EXTRA_FUNCTIONS = {f'extra_{n}': (f'Button {n}', str(n)) for n in EXTRA_NUMBERS}
# The wheel has two hat switches: Hat 1 is what the wheel's own D-pad control sends, and either hat can sit on any input (a trackpad's four directions).
HAT_DIRECTIONS = ('up', 'down', 'left', 'right')
HAT_FUNCTIONS = {f'hat{n}_{d}': (f'Hat {n} {d}', f'H{n}{d[0].upper()}') for n in (1, 2) for d in HAT_DIRECTIONS}
ALL_FUNCTIONS = {**FUNCTIONS, **EXTRA_FUNCTIONS, **HAT_FUNCTIONS}
EXTRA_INPUTS = tuple(f'{side}_{kind}' for kind in ('grip_touch', 'grip_hard', 'index_curl', 'middle_curl', 'ring_curl', 'pinky_curl', 'thumb_curl',
                                                  'index_hard', 'middle_hard', 'ring_hard', 'pinky_hard', 'thumb_hard', 'grip_tap') for side in SIDES)   # who gets a number first
MODES = ('hold', 'toggle')
SLOTS = {'button': ('press',), 'paddle': ('press',), 'dial': ('cw', 'ccw', 'push'), 'dpad': ('up', 'right', 'down', 'left')}
KIND_SLOTS = {'button': 'button', 'paddle': 'paddle', 'encoder': 'dial', 'dpad': 'dpad'}      # rig kind -> slot family
XBOX = tuple(b for b in GAMEPAD_BUTTONS if b != 'None')


def label(key):
    """'Left A', 'Right stick up', 'Left pad press up' for a message."""
    side, _, name = key.partition('_')
    parts = name.split('_')
    if 'slide' in parts:
        return f'{side.title()} pad slide {parts[-1]}'
    if parts[:2] == ['pad', 'touch'] and len(parts) == 3:
        return f'{side.title()} pad touch {parts[-1]}'
    if parts[-1] in ('up', 'down', 'left', 'right'):
        return f'{side.title()} {parts[0]} ' + ('press ' if parts[0] == 'pad' else '') + parts[-1]
    if parts[0] in ('a', 'b'):
        return f'{side.title()} ' + ' '.join([parts[0].upper()] + parts[1:])
    return f'{side.title()} ' + name.replace('_', ' ')


def short_label(key):
    """A few characters for a small key: 'L A', 'R STICK UP', 'L PAD CLICK' (the pad's plain press is its click)."""
    side, _, name = key.partition('_')
    parts = name.split('_')
    if len(parts) == 1:
        return f'{side[0].upper()} {name.upper()}'
    if 'slide' in parts:
        return f'{side[0].upper()} SLIDE {parts[-1].upper()}'
    if parts[:2] == ['pad', 'touch'] and len(parts) == 3:
        return f'{side[0].upper()} TOUCH {parts[-1].upper()}'
    tail = {'press': 'CLICK'}.get(parts[-1], parts[-1].upper())
    return f'{side[0].upper()} {parts[0].upper()} {tail}'


def assignable(key, reserved=()):
    return key in INPUTS and key not in FIXED and key not in reserved


# ---------------------------------------------------------------------------------------------- reading SteamVR
def direction(x, y):
    """'up' | 'down' | 'left' | 'right': the way a stick or finger points (y up), by whichever axis is larger."""
    return ('right' if x >= 0 else 'left') if abs(x) >= abs(y) else ('up' if y >= 0 else 'down')


class Decoder:
    """Turns what SteamVR reports for each hand into the set of input names held now (like 'left_a' or 'right_pad_up').

    raw = {'left': {'a': bool, 'b': bool, 'stick_click': bool, 'stick': (x, y), 'pad_click': bool, 'pad': (x, y)}, 'right': {...}}; a missing
    entry is an input that is not bound or not touched. A stick direction comes on past TILT_ON and goes off below TILT_OFF. A pad press is
    judged where the finger was when the click started and keeps that place until the click ends, so sliding while pressing changes nothing.
    """

    def __init__(self, clock=time.monotonic):
        self._tilt = {side: None for side in SIDES}
        self._press = {side: None for side in SIDES}
        self._clock = clock
        self._since = {}                                      # touch input -> when the finger arrived
        self._hard = set()                                    # hard presses held now
        self._curled = set()                                  # finger curl inputs held now
        self._hard_start = {}                                 # hard press -> when it came on (a quick squeeze is a tap)
        self._peak, self._let_go = {}, {}                     # hard press -> its strongest level, and when it fell below TAP_LET_GO of that
        self._curl_sup = set()                                # curls that gave way to their harder level while settling
        self._click_at = {side: 0.0 for side in SIDES}        # when the current pad click began
        self._click_hard = {side: False for side in SIDES}    # the current pad click turned out to be a hard press
        self._slide = {side: None for side in SIDES}          # side -> [last pad position, distance moved since the last step] while a thumb slides
        self._queue = {}                                      # slide input -> steps waiting to be sent
        self._pulse = {}                                      # slide input -> (on until, next allowed)
        self._slid_at = {side: -1e9 for side in SIDES}
        self.touched = frozenset()                            # touches that count right now (see update)
        self._zone = {side: None for side in SIDES}           # which way a resting thumb points on the pad (touch up/down/left/right)

    def update(self, raw, tuning=None):
        """The inputs held now. `tuning` (see TUNING) sets the touch delay and the hard-press thresholds. A touch is silent while anything else
        on the same part is held (pressing A also touches it; sliding on the pad is not a plain rest), so a touch binding never doubles a press."""
        tuning = {**TUNING, **(tuning or {})}
        now = self._clock()
        pressed, touched = set(), set()
        for side in SIDES:
            r = (raw or {}).get(side) or {}
            for name in TOUCHES:
                key = f'{side}_{name}'
                if r.get(name):
                    first = self._since.setdefault(key, now)
                    if now - first >= tuning['touch_delay_ms'] / 1000.0:
                        touched.add(key)
                else:
                    self._since.pop(key, None)
            for name, force in (('pad_hard', 'pad_force'), ('grip_hard', 'grip_force')):
                key, level = f'{side}_{name}', float(r.get(force) or 0.0)
                limit = tuning[name]
                if level >= limit or (key in self._hard and level >= limit * HYSTERESIS):
                    if key not in self._hard:
                        self._hard_start[key] = now
                        self._peak[key] = level
                        self._let_go.pop(key, None)
                    self._hard.add(key)
                    pressed.add(key)
                    self._peak[key] = max(self._peak[key], level)
                    if key not in self._let_go and level < self._peak[key] * TAP_LET_GO:
                        self._let_go[key] = now               # the squeeze started to come off: that is where a tap ends, however slowly the last of it fades
                else:
                    if key in self._hard and name == 'grip_hard' and self._let_go.get(key, now) - self._hard_start.get(key, now) <= tuning['tap_ms'] / 1000.0:
                        tap = f'{side}_grip_tap'                  # a quick hard squeeze, let go: one tap
                        self._queue[tap] = min(SLIDE_QUEUE, self._queue.get(tap, 0) + 1)
                    self._hard.discard(key)
            for name in ('a', 'b', 'trigger_click', 'stick_click'):
                if r.get(name):
                    pressed.add(f'{side}_{name}')
            x, y = r.get('stick') or (0.0, 0.0)
            size = max(abs(x), abs(y))
            if size > (TILT_OFF if self._tilt[side] else TILT_ON):
                self._tilt[side] = direction(x, y)
                pressed.add(f'{side}_stick_{self._tilt[side]}')
            else:
                self._tilt[side] = None
            if r.get('pad_click'):
                if self._press[side] is None:
                    px, py = r.get('pad') or (0.0, 0.0)
                    self._press[side] = 'press' if max(abs(px), abs(py)) < PAD_CENTRE else direction(px, py)
                    self._click_at[side], self._click_hard[side] = now, False
                settle = tuning['hard_settle_ms'] / 1000.0
                if settle > 0 and f'{side}_pad_hard' in pressed:
                    self._click_hard[side] = True                 # it went on to a hard press: the light click never fires
                if settle <= 0 or (not self._click_hard[side] and now - self._click_at[side] >= settle):
                    pressed.add(f"{side}_pad_{self._press[side]}")
            else:
                self._press[side] = None
        self.touched = frozenset(touched)                     # every touch past the delay, before the quiet rule below
        for side in SIDES:
            r = (raw or {}).get(side) or {}
            curls = r.get('curl')
            for i, finger in enumerate(FINGERS):                  # each finger: curled past its level, and past its harder level (both let go a little lower)
                level = float(curls[i]) if curls and len(curls) == 5 else 0.0
                for kind in ('curl', 'hard'):
                    key, limit = f'{side}_{finger}_{kind}', tuning[f'{finger}_{kind}']
                    if level >= limit or (key in self._curled and level >= limit * HYSTERESIS):
                        self._curled.add(key)
                        show = True
                        if kind == 'curl' and tuning['hard_settle_ms'] > 0:      # a light curl waits to see whether it is going on to the harder level
                            first = self._since.setdefault(key, now)
                            if level >= tuning[f'{finger}_hard']:
                                self._curl_sup.add(key)
                            show = key not in self._curl_sup and now - first >= tuning['hard_settle_ms'] / 1000.0
                        if show:
                            pressed.add(key)
                    else:
                        self._curled.discard(key)
                        self._since.pop(key, None)
                        self._curl_sup.discard(key)
            self._slide_steps(side, r, tuning, now)
            for name in PULSE_KEYS:                           # each queued step or tap becomes a short press with a gap after it
                key = f'{side}_{name}'
                on_until, free_at = self._pulse.get(key, (0.0, 0.0))
                if now < on_until:
                    pressed.add(key)
                elif self._queue.get(key) and now >= free_at:
                    self._queue[key] -= 1
                    on = TAP_ON if name == 'grip_tap' else SLIDE_ON
                    self._pulse[key] = (now + on, now + on + SLIDE_OFF)
                    pressed.add(key)
        for key in touched:
            side, _, name = key.partition('_')
            if name == 'pad_touch' and now - self._slid_at[side] < SLIDE_QUIET:
                continue                                      # sliding is not resting
            if not any(f'{side}_{other}' in pressed for other in TOUCHES[name]):
                pressed.add(key)
                if name == 'pad_touch':                           # where the thumb rests: a direction held for as long as it stays there
                    px, py = ((raw or {}).get(side) or {}).get('pad') or (0.0, 0.0)
                    if max(abs(px), abs(py)) > (TOUCH_ZONE_OFF if self._zone[side] else TOUCH_ZONE_ON):
                        self._zone[side] = direction(px, py)
                        pressed.add(f'{side}_pad_touch_{self._zone[side]}')
                    else:
                        self._zone[side] = None
        for side in SIDES:
            if f'{side}_pad_touch' not in pressed:
                self._zone[side] = None
        return {k for k in pressed if k in INPUTS}


    def _slide_steps(self, side, r, tuning, now):
        """Counts how far a touching thumb has travelled on the pad and queues one step per `slide_step`, along whichever way it moves most."""
        if not r.get('pad_touch') or r.get('pad_click'):
            self._slide[side] = None                          # lifted or pressing: the next touch starts counting afresh
            return
        x, y = r.get('pad') or (0.0, 0.0)
        track = self._slide[side]
        if track is None:
            self._slide[side] = [(x, y), [0.0, 0.0]]
            return
        (px, py), acc = track
        acc[0] += x - px
        acc[1] += y - py
        track[0] = (x, y)
        step = max(0.01, float(tuning['slide_step']))
        while max(abs(acc[0]), abs(acc[1])) >= step:
            along = 0 if abs(acc[0]) >= abs(acc[1]) else 1
            name = ('pad_slide_right' if acc[0] > 0 else 'pad_slide_left') if along == 0 else ('pad_slide_up' if acc[1] > 0 else 'pad_slide_down')
            acc[along] -= step if acc[along] > 0 else -step
            acc[1 - along] = 0.0                              # a slide goes one way: sideways drift does not add a step of its own
            key = f'{side}_{name}'
            self._queue[key] = min(SLIDE_QUEUE, self._queue.get(key, 0) + 1)
            self._slid_at[side] = now


# ---------------------------------------------------------------------------------------------- controls
def slots_for(control):
    """The slots a wheel control has: a button has 'press', a dial turns both ways and can be pushed, a D-pad has four directions."""
    return SLOTS.get(KIND_SLOTS.get(control.get('kind'), ''), ())


def number_for(control, slot):
    """The Windows button number a slot sends, from the control's `numbers` (None when it has none: hat directions and unnumbered paddles)."""
    numbers = control.get('numbers') or {}
    return numbers.get(slot) if isinstance(numbers.get(slot), int) else None


def generic_rig(count=32):
    """Controls for a wheel with no model or no named parts: 'Wheel button N' (what AIRSTINT has always called them) plus the two gear paddles."""
    controls = [{'id': f'wheel_button_{n}', 'kind': 'button', 'label': f'Wheel button {n}', 'numbers': {'press': n}, 'parts': []} for n in range(1, count + 1)]
    controls += [{'id': 'gear_up', 'kind': 'paddle', 'label': 'Gear up', 'numbers': {'press': 5}, 'parts': []},
                 {'id': 'gear_down', 'kind': 'paddle', 'label': 'Gear down', 'numbers': {'press': 6}, 'parts': []}]
    return {'controls': controls}


# ---------------------------------------------------------------------------------------------- profiles
def new_profile(name='Everyday'):
    return {'version': VERSION, 'name': name, 'layers': [{}, {}], 'shift': None, 'stick_start': {'left': 'directions', 'right': 'directions'}}


# Starting point for a wheel whose controls use the RS50 split's ids: the same choices as the v5 mock.
STARTER = {
    'left_a': ('left_button_2', 'press'), 'left_b': ('left_button_1', 'press'), 'right_a': ('right_button_1', 'press'), 'right_b': ('right_button_2', 'press'),
    'left_stick_click': ('left_button_5', 'press'), 'right_stick_click': ('right_button_4', 'press'), 'left_pad_press': ('left_button_7', 'press'),
    'left_pad_right': ('left_encoder', 'cw'), 'left_pad_left': ('left_encoder', 'ccw'), 'left_pad_down': ('left_encoder', 'push'),
    'right_stick_left': ('right_paddle', 'press'), 'right_stick_right': ('left_paddle', 'press'),
}
# For a wheel with no model: the numbers older versions sent (A/B -> 1-4, stick clicks 9/10, pad presses 11/12, gears 5/6).
STARTER_GENERIC = {'left_a': ('wheel_button_1', 'press'), 'left_b': ('wheel_button_2', 'press'), 'right_a': ('wheel_button_3', 'press'),
                   'right_b': ('wheel_button_4', 'press'), 'left_stick_click': ('wheel_button_9', 'press'), 'right_stick_click': ('wheel_button_10', 'press'),
                   'left_pad_press': ('wheel_button_11', 'press'), 'right_stick_left': ('gear_up', 'press'), 'right_stick_right': ('gear_down', 'press')}
XBOX_DEFAULTS = {'left_a': 'X', 'left_b': 'Y', 'right_a': 'A', 'right_b': 'B'}
# Where the older SteamVR default put them: the right trackpad's top (place the wheel) and bottom (steering toggle); the middle shows / hides the wheel.
STARTER_FUNCTIONS = {'right_pad_press': 'wheel_toggle', 'right_pad_up': 'place_wheel', 'right_pad_down': 'steer_toggle'}


def starter_profile(rig, name='Everyday'):
    """A first profile for this rig: the starter choices whose controls and slots exist on it."""
    controls = {c['id']: c for c in (rig or generic_rig()).get('controls', [])}
    table = STARTER if any(i in controls for i, _ in STARTER.values()) else STARTER_GENERIC
    profile = new_profile(name)
    for key, (control, slot) in table.items():
        if control in controls and slot in slots_for(controls[control]):
            profile['layers'][0][key] = {'control': control, 'slot': slot, 'mode': 'hold', 'xbox': XBOX_DEFAULTS.get(key), 'function': None}
    for key, function in STARTER_FUNCTIONS.items():
        profile['layers'][0][key] = {'control': None, 'slot': None, 'mode': 'hold', 'xbox': None, 'function': function}
    return profile


def who_uses(profile, layer, key):
    return (profile['layers'][layer] or {}).get(key)


def slot_input(profile, layer, control, slot):
    """The input that sends a control's slot on this layer, or None."""
    for key, b in profile['layers'][layer].items():
        if b.get('control') == control and b.get('slot') == slot:
            return key
    return None


def function_input(profile, layer, function):
    """The input that carries a function on this layer, or None."""
    for key, b in profile['layers'][layer].items():
        if b.get('function') == function:
            return key
    return None


def assign(profile, layer, key, control, slot, mode=None, reserved=()):
    """Sends `control`/`slot` from `key` (or, when `control` names a function, that function). Whatever else used that input or that
    slot on this layer is replaced. Returns what was replaced ({'input', 'control', 'slot'} or None) so the page can say so; raises
    ValueError for an input that cannot be assigned."""
    if not assignable(key, reserved):
        raise ValueError(f'{label(key) if key in INPUTS else key} cannot be assigned')
    function = control if control in ALL_FUNCTIONS else None
    if function is None and slot not in sum(SLOTS.values(), ()):
        raise ValueError('Unknown slot')
    layers = profile['layers'][layer]
    replaced = None
    previous = layers.get(key)
    if previous and (previous.get('control') or previous.get('function')):
        replaced = {'input': key, 'control': previous.get('control') or previous.get('function'), 'slot': previous.get('slot') or 'fn'}
    other = function_input(profile, layer, function) if function else slot_input(profile, layer, control, slot)
    if other and other != key:
        del layers[other]
    old = (previous or {})
    if function:
        keep = old.get('mode') if old.get('function') == function else 'hold'
        layers[key] = {'control': None, 'slot': None, 'mode': mode or keep, 'xbox': old.get('xbox'), 'function': function}
    else:
        layers[key] = {'control': control, 'slot': slot, 'mode': mode or old.get('mode', 'hold'), 'xbox': old.get('xbox'), 'function': None}
    return replaced


def set_stick_start(profile, side, mode):
    """Which way a stick works until a function switches it: 'directions' or 'axes'."""
    if side not in SIDES or mode not in STICK_MODES:
        raise ValueError('Unknown stick or mode')
    profile['stick_start'][side] = mode


def clear(profile, layer, key):
    profile['layers'][layer].pop(key, None)


def set_mode(profile, layer, key, mode):
    if mode not in MODES:
        raise ValueError('Mode must be hold or toggle')
    if key in profile['layers'][layer]:
        profile['layers'][layer][key]['mode'] = mode


def set_xbox(profile, layer, key, button):
    """The Xbox button an input also sends (None for none). An input may have only an Xbox button and no wheel control."""
    if button not in XBOX and button is not None:
        raise ValueError('Unknown Xbox button')
    binding = profile['layers'][layer].setdefault(key, {'control': None, 'slot': None, 'mode': 'hold', 'xbox': None, 'function': None})
    binding['xbox'] = button
    if not binding.get('control') and not binding.get('function') and button is None:
        del profile['layers'][layer][key]


def set_shift(profile, key):
    """The input held to reach layer 1 (None for no second layer). It does nothing else, so it is removed from both layers."""
    if key is not None and not assignable(key):
        raise ValueError('That input cannot be the shift input')
    profile['shift'] = key
    if key:
        for layer in profile['layers']:
            layer.pop(key, None)


def unassigned(profile, rig):
    """[(control id, slot)] with no input on either layer: what the page counts as "controls without an input"."""
    missing = []
    for control in (rig or {}).get('controls', []):
        for slot in slots_for(control):
            if not any(slot_input(profile, layer, control['id'], slot) for layer in (0, 1)):
                missing.append((control['id'], slot))
    return missing


PROFILE_SETTINGS = (
    'wheel_width', 'model_scale', 'offset_x', 'offset_y', 'offset_z', 'tilt', 'yaw',
    'steering_range', 'deadzone', 'smoothing', 'steer_curve', 'curve_points', 'wheel_dynamics',
    'held_response', 'wheel_inertia', 'wheel_damping', 'resistance_strength',
    'ffb_strength', 'reverse_force', 'swap_pedals', 'wheel_output', 'gamepad', 'visual_linear',
)


def validate_profile(value):
    """Cleans a profile read from disk: unknown inputs, slots, modes and Xbox buttons are dropped; a broken value gives a new profile."""
    if not isinstance(value, dict):
        return new_profile()
    profile = new_profile(str(value.get('name') or 'Profile')[:40])
    for index, layer in enumerate((value.get('layers') or [{}, {}])[:2]):
        for key, b in (layer.items() if isinstance(layer, dict) else ()):
            if key not in INPUTS or key in FIXED or not isinstance(b, dict):
                continue
            control, slot = b.get('control'), b.get('slot')
            if not (isinstance(control, str) and len(control) <= 64 and all(c.isalnum() or c == '_' for c in control)) or slot not in sum(SLOTS.values(), ()):
                control, slot = None, None
            function = b.get('function') if b.get('function') in ALL_FUNCTIONS else None
            if function:
                control, slot = None, None
            xbox = b.get('xbox') if b.get('xbox') in XBOX else None
            if control or xbox or function:
                profile['layers'][index][key] = {'control': control, 'slot': slot, 'mode': b.get('mode') if b.get('mode') in MODES else 'hold', 'xbox': xbox,
                                                 'function': function}
    start = value.get('stick_start')
    for side in SIDES:
        if isinstance(start, dict) and start.get(side) in STICK_MODES:
            profile['stick_start'][side] = start[side]
    shift = value.get('shift')
    if shift in INPUTS and shift not in FIXED:
        set_shift(profile, shift)
    setup = value.get('setup')
    if isinstance(setup, dict):
        saved = setup.get('settings')
        profile['setup'] = {
            'settings': {key: saved[key] for key in PROFILE_SETTINGS
                         if isinstance(saved, dict) and type(saved.get(key)) in (bool, int, float, str)},
            'tuning': clean_tuning(setup.get('tuning')),
            'hold': clean_hold(setup.get('hold')),
        }
    return profile


# ---------------------------------------------------------------------------------------------- the saved set
def default_store_path():
    import paths
    return paths.data_dir('binding-profiles.json')


def new_store(rig=None):
    return {'version': VERSION, 'default': 'Everyday', 'active': 'Everyday', 'profiles': [starter_profile(rig)], 'tuning': dict(TUNING), 'hold': clean_hold(None)}


def clean_store(data, rig=None):
    """A store made safe: unknown inputs, slots, modes and Xbox buttons dropped, names unique, a missing default or active profile repaired.
    Anything unusable gives a store with one starter profile."""
    try:
        profiles = [validate_profile(p) for p in (data.get('profiles') or [])][:24]
        names = {}
        for p in profiles:                                        # names are what people pick by, so keep them unique
            n = names.get(p['name'], 0)
            names[p['name']] = n + 1
            if n:
                p['name'] = f"{p['name']} {n + 1}"
        if profiles:
            default = data.get('default') if any(p['name'] == data.get('default') for p in profiles) else profiles[0]['name']
            active = data.get('active') if any(p['name'] == data.get('active') for p in profiles) else default
            return {'version': VERSION, 'default': default, 'active': active, 'profiles': profiles, 'tuning': clean_tuning(data.get('tuning')),
                    'hold': clean_hold(data.get('hold')), **({'extras': data['extras']} if data.get('extras') in (True, 2) else {}),
                    **({'essentials': data['essentials']} if data.get('essentials') in ('done', 'skipped') else {}),
                    **({'axes_start': 2} if data.get('axes_start') == 2 else {})}
    except (ValueError, AttributeError, TypeError):
        pass
    return new_store(rig)


def load_store(path=None, rig=None):
    """Every saved profile and which one is the default. A missing or damaged file gives a store with one starter profile."""
    try:
        with open(path or default_store_path(), encoding='utf-8') as handle:
            return clean_store(json.load(handle), rig)
    except (OSError, ValueError):
        return new_store(rig)


def save_store(store, path=None):
    """Writes the store without ever leaving half a file (write beside it, then replace). Returns True when saved."""
    path = path or default_store_path()
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        handle, temp = tempfile.mkstemp(dir=os.path.dirname(path), suffix='.tmp')
        with os.fdopen(handle, 'w', encoding='utf-8') as out:
            json.dump(store, out, indent=1)
        os.replace(temp, path)
        return True
    except OSError:
        return False


def map_extras(store):
    """Extra buttons start unbound: an input with nothing assigned sends nothing. An earlier build bound every grip, curl and hard-curl input to
    an extra button on first start (flag `extras` = True), which made idle finger curls flicker buttons. This takes that automatic set back out
    of each profile once (only when it is exactly the automatic pattern: the numbers in order from 13), keeps anything a person bound by hand,
    and sets the flag to 2 so it never runs again. Returns True when it changed something."""
    if not isinstance(store, dict) or store.get('extras') == 2:
        return False
    if store.get('extras') is True:
        for profile in store.get('profiles') or []:
            layer = profile['layers'][0]
            auto = [(key, layer[key].get('function')) for key in EXTRA_INPUTS if (layer.get(key) or {}).get('function') in EXTRA_FUNCTIONS]
            numbers = [int(function[6:]) for _, function in auto]
            in_order = bool(auto) and numbers == list(EXTRA_NUMBERS[:len(numbers)])
            for key, function in auto:
                if in_order or function == f'extra_{EXTRA_NUMBERS[EXTRA_INPUTS.index(key)]}':      # still the number the automatic pass gave it
                    del layer[key]
    store['extras'] = 2
    return True


def upgrade_layout(store):
    """Once per store, for the wheel with its own bar for steering, throttle and brake, the thumbsticks on the X/Y and X/Y rotation axes and two hats:
    every profile starts its thumbsticks as analog axes instead of D-pad directions (a function or the Assign page still switches them).
    Returns True when it ran."""
    if not isinstance(store, dict) or store.get('axes_start') == 2:
        return False
    for profile in store.get('profiles') or []:
        profile['stick_start'] = {'left': 'axes', 'right': 'axes'}
    store['axes_start'] = 2
    return True


def find(store, name):
    return next((p for p in store['profiles'] if p['name'] == name), None)


def copy_profile(store, name):
    """A copy of a profile under a free name ('Rally 2'); returns it."""
    source = find(store, name) or store['profiles'][0]
    new = json.loads(json.dumps(source))
    new['name'] = unique_profile_name(store, source['name'])
    store['profiles'].append(new)
    return new


def unique_profile_name(store, base):
    name = base[:40]
    for n in range(2, len(store['profiles']) + 3):
        if not find(store, name):
            return name
        suffix = f' {n}'
        name = base[:40 - len(suffix)] + suffix
    return name


def read_profile(path):
    with open(path, 'rb') as handle:
        data = handle.read(128 * 1024 + 1)
    if len(data) > 128 * 1024:
        raise ValueError('Profile file is too large')
    value = json.loads(data)
    if not isinstance(value, dict) or not isinstance(value.get('layers'), list):
        raise ValueError('Choose an exported AIRSTINT profile')
    return validate_profile(value)


def make_default(store, name):
    """The profile that is active when AIRSTINT starts (it is also the one in use now)."""
    if find(store, name):
        store['default'] = name


# ---------------------------------------------------------------------------------------------- running
class Outputs:
    """What one frame sends. `wheel` and `xbox` are the buttons held (the page's Racing wheel / Xbox / Both choice decides which are used)."""

    def __init__(self):
        self.wheel = set()          # Windows button numbers
        self.hat = frozenset()      # {'up', 'right', 'down', 'left'} held on the wheel's D-pad (hat 1)
        self.hat2 = frozenset()     # the same for the second hat
        self.xbox = set()           # Xbox button names
        self.parts = {}             # control id -> 1.0 while pressed, for the 3D wheel
        self.turns = {}             # dial control id -> steps turned this frame (+ right, - left)
        self.axes = {'left': False, 'right': False}     # a stick sends its analog position (True) or its four directions (False)
        self.events = set()         # functions pressed this frame that act once ('wheel_toggle')
        self.place = {'left': False, 'right': False}    # "place the wheel" held on an input of this hand
        self.steer_toggle = False   # the steering toggle input is held
        self.held = []              # names of the inputs held that do something (for the monitor)


class Resolver:
    def __init__(self, profile, rig, reserved=()):
        self.profile = profile
        self.controls = {c['id']: c for c in (rig or {}).get('controls', [])}
        self.reserved = frozenset(reserved)
        self._down = {}             # input -> the binding chosen when it went down
        self._latched = {}          # (control, slot) -> binding, for toggles that are on
        self._fn_latched = set()    # stick functions set to toggle that are on

    def update(self, pressed):
        pressed = {k for k in pressed if k in INPUTS}
        shift = self.profile.get('shift')
        layer = 1 if shift and shift in pressed else 0
        out = Outputs()
        for key in list(self._down):
            if key not in pressed:
                del self._down[key]
        fresh = [k for k in sorted(pressed) if k not in self._down and k != shift and k not in self.reserved and k not in FIXED]
        for key in fresh:                                          # functions first: a stick's mode decides what its directions do this frame
            binding = self.profile['layers'][layer].get(key)          # the shifted layer replaces the normal one: no fall-back to it
            function = binding.get('function') if binding else None
            if not function:
                continue
            self._down[key] = binding
            if function == 'wheel_toggle':
                out.events.add('wheel_toggle')
            elif function in STICK_FUNCTIONS and binding.get('mode') == 'toggle':
                self._fn_latched ^= {function}
        start = self.profile.get('stick_start') or {}
        for function, side in STICK_FUNCTIONS.items():
            held = any(b and b.get('function') == function and b.get('mode') != 'toggle' for b in self._down.values())
            flipped = held != (function in self._fn_latched)
            out.axes[side] = (start.get(side) == 'axes') != flipped
        for key in [k for k in self._down if k.rpartition('_')[2] in ('up', 'down', 'left', 'right') and '_stick_' in k and out.axes[k.partition('_')[0]]]:
            del self._down[key]                                    # a stick that has gone to analog lets go of its directions
        for key in fresh:
            if key in self._down:
                continue
            binding = self.profile['layers'][layer].get(key)
            if '_stick_' in key and key.rpartition('_')[2] in ('up', 'down', 'left', 'right') and out.axes[key.partition('_')[0]]:
                continue
            if binding and binding.get('function'):
                continue
            self._down[key] = binding
            if binding and binding.get('control') and binding.get('mode') == 'toggle':
                token = (binding['control'], binding['slot'])
                if token in self._latched:
                    del self._latched[token]
                else:
                    self._latched[token] = binding
            if binding and binding.get('control') in self.controls and binding.get('slot') in ('cw', 'ccw') and self.controls[binding['control']].get('kind') == 'encoder':
                out.turns[binding['control']] = out.turns.get(binding['control'], 0) + (1 if binding['slot'] == 'cw' else -1)
        active = [b for b in self._down.values() if b and b.get('mode') != 'toggle']
        active += [b for b in self._latched.values() if b['control'] in self.controls]
        for b in active:
            control = self.controls.get(b.get('control'))
            if control is not None and b.get('slot'):
                number = number_for(control, b['slot'])
                if number:
                    out.wheel.add(number)
                if control.get('kind') == 'dpad':
                    out.hat |= {b['slot']}
                if not (control.get('kind') == 'encoder' and b['slot'] in ('cw', 'ccw')):
                    out.parts[b['control']] = 1.0
        for key, b in self._down.items():
            if not b:
                continue
            if b.get('xbox'):                                      # an Xbox button follows the finger, whatever the wheel binding's mode
                out.xbox.add(b['xbox'])
            if b.get('function') == 'place_wheel':
                out.place[key.partition('_')[0]] = True
            elif b.get('function') == 'steer_toggle':
                out.steer_toggle = True
            elif b.get('function') in EXTRA_FUNCTIONS:
                out.wheel.add(int(b['function'][6:]))                  # an extra button: its number, held while the input is
            elif b.get('function') in HAT_FUNCTIONS:
                number, _, direction = b['function'][3:].partition('_')
                if number == '1':
                    out.hat |= {direction}
                else:
                    out.hat2 |= {direction}
            if b.get('control') or b.get('function') or b.get('xbox'):
                out.held.append(key)
        out.hat, out.hat2 = frozenset(out.hat), frozenset(out.hat2)
        return out

    def functions_bound(self):
        """The functions that have an input on either layer (the steering toggle needs one when steering is set to toggle)."""
        return {b['function'] for layer in self.profile['layers'] for b in layer.values() if b.get('function')}

    def forget(self):
        """Lets go of everything (controls stopped, tracking lost, profile switched)."""
        self._down.clear()
        self._latched.clear()
        self._fn_latched.clear()
