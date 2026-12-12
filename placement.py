"""Grab-and-place: move or tilt the wheel with one binding, decided by where the hand is on the wheel.

The user binds "Place wheel" (one action per hand) in SteamVR. While it is held:

  * a hand on the SIDES of the wheel (9 or 3 o'clock) MOVES it - the wheel follows the hand in X, Y and Z, and keeps
    turning (yaw) to face the headset wherever the wheel goes, so it ends up square to where you sit;
  * a hand on the TOP or BOTTOM (12 or 6 o'clock) TILTS it - the grabbed point follows the hand while the wheel
    pitches about its horizontal axis, so pulling the top towards you tips the top towards you.

  * BOTH hands held at once on opposite sides (one at 9, one at 3 o'clock) CARRY the wheel: the same as moving it with
    one hand (the two hands share the movement and the wheel faces the headset).

The choice is made once, at the moment of the press, from where that hand is then. Each hand decides on its own, so
one hand can move the wheel while the other tilts it. The result is written as the same offset_x / offset_y /
offset_z (metres) and tilt (degrees) numbers the dashboard shows, so the numeric controls keep working on top.

Pure geometry: no SteamVR, no I/O. Vectors are plain 3-sequences in tracking space.
"""
import math

MIN_FACING_DISTANCE = .05   # metres: closer than this to the headset the facing direction is meaningless
MIN_RADIUS = .06          # a hand closer than this to the wheel's centre cannot lever a tilt: it moves the wheel
OFFSET_LIMIT = 1.0        # metres, the same limit the dashboard enforces
TILT_LIMIT = 80.0         # degrees


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def wrap(angle):
    return math.atan2(math.sin(angle), math.cos(angle))


def classify(position, centre, right, up, min_radius=MIN_RADIUS):
    """'move' for a hand at the sides of the wheel (9 / 3 o'clock), 'tilt' at the top or bottom (12 / 6)."""
    offset = sub(position, centre)
    x, y = dot(offset, right), dot(offset, up)
    if math.hypot(x, y) < min_radius or abs(x) >= abs(y):
        return 'move'
    return 'tilt'


