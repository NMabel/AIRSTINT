"""The Drive page of the 16:9 window (Main.dc.html, and Neutral.dc.html when the output is neutral).

What moves while driving (pedal fills, steering ring, wheel, angle readout) is described once by live_spec(): drive_new draws it with PIL
(desktop fallback and the reference for tests) and gpu_panel.py draws the same things with the GPU every frame.
When the output is neutral an amber banner says why and the page moves down by NEUTRAL_DY: spec['dy'] carries that to the GPU.
"""
import math
from functools import lru_cache

from PIL import Image, ImageDraw

import carbon_dashboard as cd
import panel_ui
import window_layout as wl

PEDAL_X = (226, 406)                     # left edge of the left and right pedal bars
PEDAL_W, PEDAL_TOP, PEDAL_H = 76, 185, 583
PEDAL_BOTTOM = PEDAL_TOP + PEDAL_H
PEDAL_RADIUS = 8
PEDAL_NUMBER_Y = 808
TRACK = '#1B1E23'
GAUGE_AT = (658, 173)                    # the 640 x 640 box of the steering ring
GAUGE_CENTRE, GAUGE_R, GAUGE_W = (978, 493), 270.0, 18.0
DASH, GAP, DASHES, STEPS = 36.0, 6.41, 15, 6        # 15 dashes a side on a 135 degree arc; a dash lights in 6 steps
PITCH = DASH + GAP
SWEEP = DASHES * PITCH
AMBER_FROM = 13                          # the last two dashes of a side warn that the lock is near
WHEEL_SIZE, WHEEL_CENTRE = 376, (978, 472)
ANGLE_AT = (978, 712)
NEUTRAL_DY = 214                         # the banner is 190 px tall, with a 24 px gap
DIMMED = .4                              # how much of the wheel, ring and numbers stays visible while the output is neutral


def pedal_fill_px(value):
    return round(max(0., min(1., float(value))) * PEDAL_H)


def gauge_lit(fraction):
    """[(side, dash, step)] to light for a steering position -1..1 (side +1 = right). step 1..STEPS lights that many sixths of a dash."""
    fraction = max(-1., min(1., float(fraction)))
    length = abs(fraction) * SWEEP
    if length <= 0:
        return []
    side = 1 if fraction > 0 else -1
    out = []
    for k in range(DASHES):
        into = length - k * PITCH
        if into <= 0:
            break
        out.append((side, k, min(STEPS, max(1, math.ceil(into / (DASH / STEPS) - 1e-9)))))
    return out


def angle_text(angle):
    shown = round(abs(angle))
    return f'{"+" if angle > 0 and shown else "-" if angle < 0 and shown else ""}{shown}'


def live_spec(model):
    """What changes every frame on the Drive page, or None on any other page."""
    if model['ui']['page'] != 'drive':
        return None
    m, s = model, model['s']
    neutral = wl.neutral_state(m)
    throttle, brake = (0., 0.) if neutral else (float(m.get('throttle') or 0), float(m.get('brake') or 0))     # the game sees nothing: so does the page
    swap = bool(s.get('swap_pedals'))
    left_value, right_value = (throttle, brake) if swap else (brake, throttle)
    left_kind, right_kind = ('throttle', 'brake') if swap else ('brake', 'throttle')
    pedals = []
    for x, kind, value in ((PEDAL_X[0], left_kind, left_value), (PEDAL_X[1], right_kind, right_value)):
        value = max(0., min(1., value))
        pedals.append({'x': x, 'color': cd.STOP if kind == 'brake' else cd.GO, 'fill': pedal_fill_px(value), 'percent': f'{round(value * 100)}'})
    half = max(1., float(s['steering_range']))
    angle = 0. if neutral else cd.shown_angle(m)
    return {'kind': 'drive', 'pedals': pedals, 'dashes': gauge_lit(angle / half), 'wheel': round(angle * 2) / 2, 'angle_text': angle_text(angle),
            'dy': NEUTRAL_DY if neutral else 0, 'dim': bool(neutral), 'text_scale': cd.desktop_text_scale(model)}


