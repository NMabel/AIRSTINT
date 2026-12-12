"""The Feel page of the 16:9 window (Feel.dc.html): how your hands become the game's wheel, and how the wheel pushes back.

Left: steering range, dead zone and the stepped settings. Right: the response curve with a live dot where your hands are now,
curve presets, and Compare to saved / Keep changes (the "saved" feel is how it was when the page was opened, or when Keep changes was last pressed).
Additional force and pedal controls are available from Setup.
"""
import math
from functools import lru_cache

from PIL import Image, ImageDraw

import carbon_dashboard as cd
import controls
import panel_ui
import window_layout as wl

PLOT = (1289, 222, 1815, 606)            # the plot's frame (x1, y1, x2, y2); its middle is the centre of the wheel
CENTRE = ((PLOT[0] + PLOT[2]) // 2, (PLOT[1] + PLOT[3]) // 2)
HALF_W, HALF_H = (PLOT[2] - PLOT[0]) // 2, (PLOT[3] - PLOT[1]) // 2
DEAD_PRESETS = (('NONE', 0.), ('3%', .03), ('5%', .05), ('10%', .10), ('20%', .20))
LOCKS = (270, 360, 450, 540, 900)
CURVES = (('LINEAR', 'linear'), ('SOFT CENTRE', 'soft'), ('SHARP', 'sharp'))
RANGE_SEGMENTS, DAMPING_SEGMENTS = 12, 10


def plot_point(hands, game):
    """Panel pixels for a hands position and a game position, both -1..1."""
    return CENTRE[0] + hands * HALF_W, CENTRE[1] - game * HALF_H


def curve_points(deadzone, curve, steps=120):
    return [plot_point(h, controls.response(h, deadzone, curve)) for h in (-1 + 2 * i / steps for i in range(steps + 1))]


def live_spec(model):
    """The moving dot on the plot (where your hands are now, and what the game gets), or None on any other page."""
    if model['ui']['page'] != 'feel':
        return None
    m, s = model, model['s']
    hands = max(-1., min(1., cd.shown_angle(m) / max(1., float(s['steering_range'])))) if m.get('run') else 0.
    game = controls.response(hands, float(s['deadzone']), s.get('steer_curve', 'linear'), s.get('curve_points'))
    x, y = plot_point(hands, game)
    return {'kind': 'feel', 'dot': (round(x * 2) / 2, round(y * 2) / 2)}


@lru_cache(maxsize=2)
def dot_sprite(ring=True):
    S, size = 4, 48
    sheet = Image.new('RGBA', (size * S, size * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(sheet)
    c = size * S / 2
    if ring:
        d.ellipse((c - 20 * S, c - 20 * S, c + 20 * S, c + 20 * S), outline=(241, 243, 246, 110), width=2 * S)
    d.ellipse((c - 12 * S, c - 12 * S, c + 12 * S, c + 12 * S), fill=cd.WHITE)
    return sheet.resize((size, size), Image.Resampling.LANCZOS)


def _dashed(draw, points, color, width, dash=10, gap=8):
    """A polyline drawn as dashes."""
    carried, on = 0.0, True
    for (x1, y1), (x2, y2) in zip(points, points[1:]):
        length = math.hypot(x2 - x1, y2 - y1)
        at = 0.0
        while at < length:
            run = min(length - at, (dash if on else gap) - carried)
            if on:
                draw.line((x1 + (x2 - x1) * at / length, y1 + (y2 - y1) * at / length, x1 + (x2 - x1) * (at + run) / length, y1 + (y2 - y1) * (at + run) / length), fill=color, width=width)
            at += run
            carried += run
            if carried >= (dash if on else gap) - 1e-9:
                on, carried = not on, 0.0


def _plot(self, compare):
    s = self.s
    self.chip((1232, 185, 1872, 664))
    if self.dry:
        return
    S = 3
    x0, y0, x1, y1 = 1232, 185, 1872, 664
    sheet = Image.new('RGBA', ((x1 - x0) * S, (y1 - y0) * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(sheet)

    def to_sheet(points):
        return [((x - x0) * S, (y - y0) * S) for x, y in points]
    frame = to_sheet([(PLOT[0], PLOT[1]), (PLOT[2], PLOT[1]), (PLOT[2], PLOT[3]), (PLOT[0], PLOT[3]), (PLOT[0], PLOT[1])])
    d.line(frame, fill='#262A31', width=S)
    _dashed(d, to_sheet([(PLOT[0], CENTRE[1]), (PLOT[2], CENTRE[1])]), '#3A404A', S, 6 * S, 6 * S)
    _dashed(d, to_sheet([(CENTRE[0], PLOT[1]), (CENTRE[0], PLOT[3])]), '#3A404A', S, 6 * S, 6 * S)
    if compare:
        base = compare
        _dashed(d, to_sheet(curve_points(float(base['deadzone']), base.get('steer_curve') or 'linear')), '#858D99', 3 * S, 10 * S, 8 * S)
    d.line(to_sheet(curve_points(float(s['deadzone']), s.get('steer_curve', 'linear'))), fill='#AEB7C4', width=4 * S, joint='curve')
    self.img.alpha_composite(sheet.resize((x1 - x0, y1 - y0), Image.Resampling.LANCZOS), (x0, y0))
    half = round(float(s['steering_range']))
    self.text(1293, 242, 'GAME', 19, cd.DIM, 'small', 1.5)
    self.text(1296, PLOT[3] + 20, f'−{half}', 19, cd.DIM, 'small', 1.5)
    self.text(1816, PLOT[3] + 20, f'+{half}', 19, cd.DIM, 'small', 1.5, 'r')
    self.text(1552, PLOT[3] + 20, 'HANDS', 19, cd.SILVER, 'small', 1.5, 'c')
    if compare:
        self.text(1768, PLOT[3] - 30, 'SAVED', 15, cd.DIM, 'small', 1.4, 'r')
    if self.layer == 'full':
        x, y = live_spec(self.m)['dot']
        dot = dot_sprite()
        self.img.alpha_composite(dot, (round(x - dot.width / 2), round(y - dot.height / 2)))


def _meter_row(self, x, y, w, label, shown, unit, lit, count, minus, plus, seg_action, disabled=False, hint=None, size=46):
    """label and number on top, then [-] stepped segments [+]. y is the top of the label line."""
    self.lbl(x, y + 22, label, 19, cd.DIM, dim=disabled)
    if hint:
        self.text(x + int(cd._width(label.upper(), 19, 'small', 19 * .16)) + 14, y + 22, hint, 16, cd.DIM, 'body', 0, 'l', disabled)
    self.num(x + w, y + 20, shown, size, cd.WHITE, 'r', unit=unit, dim=disabled)
    row = y + 52
    self.key((x, row, x + 76, row + 76), '−', minus, size=44, em=0, disabled=disabled)
    self.key((x + w - 76, row, x + w, row + 76), '+', plus, size=44, em=0, disabled=disabled)
    x0, x1 = x + 90, x + w - 90
    seg_w = (x1 - x0 - 4 * (count - 1)) / count
    for i in range(count):
        sx = x0 + i * (seg_w + 4)
        rect = (round(sx), row + 10, round(sx + seg_w + 4) if i < count - 1 else round(x1), row + 66)
        action = seg_action(i)
        if not disabled:
            self.hits.append((rect[0], rect[1], rect[2], rect[3], action))
        if self.dry:
            continue
        hover = (not disabled) and self.m.get('hovered') == action
        color = cd.WHITE if hover else (cd.SILVER if i < lit else '#1B1E23')
        self.d.rounded_rectangle((round(sx), row + 16, round(sx + seg_w), row + 60), radius=3, fill=cd._dim(color) if disabled else color)


def _stepped(self, x, y, w, label, name, shown, unit, hint=None, disabled=False, segments=None):
    """One of the app's stepped settings (panel_ui.METERS)."""
    key, low, high, step, count = panel_ui.meter_info(name)
    lit = panel_ui.meter_lit(name, float(self.s[key]))
    segments = segments or count
    _meter_row(self, x, y, w, label, shown, unit, round(lit * segments / count), segments,
               f'inc:{key}:-1', f'inc:{key}:1',
               lambda i: f'seg:{name}:{round((i + 1) * count / segments) - 1}', disabled, hint)


def feel_new(self):
    m, s, ui = self.m, self.s, self.ui
    forces = panel_ui.forces_on(s)
    half = float(s['steering_range'])
    lock = round(2 * half)
    # steering range
    lit = min(RANGE_SEGMENTS, round(lock / 90))
    _meter_row(self, 184, 152, 1008, 'Steering range, lock to lock', '', None, lit, RANGE_SEGMENTS, 'inc:steering_range:-1', 'inc:steering_range:1',
               lambda i: f'set:steering_range:{(i + 1) * 45:g}')
    self.num(1192, 178, str(lock), 58, cd.WHITE, 'r', unit='deg')
    self.selector(tuple((str(v), None, f'set:steering_range:{v / 2:g}', lock == v) for v in LOCKS), 306, 86, 184, 1008, 10, None)
    # dead zone
    self.lbl(184, 433, 'Centre dead zone', 19, cd.DIM)
    dead = round(float(s['deadzone']), 2)
    self.selector(tuple((name, None, f'set:deadzone:{value}', abs(dead - value) < .004) for name, value in DEAD_PRESETS), 453, 86, 184, 1008, 10, None)
    # the stepped settings
    smooth, inertia, vib = float(s['smoothing']), float(s['wheel_inertia']), float(s['ffb_strength'])
    _stepped(self, 184, 571, 484, 'Smoothing', 'smooth', f'{round(smooth * 100)}', '%',
             disabled=not panel_ui.key_enabled(s, 'smoothing'), segments=10)
    _stepped(self, 708, 571, 484, 'Inertia', 'weight', f'{round(inertia)}', '%', disabled=not panel_ui.key_enabled(s, 'wheel_inertia'))
    damping = float(s['wheel_damping'])
    _meter_row(self, 184, 731, 484, 'Damping', f'{round(damping / 30 * 100)}', '%', min(DAMPING_SEGMENTS, round(damping / 3)), DAMPING_SEGMENTS,
               'inc:wheel_damping:-1', 'inc:wheel_damping:1', lambda i: f'set:wheel_damping:{(i + 1) * 3}', disabled=not forces)
    _stepped(self, 708, 731, 484, 'Force feedback', 'vib', 'OFF' if vib <= 0 else f'{round(vib * 100)}',
             None if vib <= 0 else '%', segments=10)
    # the response curve
    base = ui.get('feel_base') if ui.get('feel_cmp') else None
    self.lbl(1232, 161, 'Live · hands to game', 19, cd.DIM)
    _plot(self, base)
    hint = 'The flat middle is your dead zone. The white dot is where your hands are now. The dashed line is your saved feel.'
    for index, line in enumerate(cd._wrap(hint, round(18 * self.text_scale), 'body', 640)):
        self.text(1232, 687 + index * 21, line, 18, cd.DIM)
    self.lbl(1232, 760, 'Curve', 19, cd.DIM)
    current = s.get('steer_curve', 'linear')
    self.selector(tuple((name, None, f'set:steer_curve:{value}', current == value) for name, value in CURVES), 780, 86, 1232, 640, 10, None, size=26)
    self.key((1232, 880, 1547, 956), 'COMPARE TO SAVED', 'feel:cmp', on=bool(ui.get('feel_cmp')), pip=True, size=24)
    self.key((1557, 880, 1872, 956), 'KEEP CHANGES', 'feel:keep', size=24)


def advanced_feel(self):
    s = self.s
    forces = panel_ui.forces_on(s)
    self.key((184, 136, 386, 212), 'BACK TO SETUP', 'setup:main', size=22)
    held = s['held_response']
    self.lbl(184, 270, 'Game forces', 19, cd.DIM)
    self.selector((('OFF', None, 'set:wheel_dynamics:0', not forces), ('ON', None, 'set:wheel_dynamics:1', forces)), 300, 86, 184, 484, 10, None, size=24)
    self.lbl(708, 270, 'While you hold the wheel', 19, cd.DIM)
    self.selector((('DIRECT HANDS', None, 'set:held_response:Direct hands', held == 'Direct hands'),
                   ('GAME RESISTANCE', None, 'set:held_response:Game resistance', held == 'Game resistance')), 300, 86, 708, 600, 10, None, size=22, disabled=not forces)
    reverse, swap = bool(s['reverse_force']), bool(s['swap_pedals'])
    self.lbl(184, 452, 'Force direction', 19, cd.DIM, dim=not forces)
    self.selector((('NORMAL', None, 'set:reverse_force:0', not reverse), ('REVERSED', None, 'set:reverse_force:1', reverse)), 482, 86, 184, 484, 10, None, size=22, disabled=not forces)
    self.lbl(708, 452, 'Pedals', 19, cd.DIM)
    self.key((708, 482, 1308, 568), 'SWAP BRAKE / THROTTLE', 'tog:swap_pedals', on=swap, pip=True, size=22)
    _stepped(self, 184, 630, 484, 'Resistance', 'resist', f"{round(float(s['resistance_strength']) * 100)}", '%',
             'Game resistance only', not panel_ui.key_enabled(s, 'resistance_strength'))


def register():
    wl.PAGE_BUILDERS['feel'] = feel_new
    wl.LIVE_SPECS['feel'] = live_spec
