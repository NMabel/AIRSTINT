"""Hand markers: two tiny light-blue, slightly see-through spheres that follow your controllers, so you can see where your hands are
against the wheel in the headset.

They are two small SteamVR overlays (like the wheel itself), drawn above the wheel and visible from anywhere. Each fades out the further
the hand is from the wheel's centre: full strength once it is at the rim, gone about half a metre beyond it.
The maths (fade, facing) is pure and tested; HandMarkers is the thin layer that talks to SteamVR.
"""
import ctypes
import math

SIDES = ('left', 'right')
SIZE = .032                 # metres across: tiny
MAX_ALPHA = .8              # "a bit transparent" even when the hand is on the wheel
FADE_DISTANCE = .55         # metres beyond the wheel's rim over which a marker fades to nothing
MIN_ALPHA = .03             # below this a marker is hidden outright
SORT_ORDER = 20             # above the wheel (0), so a marker is never hidden behind it
SKY = (125, 200, 255)       # light blue
TEXTURE = 96


def alpha_for(position, centre, wheel_width):
    """How visible a marker is for a hand at `position`: MAX_ALPHA within the wheel's rim, fading smoothly to 0 over FADE_DISTANCE beyond it."""
    if position is None:
        return 0.
    distance = math.dist(position, centre)
    rim = float(wheel_width) / 2
    if distance <= rim:
        return MAX_ALPHA
    t = min(1., (distance - rim) / FADE_DISTANCE)
    return MAX_ALPHA * (1 - t * t * (3 - 2 * t))


def facing_axes(position, head):
    """(right, up, normal) of a small square at `position` that faces `head`, kept upright; the world's axes when the head is unknown or on top of it."""
    if head is None:
        return (1., 0., 0.), (0., 1., 0.), (0., 0., 1.)
    n = [head[i] - position[i] for i in range(3)]
    length = math.sqrt(sum(v * v for v in n))
    if length < 1e-4:
        return (1., 0., 0.), (0., 1., 0.), (0., 0., 1.)
    n = [v / length for v in n]
    right = (n[2], 0., -n[0])                                  # world up (0, 1, 0) x n
    size = math.hypot(right[0], right[2])
    if size < 1e-4:                                            # looking straight down or up at it
        right, size = (1., 0., 0.), 1.
    right = tuple(v / size for v in right)
    up = (n[1] * right[2] - n[2] * right[1], n[2] * right[0] - n[0] * right[2], n[0] * right[1] - n[1] * right[0])     # n x right
    return right, up, tuple(n)


def texture():
    """The marker's picture: a soft round sphere in light blue, brighter where a light would catch it. RGBA, TEXTURE pixels square."""
    from PIL import Image
    half = TEXTURE / 2
    pixels = []
    for y in range(TEXTURE):
        for x in range(TEXTURE):
            dx, dy = (x + .5 - half) / half, (y + .5 - half) / half
            r = math.hypot(dx, dy)
            edge = max(0., min(1., (1 - r) / .3))               # a soft rim
            shine = max(0., 1 - math.hypot(dx + .3, dy + .3) / .9)
            colour = tuple(int(c + (255 - c) * shine * .65) for c in SKY)
            pixels.append(colour + (int(255 * edge),))
    image = Image.new('RGBA', (TEXTURE, TEXTURE))
    image.putdata(pixels)
    return image


class HandMarkers:
    def __init__(self, vr):
        self.vr, self.api = vr, vr.VROverlay()
        self.handles, self.alpha, self.shown = {}, {}, {}
        raw = texture().tobytes()
        try:
            for side in SIDES:
                handle = self.api.createOverlay(f'airstint.hand.{side}', f'AIRSTINT {side} hand')
                self.handles[side] = handle
                self.api.setOverlayWidthInMeters(handle, SIZE)
                self.api.setOverlaySortOrder(handle, SORT_ORDER)
                self.api.setOverlayAlpha(handle, 0.)
                buffer = ctypes.create_string_buffer(raw, len(raw))
                self.api.setOverlayRaw(handle, buffer, TEXTURE, TEXTURE, 4)
                self.alpha[side], self.shown[side] = 0., False
        except Exception:
            self.close()
            raise

    def update(self, positions, centre, wheel_width, head, show=True):
        """Place both markers on their hands (positions: {'left': (x, y, z) or None, ...}) and set how visible each one is."""
        for side in SIDES:
            position = positions.get(side)
            alpha = alpha_for(position, centre, wheel_width) if show and position is not None else 0.
            handle = self.handles.get(side)
            if handle is None:
                continue
            if alpha < MIN_ALPHA:
                if self.shown[side]:
                    self.api.hideOverlay(handle)
                    self.shown[side] = False
                continue
            right, up, normal = facing_axes(position, head)
            transform = self.vr.HmdMatrix34_t()
            for i in range(3):
                for j, vector in enumerate((right, up, normal)):
                    transform.m[i][j] = vector[i]
                transform.m[i][3] = position[i]
            self.api.setOverlayTransformAbsolute(handle, self.vr.TrackingUniverseStanding, transform)
            if abs(alpha - self.alpha[side]) >= .02:
                self.api.setOverlayAlpha(handle, alpha)
                self.alpha[side] = alpha
            if not self.shown[side]:
                self.api.showOverlay(handle)
                self.shown[side] = True

    def close(self):
        for side, handle in list(self.handles.items()):
            try:
                self.api.destroyOverlay(handle)
            except Exception:
                pass
        self.handles = {}
