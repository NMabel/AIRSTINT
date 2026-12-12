"""Steering and pedal processing for controller positions in the wheel plane."""
import math
from dataclasses import dataclass

@dataclass
class Hand:
    x: float
    y: float
    grip: bool = False
    trigger: float = 0
    tracked: bool = True

# How the hands' position becomes the game's: the position (0..1 either side of the middle) is raised to this power. Soft centre (more than 1)
# turns the game's wheel less near the middle, Sharp (less than 1) turns it more; both still reach full lock exactly at full lock.
CURVES = {'linear': 1.0, 'soft': 1.7, 'sharp': .65, 'custom': 1.0}      # custom: the person's own curve, see CURVE_DEFAULT

# The custom curve is a cubic Bezier, drawn like the Pen tool in a photo editor: it starts at the centre (0, 0) and ends at full lock (1, 1), and each
# end has a handle (a control point) that is dragged out to bend the curve. Stored as the two control points, "x1,y1,x2,y2", every number 0..1
# (x along the hands' travel from the centre, y how much of the game's wheel). Left and right are mirror images. A control point inside the box can
# never make the curve turn back, so the wheel never reverses. "0.333,0.333,0.667,0.667" is a straight line.
CURVE_DEFAULT = (0.333, 0.333, 0.667, 0.667)


def clean_points(value):
    """The two control points as a tuple (x1, y1, x2, y2), each held to 0..1. Takes the stored text or a sequence; raises ValueError for anything else."""
    if value is None or value == '':
        return CURVE_DEFAULT
    parts = value.split(',') if isinstance(value, str) else list(value)
    if len(parts) != 4:
        raise ValueError('The custom curve needs four numbers')
    out = []
    for part in parts:
        n = float(part)
        if not math.isfinite(n):
            raise ValueError('The custom curve needs numbers')
        out.append(round(min(1.0, max(0.0, n)), 3))
    return tuple(out)


def format_points(points):
    return ','.join(f'{n:g}' for n in clean_points(points))


def custom_shape(x, points=None):
    """The custom curve at x (0..1): what the game gets, 0..1. Finds where along the Bezier the position is x, then reads the height there."""
    x1, y1, x2, y2 = clean_points(points)
    if x <= 0.0 or x >= 1.0:
        return 0.0 if x <= 0.0 else 1.0
    lo, hi = 0.0, 1.0
    for _ in range(40):                                # x runs 0 to 1 along the Bezier, so this always finds one place
        t = (lo + hi) / 2
        u = 1 - t
        if 3 * u * u * t * x1 + 3 * u * t * t * x2 + t * t * t < x:
            lo = t
        else:
            hi = t
    t = (lo + hi) / 2
    u = 1 - t
    return max(0.0, min(1.0, 3 * u * u * t * y1 + 3 * u * t * t * y2 + t * t * t))


def shape(value, curve='linear', points=None):
    """A steering position -1..1 through a response curve."""
    if curve == 'custom':
        return math.copysign(custom_shape(abs(value), points), value)
    power = CURVES.get(curve, 1.0)
    return value if power == 1.0 else math.copysign(abs(value) ** power, value)


def response(value, deadzone=.03, curve='linear', points=None):
    """What the game gets for the hands' position (-1..1): nothing inside the dead zone, then the rest through the response curve."""
    value = max(-1., min(1., value))
    if abs(value) <= deadzone:
        return 0.
    return shape(math.copysign((abs(value) - deadzone) / (1 - deadzone), value), curve, points)


