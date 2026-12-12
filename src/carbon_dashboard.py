"""AIRSTINT panel artwork (Carbon Dash). One 1600 x 1000 surface, drawn for both the SteamVR
dashboard and the desktop window, so the two places can never look different.

Everything on the panel is placed by Panel methods that draw AND register the hit target in one
go, so what you see is exactly what the laser or mouse can press. Layout numbers come from the
approved prototype (design/vr-dashboard/v3-one-layout).
"""
from functools import lru_cache
from pathlib import Path
import math
import os
import sys

from PIL import Image, ImageDraw, ImageFilter, ImageFont

import panel_ui
import input_sources
import input_map
import assign_page
import controller_outline
import controller_art

WIDTH, HEIGHT = 1920, 1080          # the one panel surface: the desktop window and the headset both show it (16:9, see window_layout.py)
BG = '#040506'
K1, K2, K3, K4 = '#0A0B0D', '#111317', '#191C21', '#23272E'
LINE, LINE2 = '#262A31', '#3A404A'
DIM, SILVER, WHITE = '#7E8692', '#AEB7C4', '#F1F3F6'
GO, WARN, STOP = '#3CDB82', '#FFB224', '#FF5247'
INK = '#08090B'

NAV = (('drive', 'DRIVE'), ('wheel', 'WHEEL'), ('feel', 'FEEL'), ('buttons', 'BUTTONS'), ('setup', 'SETUP'))
TITLES = {'drive': 'DRIVE', 'wheel': 'WHEEL', 'feel': 'FEEL', 'buttons': 'INPUTS', 'setup': 'SETUP'}


# ----- assets and text -----------------------------------------------------------------------

def _root():
    return Path(getattr(sys, '_MEIPASS', None) or Path(__file__).resolve().parent.parent)


@lru_cache(maxsize=1)
def _assets():
    root = _root() / 'assets' / 'branding' / 'airstint'
    found = {}
    for name, filename in (('badge', 'app-icon.png'), ('wordmark', 'wordmark-white.png'), ('wheel', 'centerline-white.png')):
        try:
            with Image.open(root / filename) as img:
                found[name] = img.convert('RGBA')
        except OSError:
            found[name] = None
    return found


@lru_cache(maxsize=96)
def _font(size, kind='body'):
    package_fonts = _root() / 'assets' / 'fonts'
    embedded = {
        'display': 'BarlowCondensed-SemiBold.woff2',
        'title': 'BarlowCondensed-BoldItalic.woff2',
        'body': 'Barlow-Regular.woff2',
        'small': 'BarlowSemiCondensed-SemiBold.woff2',
    }.get(kind, 'Barlow-Regular.woff2')
    try:
        return ImageFont.truetype(str(package_fonts / embedded), size)
    except OSError:
        pass
    fonts_dir = Path(os.environ.get('WINDIR', r'C:\Windows')) / 'Fonts'
    candidates = {
        'display': ('ARIALN.TTF', 'arial.ttf', 'segoeui.ttf'),
        'title': ('ARIALN.TTF', 'arial.ttf', 'segoeui.ttf'),
        'body': ('arial.ttf', 'segoeui.ttf', 'arialn.ttf'),
        'small': ('ARIALN.TTF', 'arial.ttf', 'segoeui.ttf'),
    }.get(kind, ('arial.ttf',))
    for name in candidates:
        try:
            return ImageFont.truetype(str(fonts_dir / name), size)
        except OSError:
            try:
                return ImageFont.truetype(name, size)
            except OSError:
                pass
    return ImageFont.load_default()


@lru_cache(maxsize=3072)
def _text_raster(text, size, fill, kind, spacing, fraction_x, fraction_y):
    """Pre-rendered labels, anchored left-middle, so live redraws never rasterize glyphs."""
    font = _font(size, kind)
    padding = 2
    if spacing and text:
        scratch = ImageDraw.Draw(Image.new('RGBA', (1, 1), (0, 0, 0, 0)))
        widths = [scratch.textlength(char, font=font) for char in text]
        positions, cursor = [], 0.0
        left = top = float('inf')
        right = bottom = float('-inf')
        for char, width in zip(text, widths):
            bounds = font.getbbox(char, anchor='lm')
            positions.append((char, cursor))
            left = min(left, cursor + bounds[0])
            top = min(top, bounds[1])
            right = max(right, cursor + bounds[2])
            bottom = max(bottom, bounds[3])
            cursor += width + spacing
        base_left, base_top = math.floor(left), math.floor(top)
        bitmap = Image.new('RGBA', (max(1, math.ceil(right) - base_left + padding * 2),
                                    max(1, math.ceil(bottom) - base_top + padding * 2)), (0, 0, 0, 0))
        draw = ImageDraw.Draw(bitmap)
        for char, x in positions:
            draw.text((padding + x - base_left + fraction_x, padding - base_top + fraction_y), char,
                      font=font, fill=fill, anchor='lm')
        return bitmap, (base_left - padding, base_top - padding)
    left, top, right, bottom = font.getbbox(text, anchor='lm')
    bitmap = Image.new('RGBA', (max(1, right - left + padding * 2), max(1, bottom - top + padding * 2)), (0, 0, 0, 0))
    ImageDraw.Draw(bitmap).text((padding - left + fraction_x, padding - top + fraction_y), text, font=font,
                                fill=fill, anchor='lm')
    return bitmap, (left - padding, top - padding)


@lru_cache(maxsize=4096)
def _text_length(text, size, kind):
    return _font(size, kind).getlength(text)


def _width(text, size, kind='body', spacing=0.0):
    text = str(text)
    if not text:
        return 0.0
    return _text_length(text, int(size), kind) + spacing * (len(text) - 1)


def _text(image, x, y, text, size=21, fill=WHITE, kind='body', spacing=0.0, align='l'):
    """Draw text vertically centred on y. align is l, c or r relative to x."""
    text = str(text)
    if not text:
        return
    width = _width(text, size, kind, spacing)
    x = x - width * {'l': 0, 'c': .5, 'r': 1}[align]
    ox, oy = math.floor(x), math.floor(y)
    bitmap, offset = _text_raster(text, int(size), fill, kind, round(spacing, 2),
                                  round(x - ox, 2), round(y - oy, 2))
    image.alpha_composite(bitmap, (ox + offset[0], oy + offset[1]))


def _wrap(text, size, kind, max_width, spacing=0.0):
    lines, line = [], ''
    for word in str(text).split():
        trial = (line + ' ' + word).strip()
        if line and _width(trial, size, kind, spacing) > max_width:
            lines.append(line)
            line = word
        else:
            line = trial
    if line:
        lines.append(line)
    return lines


def _mix(color, other, amount):
    def rgb(value):
        value = value.lstrip('#')
        return tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))
    a, b = rgb(color), rgb(other)
    return '#%02X%02X%02X' % tuple(round(a[i] * (1 - amount) + b[i] * amount) for i in range(3))


def _dim(color):
    """The prototype fades disabled controls to 32 % opacity over the panel."""
    return _mix(color, '#08090B', .68)


@lru_cache(maxsize=16)
def _asset_variant(name, width, height, mode='resize'):
    asset = _assets().get(name)
    if asset is None:
        return None
    if mode == 'contain':
        result = asset.copy()
        result.thumbnail((width, height), Image.Resampling.LANCZOS)
        return result
    return asset.resize((width, height), Image.Resampling.LANCZOS)


# ----- cached sprites ---------------------------------------------------------------------------

@lru_cache(maxsize=3)
def _background(size=(WIDTH, HEIGHT), rail=136):
    """The window's dark gradient, with the page rail down the left (rail = its width; 0 for none)."""
    width, height = size
    image = Image.linear_gradient('L').resize((width, height))
    top, bottom = Image.new('RGBA', (width, height), '#0E0F12'), Image.new('RGBA', (width, height), '#08090B')
    image = Image.composite(bottom, top, image)
    if rail:
        draw = ImageDraw.Draw(image)
        draw.rectangle((0, 0, rail, height), fill='#060708')
        draw.line((rail - 1, 0, rail - 1, height), fill=LINE, width=2 if rail > 200 else 1)
    return image


def _gradient(w, h, top, bottom):
    mask = Image.linear_gradient('L').resize((w, h))
    return Image.composite(Image.new('RGBA', (w, h), bottom), Image.new('RGBA', (w, h), top), mask)


_FACES = {  # style -> (top, bottom, border, border width)
    'key': ('#1F2228', '#15171B', '#30353D', 1.5),
    'on': ('#343840', '#22252B', '#69717D', 1.5),
    'prime': ('#F7F8FA', '#C2C8D1', '#FFFFFF', 1.5),
    'warn': ('#3A2E14', '#241C0C', WARN, 1.5),
    'flat': (BG, BG, LINE, 1.0),
}
KEY_PAD = 9


@lru_cache(maxsize=900)
def _face(w, h, style, hover, pressed, dim, pip, ring, radius):
    """A raised key (or an inset readout) with its hard shadow, at 3x then reduced for clean edges."""
    S, pad = 3, KEY_PAD
    top, bottom, border, bw = _FACES['key' if style == 'pick' else style]
    if style == 'pick':
        border = WHITE
    if hover and style in ('key', 'on'):
        border = '#9AA2AE'
    if hover and style == 'prime':
        top, bottom = '#FFFFFF', '#DADFE6'
    if dim:
        top, bottom, border = _dim(top), _dim(bottom), _dim(border)
    sheet = Image.new('RGBA', ((w + 2 * pad) * S, (h + 2 * pad + 4) * S), (0, 0, 0, 0))
    draw = ImageDraw.Draw(sheet)
    raised = style != 'flat'
    shift = 2 if pressed else 0
    box = (pad * S, (pad + shift) * S, (pad + w) * S - 1, (pad + shift + h) * S - 1)
    if ring:
        draw.rounded_rectangle((box[0] - 4 * S, box[1] - 4 * S, box[2] + 4 * S, box[3] + 4 * S),
                               radius=(radius + 4) * S, outline=(241, 243, 246, 78), width=4 * S)
    if raised:
        depth = 1 if pressed else 3
        draw.rounded_rectangle((box[0], box[1] + depth * S, box[2], box[3] + depth * S), radius=radius * S,
                               fill=(0, 0, 0, 255))
    inner_w, inner_h = box[2] - box[0] + 1, box[3] - box[1] + 1
    face = _gradient(inner_w, inner_h, top, bottom)
    mask = Image.new('L', (inner_w, inner_h), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, inner_w - 1, inner_h - 1), radius=radius * S, fill=255)
    sheet.paste(face, (box[0], box[1]), mask)
    if raised:
        draw.line((box[0] + radius * S, box[1] + 2, box[2] - radius * S, box[1] + 2), fill=(255, 255, 255, 22 if not dim else 8),
                  width=S)
    else:
        draw.rounded_rectangle((box[0] + S, box[1] + S, box[2] - S, box[1] + 3 * S), radius=radius * S,
                               fill=(0, 0, 0, 70))
    draw.rounded_rectangle(box, radius=radius * S, outline=border, width=max(1, round(bw * S)))
    if pip:
        cx, cy = box[2] - int(15.5 * S), box[1] + int(15.5 * S)
        if pip == 2 and not dim:
            glow = Image.new('RGBA', sheet.size, (0, 0, 0, 0))
            ImageDraw.Draw(glow).ellipse((cx - 8 * S, cy - 8 * S, cx + 8 * S, cy + 8 * S), fill=(241, 243, 246, 190))
            sheet.alpha_composite(glow.filter(ImageFilter.GaussianBlur(3.2 * S)))
        color = (WHITE if pip == 2 else '#2A2E35')
        draw.ellipse((cx - int(4.5 * S), cy - int(4.5 * S), cx + int(4.5 * S), cy + int(4.5 * S)),
                     fill=_dim(color) if dim else color)
    return sheet.reduce(S)