# ----- sprites -----------------------------------------------------------------------------------------------------------------
def _ring(side, start, length, grow=0.0):
    """The outline of a piece of the steering ring: `length` px of arc from `start` px, on the right (side 1) or left (-1)."""
    cx, cy = GAUGE_CENTRE
    a0, a1 = start / GAUGE_R, (start + length) / GAUGE_R
    n = max(3, int(length / 3) + 2)
    angles = [a0 + (a1 - a0) * i / (n - 1) for i in range(n)]
    outer, inner = GAUGE_R + GAUGE_W / 2 + grow, GAUGE_R - GAUGE_W / 2 - grow
    return ([(cx + outer * math.sin(side * a), cy - outer * math.cos(side * a)) for a in angles]
            + [(cx + inner * math.sin(side * a), cy - inner * math.cos(side * a)) for a in reversed(angles)])


def _sprite(polygons, colors, pad=3, scale=4):
    """Antialiased polygons (panel coordinates) drawn on a transparent sprite. Returns (image, (x, y) of its top-left in the panel)."""
    xs = [p[0] for poly in polygons for p in poly]
    ys = [p[1] for poly in polygons for p in poly]
    x0, y0 = math.floor(min(xs)) - pad, math.floor(min(ys)) - pad
    x1, y1 = math.ceil(max(xs)) + pad, math.ceil(max(ys)) + pad
    sheet = Image.new('RGBA', ((x1 - x0) * scale, (y1 - y0) * scale), (0, 0, 0, 0))
    draw = ImageDraw.Draw(sheet)
    for poly, color in zip(polygons, colors):
        draw.polygon([((x - x0) * scale, (y - y0) * scale) for x, y in poly], fill=color)
    return sheet.resize((x1 - x0, y1 - y0), Image.Resampling.LANCZOS), (x0, y0)


def _faded(image, amount):
    """The same picture at `amount` of its opacity."""
    faded = image.copy()
    faded.putalpha(image.getchannel('A').point(lambda v: round(v * amount)))
    return faded


@lru_cache(maxsize=256)
def gauge_dash(side, dash, step):
    """The lit part of one dash of the steering ring (step sixths of it), white, or amber near the end of the lock."""
    color = cd.AMBER if dash >= AMBER_FROM else cd.WHITE
    return _sprite([_ring(side, dash * PITCH, DASH * step / STEPS)], [color])


@lru_cache(maxsize=2)
def gauge_track(dim=False):
    """The unlit steering ring (both sides, with the amber hint at the lock ends) and the silver notch, as one sprite."""
    polygons, colors = [], []
    for side in (1, -1):
        for k in range(DASHES):
            polygons.append(_ring(side, k * PITCH, DASH))
            colors.append((255, 178, 36, 72) if k >= AMBER_FROM else '#1C1F25')
    polygons.append([(973, 207), (983, 207), (983, 239), (973, 239)])
    colors.append(cd.SILVER)
    image, at = _sprite(polygons, colors)
    return (_faded(image, .55) if dim else image), at