class Steering:
    MIN_TWO_HAND_SPAN = .05
    HUB_RADIUS = .02

    def __init__(self, mode='hold', steering_range=90, deadzone=.03, smoothing=.25, curve='linear', points=None):
        if mode not in ('hold','toggle') or not 10 <= steering_range <= 720 or not 0 <= deadzone < 1 or not 0 <= smoothing < 1 or curve not in CURVES:
            raise ValueError('Invalid settings')
        self.mode, self.range, self.deadzone, self.smoothing, self.curve = mode, steering_range, deadzone, smoothing, curve
        self.points = clean_points(points)
        self.reset()

    def reset(self, require_release=False):
        self.reset_id = getattr(self, 'reset_id', 0) + 1
        self.engaged = self.last_grip = False
        self.source = self.previous_point = None
        self.value = self.raw = 0.0
        self.near_hub = False
        self.require_release = require_release
        self.delta_degrees = 0.
        self.geometry_valid = True

    def update(self, left, right, enabled=True, toggle_pressed=None):
        self.delta_degrees = 0.
        self.geometry_valid = True
        if (not enabled or not left.tracked or not right.tracked or
                not all(math.isfinite(v) for v in (left.x,left.y,left.trigger,right.x,right.y,right.trigger))):
            self.reset(require_release=True)
            return (0., 0., 0.)
        grip = left.grip or right.grip
        activation = grip if self.mode == 'hold' or toggle_pressed is None else bool(toggle_pressed)
        if self.require_release:
            if not activation: self.require_release = False
            self.last_grip = activation
        elif self.mode == 'toggle':
            if activation and not self.last_grip: self.engaged = not self.engaged
            self.last_grip = activation
        else:
            self.engaged = grip
            self.last_grip = grip
        if self.engaged:
            l = self.mode == 'toggle' or left.grip
            r = self.mode == 'toggle' or right.grip
            source = 'both' if l and r else ('left' if l else 'right')
            x, y = (right.x-left.x, right.y-left.y) if source == 'both' else ((left.x,left.y) if l else (right.x,right.y))
            radius = math.hypot(x, y)
            self.near_hub = False
            if source == 'both' and radius < self.MIN_TWO_HAND_SPAN:
                self.geometry_valid = False
                self.previous_point = self.source = None
                self.raw = self.value = 0.
            else:
                if self.previous_point is not None and source == self.source:
                    px, py = self.previous_point
                    cross = px*y - py*x
                    delta = math.atan2(cross, px*x + py*y)
                    if source != 'both':
                        delta, self.near_hub = self._hub_delta(px, py, x, y, delta)
                    self.delta_degrees = math.degrees(delta)
                    # Remember physical overshoot so output stays at lock until the hands unwind.
                    limit = max(1., 3600. / self.range)
                    self.raw = max(-limit, min(limit, self.raw + self.delta_degrees/self.range))
                self.previous_point, self.source = (x, y), source
                limited = max(-1., min(1., self.raw))
                target = response(limited, self.deadzone, self.curve, self.points)
                self.value = self.smoothing*self.value + (1-self.smoothing)*target
        else:
            self.near_hub = False
            self.previous_point = self.source = None
            self.raw = self.value = 0.
        return (self.value, max(0.,min(1.,right.trigger)), max(0.,min(1.,left.trigger)))

    @classmethod
    def _hub_delta(cls, px, py, x, y, angle):
        """Integrate rotation along the sampled segment, limiting sensitivity inside the hub."""
        dx, dy = x - px, y - py
        length_sq = dx*dx + dy*dy
        if length_sq == 0:
            return 0., math.hypot(x, y) < cls.HUB_RADIUS
        # Find the portion of the segment inside the circle, even if both
        # endpoints are outside. The closest point here is on the infinite line.
        middle = -(px*dx + py*dy) / length_sq
        cross = px*y - py*x
        radius_sq = cls.HUB_RADIUS ** 2
        clearance = radius_sq - cross*cross / length_sq
        if clearance <= 0:
            return angle, False
        half = math.sqrt(clearance / length_sq)
        enter, leave = max(0., middle - half), min(1., middle + half)
        if leave <= enter:
            return angle, False
        # Outside use the true angle. Inside use cross(position, movement)/R²
        # instead of dividing by the shrinking radius squared. Pure radial
        # travel contributes zero, and tangential travel still turns the wheel.
        ax, ay = px + enter*dx, py + enter*dy
        bx, by = px + leave*dx, py + leave*dy
        before = math.atan2(enter*cross, px*ax + py*ay) if enter > 0 else 0.
        after = math.atan2((1-leave)*cross, bx*x + by*y) if leave < 1 else 0.
        return before + cross*(leave-enter)/radius_sq + after, True