@lru_cache(maxsize=24)
def _led(state, dim):
    S, size = 4, 12
    pad = 10
    sheet = Image.new('RGBA', ((size + 2 * pad) * S, (size + 2 * pad) * S), (0, 0, 0, 0))
    color = {'go': GO, 'warn': WARN, 'stop': STOP}.get(state)
    c = (size + 2 * pad) * S // 2
    r = size * S // 2
    if color is None:
        ImageDraw.Draw(sheet).ellipse((c - r, c - r, c + r, c + r), fill='#262A31')
    else:
        glow = Image.new('RGBA', sheet.size, (0, 0, 0, 0))
        ImageDraw.Draw(glow).ellipse((c - r - S * 2, c - r - S * 2, c + r + S * 2, c + r + S * 2), fill=color + 'C0')
        sheet.alpha_composite(glow.filter(ImageFilter.GaussianBlur(4.5 * S)))
        ImageDraw.Draw(sheet).ellipse((c - r, c - r, c + r, c + r), fill=_dim(color) if dim else color)
    return sheet.reduce(S)


AMBER, RED = WARN, STOP


def _hand(draw, S, x, y, width, color, points=None):
    """Round-capped line for the side-view sketches."""
    r = width / 2
    seq = points
    draw.line([(px * S, py * S) for px, py in seq], fill=color, width=int(width * S), joint='curve')
    for px, py in (seq[0], seq[-1]) + tuple(seq[1:-1]):
        draw.ellipse(((px - r) * S, (py - r) * S, (px + r) * S, (py + r) * S), fill=color)


def _dashed(draw, S, p0, p1, dash, gap, color, width):
    length = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
    if length <= 0:
        return
    dx, dy = (p1[0] - p0[0]) / length, (p1[1] - p0[1]) / length
    at = 0.0
    while at < length:
        end = min(length, at + dash)
        draw.line(((p0[0] + dx * at) * S, (p0[1] + dy * at) * S, (p0[0] + dx * end) * S, (p0[1] + dy * end) * S),
                  fill=color, width=max(1, int(width * S)))
        at += dash + gap


def _spaced(draw, S, x, y, text, size, kind, color, spacing, align='l'):
    font = _font(int(size * S), kind)
    widths = [draw.textlength(ch, font=font) for ch in text]
    total = sum(widths) + spacing * S * max(0, len(text) - 1)
    cursor = x * S - total * {'l': 0, 'c': .5, 'r': 1}[align]
    for ch, width in zip(text, widths):
        draw.text((cursor, y * S), ch, font=font, fill=color, anchor='ls')
        cursor += width + spacing * S