@lru_cache(maxsize=1)
def wheel_glow():
    """The soft light behind the wheel (a radial fade, 440 x 440)."""
    size, radius = 440, 211
    mask = Image.radial_gradient('L').resize((2 * radius, 2 * radius))             # 0 in the middle, 255 at the edge
    alpha = mask.point(lambda v: round(255 * max(0., 1. - v / 255.)))
    glow = Image.new('RGBA', (size, size), (0, 0, 0, 0))
    glow.paste(Image.new('RGBA', (2 * radius, 2 * radius), (32, 36, 43, 255)), (size // 2 - radius, size // 2 - radius), alpha)
    return glow


@lru_cache(maxsize=2)
def wheel_sprite(dim=False):
    wheel = cd._asset_variant('wheel', WHEEL_SIZE, WHEEL_SIZE)
    return _faded(wheel, DIMMED) if (dim and wheel) else wheel


@lru_cache(maxsize=1)
def pedal_caps():
    """Rounded top and bottom caps (PEDAL_RADIUS tall) for a pedal fill, per colour: {colour: (top, bottom)}."""
    out = {}
    for color in (cd.GO, cd.STOP):
        sheet = Image.new('RGBA', (PEDAL_W * 4, PEDAL_RADIUS * 8), (0, 0, 0, 0))
        ImageDraw.Draw(sheet).rounded_rectangle((0, 0, PEDAL_W * 4 - 1, PEDAL_RADIUS * 8 - 1), radius=PEDAL_RADIUS * 4, fill=color)
        whole = sheet.resize((PEDAL_W, PEDAL_RADIUS * 2), Image.Resampling.LANCZOS)
        out[color] = (whole.crop((0, 0, PEDAL_W, PEDAL_RADIUS)), whole.crop((0, PEDAL_RADIUS, PEDAL_W, PEDAL_RADIUS * 2)))
    return out


def fill_pieces(color, px):
    """The parts of a pedal fill, bottom up: [('bottom', y), ('body', y, height), ('top', y)] (so the GPU and PIL draw the same thing)."""
    px = max(0, min(PEDAL_H, int(px)))
    if px < PEDAL_RADIUS:
        return []
    top = PEDAL_BOTTOM - px
    if px < 2 * PEDAL_RADIUS:
        return [('bottom', PEDAL_BOTTOM - PEDAL_RADIUS), ('top', top)]
    return [('bottom', PEDAL_BOTTOM - PEDAL_RADIUS), ('body', top + PEDAL_RADIUS, px - 2 * PEDAL_RADIUS), ('top', top)]


@lru_cache(maxsize=1024)
def number_sprite(kind, text, dim=False, scale=1):
    """A number drawn exactly as the panel draws it, on a transparent canvas centred on its anchor.
    Returns (image, offset of the image from the anchor point)."""
    size = (140, 70) if kind == 'pedal' else (360, 120)             # just big enough for '100 %' and '+450 DEG' (measured), so a cache of them stays small
    size = tuple(round(dimension * scale) for dimension in size)
    panel = cd._transparent_panel(size)
    panel.text_scale = scale
    cx, cy = size[0] // 2, size[1] // 2
    if kind == 'pedal':
        panel.num(cx, cy, text, 58, cd.WHITE, 'c', unit='%', dim=dim)
    else:
        panel.num(cx, cy, text, 104, cd.WHITE, 'c', unit='deg', dim=dim)
    return panel.img, (-cx, -cy)


# ----- the page ------------------------------------------------------------------------------------------------------------------
def _banner(self, state, dy_top=152):
    """The amber 'why is the wheel not moving' banner (184, 152) - (1872, 342)."""
    x1, y1, x2, y2 = 184, dy_top, 1872, dy_top + 190
    if not self.dry:
        sheet = Image.new('RGBA', (x2 - x1, y2 - y1), (0, 0, 0, 0))
        ImageDraw.Draw(sheet).rounded_rectangle((0, 0, x2 - x1 - 1, y2 - y1 - 1), radius=14, fill=(32, 24, 8, 235), outline=(214, 150, 30, 200), width=1)
        self.img.alpha_composite(sheet, (x1, y1))
    self.led(221, y1 + 44, 'warn')
    self.lbl(239, y1 + 44, 'Why is the wheel not moving?', 19, cd.AMBER)
    lines = cd._wrap(state['headline'].upper(), 46, 'title', 420, 1.0)
    for n, line in enumerate(lines[:2]):
        self.text(215, y1 + 89 + n * 46, line, 46, cd.WHITE, 'title', .9)
    x, y = 671, y1 + 23
    for text, led_state in state['chips']:
        width = 19 + 12 + 10 + int(cd._width(text.upper(), 19, 'small', 19 * .16)) + 19
        if x + width > 1841:
            x, y = 671, y + 59
        self.chip((x, y, x + width, y + 45))
        self.led(x + 25, y + 22, led_state)
        self.text(x + 41, y + 22, text.upper(), 19, cd.WHITE if led_state else cd.DIM, 'small', 19 * .16)
        x += width + 14
    self.text(671, y1 + 154, state['hint'], 20, cd.SILVER, 'body', 0)


def _pedal(self, x, kind, value, label, source, dy, dim):
    cx = x + PEDAL_W / 2
    top, bottom = PEDAL_TOP + dy, PEDAL_BOTTOM + dy
    self.lbl(cx, 161 + dy, label, 19, cd.DIM, 'c')
    if not self.dry:
        self.d.rounded_rectangle((x, top, x + PEDAL_W - 1, bottom - 1), radius=PEDAL_RADIUS, fill=TRACK)
        self.d.line((x + 6, top + 1, x + PEDAL_W - 7, top + 1), fill='#0B0C0E', width=1)
        if self.layer != 'static':
            color = cd.STOP if kind == 'brake' else cd.GO
            caps_top, caps_bottom = pedal_caps()[color]
            for piece in fill_pieces(color, pedal_fill_px(value)):
                if piece[0] == 'body':
                    self.d.rectangle((x, piece[1] + dy, x + PEDAL_W - 1, piece[1] + dy + piece[2] - 1), fill=color)
                else:
                    self.img.alpha_composite(caps_top if piece[0] == 'top' else caps_bottom, (x, piece[1] + dy))
    if self.layer != 'static':
        self.num(cx, PEDAL_NUMBER_Y + dy, f'{round(max(0., min(1., value)) * 100)}', 58, cd.WHITE, 'c', unit='%', dim=dim)
    if source and not dy:
        self.fit(cx, 852, source, 15, cd.DIM, 'small', .1, 150, 'c', minimum=10)


def drive_new(self):
    m, s = self.m, self.s
    neutral = wl.neutral_state(m)
    dy, dim = (NEUTRAL_DY if neutral else 0), bool(neutral)
    if neutral:
        _banner(self, neutral)
    throttle, brake = (0., 0.) if neutral else (float(m.get('throttle') or 0), float(m.get('brake') or 0))
    swap = bool(s.get('swap_pedals'))
    left_value, right_value = (throttle, brake) if swap else (brake, throttle)
    _pedal(self, PEDAL_X[0], 'throttle' if swap else 'brake', left_value, 'Throttle' if swap else 'Brake', self._source('pedal_brake'), dy, dim)
    _pedal(self, PEDAL_X[1], 'brake' if swap else 'throttle', right_value, 'Brake' if swap else 'Throttle', self._source('pedal_throttle'), dy, dim)
    # the steering ring, the wheel and the angle
    half = max(1., float(s['steering_range']))
    angle = 0. if neutral else cd.shown_angle(m)
    if not self.dry:
        sprite, at = gauge_track(dim)
        self.img.alpha_composite(sprite, (at[0], at[1] + dy))
        self.img.alpha_composite(wheel_glow(), (758, 253 + dy))
        if self.layer != 'static':
            for dash in gauge_lit(angle / half):
                lit, lit_at = gauge_dash(*dash)
                self.img.alpha_composite(lit, (lit_at[0], lit_at[1] + dy))
            wheel = wheel_sprite(dim)
            if wheel:
                rotated = wheel.rotate(-round(angle * 2) / 2, resample=Image.Resampling.BICUBIC, expand=False)
                self.img.alpha_composite(rotated, (WHEEL_CENTRE[0] - WHEEL_SIZE // 2, WHEEL_CENTRE[1] - WHEEL_SIZE // 2 + dy))
    self.text(768, 745 + dy, f'{round(half)} L', 19, cd.DIM, 'small', 1.52, 'c', dim)
    self.text(1188, 745 + dy, f'{round(half)} R', 19, cd.DIM, 'small', 1.52, 'c', dim)
    if self.layer != 'static':
        self.num(ANGLE_AT[0], ANGLE_AT[1] + dy, angle_text(angle), 104, cd.WHITE, 'c', unit='deg', dim=dim)
    if not neutral:
        _strip(self, half)
    _actions(self, dy)


def _strip(self, half):
    s = self.s
    forces = bool(s.get('wheel_dynamics'))
    output = {'wheel': 'Wheel', 'pad': 'Gamepad', 'both': 'Both', 'off': 'Monitor'}[panel_ui.output_choice(s)]
    force_off = float(s['ffb_strength']) <= 0 or not forces
    cells = (('Lock to lock', f'{round(2 * half)}', 'deg'), ('Inertia', f'{round(float(s["wheel_inertia"]))}', '%'),
             ('Force feedback', 'OFF' if force_off else f'{round(float(s["ffb_strength"]) * 100)}', '' if force_off else '%'),
             ('Output', output, ''), ('Refresh', '30' if s.get('wheel_rate') == '30' else 'Full', 'hz' if s.get('wheel_rate') == '30' else ''))
    self.line((184, 874), (1872, 874), cd.LINE, 1)
    for i, (label, value, unit) in enumerate(cells):
        x = 184 + i * 337.6
        pad = 0 if i == 0 else 28
        if i:
            self.line((round(x), 875), (round(x), 1044), cd.LINE, 1)
        self.lbl(x + pad, 910, label, 19, cd.DIM)
        self.num(x + pad, 954, value.upper(), 46, cd.WHITE, 'l', unit=unit or None)


def _actions(self, dy):
    """The right-hand column: Recenter, Pause, wheel visibility and grip mode."""
    m, s = self.m, self.s
    if self.run and m.get('recenter_pending'):
        title, sub, action = 'CANCEL RECENTER', 'Keep the current wheel position', 'cancel_recenter'
    elif self.run:
        title, sub, action = 'RECENTER', 'Places the wheel where you are looking', 'recenter'
    else:
        title, sub, action = 'START CONTROLS', 'The wheel appears where you are looking', 'start'
    self.key((1432, 152 + dy, 1872, 372 + dy), None, action, prime=True, disabled=(not self.run and self.vr))
    self.fit(1652, 247 + dy, title, 58 if self.run else 50, cd.INK, 'title', .03, 400, 'c', minimum=30)
    self.text(1652, 296 + dy, sub, 19, '#2B3038', 'body', 0, 'c')
    paused = bool(m.get('paused'))
    self.key((1432, 396 + dy, 1872, 504 + dy), None, 'pause', warn=paused, disabled=not self.run)
    off = not self.run
    self.led(1465, 450 + dy, 'warn' if paused else 'go' if self.run else None, off)
    self.fit(1488, 450 + dy, 'RESUME OUTPUT' if paused else 'PAUSE', 28, cd.WHITE if paused else cd.SILVER, 'display', .07, 210, 'l', off)
    self.text(1846, 450 + dy, 'Output is neutral' if (paused or dy) else 'Output is live' if self.run else 'Controls are stopped', 17, cd.DIM, 'body', 0, 'r', off)
    self.lbl(1432, 538 + dy, 'Wheel in VR', 19, cd.DIM)
    visible = bool(s['wheel_visible'])
    self.selector((('SHOWN', None, 'set:wheel_visible:1', visible), ('HIDDEN', None, 'set:wheel_visible:0', not visible)), 559 + dy, 86, 1432, 440, 10, None)
    self.lbl(1432, 679 + dy, 'Grip', 19, cd.DIM)
    self.selector((('HOLD', None, 'set:mode:hold', s['mode'] == 'hold'), ('TOGGLE', None, 'set:mode:toggle', s['mode'] == 'toggle')), 700 + dy, 86, 1432, 440, 10, None)


def prewarm(max_angle=200, pause=0.0):
    """Build every live sprite once (steering ring pieces, pedal and angle numbers, pedal caps) so driving never hits a cold cache."""
    import time
    gauge_track()
    wheel_glow()
    pedal_caps()
    for side in (1, -1):
        for dash in range(DASHES):
            for step in range(1, STEPS + 1):
                gauge_dash(side, dash, step)
        if pause:
            time.sleep(pause)
    for value in range(0, 101):
        number_sprite('pedal', str(value))
    for degrees in range(0, int(max_angle) + 1):
        for sign in (('',) if degrees == 0 else ('+', '-')):
            number_sprite('angle', f'{sign}{degrees}')
        if pause and degrees % 20 == 0:
            time.sleep(pause)
    wheel_sprite()


def register():
    wl.PAGE_BUILDERS['drive'] = drive_new
    wl.LIVE_SPECS['drive'] = live_spec
    wl.PAGE_PREWARM.append(prewarm)