class Placement:
    def __init__(self):
        self.hands = {}      # side -> anchor data for a hand that is currently placing

    @property
    def active(self):
        return bool(self.hands)

    def modes(self):
        return {side: hand['mode'] for side, hand in self.hands.items()}

    def _anchor(self, side, mode, position, frame):
        base_up, base_normal = frame['base_up'], frame['base_normal']
        pivot = tuple(frame['centre'])
        pitch_normal = frame.get('pitch_normal', base_normal)      # the wheel's own pitch plane (it turns with the yaw)
        offset = sub(position, pivot)
        self.hands[side] = {
            'mode': mode, 'start': tuple(position), 'pivot': pivot, 'pitch_normal': tuple(pitch_normal),
            'offsets': tuple(frame['offsets']), 'tilt': float(frame['tilt']),
            'phi': math.atan2(dot(offset, pitch_normal), dot(offset, base_up)),
        }

    def update(self, pressed, positions, frame, head_position=None):
        """Advance one frame.

        pressed:   {'left': bool, 'right': bool} - the Place wheel binding of each hand
        positions: {'left': (x, y, z) or None, ...} - controller positions, None when not tracked
        frame:     centre, right, up (the wheel as drawn: yaw and tilt included), base_right, base_up, base_normal (the
                   spawn axes the offsets are measured in), pitch_normal (the yawed wheel's own normal), offsets (x, y, z)
                   in metres, tilt and yaw in degrees
        head_position: where the headset is, for the carry gesture (the wheel turns to face it)
        Returns the settings that changed, e.g. {'offset_x': 0.12, 'tilt': 7.5, 'yaw': 20.0}; empty when nothing moved.
        """
        changed_set = False
        for side in ('left', 'right'):
            held, position = bool(pressed.get(side)), positions.get(side)
            if side in self.hands and not held:
                del self.hands[side]
                changed_set = True
            elif held and side not in self.hands and position is not None:
                mode = classify(position, frame['centre'], frame['right'], frame['up'])
                self._anchor(side, mode, position, frame)
                changed_set = True
        if changed_set:
            # Hands joined or left: restart every remaining hand from the wheel as it is now, so nothing jumps.
            for side, hand in list(self.hands.items()):
                position = positions.get(side)
                if position is not None:
                    mode = hand['mode']
                    if mode == 'carry':      # the pair was broken: the hand that is left decides again from where it is
                        mode = classify(position, frame['centre'], frame['right'], frame['up'])
                    self._anchor(side, mode, position, frame)
            if len(self.hands) == 2 and all(positions.get(s) is not None for s in self.hands):
                sides = [dot(sub(positions[s], frame['centre']), frame['right']) for s in ('left', 'right')]
                if all(h['mode'] == 'move' for h in self.hands.values()) and sides[0] * sides[1] < 0:
                    for hand in self.hands.values():      # one hand on each side at once: carry the wheel and face it to the head
                        hand['mode'] = 'carry'
        movers = [(s, h) for s, h in self.hands.items() if h['mode'] in ('move', 'carry') and positions.get(s) is not None]
        tilters = [(s, h) for s, h in self.hands.items() if h['mode'] == 'tilt' and positions.get(s) is not None]
        offsets, tilt = tuple(frame['offsets']), float(frame['tilt'])
        right, base_up, base_normal = frame.get('base_right', frame['right']), frame['base_up'], frame['base_normal']
        if movers:
            delta = [0., 0., 0.]
            for side, hand in movers:
                moved = sub(positions[side], hand['start'])
                for i, axis in enumerate((right, base_up, base_normal)):
                    delta[i] += dot(moved, axis) / len(movers)
            start = movers[0][1]['offsets']
            offsets = tuple(max(-OFFSET_LIMIT, min(OFFSET_LIMIT, start[i] + delta[i])) for i in range(3))
        if tilters:
            total = 0.
            for side, hand in tilters:
                offset = sub(positions[side], hand['pivot'])
                phi = math.atan2(dot(offset, hand['pitch_normal']), dot(offset, base_up))
                total += hand['tilt'] + math.degrees(wrap(phi - hand['phi']))
            tilt = max(-TILT_LIMIT, min(TILT_LIMIT, total / len(tilters)))
        result = {}
        for key, new, old in (('offset_x', offsets[0], frame['offsets'][0]), ('offset_y', offsets[1], frame['offsets'][1]),
                              ('offset_z', offsets[2], frame['offsets'][2])):
            new = round(new, 3)
            if new != round(old, 3):
                result[key] = new
        if head_position is not None and any(h['mode'] in ('move', 'carry') for h in self.hands.values()):
            # Face the headset from where the wheel will be after this frame's movement (horizontally: it stays upright).
            moved = [offsets[i] - frame['offsets'][i] for i in range(3)]
            centre = [frame['centre'][i] + right[i] * moved[0] + base_up[i] * moved[1] + base_normal[i] * moved[2] for i in range(3)]
            to_head = sub(head_position, centre)
            to_head = (dot(to_head, right), dot(to_head, base_up), dot(to_head, base_normal))     # in the spawn axes
            if math.hypot(to_head[0], to_head[2]) >= MIN_FACING_DISTANCE:
                # the turned normal is  n*cos(yaw) - r*sin(yaw); point it at the head
                yaw = math.degrees(math.atan2(-to_head[0], to_head[2]))
                new_yaw = round(yaw, 1)
                if new_yaw != round(float(frame.get('yaw', 0.)), 1):
                    result['yaw'] = new_yaw
        new_tilt = round(tilt, 1)
        if new_tilt != round(float(frame['tilt']), 1):
            result['tilt'] = new_tilt
        return result