@lru_cache(maxsize=12)
def _side_view(size_cm, y_cm, z_cm, tilt):
    """Your seat, your arms and the wheel from the side, 580 x 440 units drawn into 543 x 412."""
    S = 3
    sheet = Image.new('RGBA', (580 * S, 440 * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(sheet)
    s, hx, hy = 3.5, 372, 206
    cx, cy, half = hx - z_cm * s, hy - y_cm * s, size_cm * s / 2
    d.line((24 * S, 404 * S, 556 * S, 404 * S), fill=LINE, width=int(1.5 * S))
    _hand(d, S, 0, 0, 30, '#14161A', ((106, 136), (96, 332)))
    _hand(d, S, 0, 0, 26, '#14161A', ((96, 352), (300, 352)))
    d.rectangle((144 * S, 364 * S, 156 * S, 402 * S), fill='#14161A')
    d.rectangle((256 * S, 364 * S, 268 * S, 402 * S), fill='#14161A')
    _hand(d, S, 0, 0, 46, '#22262D', ((166, 166), (148, 304)))
    _hand(d, S, 0, 0, 40, '#22262D', ((150, 318), (296, 328)))
    _hand(d, S, 0, 0, 30, '#22262D', ((296, 328), (352, 396)))
    ex, ey = (184 + cx) / 2 - 8, (186 + cy) / 2 + 34
    _hand(d, S, 0, 0, 19, '#343942', ((184, 186), (ex, ey), (cx, cy)))
    d.ellipse((138 * S, 70 * S, 206 * S, 138 * S), fill='#22262D')
    d.rounded_rectangle((184 * S, 86 * S, 230 * S, 118 * S), radius=8 * S, fill=SILVER)
    _dashed(d, S, (236, 102), (548, 102), 3, 8, LINE2, 1.5)
    _dashed(d, S, (hx, hy - half), (hx, hy + half), 5, 6, '#59606B', 2)
    d.line(((hx - 9) * S, hy * S, (hx + 9) * S, hy * S), fill=DIM, width=2 * S)
    d.line((hx * S, (hy - 9) * S, hx * S, (hy + 9) * S), fill=DIM, width=2 * S)
    theta = math.radians(-tilt)
    top = (cx + half * math.sin(theta), cy - half * math.cos(theta))
    bottom = (cx - half * math.sin(theta), cy + half * math.cos(theta))
    _hand(d, S, 0, 0, 13, WHITE, (top, bottom))
    lx = max(cx, hx) + (112 if y_cm != 0 else 40)
    _spaced(d, S, lx, cy - 6, 'Ø %g CM' % size_cm, 30, 'display', WHITE, .9)
    _spaced(d, S, lx, cy + 22, 'UPRIGHT' if tilt == 0 else 'TILT %g°' % abs(tilt), 17, 'small', DIM, 1.4)
    if y_cm != 0:
        dx = max(cx, hx) + 34
        for seg in ((dx, hy, dx, cy), (dx - 7, hy, dx + 7, hy), (dx - 7, cy, dx + 7, cy)):
            d.line([v * S for v in seg], fill=SILVER, width=int(1.5 * S))
        _spaced(d, S, dx + 12, (hy + cy) / 2 + 6, '%g CM' % abs(y_cm), 17, 'small', SILVER, 1.4)
    if z_cm != 0:
        dy = max(cy, hy) + half + 26
        for seg in ((hx, dy, cx, dy), (hx, dy - 7, hx, dy + 7), (cx, dy - 7, cx, dy + 7)):
            d.line([v * S for v in seg], fill=SILVER, width=int(1.5 * S))
        _spaced(d, S, (hx + cx) / 2, dy + 26, '%g CM' % abs(z_cm), 17, 'small', SILVER, 1.4, 'c')
    return sheet.reduce(S).resize((543, 412), Image.Resampling.LANCZOS)


@lru_cache(maxsize=12)
@lru_cache(maxsize=1)
def _builtin_preview():
    from wheel_mesh import render_wheel
    return render_wheel(0, 272)


def _front_view(size_cm, x_cm, y_cm):
    S = 3
    sheet = Image.new('RGBA', (580 * S, 300 * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(sheet)
    f, ox, oy = 3.5, 250, 112
    wx, wy, r = ox + x_cm * f, oy - y_cm * f, size_cm * f / 2
    d.line(((ox - 210) * S, oy * S, (ox + 84) * S, oy * S), fill='#1E2126', width=int(1.5 * S))
    d.line((ox * S, (oy - 100) * S, ox * S, (oy + 180) * S), fill='#1E2126', width=int(1.5 * S))
    wheel = _assets().get('wheel')
    if wheel is not None and r >= 2:
        side = max(2, int(round(2 * r * S)))
        art = wheel.resize((side, side), Image.Resampling.LANCZOS)
        sheet.paste(art, (int(round((wx - r) * S)), int(round((wy - r) * S))), art)
    for k, name in ((-1, 'L'), (1, 'R')):
        hx = ox + k * 65
        d.ellipse(((hx - 16) * S, (oy - 16) * S, (hx + 16) * S, (oy + 16) * S), fill='#0A0B0D')
        for step in range(0, 360, 30):
            d.arc(((hx - 16) * S, (oy - 16) * S, (hx + 16) * S, (oy + 16) * S), start=step, end=step + 18, fill=SILVER, width=int(1.6 * S))
        _spaced(d, S, hx, oy + 6, name, 17, 'small', SILVER, 1.4, 'c')
    d.line(((ox + 92) * S, oy * S, (ox + 186) * S, oy * S), fill='#59606B', width=int(1.5 * S))
    _spaced(d, S, ox + 196, oy - 4, 'YOUR HANDS AT', 17, 'small', DIM, 1.4)
    _spaced(d, S, ox + 196, oy + 18, 'CALIBRATION', 17, 'small', DIM, 1.4)
    return sheet.reduce(S).resize((543, 281), Image.Resampling.LANCZOS)


@lru_cache(maxsize=24)
def _spiral(lock):
    """Little picture of how far the wheel turns lock to lock."""
    S, c = 3, 65
    sheet = Image.new('RGBA', (130 * S, 130 * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(sheet)
    d.ellipse(((c - 62) * S, (c - 62) * S, (c + 62) * S, (c + 62) * S), fill=BG, outline=LINE, width=int(1.5 * S))
    d.line((c * S, 3 * S, c * S, 15 * S), fill=SILVER, width=4 * S)
    half = lock / 2.0
    points, a = [], -half
    while a <= half + 1e-9:
        r = 24 + ((a + half) / lock) * 30
        points.append(((c + r * math.sin(math.radians(a))) * S, (c - r * math.cos(math.radians(a))) * S))
        a += 5
    if len(points) > 1:
        d.line(points, fill=SILVER, width=int(3.2 * S), joint='curve')
    for px, py in (points[0], points[-1]):
        d.ellipse((px - 4.5 * S, py - 4.5 * S, px + 4.5 * S, py + 4.5 * S), fill=WHITE)
    d.ellipse(((c - 5) * S, (c - 5) * S, (c + 5) * S, (c + 5) * S), fill='#59606B')
    return sheet.reduce(S).resize((126, 126), Image.Resampling.LANCZOS)


@lru_cache(maxsize=16)
def _controllers(hot):
    """The two controllers, 628 x 590 units. The part named in hot is lit white."""
    S = 2
    sheet = Image.new('RGBA', (628 * S, 590 * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(sheet)

    def ellipse(box, fill, outline, width=1.6):
        d.ellipse([v * S for v in box], fill=fill, outline=outline, width=max(1, int(width * S)))

    def rrect(box, radius, fill, outline, width=1.6):
        d.rounded_rectangle([v * S for v in box], radius=radius * S, fill=fill, outline=outline, width=max(1, int(width * S)))

    for side, ox in (('l', 8), ('r', 320)):
        m = -1 if side == 'l' else 1
        X = lambda x, ox=ox, m=m: ox + 150 + m * (x - 150)
        # strap: a cubic curve drawn as a polyline
        p = [(X(236), 150), (X(304), 250), (X(296), 430), (X(196), 520)]
        pts = []
        for i in range(41):
            t = i / 40
            a = (1 - t) ** 3
            b = 3 * (1 - t) ** 2 * t
            c = 3 * (1 - t) * t ** 2
            e = t ** 3
            pts.append((a * p[0][0] + b * p[1][0] + c * p[2][0] + e * p[3][0], a * p[0][1] + b * p[1][1] + c * p[2][1] + e * p[3][1]))
        _hand(d, S, 0, 0, 14, LINE, tuple(pts))
        rrect((X(150) - 50, 250, X(150) + 50, 540), 46, '#14161A', '#59606B')
        on = hot == side + '_trig'
        rrect((X(140) - 44, 30, X(140) + 44, 100), 20, WHITE if on else '#090A0C', WHITE if on else '#59606B')
        rrect((X(140) - 108, 68, X(140) + 108, 300), 84, '#14161A', '#59606B')
        parts = (('stick', 88, 150, 36, 36, ''), ('pad', 150, 200, 23, 48, ''), ('b', 204, 140, 21, 21, 'B'), ('a', 212, 196, 21, 21, 'A'))
        for name, px, py, rx, ry, label in parts:
            lit = hot == side + '_' + name
            ellipse((X(px) - rx, py - ry, X(px) + rx, py + ry), WHITE if lit else '#090A0C', WHITE if lit else '#59606B')
            if label:
                font = _font(17 * S, 'small')
                d.text((X(px) * S, py * S), label, font=font, fill=INK if lit else SILVER, anchor='mm')
            if name == 'stick':
                ellipse((X(88) - 21, 129, X(88) + 21, 171), '#22262D', '#22262D', 0)
        font = _font(17 * S, 'small')
        d.text((X(140) * S, 52 * S), 'TRIGGER', font=font, fill=INK if on else SILVER, anchor='mm')
        ellipse((X(150) - 7, 265, X(150) + 7, 279), '#090A0C', LINE2, 1.5)
        for k in range(0, 360, 18):
            pass
        rrect((X(150) - 40, 330, X(150) + 40, 500), 36, None, LINE2, 1.5)
        d.text((X(150) * S, 415 * S), 'GRIP', font=font, fill='#59606B', anchor='mm')
        d.text((X(150) * S, 566 * S), 'LEFT' if side == 'l' else 'RIGHT', font=font, fill=DIM, anchor='mm')
    return sheet.reduce(S)


# ----- Buttons > Assign (version 5 of the design) ------------------------------------------------

_SPOT = {   # state -> (fill, outline, dashed, width)
    'idle': ('#0A0B0D', '#59606B', False, 2), 'set': ('#232830', '#9AA3B0', False, 2), 'empty': ('#0A0B0D', WARN, True, 2),
    'cand': ('#0A0B0D', WHITE, True, 2), 'sel': (WHITE, WHITE, False, 2), 'link': ('#232830', WHITE, False, 4),
    'fixed': ('#0B0C0E', '#2E333B', True, 2), 'res': ('#201A0C', WARN, True, 2), 'hover': ('#232830', WHITE, False, 3)}


@lru_cache(maxsize=96)
def _spot_sprite(rx, ry, state):
    """A round (or oval) hotspot, anti-aliased, with a dashed edge for states that mean 'not yet' or 'not available'."""
    S, pad = 3, 4
    fill, outline, dashed, width = _SPOT[state]
    sheet = Image.new('RGBA', ((2 * rx + 2 * pad) * S, (2 * ry + 2 * pad) * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(sheet)
    box = (pad * S, pad * S, (pad + 2 * rx) * S, (pad + 2 * ry) * S)
    d.ellipse(box, fill=fill)
    if dashed:
        count = max(8, int(math.pi * (rx + ry) / 9))
        for i in range(count):
            start = i * 360 / count
            d.arc(box, start, start + 360 / count * .55, fill=outline, width=width * S)
    else:
        d.ellipse(box, outline=outline, width=width * S)
    return sheet.reduce(S)


_PICTURE = {}


def _wheel_picture(picture, size):
    """The wheel's front picture at the size the page shows it (one is kept: the wheel on show)."""
    if _PICTURE.get('key') != (id(picture), size):
        _PICTURE.update(key=(id(picture), size), image=picture.resize((size, size), Image.Resampling.LANCZOS).convert('RGBA'))
    return _PICTURE['image']


CTL_X0, CTL_Y0, CTL_SCALE = 930, 290, 1.1            # the two controllers' sheet (548 x 336 units) placed on the panel


def _ctl_point(side, x, y):
    """A point of the controller drawing (units of the design mock: left is mirrored) on the panel."""
    X = 316 - x if side == 'left' else 312 + x
    return CTL_X0 + (X - 40) * CTL_SCALE, CTL_Y0 + y * CTL_SCALE


CTL_PARTS = {'trigger': (140, 24, 50, 15), 'curl': (84, 250, 36, 14), 'tight': (216, 262, 32, 14), 'grip': (150, 288, 58, 13), 'stick': (86, 168, 44, 44), 'slide': (154, 158, 24, 13), 'pad': (150, 222, 28, 46), 'b': (208, 150, 26, 26), 'a': (218, 218, 26, 26)}


OUTLINE_W = 384                                       # pixels across one controller drawing on the Assign page
_OUT_ORIGIN = {'left': (752, 262), 'right': (1168, 262)}
_SCALED = {}
OUT_W_REAL = 296                                      # the width of one real controller picture (controller_model.OUT_W)
_REAL_ORIGIN = {'left': (934, 262), 'right': (1250, 262)}


def _scaled(image, width):
    """A drawing at the width the page shows it (the last one used is kept)."""
    key = (id(image), width)
    if _SCALED.get('key') != key:
        _SCALED.update(key=key, image=image.resize((width, round(image.height * width / image.width)), Image.Resampling.LANCZOS))
    return _SCALED['image']


def _shape_style(state, hovered):
    """(fill, line, line width, text colour) for a pressable shape on the controller drawing."""
    if state == 'sel':
        return (255, 255, 255, 205), (255, 255, 255, 255), 2, INK
    if state == 'link':
        style = ((255, 178, 36, 60), (255, 178, 36, 235), 2, WHITE)
    elif state in ('set', 'res'):
        style = ((60, 219, 130, 52), (60, 219, 130, 215), 2, WHITE)
    elif state == 'fixed':
        return None, (120, 128, 140, 110), 1, '#59606B'
    elif state == 'cand':
        style = ((255, 255, 255, 9), (174, 183, 196, 120), 1, SILVER)
    else:
        style = (None, None, 1, SILVER)
    if hovered:
        return (255, 255, 255, 85 if state in ('idle', 'cand') else 105), (255, 255, 255, 255), 2, WHITE
    return style


def _real_layout(picture, origin):
    """Where each pressable spot goes on the real controller picture: {part: (x, y, half width, half height)} in panel pixels.
    The face parts sit on the model's own parts (a little larger than they are so they can be hit); the pull, grip and finger spots go down the handle."""
    ox, oy = origin
    spots, k = picture['spots'], picture['scale']
    out = {}
    for part, (half_w, half_h) in (('stick', (.0068, .0068)), ('pad', (.0085, .0145)), ('a', (.005, .005)), ('b', (.005, .005))):
        x, y = spots[part]
        out[part] = (ox + x, oy + y, max(13.0, half_w * k), max(13.0, half_h * k))
    px, py, prx, pry = out['pad']
    out['slide'] = (px, py - pry - 14, 28.0, 12.0)
    for part in ('trigger', 'grip', 'curl', 'tight'):
        x, y = spots[part]
        out[part] = (ox + x, oy + y, 52.0, 15.0)
    return out


@lru_cache(maxsize=1)
def _controller_sheet():
    """The static parts of the two controllers: body, trigger and grip (both fixed), and the LEFT / RIGHT names."""
    S = 2
    w, h = int(548 * CTL_SCALE) + 8, int(340 * CTL_SCALE) + 8
    sheet = Image.new('RGBA', (w * S, h * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(sheet)
    for side in ('left', 'right'):
        def P(x, y, side=side):
            px, py = _ctl_point(side, x, y)
            return (px - CTL_X0 + 4) * S, (py - CTL_Y0 + 4) * S
        a, b = P(150 - 108, 60), P(150 + 108, 312)
        box = (min(a[0], b[0]), a[1], max(a[0], b[0]), b[1])
        d.rounded_rectangle(box, radius=86 * CTL_SCALE * S, fill='#14161A', outline='#59606B', width=2 * S)
        a, b = P(140 - 50, 2), P(140 + 50, 68)
        d.rounded_rectangle((min(a[0], b[0]), a[1], max(a[0], b[0]), b[1]), radius=22 * CTL_SCALE * S, fill='#0B0C0E', outline='#2E333B', width=2 * S)
    return sheet.reduce(S)


def _assign_state(s, ui, controls):
    """Everything the Assign page needs to know, worked out once: the active profile, the chosen wheel control and slot, what uses what."""
    store = s.get('input_profiles') or input_map.new_store(None)
    profile = assign_page.active(store)
    layer = int(ui.get('layer') or 0)
    by_id = {c['id']: c for c in controls}
    wsel = by_id.get(ui.get('wsel'))
    slot = None
    if wsel:
        slot = ui.get('slot') if ui.get('slot') in wsel['slots'] else next((sl for sl in wsel['slots'] if not _slot_input(profile, layer, wsel, sl)), wsel['slots'][0])
    used = {key: (b['control'], b['slot']) if b.get('control') else (b['function'], 'fn') for key, b in profile['layers'][layer].items() if b.get('control') or b.get('function')}
    return {'store': store, 'profile': profile, 'layer': layer, 'by_id': by_id, 'wsel': wsel, 'slot': slot, 'used': used,
            'default': store.get('default') == profile['name'], 'mine': _slot_input(profile, layer, wsel, slot) if wsel else None}


def _slot_input(profile, layer, control, slot):
    """The input that sends a wheel control's slot (or carries a function) on a layer, or None."""
    if control['kind'] == 'function':
        return input_map.function_input(profile, layer, control['id'])
    return input_map.slot_input(profile, layer, control['id'], slot)


_SLOT_WORDS = {'press': 'Pressed', 'cw': 'Turn right', 'ccw': 'Turn left', 'push': 'Pushed in', 'up': 'Up', 'right': 'Right', 'down': 'Down', 'left': 'Left'}


def _shorten(text, width):
    """A label cut to what fits a key of this width (about 9 px a character at the small size)."""
    room = max(4, int(width / 9.5))
    return text if len(text) <= room else text[:room - 1] + '.'


# ----- model ------------------------------------------------------------------------------------

def default_model(**overrides):
    from_launcher = {'mode': 'hold', 'steering_range': 90., 'deadzone': .03, 'smoothing': .25, 'swap_pedals': False,
                     'wheel_visible': True, 'wheel_width': .52, 'wheel_opacity': 1., 'offset_x': 0., 'offset_y': 0.,
                     'offset_z': 0., 'tilt': 0., 'yaw': 0., 'wheel_dynamics': True, 'resistance_strength': .35, 'wheel_damping': 8.,
                     'ffb_strength': .25, 'reverse_force': False, 'held_response': 'Direct hands', 'wheel_inertia': 100., 'steer_curve': 'linear', 'curve_points': '0.333,0.333,0.667,0.667',
                     'spawn_distance': .55, 'spawn_drop': .35, 'input_mode': 'actions', 'wheel_output': False, 'gamepad': False,
                     'wheel_rate': 'full', 'panel_rate': 'full', 'desktop_rate': 'full', 'status_style': 'colour', 'desktop_text': 'normal',
                     'wheel_model': '', 'model_axis': 'auto', 'model_flip': False, 'model_roll': 0., 'wheel_3d': False, 'model_scale': 100., 'model_on': True, 'game_rev': False, 'wheel_shading': 'lit'}
    from_launcher['button_map'] = input_sources.default_button_map()
    model = {'s': from_launcher, 'ui': panel_ui.new_ui(), 'ctx': 'desk', 'run': False, 'paused': False,
             'tracking': (False, False), 'output': None, 'msg': '', 'angle': 0., 'throttle': 0., 'brake': 0.,
             'hovered': None, 'pressed': None, 'saved': True, 'slots': [], 'status': None}
    model.update(overrides)
    return model


def button_at(x, y, hits, flip=True):
    """Find the key under a point. SteamVR mouse coordinates start bottom-left, so flip them."""
    if flip:
        y = HEIGHT - y
    for hit in reversed(hits):
        x1, y1, x2, y2, action = hit[:5]
        if x1 <= x <= x2 and y1 <= y <= y2 and (len(hit) < 6 or hit[5] is None or controller_outline.inside(hit[5], x, y)):
            return action                                            # a hit may carry a shape (an ellipse or polygon) that the point must also be in
    return None


# ----- the panel --------------------------------------------------------------------------------

def desktop_text_scale(model):
    if model.get('ctx') == 'vr':
        return 1
    return {'large': 1.25, 'extra': 1.5}.get(model['s'].get('desktop_text'), 1)


class Panel:
    def __init__(self, model, dry=False, layer='full', size=None, hover_patches=None):
        # layer: 'full' draws everything; 'static' leaves out the live parts of the Drive page (see live_spec)
        # size: the surface to draw on. The default is the 16:9 layout (window_layout.py).
        self.m, self.dry, self.hits, self.layer = model, dry, [], layer
        self.hover_patches = hover_patches
        self.s, self.ui = model['s'], model['ui']
        self.vr = model.get('ctx') == 'vr'
        self.text_scale = desktop_text_scale(model)
        self.run = bool(model.get('run'))
        self.w, self.h = size or (WIDTH, HEIGHT)
        if not dry:
            self.img = _background((self.w, self.h), 136 if (self.w, self.h) == (WIDTH, HEIGHT) else 236).copy()
            self.d = ImageDraw.Draw(self.img)

    # primitives -----------------------------------------------------------------------------------

    def hit(self, rect, action, shape=None):
        if action:
            self.hits.append((rect[0], rect[1], rect[2], rect[3], action) + ((shape,) if shape else ()))

    def text(self, x, y, text, size=21, fill=WHITE, kind='body', sp=0.0, align='l', dim=False):
        self._draw_text(x, y, text, round(size * self.text_scale), fill, kind, sp, align, dim)

    def _draw_text(self, x, y, text, size, fill, kind, sp, align, dim):
        if not self.dry:
            _text(self.img, x, y, text, size, _dim(fill) if dim else fill, kind, sp, align)

    def lbl(self, x, y, text, size=19, fill=DIM, align='l', dim=False):
        self.text(x, y, str(text).upper(), size, fill, 'small', size * .16, align, dim)

    def fit(self, x, y, text, size, fill, kind='display', em=.07, max_width=None, align='c', dim=False, minimum=15):
        text = str(text)
        size = round(size * self.text_scale)
        while max_width and size > minimum and _width(text, size, kind, size * em) > max_width:
            size -= 1
        self._draw_text(x, y, text, size, fill, kind, size * em, align, dim)

    def num(self, x, y, value, size=46, fill=WHITE, align='l', unit=None, dim=False):
        value = str(value)
        size = round(size * self.text_scale)
        if unit:
            gap = size * .25
            unit_size = max(15, round(size * .34))
            total = _width(value, size, 'display', 0) + gap + _width(unit.upper(), unit_size, 'small', unit_size * .08)
            x -= total * {'l': 0, 'c': .5, 'r': 1}[align]
            self._draw_text(x, y, value, size, fill, 'display', 0, 'l', dim)
            self._draw_text(x + _width(value, size, 'display', 0) + gap, y + size * .12, unit.upper(), unit_size, DIM,
                            'small', unit_size * .08, 'l', dim)
        else:
            self._draw_text(x, y, value, size, fill, 'display', 0, align, dim)

    def led(self, x, y, state, dim=False):
        if not self.dry:
            if self.s.get('status_style') == 'shape' and state in ('go', 'warn', 'stop', None):
                color = {'go': GO, 'warn': WARN, 'stop': STOP, None: SILVER}[state]
                color = _dim(color) if dim else color
                if state == 'warn':
                    self.d.polygon(((x, y - 7), (x + 8, y + 7), (x - 8, y + 7)), fill=color)
                elif state == 'stop':
                    self.d.rectangle((x - 7, y - 7, x + 7, y + 7), fill=color)
                else:
                    self.d.ellipse((x - 7, y - 7, x + 7, y + 7), fill=color if state else None, outline=color, width=2)
                return
            sprite = _led(state, bool(dim))
            self.img.alpha_composite(sprite, (int(x - sprite.width / 2), int(y - sprite.height / 2)))

    def line(self, p0, p1, color=LINE, width=1):
        if not self.dry:
            self.d.line((p0, p1), fill=color, width=width)

    def chip(self, rect):
        if not self.dry:
            x1, y1, x2, y2 = rect
            self.img.alpha_composite(_face(x2 - x1, y2 - y1, 'flat', False, False, False, 0, False, 14), (x1 - KEY_PAD, y1 - KEY_PAD))

    def key(self, rect, label=None, action=None, *, on=False, prime=False, disabled=False, sub=None, size=28,
            pip=False, warn=False, pick=False, style=None, kind='display', em=.07, ink=None, label_color=None):
        x1, y1, x2, y2 = rect
        if action and not disabled:
            self.hits.append((x1, y1, x2, y2, action))
        if self.dry:
            return
        hover = bool(action) and not disabled and self.m.get('hovered') == action
        pressed = bool(action) and not disabled and self.m.get('pressed') == action
        face = style or ('prime' if prime else 'warn' if warn else 'pick' if pick else 'on' if on else 'key')
        sprite = _face(x2 - x1, y2 - y1, face, hover, pressed, bool(disabled), (2 if on else 1) if pip else 0,
                       bool(pick), 14)
        self.img.alpha_composite(sprite, (x1 - KEY_PAD, y1 - KEY_PAD))
        if label is None:
            return
        if prime:
            color = ink or INK
        elif label_color:
            color = label_color
        else:
            color = WHITE if (on or pick or hover or warn) else SILVER
        shift = 2 if pressed else 0
        cx, cy = (x1 + x2) / 2, (y1 + y2) / 2 + shift
        room = x2 - x1 - (44 if pip else 28)
        if sub:
            self.fit(cx, cy - 11, label, size, color, kind, em, room, dim=disabled)
            self.text(cx, cy + 17, str(sub).upper(), 16, DIM, 'small', 1.6, 'c', disabled)
        else:
            self.fit(cx, cy, label, size, color, kind, em, room, dim=disabled)

    def meter(self, name, x, w, head_y, row_y, label, small, shown, disabled=False):
        """Label and number on top, then  [-] [segments] [+]  underneath. No dragging anywhere."""
        key, low, high, step, count = panel_ui.meter_info(name)
        value = float(self.s[key])
        lit = panel_ui.meter_lit(name, value)
        self.lbl(x, head_y + 20, label, 19, DIM, dim=disabled)
        if small:
            self.text(x + _width(label.upper(), 19, 'small', 19 * .16) + 14, head_y + 20, small, 16, DIM, 'body', 0, 'l', disabled)
        self.num(x + w, head_y + 18, shown, 46, WHITE, 'r', dim=disabled)
        self.key((x, row_y, x + 76, row_y + 76), '−', f'inc:{key}:-1', disabled=disabled, size=44, em=0)
        self.key((x + w - 76, row_y, x + w, row_y + 76), '+', f'inc:{key}:1', disabled=disabled, size=44, em=0)
        x0, x1 = x + 90, x + w - 90
        seg_w = (x1 - x0 - 4 * (count - 1)) / count
        for i in range(count):
            sx = x0 + i * (seg_w + 4)
            rect = (round(sx), row_y + 10, round(sx + seg_w + 4) if i < count - 1 else round(x1), row_y + 66)
            action = f'seg:{name}:{i}'
            if not disabled:
                self.hits.append((rect[0], rect[1], rect[2], rect[3], action))
            if self.dry:
                continue
            hover = (not disabled) and self.m.get('hovered') == action
            color = WHITE if hover else (SILVER if i < lit else '#1B1E23')
            self.d.rounded_rectangle((round(sx), row_y + 16, round(sx + seg_w), row_y + 60), radius=3,
                                     fill=_dim(color) if disabled else color)

    def selector(self, items, y, h, x, w, gap, current, size=28, two=False, disabled=False, on_all=False):
        """A row of exclusive keys. items = [(label, sub, action, selected)]."""
        n = len(items)
        key_w = (w - gap * (n - 1)) / n
        for i, (label, sub, action, selected) in enumerate(items):
            kx = round(x + i * (key_w + gap))
            self.key((kx, y, round(x + i * (key_w + gap) + key_w), y + h), label, action, on=selected, pip=True,
                     sub=sub, size=size, disabled=disabled)

    # chrome ------------------------------------------------------------------------------------------

    # pages -------------------------------------------------------------------------------------------

    def build(self):
        page = self.ui['page']
        self.chrome_new()
        window_layout.PAGE_BUILDERS.get(page, window_layout.PAGE_BUILDERS['drive'])(self)
        return self

    # DRIVE
    def _source(self, action):
        """The control SteamVR has bound to an action, as text for a small label ('' when controls are not running)."""
        if not self.run:
            return ''
        where = (self.m.get('bound') or {}).get(action)
        return str(where).upper() if where else 'NOT BOUND'

    def _model_card(self):
        """The wheel shown in the headset: a preview, what it is, and how it is turned. The file itself is chosen on the desktop."""
        m, s = self.m, self.s
        self.lbl(276, 643, 'Wheel model', 19, DIM)
        controls = int(m.get('model_controls') or 0)
        self.key((560, 630, 650, 664), 'REV LIGHTS', 'tog:game_rev', on=bool(s.get('game_rev')), pip=True, size=13, sub=None, disabled=not controls)
        self.key((656, 630, 736, 664), 'ANIMATE', 'rig_demo', on=bool(m.get('rig_demo')), pip=True, size=14, sub=None, disabled=not controls)
        self.key((742, 630, 820, 664), 'SHADE ' + str(s.get('wheel_shading', 'lit')).upper(), 'cyc:wheel_shading', size=13, disabled=not (bool(s.get('model_on', True)) and bool(s.get('wheel_3d'))))
        preview = m.get('model_preview')
        title, detail, bad = m.get('model_status') or ('Built-in wheel', 'Choose your own .glb or .obj', False)
        custom = preview is not None
        self.chip((276, 676, 548, 948))
        if not self.dry:
            self.img.alpha_composite(preview if custom else _builtin_preview(), (276, 676))
        if custom:                           # look at the model in 3D on the desktop: turn it, play its parts (in the headset it points you there)
            self.key((286, 906, 430, 938), 'INSPECT 3D', 'inspect', size=15, em=.1)
        self.fit(572, 697, title, 22, WHITE, 'display', .05, 248, 'l')
        for n, line in enumerate(_wrap(str(detail), 17, 'body', 248)[:2]):
            self.text(572, 727 + n * 22, line, 17, RED if bad else DIM)
        self.key((572, 772, 742, 808), 'CHOOSE FILE', 'model', size=20)
        self.key((750, 772, 820, 808), 'RESET', 'model_clear', size=15, em=.1, disabled=not (custom or bad or s.get('wheel_model')))
        mine, three_d = bool(s.get('model_on', True)), bool(s.get('wheel_3d'))
        self.key((572, 811, 692, 847), 'MINE', 'tog:model_on', on=mine and custom, pip=True, size=19, sub=None, disabled=not custom)
        self.key((700, 811, 820, 847), '3D BETA', 'tog:wheel_3d', on=three_d and custom, pip=True, size=19, sub=None, disabled=not custom)
        self.key((572, 850, 690, 886), 'FLIP', 'tog:model_flip', on=bool(s.get('model_flip')), pip=True, size=19, disabled=not custom)
        self.key((698, 850, 820, 886), 'AXIS ' + str(s.get('model_axis', 'auto')).upper(), 'cyc:model_axis', size=17, disabled=not custom)
        for y, label, action in ((889, 'ROLL ' + f"{float(s.get('model_roll', 0.)):g}°", 'model_roll'), (928, 'SCALE ' + f"{round(float(s.get('model_scale', 100.)))}%", 'model_scale')):
            self.key((572, y, 622, y + 36), '−', f'inc:{action}:-1', size=28, em=0, disabled=not custom)
            self.key((770, y, 820, y + 36), '+', f'inc:{action}:1', size=28, em=0, disabled=not custom)
            self.text(696, y + 18, label, 18, WHITE if custom else DIM, 'display', .5, 'c')

    def _arrow(self, rect, direction, action):
        x1, y1, x2, y2 = rect
        hover = self.m.get('hovered') == action
        cx, cy = (x1 + x2) / 2, (y1 + y2) / 2 + (2 if self.m.get('pressed') == action else 0)
        color = WHITE if hover else SILVER
        sign = -1 if direction in ('left', 'up') else 1
        if direction in ('left', 'right'):
            tip, tail = (cx + sign * 15, cy), (cx - sign * 15, cy)
            heads = ((tip[0] - sign * 10, cy - 10), (tip[0] - sign * 10, cy + 10))
        else:
            tip, tail = (cx, cy + sign * 15), (cx, cy - sign * 15)
            heads = ((cx - 10, tip[1] - sign * 10), (cx + 10, tip[1] - sign * 10))
        self.d.line((tail, tip), fill=color, width=4)
        for head in heads:
            self.d.line((tip, head), fill=color, width=4)

    # BUTTONS
    def buttons_list(self, shared=False):
        """Every action SteamVR can bind, and what it sends to the game. Which physical control drives an
        action is chosen in SteamVR's own binding menu (the key at the bottom opens it)."""
        s, ui = self.s, self.ui
        bound = self.m.get('bound') or {}
        gamepad = bool(s.get('gamepad'))
        rows = input_sources.ROWS
        per_page = panel_ui.ROWS_PER_PAGE
        page = min(int(ui.get('grp', 0)), (len(rows) - 1) // per_page)
        shown = rows[page * per_page:(page + 1) * per_page]
        if not shared:
            self.lbl(276, 167, 'SteamVR actions · pick one to choose what it sends to the game', 19, DIM)
        top = 224 if shared else 197
        left, width = (184, 1688) if shared else (276, 1284)
        column = (width - 22) // 2
        self.selector([('CONTROLS · GEARS · 1-6', None, 'grp:0', page == 0), ('BUTTONS 7-16', None, 'grp:1', page == 1)],
                      top, 86, left, width, 10, None)
        for i, action in enumerate(shown):
            x = left if i < 6 else left + column + 22
            y = top + 106 + (i % 6) * 86
            rect = (x, y, x + column, y + 76)
            toggle = action in input_sources.INFO_ACTIONS
            entry = s['button_map'].get(action)
            selected = ui.get('pick') == action
            if toggle:
                self.chip(rect)
            else:
                self.key(rect, None, f'pick:{"" if selected else action}', pick=selected)
            if self.dry:
                continue
            if self.m.get('run'):
                where = bound.get(action)
                where_text = str(where).upper() if where else 'NOT BOUND'
                where_color = SILVER if where else DIM
            else:
                where_text, where_color = 'START CONTROLS TO SEE', DIM
            hovered = self.m.get('hovered') == f'pick:{action}'
            self.lbl(x + 21, y + 23, input_sources.label(action), 15, DIM)
            self.fit(x + 21, y + 53, where_text, 26, where_color if not toggle else DIM, 'display', .06, 330, 'l')
            if toggle:
                value = {input_sources.TOGGLE_ACTION: 'GRAB / RELEASE · TOGGLE MODE', input_sources.PLACE_ACTION: 'MOVE · TILT · CARRY',
                         'pedal_throttle': 'THROTTLE', 'pedal_brake': 'BRAKE'}.get(action, '')
            else:
                value = f'WHEEL {entry["wheel"]}' if entry['wheel'] else 'OFF'
                if gamepad and entry['gamepad'] != 'None':
                    value += f' · {entry["gamepad"].upper()}'
            self.fit(x + column - 21, y + 53, value, 26, DIM if toggle else (WHITE if selected or hovered else SILVER), 'display', .06, 250, 'r')
        footer = 904 if shared else 869
        self.line((left, footer - 20), (left + width, footer - 20), LINE, 1)
        picked = ui.get('pick')
        if not picked:
            for n, line in enumerate(_wrap("Bind any control to these in SteamVR, on either hand. Place wheel: hold on the wheel's side (9 or 3 o'clock) to move it and turn it to face you, on its top or bottom (12 or 6) to tilt it. Flip the pedals on the Wheel page.", 21, 'body', 900)[:3]):
                self.text(left, footer + 15 + n * 28, line, 21, DIM)
            self.key((left + width - 311, footer, left + width, footer + 84), 'STEAMVR BINDINGS', 'bindings', disabled=not self.run, size=26)
            return
        self.lbl(left, footer + 24, input_sources.label(picked), 17, DIM)
        self.text(left, footer + 58, 'SENDS', 32, WHITE, 'display', 1.6)
        self._wheel_picker(picked, 526, footer)
        self.key((left + width - 130, footer, left + width, footer + 84), 'DONE', 'pick:', size=26)

    def tune(self):
        """Touch and press tuning: touch delay, how hard counts as hard, slide step, squeeze tap time and the light-versus-hard wait."""
        store = self.s.get('input_profiles') or input_map.new_store(None)
        tuning = input_map.clean_tuning(store.get('tuning'))
        self.key((1330, 138, 1560, 180), 'ASSIGN BY WHEEL', 'asg:sub:assign', size=17, em=.08)
        self.key((830, 138, 1040, 180), 'PRESS & TOUCH', 'asg:tunetab:general', on=True, size=16, em=.06)
        self.key((1050, 138, 1260, 180), 'FINGERS', 'asg:tunetab:fingers', size=16, em=.06)
        self.lbl(276, 167, 'Touch and press', 19, DIM)
        ms = lambda v: 'INSTANT' if v == 0 else f'{v} MS'
        rows = (('touch_delay_ms', 'TOUCH DELAY', 'How long a finger rests before a touch counts. 0 is instant.', ms),
                ('pad_hard', 'TRACKPAD HARD PRESS', 'How hard the trackpad is pushed to count as a hard press.', lambda v: f'{round(v * 100)} %'),
                ('grip_hard', 'GRIP HARD SQUEEZE', 'How hard the grip is squeezed to count as a hard squeeze.', lambda v: f'{round(v * 100)} %'),
                ('tap_ms', 'SQUEEZE TAP TIME', 'A hard squeeze let go within this time is a tap.', lambda v: f'{v} MS'),
                ('hard_settle_ms', 'LIGHT VS HARD WAIT', 'A light press waits this long, so a hard press fires only itself.', lambda v: 'OFF' if v == 0 else f'{v} MS'),
                ('slide_step', 'PAD SLIDE STEP', 'How far a thumb slides on the pad for one step.', lambda v: f'{round(2 / v)} / PAD'))
        notes = {'tap_ms': 'Give the TAP input under GRIP, on the Assign page, to a button: for example shift up on the right hand and shift down on the left. Held longer, it is the HARD input instead.',
                 'hard_settle_ms': 'For the pad click and the finger curls. Off: the light input fires at once, then the hard one. On: the light one fires this much later, and not at all if the press goes hard.',
                 'slide_step': 'Each way you can slide gets its own input, under the SLIDE spot above the pad on the Assign page: give it a dial turn or any button.'}
        levels = list(self.m.get('assign_levels') or [])
        have = len(levels) == 28
        for n, (name, title, hint, show) in enumerate(rows):
            y = 196 + n * 112
            self.chip((276, y, 1560, y + 104))
            self.text(306, y + 12, title, 26, WHITE, 'display', 1.6)
            for k, line in enumerate(_wrap(hint, 17, 'body', 295)[:3]):
                self.text(306, y + 50 + k * 20, line, 17, DIM)
            if name == 'touch_delay_ms':                           # a lamp for every touch sensor, lit while a finger is on it (before the delay)
                for row, side in enumerate(('LEFT', 'RIGHT')):
                    self.text(662, y + 14 + row * 44, side, 15, DIM, 'small', 1.2, 'r')
                    for i, word in enumerate(('PAD', 'GRIP', 'A', 'B', 'STICK', 'TRIGGER')):
                        on = bool(have and levels[4 + row * 6 + i])
                        cx = 700 + i * 72
                        self.led(cx, y + 24 + row * 44, 'go' if on else None)
                        self.text(cx, y + 40 + row * 44, word, 13, SILVER if on else DIM, 'small', .6, 'c')
            elif name in notes:
                for k, line in enumerate(_wrap(notes[name], 16, 'body', 470)[:4]):
                    self.text(680, y + 12 + k * 21, line, 16, DIM)
            else:                                                   # two bars, left and right hand, with the hard-press level marked
                at = 0 if name == 'pad_hard' else 1
                for row, (word, idx) in enumerate((('LEFT', at), ('RIGHT', at + 2))):
                    level = levels[idx] if have else 0.0
                    bx, by, bw, bh = 680, y + 18 + row * 38, 360, 20
                    self.text(bx - 14, by + 1, word, 15, DIM, 'small', 1.2, 'r')
                    if not self.dry:
                        self.d.rectangle((bx, by, bx + bw, by + bh), fill='#0E1013', outline=LINE2)
                        if level > 0:
                            self.d.rectangle((bx + 1, by + 1, bx + max(2, int((bw - 1) * level)), by + bh - 1), fill=GO if level >= tuning[name] else SILVER)
                        cut = bx + int(bw * tuning[name])
                        self.d.line(((cut, by - 5), (cut, by + bh + 5)), fill=WARN, width=3)
                    self.text(bx + bw + 14, by + 1, f'{round(level * 100)} %' if have else '--', 16, WHITE if have else DIM, 'small', 1.0)
            steps = input_map.TUNING_STEPS[name]
            self.key((1170, y + 12, 1250, y + 92), '-', f'bind:tune:{name}:down', disabled=tuning[name] == steps[0], size=34)
            self.fit(1360, y + 52, show(tuning[name]), 26, WHITE, 'display', .05, 100, 'c')
            self.key((1470, y + 12, 1550, y + 92), '+', f'bind:tune:{name}:up', disabled=tuning[name] == steps[-1], size=34)
        self.text(276, 872, 'A touch is ignored while that same part is pressed, slid or pushed. Hard presses let go a little below their level so they do not flicker.', 17, DIM)

    def shape_spot(self, poly, state, label='', action=None, sub=None, size=17):
        """A pressable part of the controller drawing: nothing shows until the pointer is over it (or it has something, or it could take what is being placed)."""
        xs, ys = [p[0] for p in poly], [p[1] for p in poly]
        x1, y1, x2, y2 = int(min(xs)) - 3, int(min(ys)) - 3, int(max(xs)) + 3, int(max(ys)) + 3
        if action:
            self.hit((x1, y1, x2, y2), action, ('poly', [(round(x, 1), round(y, 1)) for x, y in poly]))
        if self.dry:
            return
        patch = None
        if self.hover_patches is not None and action and state != 'fixed':
            # Capture the pixels beneath the part so its hover can replace the normal
            # fill and label in one small GPU draw, including the tooltip above it.
            tip = f'{label} · {sub} SET' if sub else label
            margin = math.ceil(_width(tip, round(15 * self.text_scale), 'small', .9) / 2) + 20
            cx = (x1 + x2) // 2
            left, top = max(0, min(x1, cx - margin)), max(0, y1 - 40)
            right = min(self.w, max(x2, cx + margin))
            patch = Panel({**self.m, 'hovered': action}, dry=True, size=(right - left, y2 - top))
            patch.dry = False
            patch.img = self.img.crop((left, top, right, y2))
            patch.d = ImageDraw.Draw(patch.img)
            patch.shape_spot([(x - left, y - top) for x, y in poly], state, label, action, sub, size)
        hovered = bool(action) and self.m.get('hovered') == action and state != 'fixed'
        fill, line, width, ink = _shape_style(state, hovered)
        if fill or line:
            S = 3
            layer = Image.new('RGBA', ((x2 - x1) * S, (y2 - y1) * S), (0, 0, 0, 0))
            d = ImageDraw.Draw(layer)
            pts = [((x - x1) * S, (y - y1) * S) for x, y in poly]
            if fill:
                d.polygon(pts, fill=fill)
            if line:
                d.line(pts + [pts[0]], fill=line, width=width * S, joint='curve')
            self.img.alpha_composite(layer.resize((x2 - x1, y2 - y1), Image.Resampling.LANCZOS), (x1, y1))
        cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
        roomy = (x2 - x1) >= 64 and (y2 - y1) >= 36                  # a small part (a button) has no room for words: its name shows when the pointer is on it
        if label and roomy and state in ('set', 'sel', 'link', 'res', 'cand') and not hovered:
            if sub:
                self.fit(cx, cy - 8, label, size, ink, 'small', .04, max(20, x2 - x1 - 10), 'c', minimum=11)
                self.text(cx, cy + 11, sub, 15, ink, 'small', .4, 'c')
            else:
                self.fit(cx, cy, label, size, ink, 'small', .04, max(20, x2 - x1 - 10), 'c', minimum=11)
        if hovered and label:
            self._tooltip(cx, y1 - 4, f'{label} · {sub} SET' if sub else label)
        elif state == 'sel' and label and not roomy:
            self._tooltip(cx, y1 - 4, label)

        if patch is not None:
            from PIL import ImageChops
            normal = self.img.crop((left, top, right, y2))
            mask = ImageChops.difference(patch.img.convert('RGB'), normal.convert('RGB')).convert('L').point(lambda v: 255 if v else 0)
            patch.img.putalpha(mask)
            self.hover_patches[action] = (left, top, object(), patch.img)

    def _tooltip(self, cx, bottom, text):
        """A small dark label just above a spot, kept on the panel."""
        width = int(_width(text, 15, 'small', .9)) + 22
        x1 = int(max(8, min(self.w - width - 8, cx - width / 2)))
        y1 = int(max(8, bottom - 28))
        if self.dry:
            return
        layer = Image.new('RGBA', (width + 4, 28), (0, 0, 0, 0))
        ImageDraw.Draw(layer).rounded_rectangle((1, 1, width + 1, 26), radius=13, fill=(11, 13, 16, 245), outline=(174, 183, 196, 255), width=1)
        self.img.alpha_composite(layer, (x1 - 1, y1))
        self.text(x1 + width / 2, y1 + 14, text, 15, WHITE, 'small', .9, 'c')

    def pill_spot(self, rect, state, label, action, sub=None):
        """A small labelled button on the controller picture for an input group that is not a part of the controller."""
        x1, y1, x2, y2 = (round(v) for v in rect)
        self.hit((x1, y1, x2, y2), action)
        if self.dry:
            return
        hovered = bool(action) and self.m.get('hovered') == action
        fill, line, width, ink = _shape_style(state, hovered)
        base = (11, 13, 16, 255)
        S = 3
        layer = Image.new('RGBA', ((x2 - x1 + 4) * S, (y2 - y1 + 4) * S), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        box = (2 * S, 2 * S, (x2 - x1 + 2) * S, (y2 - y1 + 2) * S)
        d.rounded_rectangle(box, radius=(y2 - y1) * S // 2, fill=base)
        if fill:
            d.rounded_rectangle(box, radius=(y2 - y1) * S // 2, fill=fill)
        d.rounded_rectangle(box, radius=(y2 - y1) * S // 2, outline=line or (89, 96, 107, 255), width=max(1, width) * S)
        self.img.alpha_composite(layer.resize((x2 - x1 + 4, y2 - y1 + 4), Image.Resampling.LANCZOS), (x1 - 2, y1 - 2))
        text = f'{label} · {sub}' if sub else label
        self.fit((x1 + x2) / 2, (y1 + y2) / 2, text, 15, ink if state != 'idle' else SILVER, 'small', .06, x2 - x1 - 10, 'c', minimum=11)

    def spot(self, cx, cy, rx, ry, state, label='', action=None, sub=None, size=19):
        """A round hotspot: drawn in its state, pressable when it has an action, brighter under the pointer."""
        rect = (round(cx - rx), round(cy - ry), round(cx + rx), round(cy + ry))
        if action:
            self.hit(rect, action)
        if self.dry:
            return
        hovered = bool(action) and self.m.get('hovered') == action and state in ('idle', 'set', 'empty', 'cand')
        sprite = _spot_sprite(int(rx), int(ry), 'hover' if hovered else state)
        self.img.alpha_composite(sprite, (round(cx - rx) - 4, round(cy - ry) - 4))
        color = INK if state == 'sel' else WHITE if hovered else SILVER if state != 'fixed' else '#59606B'
        if sub:
            self.text(cx, cy - 9, label, size, color, 'small', .6, 'c')
            self.text(cx, cy + 12, sub, 16, INK if state == 'sel' else WHITE, 'small', .4, 'c')
        elif label:
            self.fit(cx, cy, label, size, color, 'small', .04, 2 * rx - 6, 'c', minimum=12)

    def assign(self, shared=False):
        m, s, ui = self.m, self.s, self.ui
        view = m.get('assign') or {'controls': assign_page.controls_for(None), 'spots': {}, 'picture': None}
        controls, spots, picture = view['controls'], view['spots'], view.get('picture')
        functions = view.get('functions') or assign_page.function_controls()
        st = _assign_state(s, ui, controls + functions)
        profile, layer, wsel, slot, used, by_id = st['profile'], st['layer'], st['wsel'], st['slot'], st['used'], st['by_id']
        hand = ui.get('hand', 'right')
        picking = ui.get('picking')
        opened = ui.get('ing')
        outline = view.get('outlines')                               # Valve's line drawing of the controllers: the roomy click-on-the-controller layout

        def slot_key(control, sl, l=layer):
            return _slot_input(profile, l, control, sl)

        def first_slot(c):
            return next((sl for sl in c['slots'] if not slot_key(c, sl)), c['slots'][0])

        def next_slot(c, now):
            return next((sl for sl in c['slots'] if sl != now and not slot_key(c, sl)), now)

        missing = sum(1 for c in controls for sl in c['slots'] if not any(slot_key(c, sl, l) for l in (0, 1)))
        if shared:
            from page_inputs import assigned_tuning

            self.lbl(184, 264, '1 · Pick a control on the wheel', 19, DIM)
            self.lbl(784, 264, '2 · What the controller does', 19, DIM)
            selected_input = st['mine'] or opened
            title = input_map.label(selected_input) if selected_input else 'the input'
            self.fit(1352, 272, f'3 · TUNE {title.upper()}', 19, DIM, 'small', .12, 510, 'l')
            if not assigned_tuning(self, st['store'], st['mine'], opened, x=1352, width=520):
                self.fit(1352, 370, wsel['label'] if wsel else 'Choose a wheel control', 32,
                         WHITE, max_width=520, align='l')
                self.fit(1352, 418, 'Select a controller input to see its settings.' if not selected_input
                         else 'This input has no tuning adjustments.', 21, SILVER, 'body', .02, 520, 'l')
            self.lbl(1352, 692, 'Bound on ' + ('Shifted' if layer else 'Normal'), 17, DIM)
            summary = ([wsel] if wsel else []) + [c for c in controls if c != wsel and any(slot_key(c, sl) for sl in c['slots'])]
            self.chip((1352, 716, 1872, 818))
            for index, control in enumerate(summary[:3]):
                sl = slot if control == wsel else next(sl for sl in control['slots'] if slot_key(control, sl))
                source = slot_key(control, sl)
                y = 733 + index * 32
                self.led(1372, y, 'go' if source else None)
                self.fit(1390, y, control['label'].upper(), 19, WHITE, max_width=223, align='l')
                self.fit(1856, y, input_map.short_label(source).upper() if source else 'NOT BOUND',
                         16, DIM, 'small', .06, 215, 'r')
            if not summary:
                self.text(1372, 746, 'No assignments on this layer', 20, DIM)
        else:
            self.lbl(276, 167, profile['name'], 19, DIM)
            self.key((1394, 138, 1560, 180), 'CURRENT LIST', 'asg:sub:list', size=15, em=.06)
            self.key((1196, 138, 1384, 180), 'STEAMVR BINDINGS', 'bindings', size=15, em=.06, disabled=not self.run)
            self.key((1030, 138, 1186, 180), 'TOUCH & PRESS', 'asg:sub:tune', size=15, em=.06)
            self.key((846, 138, 1020, 180), 'HOLD THE WHEEL', 'asg:sub:hold', size=15, em=.06)

        def input_state(key):
            if key in input_map.FIXED:
                return 'fixed', 'FIXED'
            if key == profile.get('shift'):
                return 'shift', 'SHIFT'
            if key in used:
                c = by_id.get(used[key][0])
                return 'used', (c['short'] if c else '?')
            return 'free', ''

        def input_action(key):
            kind = input_state(key)[0]
            if kind in ('fixed', 'res') or (kind == 'shift' and picking != 'shift'):
                return None
            if picking == 'shift':
                return f'bind:shift:{key}'
            if wsel:
                return f'bind:set:{layer}:{key}:{wsel["id"]}:{slot}:{next_slot(wsel, slot)}'
            if key in used:
                return f'asg:w:{used[key][0]}:{used[key][1]}'
            return None

        # --- the wheel --------------------------------------------------------------------------
        x = 184 if shared else 276                                  # the functions: not wheel buttons, but they can sit on any input
        words = {'stick_left_axes': 'AXES · LEFT', 'stick_right_axes': 'AXES · RIGHT', 'wheel_toggle': 'SHOW / HIDE', 'steer_toggle': 'STEER TOGGLE', 'place_wheel': 'PLACE WHEEL'}
        for f, width in zip(functions, (104, 104, 104, 116, 116) if shared else (108, 118, 112, 150, 134)):
            here = slot_key(f, 'fn')
            fy = 1000 if shared else 206
            self.key((x, fy, x + width, fy + 48), words.get(f['id'], f['label'].upper()), f'asg:w:{f["id"]}:fn',
                     on=bool(here), pick=bool(wsel and wsel['id'] == f['id']), size=15, em=.04)
            x += width + 3
        linked = set()
        if opened and not wsel:
            side, _, grp = opened.partition('_')
            linked = {used[k][0] for k in assign_page.group_inputs(side, grp) if k in used}
        if spots and picture is not None:
            xs, ys = [p[0] for p in spots.values()], [p[1] for p in spots.values()]
            span = min(1.0, max(max(xs) - min(xs), max(ys) - min(ys)) + .16)
            left = max(0.0, min(1.0 - span, (min(xs) + max(xs)) / 2 - span / 2))
            top = max(0.0, min(1.0 - span, (min(ys) + max(ys)) / 2 - span / 2))
            size, x0, y0 = (450, 239, 356) if shared else (430, 290, 270)
            if not self.dry:
                crop = (round(left * picture.width), round(top * picture.height), round((left + span) * picture.width), round((top + span) * picture.height))
                key = (id(picture), crop, size)
                if _PICTURE.get('key') != key:
                    _PICTURE.update(key=key, image=picture.crop(crop).resize((size, size), Image.Resampling.LANCZOS).convert('RGBA'))
                self.img.alpha_composite(_PICTURE['image'], (x0, y0))
            points = {cid: (x0 + (px - left) / span * size, y0 + (py - top) / span * size) for cid, (px, py) in spots.items()}
            paddles = {c['id'] for c in controls if c['kind'] == 'paddle'}
            for c in controls:
                if c['id'] not in points:
                    continue
                cx, cy = points[c['id']]
                if c['kind'] == 'paddle':
                    cx = x0 + (32 if spots[c['id']][0] < left + span / 2 else size - 32)
                near = min((math.hypot(cx - ox, cy - oy) for oid, (ox, oy) in points.items() if oid != c['id'] and oid not in paddles), default=60)
                r = max(11, min({'dial': 30, 'dpad': 27, 'paddle': 27}.get(c['kind'], 23), .47 * near))
                state = 'sel' if wsel and wsel['id'] == c['id'] else 'link' if c['id'] in linked else \
                    'set' if any(slot_key(c, sl, l) for l in (0, 1) for sl in c['slots']) else 'empty'
                self.spot(cx, cy, r, r, state, c['short'], f'asg:w:{c["id"]}:{first_slot(c)}', size=18 if r > 17 else 15)
        else:
            if shared:                               # the built-in wheel has no picture of its buttons, so none is invented: the numbered keys it outputs
                self.text(192, 296, 'Your wheel model has no named buttons: use the numbers.' if m.get('model_preview') is not None else 'Built-in wheel: its buttons by number.', 19, DIM)
            for i, c in enumerate(controls):         # no model with named parts: the numbered buttons as a grid
                x, y = (192 + (i % 6) * 91, 336 + (i // 6) * 67) if shared else (276 + (i % 6) * 106, 262 + (i // 6) * 62)
                bound = any(slot_key(c, sl, l) for l in (0, 1) for sl in c['slots'])
                label = c['label'].replace('Wheel button ', '').upper()
                self.key((x, y, x + (84 if shared else 100), y + 56), label, f'asg:w:{c["id"]}:{first_slot(c)}', on=bound, pick=bool(wsel and wsel['id'] == c['id']), size=22, em=.04)

        # --- the controllers --------------------------------------------------------------------
        if wsel:
            name = wsel['label'] + (f" · {_SLOT_WORDS[slot].lower()}" if len(wsel['slots']) > 1 else '')
            ask = f'Where should {name} go?'
        elif picking == 'shift':
            ask = 'Hold which input for the second layer?'
        elif opened:
            ask = f"{opened.split('_')[0].title()} {opened.split('_')[1]}"
        else:
            ask = 'Pick a wheel control first'
        if not shared:
            self.fit(930, 232, ask.upper(), 28, WHITE if (wsel or picking) else SILVER, 'display', .05, 340, 'l')
        self.selector((('L HAND', None, 'asg:hand:left', hand == 'left'),
                       ('R HAND', None, 'asg:hand:right', hand == 'right')),
                      286 if shared else 200, 70, 776 if shared else 930, 544 if shared else 290, 10, None, size=24)
        self.selector((('NORMAL', None, 'asg:layer:0', layer == 0),
                       ('SHIFTED', None, 'asg:layer:1', layer == 1)),
                      152 if shared else 200, 76, 1452 if shared else 1232, 420 if shared else 328, 10, None, size=24)

        def part_info(side, grp):
            """(state, label, sub, action) of one pressable part of a controller."""
            keys = assign_page.group_inputs(side, grp)
            if len(keys) == 1:
                kind, text = input_state(keys[0])
                state = {'fixed': 'fixed', 'res': 'res', 'used': 'set', 'shift': 'set'}.get(kind) or ('cand' if (wsel or picking) else 'idle')
                if st['mine'] == keys[0] or (picking == 'shift' and profile.get('shift') == keys[0]):
                    state = 'sel'
                return state, (grp.upper() if not text else text), None, input_action(keys[0])
            kinds = [input_state(k)[0] for k in keys]
            count = sum(1 for k in kinds if k in ('used', 'shift'))
            state = 'sel' if opened == f'{side}_{grp}' else 'link' if st['mine'] in keys else 'set' if count else \
                'cand' if ((wsel or picking) and 'free' in kinds) else 'idle'
            return state, {'tight': 'HARD'}.get(grp, grp.upper()), (str(count) if count else None), f'asg:g:{side}_{grp}'

        def binding_callouts(x, y, width, spacing, height):
            for i, (group, title, name) in enumerate((
                    ('stick', 'Stick click', 'stick_click'), ('slide', 'Pad slide', None),
                    ('b', 'B button', 'b'), ('a', 'A button', 'a'),
                    ('trigger', 'Trigger pull', None), ('grip', 'Grip tap', 'grip_tap'))):
                if group == 'trigger':
                    value = 'BRAKE' if (hand == 'left') != bool(s.get('swap_pedals')) else 'THROTTLE'
                else:
                    keys = [f'{hand}_{name}'] if name else assign_page.group_inputs(hand, group)
                    targets = list(dict.fromkeys(by_id[used[key][0]]['label'] for key in keys
                                                 if key in used and used[key][0] in by_id))
                    value = ', '.join(targets).upper() or 'NOT BOUND'
                top = y + i * spacing
                action = f'asg:g:{hand}_{group}'
                self.key((x, top, x + width, top + height), action=action,
                         pick=opened == f'{hand}_{group}')
                self.fit(x + 13, top + height * .28, title.upper(), 15, DIM, 'small', .08, width - 26, 'l')
                self.fit(x + 13, top + height * .69, value, 23, WHITE, 'display', .03, width - 26, 'l')

        if outline and hand in outline:
            ox, oy = (794, 412) if shared else (1002, 270)
            outline_width = 235 if shared else OUTLINE_W
            k = outline_width / controller_outline.WIDTH
            if shared and not self.dry:
                for i, part in enumerate(('stick', 'pad', 'b', 'a', 'trigger', 'grip')):
                    shape = controller_outline.region(hand, part)
                    pts = controller_outline.outline_polygon(shape)
                    sx = ox + k * sum(x for x, _ in pts) / len(pts)
                    sy = oy + k * sum(y for _, y in pts) / len(pts)
                    dx, dy = 1068 - sx, 436 + i * 68 - sy
                    length = math.hypot(dx, dy)
                    for d in range(0, int(length), 10):
                        end = min(length, d + 4)
                        self.line((sx + dx*d/length, sy + dy*d/length),
                                  (sx + dx*end/length, sy + dy*end/length), LINE2, 1)
            if not self.dry:
                self.img.alpha_composite(_scaled(outline[hand]['image'], outline_width), (ox, oy))
            pedal = 'BRAKE' if (hand == 'left') != bool(s.get('swap_pedals')) else 'THROTTLE'
            trigger = controller_outline.region(hand, 'trigger')
            if not shared:
                self.text(ox + trigger[1] * k, oy + (trigger[2] + 37) * k, f'PULL = {pedal}', 15, '#8A93A0', 'small', 1.5, 'c')
            for part in ('grip', 'trigger', 'stick', 'pad', 'b', 'a'):          # later regions win where outlines overlap
                shape = (outline[hand].get('regions') or {}).get(part) or controller_outline.region(hand, part)
                poly = [(ox + x * k, oy + y * k) for x, y in controller_outline.outline_polygon(shape)]
                state, label, sub, action = part_info(hand, part)
                self.shape_spot(poly, state, label, action, sub, size=18 if part in ('grip', 'trigger', 'stick', 'pad') else 15)
            for part in (('curl', 'tight') if shared else ('slide', 'curl', 'tight')):
                cx, cy = controller_outline.pill(hand, part)
                ax, ay = controller_outline.anchor(hand, part)
                cx, cy, ax, ay = ox + cx * k, oy + cy * k, ox + ax * k, oy + ay * k
                self.line((cx, cy), (ax, ay), '#59606B', 1)
                if not self.dry:
                    self.d.ellipse((ax - 3, ay - 3, ax + 3, ay + 3), fill='#59606B')
                state, label, sub, action = part_info(hand, part)
                self.pill_spot((cx - 40, cy - 15, cx + 40, cy + 15), state, label, action, sub)
            if shared:
                binding_callouts(1068, 406, 240, 68, 60)
        else:
            ox, oy, art_scale = (810, 372, .79) if shared else (940, 270, .96)
            if not self.dry:
                art = controller_art.fallback_image(hand).resize((round(528 * art_scale), round(580 * art_scale)), Image.Resampling.LANCZOS)
                self.img.alpha_composite(art, (ox, oy))
            # Clickable callouts mirror the artifact fallback; the SteamVR
            # SVG path above replaces this drawing as soon as it is available.
            binding_callouts(ox + round(312 * art_scale), oy + round(24 * art_scale),
                             round(216 * art_scale), round(94 * art_scale), round(64 * art_scale))
            for group in ('stick', 'pad', 'b', 'a', 'trigger', 'grip'):
                shape = controller_art.fallback_regions(hand, (ox, oy), art_scale).get(group)
                if shape:
                    state, label, sub, action = part_info(hand, group)
                    self.shape_spot(controller_outline.outline_polygon(shape), state, label, action, sub,
                                    size=16)
        if shared:
            self.lbl(1372, 190, 'Layer', 19, DIM)
            self.key((184, 760, 744, 826), 'CLEAR', f"bind:clear:{layer}:{st['mine']}" if st['mine'] else None,
                     disabled=not st['mine'], size=22)
            self.key((1106, 995, 1316, 1048), 'CURRENT LIST', 'asg:sub:list', size=18)
            note = ('These assignments are live.' if m.get('assign_live') else
                    'Current List shows the active SteamVR bindings.' if self.run else
                    'Start controls to see which bindings are active.')
            self.fit(1856, 1023, note, 18, DIM, 'body', .02, 590, 'r')
            self.key((806, 995, 1096, 1048), 'STEAMVR BINDINGS', 'bindings', size=18, disabled=not self.run)
        if not shared:
            if outline:
                lx, status_y, legend_y, width = 276, 712, 768, 440
                legend = 'Trigger pull and grip squeeze are fixed. A stick is either directions or analog axes.'
            else:
                toggle_at = input_map.function_input(profile, 0, 'wheel_toggle')
                lx, status_y, legend_y, width = 930, 772, 690, 620
                legend = ('Trigger pull and grip squeeze are fixed (pedals, grabbing the wheel). '
                          f"{input_map.label(toggle_at) if toggle_at else 'Nothing'} shows or hides the wheel. "
                          'A stick is either four directions or analog axes; a stick function above switches it live.')
            for n, line in enumerate(_wrap(legend, 18, 'body', width)[:3]):
                self.text(lx, legend_y + n * 24, line, 18, DIM)
            if not self.run:
                self.text(lx, status_y, 'START CONTROLS TO SEE WHETHER THESE CHOICES ARE ACTIVE', 16, DIM, 'small', 1.1)
            elif m.get('assign_live'):
                self.text(lx, status_y, 'ACTIVE · these choices control the wheel now', 16, GO, 'small', 1.1)
            else:
                for n, line in enumerate(_wrap('NOT ACTIVE · SteamVR still uses the older binding, so the Current list is in charge. '
                                               'Open the SteamVR bindings and choose Reset to default.', 16, 'small', width, 1.1)[:2]):
                    self.text(lx, status_y + n * 22, line, 16, WARN, 'small', 1.1)
        self.line((276, 834), (1560, 834), LINE, 1)

        # --- the drawer --------------------------------------------------------------------------
        if picking == 'shift':
            self.lbl(276, 893, 'Second layer', 17, DIM)
            self.text(276, 927, 'SHIFT INPUT', 32, WHITE, 'display', 1.6)
            self.text(526, 911, 'Touch the input you will hold to reach the Shifted layer.', 21, SILVER)
            self.key((1190, 869, 1410, 953), 'NO SHIFT', 'bind:shift:none', size=24)
            self.key((1420, 869, 1560, 953), 'CANCEL', 'asg:back', size=24)
            return
        if opened:
            side, _, grp = opened.partition('_')
            self.lbl(276, 893, f'For {wsel["label"].split(":")[0]}' if wsel else 'What this does', 17, DIM)
            self.text(276, 927, f'{side} {"hard curl" if grp == "tight" else "finger curl" if grp == "curl" else grp}'.upper(), 32 if grp not in ('curl', 'tight') else 26, WHITE, 'display', 1.6)
            x = 526
            keys = assign_page.group_inputs(side, grp)
            compact = {'wheel_toggle': 'SHOW/HIDE', 'steer_toggle': 'STEER TOG.', 'place_wheel': 'PLACE', 'stick_left_axes': 'L AXES', 'stick_right_axes': 'R AXES'}
            width = min(140, int((1280 - 526 - 8 * (len(keys) - 1)) / len(keys)))
            for key in keys:
                last = key.rsplit('_', 1)[-1]
                word = {'a': 'PRESS', 'b': 'PRESS', 'press': 'CLICK'}.get(last, last.upper())
                if last in ('curl', 'hard') and key.split('_')[1] in input_map.FINGERS:
                    word = key.split('_')[1].upper()
                kind, text = input_state(key)
                sub = {'free': 'FREE', 'fixed': 'FIXED', 'res': 'WHEEL TOGGLE', 'shift': 'SHIFT'}.get(kind) or (compact.get(used[key][0]) or (by_id[used[key][0]]['label'] if used[key][0] in by_id else '?'))
                action = input_action(key)
                self.key((x, 869, x + width, 953), word, action, disabled=action is None and kind != 'free', on=st['mine'] == key, sub=sub[:width // 9], size=22 if width > 120 else 18)
                x += width + 8
            self.key((1290, 869, 1560, 953), 'BACK', 'asg:back', size=24)
            return
        if wsel and wsel['kind'] == 'function':
            self.lbl(276, 893, 'Function', 17, DIM)
            self.fit(276 + 105, 927, wsel['label'].upper(), 24, WHITE, 'display', .04, 205, 'c')
            mine = st['mine']
            binding = profile['layers'][layer].get(mine) if mine else None
            right = 1560 - 98
            self.key((right, 869, right + 98, 953), 'DONE', 'asg:done', size=22)
            right -= 98
            self.key((right, 869, right + 90, 953), 'CLEAR', f'bind:clear:{layer}:{mine}' if mine else None, disabled=not mine, size=20)
            side = input_map.STICK_FUNCTIONS.get(wsel['id'])
            if side:
                start = profile['stick_start'][side]
                right -= 210
                self.key((right, 869, right + 202, 953), f'STARTS · {start.upper()}', f'bind:start:{side}:next', size=19, sub='press to change')
                for mode, word in (('toggle', 'TOGGLE'), ('hold', 'HOLD')):
                    right -= 108
                    self.key((right, 869, right + 100, 953), word, f'bind:mode:{layer}:{mine}:{mode}' if mine else None, disabled=not mine,
                             on=bool(binding and binding.get('mode') == mode), pip=True, size=18)
            left = 526
            self.chip((left, 869, right - 12, 953))
            note = {'stick_left_axes': 'Hold or toggle to switch the left stick', 'stick_right_axes': 'Hold or toggle to switch the right stick',
                    'wheel_toggle': 'Press to show or hide the wheel', 'steer_toggle': 'Press to grab or release the wheel (toggle mode)',
                    'place_wheel': 'Hold to move, turn or tilt the wheel'}.get(wsel['id'], '')
            self.lbl(left + 18, 893, note, 16, DIM)
            self.fit(left + 18, 927, (input_map.label(mine) if mine else 'Pick an input on a controller').upper(), 28, WHITE if mine else SILVER, 'display', .05, right - left - 50, 'l')
            return
        if wsel:
            self.lbl(276, 893, 'Wheel control', 17, DIM)
            self.fit(276 + 105, 927, wsel['label'].upper(), 32, WHITE, 'display', .05, 200, 'c')
            mine = st['mine']
            binding = profile['layers'][layer].get(mine) if mine else None
            right = 1560
            right -= 98
            self.key((right, 869, right + 98, 953), 'DONE', 'asg:done', size=22)
            right -= 98
            self.key((right, 869, right + 90, 953), 'CLEAR', f'bind:clear:{layer}:{mine}' if mine else None, disabled=not mine, size=20)
            right -= 138
            gamepad = bool(s.get('gamepad'))
            self.key((right, 869, right + 130, 953), f"XBOX · {(binding or {}).get('xbox') or 'NONE'}".upper(),
                     f'bind:xbox:{layer}:{mine}:next' if mine else None, disabled=not mine or not gamepad, size=18,
                     sub=None if not mine else ('PRESS TO CHANGE' if gamepad else 'GAMEPAD OFF'))
            if len(wsel['slots']) == 1 or wsel['kind'] == 'dpad':
                for mode in ('toggle', 'hold'):
                    right -= 100
                    self.key((right, 869, right + 94, 953), mode.upper(), f'bind:mode:{layer}:{mine}:{mode}' if mine else None, disabled=not mine,
                             on=bool(binding and binding.get('mode') == mode), pip=True, size=18)
            left = 526
            width = min(200, int((right - 12 - left - 8 * (len(wsel['slots']) - 1)) / len(wsel['slots'])))
            if len(wsel['slots']) > 1:
                for sl in wsel['slots']:
                    here = slot_key(wsel, sl)
                    number = wsel['numbers'].get(sl)
                    sub = (input_map.short_label(here) if here else 'NOT SET') + (f' · {number}' if number else '')
                    self.key((left, 869, left + width, 953), _SLOT_WORDS[sl].upper(), f'asg:slot:{sl}', on=sl == slot, pip=True, size=19, sub=_shorten(sub, width))
                    left += width + 8
            else:
                self.chip((left, 869, right - 12, 953))
                number = wsel['numbers'].get(slot)
                self.lbl(left + 18, 893, f'Wheel button {number}' if number else 'No wheel number yet', 16, DIM)
                self.fit(left + 18, 927, (input_map.label(mine) if mine else 'Pick an input on a controller').upper(), 28, WHITE if mine else SILVER, 'display', .05, right - left - 50, 'l')
            return
        self.lbl(276, 893, 'Binding profile', 17, DIM)
        self.fit(276 + 105, 927, (profile['name'] + (' · DEFAULT' if st['default'] else '')).upper(), 30, WHITE, 'display', .05, 220, 'c')
        shift = profile.get('shift')
        keys = (('SWITCH', f"{len(st['store']['profiles'])} saved", 'bind:prof:next', False), ('NEW', 'copy of this one', 'bind:prof:new', False),
                ('DEFAULT' if st['default'] else 'SET AS DEFAULT', 'loads at start', 'bind:prof:default', st['default']),
                ('START OVER', 'usual layout', 'bind:prof:starter', False),
                ('SHIFT', input_map.label(shift) if shift else 'none', 'asg:shiftpick', False))
        x = 526
        for label, sub, action, off in keys:
            self.key((x, 869, x + 198, 953), label, action, disabled=off, sub=sub, size=21)
            x += 207

    def _wheel_picker(self, action, x0, y=869):
        entry = self.s['button_map'][action]
        self.key((x0, y, x0 + 84, y + 84), '−', f'btn:{action}:wheel:-1', size=44, em=0)
        chip_w = 230
        self.chip((x0 + 94, y, x0 + 94 + chip_w, y + 84))
        label = f'Wheel button {entry["wheel"]}' if entry['wheel'] else 'Off'
        self.fit(x0 + 94 + chip_w / 2, y + 42, label.upper(), 30, WHITE, 'display', .06, chip_w - 20, 'c')
        px = x0 + 94 + chip_w + 10
        self.key((px, y, px + 84, y + 84), '+', f'btn:{action}:wheel:1', size=44, em=0)
        px += 94
        gamepad = bool(self.s.get('gamepad'))
        self.key((px, y, 1180, y + 84), f'XBOX · {entry["gamepad"].upper()}', f'btn:{action}:pad:next', disabled=not gamepad,
                 size=22, sub='Press to change' if gamepad else 'Gamepad output is off')
        part = str(entry.get('part') or '')
        has_parts = bool(self.m.get('model_controls'))
        text = part.replace('_', ' ').upper() or ('AUTO' if action in input_sources.SHIFT_ACTIONS else 'NONE')
        self.key((1190, y, 1410, y + 84), text, f'btn:{action}:part:1', disabled=not has_parts, size=22,
                 sub='Moves on the 3D wheel' if has_parts else 'Needs a model with parts')


def render_panel(model, layer='full', hover_patches=None):
    """Draw the whole panel. Returns (RGBA image, hit rectangles in image coordinates).

    layer='static' leaves out what moves on the Drive page (pedal fills and numbers, steering ring, wheel and angle
    readout); the GPU renderer draws those every frame on top (see live_spec).
    """
    panel = Panel(model, layer=layer, hover_patches=hover_patches).build()
    return panel.img, panel.hits


def hits_for(model):
    """The pressable rectangles for a model, without drawing anything."""
    return Panel(model, dry=True).build().hits


def dashboard_icon():
    badge = _asset_variant('badge', 512, 512)
    return badge


# ----- the live parts of the Drive page ---------------------------------------------------------
# Everything that moves while driving is described once, by window_layout.live_spec. Panel.drive_new draws it with PIL (desktop
# fallback and the reference image for tests); gpu_panel.py draws the same things with the GPU every frame.

def shown_angle(model):
    """The steering angle as the panel draws it. The control code's sign is what the game needs (turning right
    steers right in the game); the panel showed it mirrored, so it is negated here and nowhere else."""
    return -float(model.get('angle') or 0.)


def live_spec(model):
    """What changes every frame on the Drive page, or None on any other page."""
    function = window_layout.LIVE_SPECS.get(model['ui']['page'])
    return function(model) if function else None


def _transparent_panel(size):
    panel = Panel({'s': {}, 'ui': {}}, size=size)
    panel.img = Image.new('RGBA', size, (0, 0, 0, 0))
    panel.d = ImageDraw.Draw(panel.img)
    return panel


def prewarm_live(max_angle=200, pause=0.0):
    """Build every live sprite once so driving never hits a cold cache. About 3 seconds of work: run it on a background thread."""
    window_layout.prewarm(max_angle, pause)


import window_layout        # noqa: E402  (after Panel: the layout modules read this module's helpers when they run)
window_layout.install(Panel)
import page_drive           # noqa: E402

