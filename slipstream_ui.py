"""AIRSTINT desktop window, Slipstream layout (desktop only; the SteamVR dashboard keeps Carbon Dash).

Slipstream is the flatter, more compact desktop design in design/slipstream/index.html and DESIGN-SYSTEM.md. It is drawn
with the same engine as carbon_dashboard.py: one PIL picture plus a list of pressable rectangles, and every rectangle
sends the same panel action strings (panel_ui), so a setting behaves exactly the same in either layout.

Every page is drawn natively. Controls (slipstream_controls.py and slipstream_assign.py) covers Assign, Touch & press, Fingers,
Hold the wheel, Current list and Profiles.
"""
from functools import lru_cache
import math
import time

from PIL import Image, ImageDraw, ImageFilter

import assign_page
import carbon_dashboard as cd
import controller_outline
import controls
import input_map
import panel_ui
import window_layout

WIDTH, HEIGHT = 1600, 900
TITLE_H, RAIL_W = 56, 200
CONTENT = (228, TITLE_H + 24, WIDTH - 28, HEIGHT - 24)       # x1, y1, x2, y2 of the page area

BG, WIN = '#050607', '#0A0B0D'
S1, S2, S3, S4 = '#0F1114', '#14171B', '#1A1D22', '#23272E'
LINE, LINE2, EDGE = '#1E2126', '#2E333B', '#3A404A'
DIM, MUTE, SILVER, WHITE = '#7E8692', '#9AA2AE', '#AEB7C4', '#F1F3F6'
GO, WARN, STOP = cd.GO, cd.WARN, cd.STOP
INK = '#08090B'

NAV = (('drive', 'Drive'), ('wheel', 'Wheel'), ('feel', 'Feel'), ('buttons', 'Controls'), ('setup', 'Settings'))
TITLES = dict(NAV)
LAYOUTS = ('carbon', 'slipstream')
LAYOUT_NAMES = {'carbon': 'Carbon Dash', 'slipstream': 'Slipstream'}


# ----- sprites -----------------------------------------------------------------------------------

@lru_cache(maxsize=1)
def _frame():
    """Window background: title bar, rail and the page area."""
    image = Image.new('RGBA', (WIDTH, HEIGHT), WIN)
    draw = ImageDraw.Draw(image)
    title = cd._gradient(WIDTH, TITLE_H, '#0E1013', WIN)
    image.alpha_composite(title, (0, 0))
    rail = cd._gradient(RAIL_W, HEIGHT - TITLE_H, '#0B0C0E', '#090A0C')
    image.alpha_composite(rail, (0, TITLE_H))
    draw.line((0, TITLE_H - 1, WIDTH, TITLE_H - 1), fill=LINE, width=1)
    draw.line((RAIL_W - 1, TITLE_H, RAIL_W - 1, HEIGHT), fill=LINE, width=1)
    return image


@lru_cache(maxsize=512)
def _box(w, h, fill, outline, radius, width=1, top=None, highlight=False):
    """A rounded box drawn at 3x and reduced for clean edges. top: a second colour for a vertical gradient."""
    S = 3
    w, h = max(2, int(w)), max(2, int(h))
    sheet = Image.new('RGBA', (w * S, h * S), (0, 0, 0, 0))
    mask = Image.new('L', sheet.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, w * S - 1, h * S - 1), radius=radius * S, fill=255)
    face = cd._gradient(w * S, h * S, top, fill) if top else Image.new('RGBA', sheet.size, fill)
    sheet.paste(face, (0, 0), mask)
    draw = ImageDraw.Draw(sheet)
    if highlight:
        draw.line((radius * S, S + 1, w * S - radius * S, S + 1), fill=(255, 255, 255, 18), width=S)
    if outline:
        draw.rounded_rectangle((0, 0, w * S - 1, h * S - 1), radius=radius * S, outline=outline, width=max(1, round(width * S)))
    return sheet.reduce(S)


@lru_cache(maxsize=64)
def _ring(lit, sign, size=460):
    """The steering ring: 40 segments over 270 degrees, lit from the top towards the side the wheel is turned."""
    S, segs = 2, 40
    sheet = Image.new('RGBA', (size * S, size * S), (0, 0, 0, 0))
    draw = ImageDraw.Draw(sheet)
    c, r, wid = size * S / 2, (size / 2 - 14) * S, 13 * S
    half = segs // 2
    for i in range(segs):
        right = i >= half
        k = i - half if right else half - 1 - i
        on = lit and ((sign > 0 and right) or (sign < 0 and not right)) and k < lit
        color = '#1C1F25'
        if on:
            color = STOP if k >= half - 1 else WARN if k >= half - 3 else WHITE
        a0 = -135 + i * (270 / segs) + .8
        a1 = -135 + (i + 1) * (270 / segs) - .8
        draw.arc((c - r, c - r, c + r, c + r), a0 - 90, a1 - 90, fill=color, width=wid)
    nx = c
    draw.rounded_rectangle((nx - 3 * S, c - r - wid / 2 - 6 * S, nx + 3 * S, c - r + wid / 2 + 6 * S), radius=2 * S, fill=SILVER)
    return sheet.reduce(S)


@lru_cache(maxsize=4)
def _glow(color, size=64):
    sheet = Image.new('RGBA', (size, size), (0, 0, 0, 0))
    ImageDraw.Draw(sheet).ellipse((size * .3, size * .3, size * .7, size * .7), fill=color + '70')
    return sheet.filter(ImageFilter.GaussianBlur(size * .12))


# ----- the window ---------------------------------------------------------------------------------

def _previewed(model):
    """While the preview is open (the flask key in the title bar), draw pretend states instead of the real ones: controls stopped, a hand lost,
    the VR menu open, output paused, or simulated driving. Only the picture changes; nothing is sent to the bridge or the headset."""
    demo = (model.get('ui') or {}).get('demo')
    if not demo:
        return model
    shown = dict(model, run=demo['run'], tracking=(demo['left'], demo['right']), dashboard_open=demo['menu'], paused=demo['paused'], status=None)
    if demo['driving']:
        t = time.monotonic()
        pedal = math.sin(.9 * t + 1)
        shown.update(angle=round(70 * math.sin(1.3 * t) * 2) / 2, throttle=round(max(0., pedal) * .9, 2), brake=round(max(0., -pedal) * .6, 2))
    return shown


class SlipPanel:
    def __init__(self, model, dry=False):
        model = _previewed(model)
        self.m, self.dry, self.hits = model, dry, []
        self.s, self.ui = model['s'], model['ui']
        self.run = bool(model.get('run'))
        if not dry:
            self.img = _frame().copy()
            self.d = ImageDraw.Draw(self.img)

    # primitives ---------------------------------------------------------------------------------

    def hit(self, rect, action, shape=None):
        if action:
            self.hits.append((rect[0], rect[1], rect[2], rect[3], action) + ((shape,) if shape else ()))

    def text(self, x, y, text, size=14, fill=WHITE, kind='body', sp=0.0, align='l'):
        if not self.dry and text not in (None, ''):
            cd._text(self.img, x, y, text, size, fill, kind, sp, align)

    def label(self, x, y, text, size=12, fill=DIM, align='l'):
        self.text(x, y, str(text).upper(), size, fill, 'small', size * .16, align)

    def fit(self, x, y, text, size, fill, kind='display', sp=0.0, max_width=None, align='l', minimum=10):
        text = str(text)
        while max_width and size > minimum and cd._width(text, size, kind, sp) > max_width:
            size -= 1
        self.text(x, y, text, size, fill, kind, sp, align)

    def number(self, x, y, value, size=40, fill=WHITE, align='l', unit=None):
        value = str(value)
        if not unit:
            self.text(x, y, value, size, fill, 'display', 0, align)
            return
        unit_size = max(10, round(size * .34))
        total = cd._width(value, size, 'display') + 4 + cd._width(unit.upper(), unit_size, 'small', unit_size * .1)
        x -= total * {'l': 0, 'c': .5, 'r': 1}[align]
        self.text(x, y, value, size, fill, 'display')
        self.text(x + cd._width(value, size, 'display') + 4, y + size * .14, unit.upper(), unit_size, DIM, 'small', unit_size * .1)

    def put(self, sprite, x, y):
        if not self.dry and sprite is not None:
            self.img.alpha_composite(sprite, (int(x), int(y)))

    def box(self, rect, fill, outline=None, radius=10, width=1, top=None, highlight=False):
        x1, y1, x2, y2 = rect
        self.put(_box(x2 - x1, y2 - y1, fill, outline, radius, width, top, highlight), x1, y1)

    def card(self, rect, title=None, note=None):
        self.box(rect, S1, LINE, 14)
        if title:
            self.label(rect[0] + 18, rect[1] + 24, title, 13, MUTE)
        if note:
            self.text(rect[2] - 18, rect[1] + 24, note, 13, DIM, 'body', 0, 'r')

    def led(self, x, y, state, dim=False):
        if not self.dry:
            sprite = cd._led(state, bool(dim))
            self.img.alpha_composite(sprite, (int(x - sprite.width / 2), int(y - sprite.height / 2)))

    def line(self, p0, p1, color=LINE, width=1):
        if not self.dry:
            self.d.line((p0, p1), fill=color, width=width)

    def state_of(self, action, disabled):
        hover = bool(action) and not disabled and self.m.get('hovered') == action
        pressed = bool(action) and not disabled and self.m.get('pressed') == action
        return hover, pressed

    def button(self, rect, label, action, *, primary=False, on=False, disabled=False, warn=False, size=13, sub=None):
        x1, y1, x2, y2 = rect
        if action and not disabled:
            self.hit(rect, action)
        if self.dry:
            return
        hover, pressed = self.state_of(action, disabled)
        dy = 1 if pressed else 0
        if primary:
            self.box((x1, y1 + dy, x2, y2 + dy), '#D6DBE2' if hover else '#C2C8D1', '#FFFFFF', 11, 1, '#FFFFFF' if hover else '#F7F8FA')
            color = INK
        else:
            fill, edge = (S4, '#4A515C') if on else ((S4, EDGE) if hover else (S3, LINE2))
            if warn:
                edge = WARN
            self.box((x1, y1 + dy, x2, y2 + dy), fill, edge, 9, 1, highlight=True)
            color = WARN if warn else (WHITE if (on or hover) else SILVER)
        if disabled:
            color = '#4A515C'
        cx, cy = (x1 + x2) / 2, (y1 + y2) / 2 + dy
        if sub:
            self.fit(cx, cy - 8, str(label).upper(), size, color, 'small', size * .1, x2 - x1 - 16, 'c')
            self.text(cx, cy + 10, sub, 11, INK if primary else DIM, 'body', 0, 'c')
        else:
            self.fit(cx, cy, str(label).upper(), size, color, 'small', size * .1, x2 - x1 - 16, 'c')

    def segmented(self, rect, items, size=12, disabled=False):
        """A row of exclusive choices: items = [(label, action, selected)]."""
        x1, y1, x2, y2 = rect
        self.box(rect, S2, LINE, 10)
        n = len(items)
        w = (x2 - x1 - 6) / n
        for i, (label, action, selected) in enumerate(items):
            r = (round(x1 + 3 + i * w), y1 + 3, round(x1 + 3 + (i + 1) * w), y2 - 3)
            if action and not disabled and not selected:
                self.hit(r, action)
            if self.dry:
                continue
            hover, _ = self.state_of(action, disabled)
            if selected:
                self.box(r, S4, EDGE, 7, 1, highlight=True)
            color = '#4A515C' if disabled else WHITE if selected else SILVER if hover else DIM
            self.fit((r[0] + r[2]) / 2, (r[1] + r[3]) / 2, str(label).upper(), size, color, 'small', size * .1, r[2] - r[0] - 10, 'c')

    def switch(self, x, y, on, action, disabled=False):
        """A 40 x 22 switch with its top-left corner at (x, y)."""
        rect = (x, y, x + 40, y + 22)
        if not disabled:
            self.hit((x - 6, y - 6, x + 46, y + 28), action)
        if self.dry:
            return
        self.box(rect, WHITE if on else '#2A2E35', None, 11)
        knob = (x + 21, y + 3) if on else (x + 3, y + 3)
        self.box((knob[0], knob[1], knob[0] + 16, knob[1] + 16), '#0A0B0D' if on else SILVER, None, 8)
        if disabled:
            self.box(rect, '#0F1114A0', None, 11)

    def stepper(self, x, y, value, key, disabled=False, width=150, unit=None):
        """[-] value [+]  sending inc:<key>:-1 and inc:<key>:1. (x, y) is the top-left; the row is 30 high."""
        self.button((x, y, x + 30, y + 30), '−', f'inc:{key}:-1', disabled=disabled, size=17)
        self.button((x + width - 30, y, x + width, y + 30), '+', f'inc:{key}:1', disabled=disabled, size=17)
        self.number(x + width / 2, y + 15, value, 20, '#4A515C' if disabled else WHITE, 'c', unit)

    def meter(self, name, x, y, w, disabled=False):
        """[-] segments [+] for a panel_ui meter. Clicking a segment jumps to it."""
        key, low, high, step, count = panel_ui.meter_info(name)
        lit = panel_ui.meter_lit(name, self.s[key])
        self.button((x, y, x + 30, y + 30), '−', f'inc:{key}:-1', disabled=disabled, size=17)
        self.button((x + w - 30, y, x + w, y + 30), '+', f'inc:{key}:1', disabled=disabled, size=17)
        x0, x1 = x + 40, x + w - 40
        seg = (x1 - x0 - 3 * (count - 1)) / count
        for i in range(count):
            sx = x0 + i * (seg + 3)
            action = f'seg:{name}:{i}'
            if not disabled:
                self.hit((round(sx), y, round(sx + seg + 3), y + 30), action)
            if self.dry:
                continue
            hover = (not disabled) and self.m.get('hovered') == action
            on = i < lit
            color = WHITE if hover or (on and i == lit - 1) else SILVER if on else '#1D2026'
            if disabled:
                color = cd._dim(color)
            h = 14 if on else 10
            self.d.rounded_rectangle((round(sx), y + 15 - h / 2, round(sx + seg), y + 15 + h / 2), radius=3, fill=color)

    def setting(self, x1, x2, y, title, hint=None, disabled=False):
        """The left half of a settings row: a title and a one-line hint. y is the row's centre."""
        color = '#4A515C' if disabled else WHITE
        if hint:
            self.text(x1, y - 8, title, 15, color, 'body')
            self.fit(x1, y + 11, hint, 12, DIM, 'body', 0, x2 - x1)
        else:
            self.text(x1, y, title, 15, color, 'body')

    def bar(self, rect, value, color=WHITE, vertical=False):
        """A live bar: a continuous fill that follows the value exactly."""
        if self.dry:
            return
        x1, y1, x2, y2 = rect
        r = (x2 - x1) // 2 if vertical else (y2 - y1) // 2
        self.box(rect, '#1B1E23', None, r)
        v = max(0., min(1., float(value)))
        if vertical:
            h = round((y2 - y1) * v)
            if h > 2:
                self.box((x1, y2 - h, x2, y2), color, None, min(r, h // 2))
        else:
            w = round((x2 - x1) * v)
            if w > 2:
                self.box((x1, y1, x1 + w, y2), color, None, min(r, w // 2))

    def chip(self, x, y, text):
        w = cd._width(text.upper(), 11, 'small', 1.1) + 22
        self.box((x, y, x + w, y + 24), S2, LINE, 12)
        self.text(x + 11, y + 12, text.upper(), 11, MUTE, 'small', 1.1)
        return w

    # chrome -------------------------------------------------------------------------------------------

    def chrome(self):
        page = self.ui['page'] if self.ui['page'] in TITLES else 'drive'
        self.put(cd._asset_variant('badge', 28, 28), 16, 14)
        if not self.dry:
            wordmark = cd._asset_variant('wordmark', 100, 16, 'contain')
            self.put(wordmark, 54, 28 - (wordmark.height // 2 if wordmark else 0))
        self.text(WIDTH / 2, 28, TITLES[page], 20, WHITE, 'display', .4, 'c')
        edge = self._status_cluster()
        self._profile_key(edge - 12)
        self._search_key(edge - 12 - 156 - 10)
        self._demo_key(edge - 12 - 156 - 10 - 150 - 8)
        # rail
        for i, (name, label) in enumerate(NAV):
            y = TITLE_H + 16 + i * 46
            rect = (12, y, RAIL_W - 12, y + 40)
            action = f'nav:{name}'
            self.hit(rect, action)
            if self.dry:
                continue
            hover, _ = self.state_of(action, False)
            if page == name:
                self.box(rect, S3, LINE2, 10, highlight=True)
            color = WHITE if page == name else SILVER if hover else DIM
            self._icon(name, 36, y + 20, color)
            self.text(58, y + 20, label, 15, color, 'small', .4)
        # rail footer: controls state and the one key that changes it
        fy = HEIGHT - 92
        self.box((12, fy, RAIL_W - 12, HEIGHT - 12), S1, LINE, 12)
        self.led(28, fy + 22, 'go' if self.run else None)
        self.label(40, fy + 22, 'Controls running' if self.run else 'Controls stopped', 11, DIM)
        if self.run:
            self.button((24, fy + 40, RAIL_W - 24, fy + 68), 'Stop controls', 'stop', size=11)
        else:
            self.button((24, fy + 40, RAIL_W - 24, fy + 68), 'Start controls', 'start', size=11)
        # a flashed message shows as a toast in the corner
        msg = self.m.get('msg')
        if msg and not self.dry:
            w = min(520, cd._width(msg, 14, 'body') + 52)
            x2, y2 = WIDTH - 20, HEIGHT - 20
            self.box((x2 - w, y2 - 44, x2, y2), S3, LINE2, 12)
            self.led(x2 - w + 20, y2 - 22, 'go')
            self.fit(x2 - w + 34, y2 - 22, msg, 14, WHITE, 'body', 0, w - 46)

    def status_items(self):
        """The four lights of the title bar as (name, state): both hands, the game output, and game forces. Shared with the web window."""
        m, s = self.m, self.s
        left, right = m.get('tracking') or (False, False)
        if s.get('wheel_output'):
            out = 'Wheel'
        elif s.get('gamepad'):
            out = 'Gamepad'
        else:
            out = 'Monitor'
        held = m.get('dashboard_open') or m.get('paused')
        return (('L', 'go' if (self.run and left) else ('stop' if self.run else None)),
                ('R', 'go' if (self.run and right) else ('stop' if self.run else None)),
                (out, (('warn' if held else 'go') if out != 'Monitor' else None) if self.run else None),
                ('Forces', 'go' if (self.run and s.get('wheel_dynamics')) else None))

    def _status_cluster(self):
        items = self.status_items()
        widths = [cd._width(t.upper(), 11, 'small', 1.3) + 22 for t, _ in items]
        total = sum(widths) + 12 * (len(items) - 1) + 24
        x2 = WIDTH - 16
        x = x2 - total
        edge = x
        self.box((x, 11, x2, 45), S1, LINE, 9)
        x += 12
        for (text, state), w in zip(items, widths):
            self.led(x + 5, 28, state)
            self.text(x + 16, 28, text.upper(), 11, MUTE if state else DIM, 'small', 1.3)
            x += w + 12
        return edge

    def _demo_key(self, right):
        """The preview key (a flask): pretend states, to see what each state looks like without changing anything real."""
        rect = (right - 34, 11, right, 45)
        action = 'demo:close' if self.ui.get('demo') else 'demo:open'
        self.hit(rect, action)
        if self.dry:
            return
        hover, _ = self.state_of(action, False)
        on = bool(self.ui.get('demo'))
        self.box(rect, S4 if on else S2 if hover else S1, '#4A515C' if on else EDGE if hover else LINE, 9)
        color = WHITE if on or hover else MUTE
        cx = (rect[0] + rect[2]) / 2
        d = self.d
        d.line((cx - 3, 18, cx - 3, 26), fill=color, width=2)
        d.line((cx + 3, 18, cx + 3, 26), fill=color, width=2)
        d.line((cx - 3, 26, cx - 8, 36), fill=color, width=2)
        d.line((cx + 3, 26, cx + 8, 36), fill=color, width=2)
        d.line((cx - 8, 36, cx + 8, 36), fill=color, width=2)
        d.line((cx - 5, 17, cx + 5, 17), fill=color, width=2)

    def _demo_menu(self):
        demo = self.ui.get('demo')
        if not demo:
            return
        x2 = WIDTH - 16
        box = (x2 - 330, 56, x2, 56 + 60 + 6 * 40 + 56)
        self.box(box, '#14161A', LINE2, 14)
        self.label(box[0] + 18, box[1] + 26, 'Preview', 12, WARN)
        self.text(box[0] + 18, box[1] + 48, 'Pretend states. Nothing real changes.', 13, DIM)
        for i, (key, title) in enumerate((('run', 'Controls running'), ('left', 'Left hand tracked'), ('right', 'Right hand tracked'), ('menu', 'VR menu open'),
                                          ('paused', 'Output paused'), ('driving', 'Simulated driving'))):
            y = box[1] + 80 + i * 40
            self.text(box[0] + 18, y, title, 15, WHITE)
            self.switch(box[2] - 58, y - 11, bool(demo[key]), f'demo:{key}')
        self.button((box[0] + 18, box[3] - 48, box[2] - 18, box[3] - 14), 'End preview', 'demo:close', size=12)

    def _search_key(self, right):
        """Opens the command palette (also Ctrl K)."""
        rect = (right - 150, 11, right, 45)
        self.hit(rect, 'palette:open')
        if self.dry:
            return
        hover, _ = self.state_of('palette:open', False)
        self.box(rect, S2 if hover else S1, EDGE if hover else LINE, 9)
        d = self.d
        d.ellipse((rect[0] + 14, 22, rect[0] + 26, 34), outline=DIM, width=2)
        d.line((rect[0] + 25, 33, rect[0] + 30, 38), fill=DIM, width=2)
        self.text(rect[0] + 40, 28, 'Search', 13, MUTE, 'body')
        self.box((rect[2] - 56, 17, rect[2] - 8, 39), S3, None, 5)
        self.text(rect[2] - 32, 28, 'Ctrl K', 10, MUTE, 'small', .4, 'c')

    def _profile_key(self, right):
        """The active input profile in the title bar; it opens the profile list (the same key as Carbon Dash's header)."""
        import window_layout
        rect = (right - 156, 11, right, 45)
        self.hit(rect, 'profiles:0')
        if self.dry:
            return
        hover, _ = self.state_of('profiles:0', False)
        self.box(rect, S3 if hover else S2, EDGE if hover else LINE2, 9, highlight=True)
        self.label(rect[0] + 12, 28, 'Profile', 10, DIM)
        self.fit(rect[0] + 64, 28, str(window_layout._profile_name(self)).upper(), 15, SILVER, 'display', .6, 84, 'l', minimum=10)

    def _icon(self, name, cx, cy, color):
        d = self.d
        if name == 'drive':
            d.ellipse((cx - 9, cy - 9, cx + 9, cy + 9), outline=color, width=2)
            d.ellipse((cx - 2, cy - 2, cx + 2, cy + 2), outline=color, width=1)
            d.line((cx - 8, cy - 1, cx - 2, cy), fill=color, width=2)
            d.line((cx + 8, cy - 1, cx + 2, cy), fill=color, width=2)
            d.line((cx, cy + 2, cx, cy + 9), fill=color, width=2)
        elif name == 'wheel':
            d.polygon(((cx, cy - 9), (cx + 8, cy - 4), (cx + 8, cy + 5), (cx, cy + 10), (cx - 8, cy + 5), (cx - 8, cy - 4)), outline=color, width=2)
            d.line((cx - 8, cy - 4, cx, cy + 1, cx + 8, cy - 4), fill=color, width=2)
            d.line((cx, cy + 1, cx, cy + 10), fill=color, width=2)
        elif name == 'feel':
            d.line([(cx - 10 + i, cy + 6 - 12 * math.sin(i / 20 * math.pi) ** 2 * (1 if i < 10 else 1)) for i in range(21)], fill=color, width=2)
        elif name == 'buttons':
            d.rounded_rectangle((cx - 11, cy - 5, cx + 11, cy + 6), radius=5, outline=color, width=2)
            d.line((cx - 6, cy - 2, cx - 6, cy + 3), fill=color, width=2)
            d.line((cx - 8, cy, cx - 3, cy), fill=color, width=2)
            d.ellipse((cx + 3, cy - 2, cx + 6, cy + 1), fill=color)
        else:
            for row, knob in ((-5, -3), (5, 3)):
                d.line((cx - 10, cy + row, cx + 10, cy + row), fill=color, width=2)
                d.ellipse((cx + knob - 3, cy + row - 3, cx + knob + 3, cy + row + 3), fill=WIN, outline=color, width=2)

    # pages --------------------------------------------------------------------------------------------

    def build(self):
        self.chrome()
        self._build_page()
        self._demo_menu()
        import slipstream_palette
        slipstream_palette.draw(self)
        return self

    def _build_page(self):
        page = self.ui['page']
        import slipstream_controls
        if page == 'setup' and 'welcome_step' in self.ui:
            import slipstream_welcome
            slipstream_welcome.welcome(self)
            return
        if page == 'buttons':
            slipstream_controls.controls(self)
            return
        {'drive': self.drive, 'wheel': self.wheel, 'feel': self.feel, 'setup': self.settings}.get(page, self.drive)()
        return

    # DRIVE
    def _state(self):
        m, s = self.m, self.s
        if m.get('status'):
            return 'warn', 'Attention', 'Controls need attention', m['status']
        if not self.run and m.get('starting'):
            return None, 'Starting', 'Starting the controls', m['starting']
        if not self.run:
            return None, 'Stopped', 'Controls are stopped', 'Start controls and the wheel appears where you are looking.'
        if m.get('dashboard_open'):
            return 'warn', 'Wheel released', 'The VR menu is open', 'Game output is held neutral until you close the SteamVR menu.'
        if m.get('paused'):
            return 'warn', 'Paused', 'Output paused', 'The game sees a centred wheel and idle pedals until you resume.'
        left, right = m.get('tracking') or (False, False)
        if not (left and right):
            side = 'Left' if not left else 'Right'
            return 'warn', 'Wheel released', f'{side} hand not tracked', f'Bring the {side.lower()} controller back into view, then take the wheel again.'
        out = 'a racing wheel and an Xbox pad' if (s.get('wheel_output') and s.get('gamepad')) else 'a racing wheel' if s.get('wheel_output') else 'an Xbox pad' if s.get('gamepad') else None
        sub = f'Steering and pedals go to the game as {out}.' if out else 'Game output is off. Everything here still works.'
        return 'go', 'Live', 'Output live', sub

    def drive(self):
        m, s = self.m, self.s
        x1, y1, x2, y2 = CONTENT
        state, eyebrow, title, sub = self._state()
        # status card
        hero = (x1, y1, x2, y1 + 118)
        warn = state == 'warn'
        self.box(hero, '#1A160E' if warn else S1, '#6B5320' if warn else LINE, 14)
        if not self.dry:
            glow = {'go': GO, 'warn': WARN}.get(state)
            if glow:
                g = _glow(glow, 72)
                self.put(g, x1 + 46 - 36, y1 + 59 - 36)
        self.led(x1 + 46, y1 + 59, state)
        self.label(x1 + 84, y1 + 34, eyebrow, 12, WARN if warn else DIM)
        self.fit(x1 + 84, y1 + 64, title, 32, WHITE, 'display', 0, 620)
        self.fit(x1 + 84, y1 + 94, sub, 14, MUTE, 'body', 0, 700)
        if self.run:
            paused = bool(m.get('paused'))
            self.button((x2 - 380, y1 + 37, x2 - 250, y1 + 81), 'Resume' if paused else 'Pause', 'pause', warn=paused, size=13)
            self.button((x2 - 236, y1 + 30, x2 - 24, y1 + 88), 'Recenter', 'recenter', primary=True, size=17)
        else:
            self.button((x2 - 260, y1 + 30, x2 - 24, y1 + 88), 'Start controls', 'start', primary=True, size=16)
        # steering card
        top = y1 + 134
        game_top = y2 - 170
        steer = (x1, top, x1 + 780, game_top - 16)
        self.card(steer, 'Steering')
        half = max(1., float(s['steering_range']))
        lock = round(2 * half)
        cx = steer[2] - 18
        for text in (f'{round(float(s["smoothing"]) * 100)}% smoothing', f'{round(float(s["deadzone"]) * 100)}% dead zone', f'{lock}° lock'):
            w = cd._width(text.upper(), 11, 'small', 1.1) + 22
            cx -= w
            self.chip(cx, steer[1] + 12, text)
            cx -= 6
        angle = cd.shown_angle(m)
        fraction = max(-1., min(1., angle / half))
        lit = int(round(abs(fraction) * 20))
        sign = 0 if lit == 0 else (1 if fraction > 0 else -1)
        size = 330
        gx, gy = (steer[0] + steer[2]) / 2, steer[1] + 52 + size / 2
        if not self.dry:
            self.put(_ring(lit, sign, size), gx - size / 2, gy - size / 2)
            wheel = cd._asset_variant('wheel', 190, 190)
            if wheel:
                rotated = wheel.rotate(-round(angle * 2) / 2, resample=Image.Resampling.BICUBIC, expand=False)
                self.put(rotated, gx - 95, gy - 106)
        self.number(gx, steer[3] - 58, f'{"+" if angle > .5 else ""}{round(angle)}°', 48, WHITE, 'c')
        self.label(gx, steer[3] - 24, 'Centre' if abs(angle) < 1.5 else 'Right' if angle > 0 else 'Left', 12, DIM, 'c')
        # pedals card
        side_x = steer[2] + 16
        pedals = (side_x, top, x2, top + 230)
        self.card(pedals, 'Pedals', 'Triggers')
        throttle, brake = float(m.get('throttle') or 0), float(m.get('brake') or 0)
        swap = bool(s.get('swap_pedals'))
        col_w = (pedals[2] - pedals[0]) / 2
        for i, (name, value, color, hand) in enumerate((('Brake', brake, STOP, 'R' if swap else 'L'), ('Throttle', throttle, GO, 'L' if swap else 'R'))):
            cxp = pedals[0] + col_w * i + col_w / 2
            self.bar((round(cxp - 22), pedals[1] + 46, round(cxp + 22), pedals[1] + 136), value, color, vertical=True)
            self.number(cxp, pedals[1] + 166, round(max(0., min(1., value)) * 100), 30, WHITE, 'c', '%')
            self.label(cxp, pedals[1] + 204, f'{name} · {hand}', 11, DIM, 'c')
        # quick settings card
        quick = (side_x, pedals[3] + 16, x2, steer[3])
        self.card(quick, 'Quick settings')
        qx1, qx2 = quick[0] + 18, quick[2] - 18
        rows = quick[1] + 66
        self.setting(qx1, qx2 - 60, rows, 'Show wheel in VR')
        visible = bool(s['wheel_visible'])
        self.switch(qx2 - 40, rows - 11, visible, f'set:wheel_visible:{0 if visible else 1}')
        self.line((qx1, rows + 26), (qx2, rows + 26))
        rows += 56
        self.setting(qx1, qx2 - 190, rows, 'Grip', 'Hold to steer, or press to grab')
        mode = s['mode']
        self.segmented((qx2 - 180, rows - 17, qx2, rows + 17), (('Hold', 'set:mode:hold', mode == 'hold'), ('Toggle', 'set:mode:toggle', mode == 'toggle')))
        self.line((qx1, rows + 28), (qx2, rows + 28))
        rows += 62
        vib = float(s['ffb_strength'])
        self.setting(qx1, qx2, rows - 18, 'Vibration', 'Game forces through the controllers')
        self.text(qx2, rows - 26, 'Off' if vib <= 0 else f'{round(vib * 100)}%', 15, WHITE, 'display', 0, 'r')
        self.meter('vib', qx1, rows + 6, qx2 - qx1)
        self._game_sees((x1, game_top, x2, y2))

    def _game_sees(self, box):
        """What the game receives: the three axes as the game gets them, and which of the wheel's 32 buttons are in use."""
        m, s = self.m, self.s
        held = bool(window_layout.neutral_state(m)) or not self.run
        self.card(box, 'What the game sees', 'Check here first if a game does not respond')
        half = max(1., float(s['steering_range']))
        hands = max(-1., min(1., cd.shown_angle(m) / half))
        steer = 0. if held else controls.response(hands, float(s['deadzone']), s.get('steer_curve', 'linear'), s.get('curve_points'))
        throttle, brake = (0., 0.) if held else (max(0., min(1., float(m.get('throttle') or 0))), max(0., min(1., float(m.get('brake') or 0))))
        x1, y1 = box[0] + 18, box[1] + 50
        bar_w = 330
        for i, (name, value, color, shown) in enumerate((('Steering', steer, SILVER, f'{round(steer * 100):+d}'), ('Throttle', throttle, GO, f'{round(throttle * 100)}'), ('Brake', brake, STOP, f'{round(brake * 100)}'))):
            y = y1 + i * 36
            self.label(x1, y + 8, name, 11, DIM)
            track = (x1 + 90, y + 2, x1 + 90 + bar_w, y + 14)
            self.box(track, '#1B1E23', None, 6)
            if not self.dry:
                if i == 0:
                    mid = (track[0] + track[2]) / 2
                    edge = mid + (track[2] - track[0]) / 2 * value
                    if abs(edge - mid) > 3:
                        self.box((round(min(mid, edge)), track[1], round(max(mid, edge)), track[3]), color, None, 5)
                    self.line((mid, track[1] - 3), (mid, track[3] + 3), LINE2)
                elif value > .01:
                    self.box((track[0], track[1], track[0] + max(8, round((track[2] - track[0]) * value)), track[3]), color, None, 5)
            self.text(track[2] + 44, y + 8, shown, 14, MUTE if held else WHITE, 'display', 0, 'r')
        used = self._numbers_in_use()
        pressed = set() if held else {int(n) for n in (m.get('game_buttons') or ())}
        gx = box[0] + 18 + 90 + bar_w + 80
        self.label(gx, y1 + 8, 'Wheel buttons', 11, DIM)
        cols = 16
        cell = (box[2] - 18 - gx - 4 * (cols - 1)) / cols
        for n in range(1, 33):
            cx = gx + ((n - 1) % cols) * (cell + 4)
            cy = y1 + 24 + ((n - 1) // cols) * 32
            rect = (round(cx), round(cy), round(cx + cell), round(cy + 28))
            on = n in used
            down = n in pressed
            self.box(rect, WHITE if down else S3 if on else '#16191D', '#FFFFFF' if down else EDGE if on else LINE, 5)
            self.text((rect[0] + rect[2]) / 2, (rect[1] + rect[3]) / 2, str(n), 10, INK if down else SILVER if on else '#4A515C', 'small', 0, 'c')
        self.text(gx, y1 + 24 + 2 * 32 + 8, 'A white number is pressed now. Brighter outlines have something assigned (change them under Controls).', 12, DIM)
        if held and self.run:
            self.text(box[0] + 18 + 90, y1 + 3 * 36 + 4, 'Output is held neutral right now.', 12, WARN)

    def _numbers_in_use(self):
        """The wheel button numbers (1-32) that have something assigned to them."""
        m, s = self.m, self.s
        used = {int(e['wheel']) for e in (s.get('button_map') or {}).values() if isinstance(e, dict) and e.get('wheel')}
        view = m.get('assign') or {'controls': assign_page.controls_for(None), 'functions': assign_page.function_controls()}
        controls_ = view['controls']
        st = cd._assign_state(s, self.ui, controls_ + (view.get('functions') or assign_page.function_controls()))
        for c in controls_:
            for sl in c['slots']:
                number = c.get('numbers', {}).get(sl)
                if number and any(cd._slot_input(st['profile'], layer, c, sl) for layer in (0, 1)):
                    used.add(int(number))
        return used

    # FEEL
    def feel(self):
        s = self.s
        x1, y1, x2, y2 = CONTENT
        left = (x1, y1, x1 + 660, y2)
        self.card(left, 'Response')
        ui = self.ui
        self.switch(left[2] - 58, left[1] + 13, bool(ui.get('feel_cmp')), 'feel:cmp')
        self.text(left[2] - 70, left[1] + 24, 'Compare to saved', 13, MUTE, 'body', 0, 'r')
        base = ui.get('feel_base') or {}
        changed = any(base.get(k) is not None and base[k] != s.get(k) for k in panel_ui.FEEL_KEYS)
        self.button((left[0] + 130, left[1] + 10, left[0] + 262, left[1] + 38), 'Keep changes', 'feel:keep', disabled=not changed, size=11)
        self.button((left[0] + 270, left[1] + 10, left[0] + 356, left[1] + 38), 'Revert', 'feel:revert', disabled=not changed, size=11)
        if changed:
            self.led(left[0] + 376, left[1] + 24, 'warn')
            self.label(left[0] + 388, left[1] + 24, 'Not saved', 10, WARN)
        # the response curve: dead zone in the middle, straight after it (what the bridge does today)
        plot = (left[0] + 18, left[1] + 46, left[2] - 18, left[1] + 380)
        self.box(plot, S2, LINE, 12)
        px1, py1, px2, py2 = plot[0] + 30, plot[1] + 22, plot[2] - 30, plot[3] - 34
        cxp, cyp = (px1 + px2) / 2, (py1 + py2) / 2
        dead = float(s['deadzone'])
        if not self.dry:
            for i in range(5):
                gx = px1 + (px2 - px1) * i / 4
                gy = py1 + (py2 - py1) * i / 4
                self.d.line((gx, py1, gx, py2), fill=LINE2, width=1)
                self.d.line((px1, gy, px2, gy), fill=LINE2, width=1)
            dw = (px2 - px1) / 2 * dead
            if dw > 0:
                self.box((round(cxp - dw), round(py1), round(cxp + dw), round(py2)), '#251F12', None, 2)

            curve = s.get('steer_curve', 'linear')
            base = ui.get('feel_base') if ui.get('feel_cmp') else None

            def at(x, dz=dead, name=curve):
                return controls.response(x, dz, name, s.get('curve_points') if dz == dead else (ui.get('feel_base') or {}).get('curve_points'))

            def path(dz, name):
                return [(cxp + (px2 - px1) / 2 * (i / 60 - 1), cyp - (py2 - py1) / 2 * at(i / 60 - 1, dz, name)) for i in range(121)]
            sheet = Image.new('RGBA', ((plot[2] - plot[0]) * 2, (plot[3] - plot[1]) * 2), (0, 0, 0, 0))
            draw = ImageDraw.Draw(sheet)
            if base and base.get('deadzone') is not None:
                saved = path(float(base['deadzone']), base.get('steer_curve') or 'linear')
                for i in range(0, len(saved) - 1, 4):
                    draw.line([((x - plot[0]) * 2, (y - plot[1]) * 2) for x, y in saved[i:i + 3]], fill='#858D99', width=5)
            draw.line([((x - plot[0]) * 2, (y - plot[1]) * 2) for x, y in path(dead, curve)], fill=SILVER, width=7, joint='curve')
            self.img.alpha_composite(sheet.reduce(2), (plot[0], plot[1]))
            half = max(1., float(s['steering_range']))
            hand = max(-1., min(1., cd.shown_angle(self.m) / half))
            dx, dy = cxp + (px2 - px1) / 2 * hand, cyp - (py2 - py1) / 2 * at(hand)
            self.d.ellipse((dx - 15, dy - 15, dx + 15, dy + 15), outline='#4A515C', width=2)
            self.d.ellipse((dx - 7, dy - 7, dx + 7, dy + 7), fill=WHITE)
        self.label(px1, py2 + 20, 'Full left', 11)
        self.label(cxp, py2 + 20, 'Hands', 11, DIM, 'c')
        self.label(px2, py2 + 20, 'Full right', 11, DIM, 'r')
        # steering range, dead zone, smoothing
        rx1, rx2 = left[0] + 18, left[2] - 18
        y = plot[3] + 36
        current = s.get('steer_curve', 'linear')
        self.setting(rx1, rx2 - 320, y, 'Curve', 'How fast the wheel responds near the centre')
        self.segmented((rx2 - 300, y - 16, rx2, y + 16), (('Linear', 'set:steer_curve:linear', current == 'linear'), ('Soft centre', 'set:steer_curve:soft', current == 'soft'),
                                                         ('Sharp', 'set:steer_curve:sharp', current == 'sharp')), 11)
        self.line((rx1, y + 26), (rx2, y + 26))
        y += 56
        lock = round(2 * float(s['steering_range']))
        self.setting(rx1, rx2 - 200, y, 'Steering range', 'Lock to lock, as games show it. Set the same in the game.')
        self.stepper(rx2 - 150, y - 15, f'{lock}°', 'steering_range')
        y += 46
        px = rx2
        for value in (900, 540, 450, 360, 270):
            w = 52
            px -= w
            self.button((px, y - 13, px + w - 6, y + 13), str(value), f'set:steering_range:{value / 2:g}', on=lock == value, size=12)
        self.line((rx1, y + 26), (rx2, y + 26))
        y += 64
        self.setting(rx1, rx2 - 300, y - 18, 'Centre dead zone', 'Small moves near the centre do nothing')
        self.text(rx2, y - 26, 'None' if dead <= 0 else f'{round(dead * 100)}%', 15, WHITE, 'display', 0, 'r')
        self.meter('dead', rx1, y + 4, rx2 - rx1)
        y += 72
        smooth = float(s['smoothing'])
        off = not panel_ui.key_enabled(s, 'smoothing')
        self.setting(rx1, rx2 - 300, y - 18, 'Hand smoothing', 'Calms shaky hands; off with Game resistance' if off else 'Calms shaky hands, adds a little delay', off)
        self.text(rx2, y - 26, 'Off' if smooth <= 0 else f'{round(smooth * 100)}%', 15, '#4A515C' if off else WHITE, 'display', 0, 'r')
        self.meter('smooth', rx1, y + 4, rx2 - rx1, disabled=off)
        # game forces
        right = (left[2] + 16, y1, x2, y2)
        self.card(right, 'Game forces')
        fx1, fx2 = right[0] + 18, right[2] - 18
        forces = panel_ui.forces_on(s)
        self.segmented((fx2 - 170, right[1] + 10, fx2, right[1] + 40), (('Off', 'set:wheel_dynamics:0', not forces), ('On', 'set:wheel_dynamics:1', forces)))
        y = right[1] + 82
        held = s['held_response']
        self.segmented((fx1, y - 18, fx2, y + 18), (('Direct hands', 'set:held_response:Direct hands', held == 'Direct hands'),
                                                    ('Game resistance', 'set:held_response:Game resistance', held == 'Game resistance')), 12, disabled=not forces)
        if not forces:
            hint = 'Game forces are off. The wheel only follows your hands.'
        elif panel_ui.game_resistance(s):
            hint = 'Game forces push back on the wheel while you hold it.'
        else:
            hint = 'The wheel follows your hands. Game forces move it after you let go.'
        self.fit(fx1, y + 36, hint, 13, DIM, 'body', 0, fx2 - fx1)
        y += 96
        for name, title, hint, key, shown in (
                ('weight', 'Weight', 'How heavy it feels; Game resistance only', 'wheel_inertia', f'{round(float(s["wheel_inertia"]))}%'),
                ('resist', 'Resistance', 'How hard the game pushes back', 'resistance_strength', f'{round(float(s["resistance_strength"]) * 100)}%'),
                ('vib', 'Vibration', 'Game forces through the controllers', 'ffb_strength', 'Off' if float(s['ffb_strength']) <= 0 else f'{round(float(s["ffb_strength"]) * 100)}%')):
            off = not panel_ui.key_enabled(s, key)
            self.setting(fx1, fx2 - 120, y - 18, title, hint, off)
            self.text(fx2, y - 26, shown, 15, '#4A515C' if off else WHITE, 'display', 0, 'r')
            self.meter(name, fx1, y + 4, fx2 - fx1, disabled=off)
            y += 76
        self.line((fx1, y - 18), (fx2, y - 18))
        y += 14
        adv_off = not forces
        self.setting(fx1, fx2 - 170, y, 'Return to centre', 'Damping when you let go', adv_off)
        self.stepper(fx2 - 150, y - 15, round(float(s['wheel_damping'])), 'wheel_damping', disabled=adv_off)
        y += 58
        reverse = bool(s['reverse_force'])
        self.setting(fx1, fx2 - 200, y, 'Force direction', 'For games that push the wrong way', adv_off)
        self.segmented((fx2 - 190, y - 16, fx2, y + 16), (('Normal', 'set:reverse_force:0', not reverse), ('Reversed', 'set:reverse_force:1', reverse)), disabled=adv_off)
        y += 58
        swap = bool(s['swap_pedals'])
        self.setting(fx1, fx2 - 60, y, 'Swap pedals', 'Left trigger is throttle, right is brake' if swap else 'Right trigger is throttle, left is brake')
        self.switch(fx2 - 40, y - 11, swap, 'tog:swap_pedals')

    # WHEEL
    def _arrow(self, rect, direction, action):
        if self.dry:
            return
        x1, y1, x2, y2 = rect
        hover, pressed = self.state_of(action, False)
        cx, cy = (x1 + x2) / 2, (y1 + y2) / 2 + (1 if pressed else 0)
        color = WHITE if hover else SILVER
        sign = -1 if direction in ('left', 'up') else 1
        if direction in ('left', 'right'):
            tip, tail = (cx + sign * 9, cy), (cx - sign * 9, cy)
            heads = ((tip[0] - sign * 6, cy - 6), (tip[0] - sign * 6, cy + 6))
        else:
            tip, tail = (cx, cy + sign * 9), (cx, cy - sign * 9)
            heads = ((cx - 6, tip[1] - sign * 6), (cx + 6, tip[1] - sign * 6))
        self.d.line((tail, tip), fill=color, width=2)
        for head in heads:
            self.d.line((head, tip), fill=color, width=2)

    def _fit_picture(self, picture, box, zoom=1.):
        x1, y1, x2, y2 = box
        scale = min((x2 - x1) / picture.width, (y2 - y1) / picture.height) * zoom
        shown = picture.resize((max(1, round(picture.width * scale)), max(1, round(picture.height * scale))), Image.Resampling.LANCZOS)
        w, h = x2 - x1, y2 - y1
        if shown.width > w or shown.height > h:                 # zoomed in: the middle of the picture fills the box
            left, top = max(0, (shown.width - w) // 2), max(0, (shown.height - h) // 2)
            shown = shown.crop((left, top, left + min(w, shown.width), top + min(h, shown.height)))
        self.put(shown, x1 + (w - shown.width) // 2, y1 + (h - shown.height) // 2)

    def _parts_list(self, box):
        """What was found on the loaded model: each part, its kind, and the wheel button numbers that move it."""
        x1, y1, x2, y2 = box
        parts = list(self.m.get('model_parts') or ())
        if not parts:
            self.text(x1, y1 + 20, 'No named buttons, dials or paddles were found on this model.', 13, DIM)
            return
        per = max(1, (y2 - y1 - 44) // 34)
        pages = (len(parts) + per - 1) // per
        page = min(int(self.ui.get('wpage', 0)), pages - 1)
        mapped = {}
        for entry in (self.s.get('button_map') or {}).values():
            if isinstance(entry, dict) and entry.get('part') and entry.get('wheel'):
                mapped.setdefault(entry['part'], []).append(int(entry['wheel']))
        for i, (pid, label, kind) in enumerate(parts[page * per:(page + 1) * per]):
            y = y1 + i * 34
            self.button((x1, y, x2, y + 30), '', f'rig:part:{pid}', on=pid == self.ui.get('wpart'), size=11)       # click a part: it plays on the wheel in the headset
            self.fit(x1 + 12, y + 15, label, 14, WHITE, 'body', 0, (x2 - x1) * .5)
            self.label(x1 + (x2 - x1) * .56, y + 15, kind.replace('_', ' '), 10)
            numbers = ', '.join(str(n) for n in sorted(mapped.get(pid, ())))
            self.text(x2 - 12, y + 15, f'Wheel {numbers}' if numbers else 'No button', 12, SILVER if numbers else DIM, 'small', .4, 'r')
        self.text(x1, y2 - 18, 'Click a part to play it on the wheel in the headset.' if not self.ui.get('wpart') else 'Playing on the wheel. Click it again to stop.', 12, DIM)
        if pages > 1:
            by = y2 - 32
            self.button((x2 - 186, by, x2 - 142, by + 30), '‹', f'wpage:{max(0, page - 1)}', disabled=page == 0, size=17)
            self.text(x2 - 90, by + 15, f'{page + 1} / {pages}', 13, SILVER, 'body', 0, 'c')
            self.button((x2 - 44, by, x2, by + 30), '›', f'wpage:{min(pages - 1, page + 1)}', disabled=page == pages - 1, size=17)

    def wheel(self):
        m, s = self.m, self.s
        x1, y1, x2, y2 = CONTENT
        preview = m.get('model_preview')
        custom = preview is not None
        controls = int(m.get('model_controls') or 0)
        status = m.get('model_status')
        title, detail, bad = status or ('Built-in wheel', '', False)
        model_size = m.get('model_diameter')
        width_cm = round(float(model_size) * 100) if model_size else round(float(s['wheel_width']) * 100)
        x_cm, y_cm, z_cm = (round(float(s[k]) * 100) for k in ('offset_x', 'offset_y', 'offset_z'))
        step = int(self.ui['step'])
        top = 510
        # the wheel you hold: its picture and the side view of where it sits
        view = (x1, y1, x1 + 800, y1 + top)
        self.card(view)
        self.label(view[0] + 18, view[1] + 26, 'Your wheel', 12, DIM)
        self.fit(view[0] + 18, view[1] + 58, str(title), 28, WHITE, 'display', .3, 560)
        cx = view[0] + 18
        for chip in (('Your model', f'{controls} controls found' if controls else 'No named controls') if custom else ('Built in', 'No parts to move')):
            cx += self.chip(cx, view[1] + 78, chip) + 6
        for i, name in enumerate(('Wheel', 'Side view')):
            box = (view[0] + 18 + i * 392, view[1] + 116, view[0] + 18 + i * 392 + 374, view[1] + top - 18)
            self.box(box, '#0B0C0E', LINE, 12)
            self.label(box[0] + 14, box[1] + 22, name, 11, DIM)
            if i == 0 and custom:
                self.hit((box[0], box[1] + 36, box[2], box[3]), 'orbit:drag')      # drag turns the model, scroll zooms (airstint_ui.PanelHost); the keys below win where they sit
            if self.dry:
                continue
            inner = (box[0] + 16, box[1] + 40, box[2] - 16, box[3] - 16)
            if i == 0:
                orbit = list(self.ui.get('orbit') or (0, 0)) if custom else [0, 0]
                away = custom and (round(orbit[0]) % 360 or round(orbit[1]))
                picture = (m.get('model_view') if away and m.get('model_view') is not None else preview) if custom else cd._builtin_preview()
                turn = round(cd.shown_angle(m) * 2) / 2 if (self.run and not away) else 0.
                if turn:
                    picture = picture.rotate(-turn, resample=Image.Resampling.BICUBIC, expand=False)      # the picture turns with your hands, as the wheel does in the headset
                self._fit_picture(picture, (inner[0], inner[1], inner[2], inner[3] - (84 if custom and controls else 44 if custom else 0)), float(self.ui.get('zoom', 1.)) if custom else 1.)
                if custom and away and m.get('model_view') is None:
                    self.text((inner[0] + inner[2]) / 2, (inner[1] + inner[3]) / 2, 'Drawing this side...', 14, DIM, 'body', 0, 'c')
                if custom:
                    self.text(box[2] - 14, box[1] + 22, 'Drag to turn · scroll to zoom', 11, DIM, 'small', 1.1, 'r')
                elif self.run:
                    self.text(box[2] - 14, box[1] + 22, 'Turns with your hands', 11, DIM, 'small', 1.1, 'r')
            else:
                self._fit_picture(cd._side_view(width_cm, y_cm, z_cm, float(s['tilt'])), inner)
        if custom:
            by = view[1] + top - 18 - 46 - (40 if controls else 0)
            current = self.ui.get('wview', 'front')                                        # 'free' once the model has been dragged: no preset is lit
            self.segmented((view[0] + 30, by, view[0] + 30 + 264, by + 32), tuple((name.capitalize(), f'wview:{name}', current == name) for name in ('front', 'side', 'back', 'top')), 11)
            if controls:
                shading = str(s.get('wheel_shading', 'lit'))
                self.button((view[0] + 30, by + 40, view[0] + 130, by + 72), 'Animate', 'rig_demo', on=bool(m.get('rig_demo')), size=11)
                self.button((view[0] + 138, by + 40, view[0] + 258, by + 72), 'Shade ' + shading, 'cyc:wheel_shading', on=shading == 'lit', size=11)
        # the model: choose, inspect, and what a loaded model can do
        pc = (view[2] + 16, y1, x2, y1 + top)
        self.card(pc, 'Wheel model')
        px1, px2 = pc[0] + 18, pc[2] - 18
        reset = custom or bad or bool(s.get('wheel_model'))
        keys = [('Choose file', 'model', not custom)]
        if custom:
            keys.append(('Inspect 3D', 'inspect', False))
        if reset:
            keys.append(('Reset to built-in', 'model_clear', False))
        kw = (px2 - px1 - 10 * (len(keys) - 1)) / len(keys)
        for i, (label, action, primary) in enumerate(keys):
            self.button((round(px1 + i * (kw + 10)), pc[1] + 46, round(px1 + i * (kw + 10) + kw), pc[1] + 84), label, action, primary=primary, size=12)
        if custom or bad:
            for n, line in enumerate(cd._wrap(str(detail), 13, 'body', px2 - px1)[:3]):
                self.text(px1, pc[1] + 108 + n * 18, line, 13, STOP if bad else DIM)
        else:
            self.text(px1, pc[1] + 112, 'The built-in wheel has no parts', 15, WHITE)
            for n, line in enumerate(cd._wrap('Load a .glb or .obj model and AIRSTINT finds its buttons, dials, paddles and rev lights for you.', 13, 'body', px2 - px1)[:3]):
                self.text(px1, pc[1] + 134 + n * 18, line, 13, DIM)
        if custom:
            tab = self.ui.get('wtab', 'options')
            self.segmented((px1, pc[1] + 172, px1 + 220, pc[1] + 202), (('Options', 'wtab:options', tab == 'options'), (f'Parts · {len(m.get("model_parts") or ())}', 'wtab:parts', tab == 'parts')), 11)
        if custom and self.ui.get('wtab') == 'parts':
            self._parts_list((px1, pc[1] + 218, px2, pc[3] - 14))
        elif custom:
            y = pc[1] + 232
            self.line((px1, y - 22), (px2, y - 22))
            mine, three_d = bool(s.get('model_on', True)), bool(s.get('wheel_3d'))
            for label, hint, action, on in (('Show my model', 'Off draws the built-in wheel', 'tog:model_on', mine), ('3D beta', 'A solid 3D wheel in the headset', 'tog:wheel_3d', three_d),
                                            ('Flip', 'Turn the model back to front', 'tog:model_flip', bool(s.get('model_flip')))):
                self.setting(px1, px2 - 60, y, label, hint)
                self.switch(px2 - 40, y - 11, on, action)
                y += 44
            self.setting(px1, px2 - 190, y, 'Axis', 'Which way the model turns')
            self.button((px2 - 150, y - 15, px2, y + 15), 'Axis ' + str(s.get('model_axis', 'auto')), 'cyc:model_axis', size=11)
            y += 44
            for label, key, shown, unit in (('Roll', 'model_roll', f"{float(s.get('model_roll', 0.)):g}", 'deg'), ('Scale', 'model_scale', f"{round(float(s.get('model_scale', 100.)))}", '%')):
                self.setting(px1, px2 - 190, y, label)
                self.stepper(px2 - 150, y - 15, shown, key, unit=unit)
                y += 44
        # size, position, angle and look
        by1 = y1 + top + 16
        w = (x2 - x1 - 32) // 3
        sc, pc2, ac = (x1, by1, x1 + w, y2), (x1 + w + 16, by1, x1 + 2 * w + 16, y2), (x1 + 2 * w + 32, by1, x2, y2)
        self.card(sc, 'Size', 'From your wheel model: use Scale' if model_size else 'Width of the rim')
        self.number(sc[0] + 18, sc[1] + 86, width_cm, 56, WHITE, 'l', unit='cm')
        self.button((sc[2] - 18 - 74, sc[1] + 70, sc[2] - 18 - 40, sc[1] + 104), '−', 'inc:wheel_width:-1', disabled=bool(model_size), size=17)
        self.button((sc[2] - 18 - 34, sc[1] + 70, sc[2] - 18, sc[1] + 104), '+', 'inc:wheel_width:1', disabled=bool(model_size), size=17)
        pw = (sc[2] - sc[0] - 36 - 24) / 4
        for i, (name, cm) in enumerate((('Formula', 28), ('GT', 32), ('Road', 37), ('Truck', 45))):
            px = round(sc[0] + 18 + i * (pw + 8))
            self.button((px, sc[1] + 128, round(px + pw), sc[1] + 184), name, f'set:wheel_width:{cm / 100:.2f}', on=width_cm == cm and not model_size,
                        disabled=bool(model_size), size=12, sub=f'{cm} cm')
        if model_size:
            for n, line in enumerate(cd._wrap('A loaded model is shown at its real size. Use Scale to change it.', 13, 'body', sc[2] - sc[0] - 36)[:2]):
                self.text(sc[0] + 18, sc[1] + 210 + n * 18, line, 13, DIM)
        self.card(pc2, 'Position')
        self.segmented((pc2[2] - 138, pc2[1] + 10, pc2[2] - 18, pc2[1] + 38), (('1 cm', 'ustep:1', step == 1), ('5 cm', 'ustep:5', step == 5)), 11)
        dx, dy = pc2[0] + 18, pc2[1] + 56
        for rect, glyph, action in (((dx + 46, dy, dx + 88, dy + 42), 'up', f'off:y:{step}'), ((dx, dy + 46, dx + 42, dy + 88), 'left', f'off:x:-{step}'),
                                    ((dx + 92, dy + 46, dx + 134, dy + 88), 'right', f'off:x:{step}'), ((dx + 46, dy + 92, dx + 88, dy + 134), 'down', f'off:y:-{step}')):
            self.button(rect, '', action)
            self._arrow(rect, glyph, action)
        self.button((dx + 46, dy + 46, dx + 88, dy + 88), 'Reset', 'reset:position', size=10)
        self.button((dx + 148, dy, dx + 252, dy + 42), 'Closer', f'off:z:{step}', size=12)
        self.button((dx + 148, dy + 46, dx + 252, dy + 88), 'Farther', f'off:z:-{step}', size=12)
        for i, (label, value, plus, minus) in enumerate((('Side', x_cm, 'right', 'left'), ('Height', y_cm, 'up', 'down'), ('Reach', z_cm, 'closer', 'farther'))):
            ry = dy + 6 + i * 46
            self.label(dx + 276, ry + 4, label, 10)
            self.number(dx + 276, ry + 24, abs(value), 22, WHITE, 'l', unit='cm' if value == 0 else f'cm {plus if value > 0 else minus}')
        self.card(ac, 'Angle and look')
        yaw, tilt, opacity = float(s.get('yaw', 0.)), float(s['tilt']), float(s['wheel_opacity'])
        y = ac[1] + 72
        for label, hint, key, shown, unit in (
                ('Tilt', 'Upright' if tilt == 0 else ('Top toward you' if tilt > 0 else 'Top away from you'), 'tilt', f'{tilt:g}', 'deg'),
                ('Turn', 'Faces ahead' if yaw == 0 else ('Right side toward you' if yaw > 0 else 'Left side toward you'), 'yaw', f'{yaw:g}', 'deg'),
                ('Opacity', 'See-through' if opacity < .95 else 'Solid', 'wheel_opacity', f'{round(opacity * 100)}', '%')):
            self.setting(ac[0] + 18, ac[2] - 190, y, label, hint)
            self.stepper(ac[2] - 168, y - 15, shown, key, unit=unit)
            y += 56
        if controls:
            self.setting(ac[0] + 18, ac[2] - 80, y, 'Rev lights', 'Follow the engine when a game sends it')
            self.switch(ac[2] - 58, y - 11, bool(s.get('game_rev')), 'tog:game_rev')

    # SETTINGS
    def settings(self):
        m, s = self.m, self.s
        x1, y1, x2, y2 = CONTENT
        mid = (x1 + x2) // 2
        colw = mid - 8 - x1
        L, R = (x1, mid - 8), (mid + 8, x2)
        # controls
        c = (L[0], y1, L[1], y1 + 150)
        self.card(c, 'Controls')
        self.led(c[0] + 26, c[1] + 70, 'go' if self.run else None)
        self.text(c[0] + 42, c[1] + 70, 'Running' if self.run else 'Stopped', 30, WHITE, 'display')
        self.segmented((c[2] - 260, c[1] + 52, c[2] - 18, c[1] + 88), (('Start', 'start', self.run), ('Stop', 'stop', not self.run)))
        self.fit(c[0] + 18, c[1] + 118, 'Started automatically when the window opened.' if self.run else 'Press Start, or Start controls on Drive.', 13, DIM, 'body', 0, colw - 210)
        self.button((c[2] - 190, c[1] + 104, c[2] - 18, c[1] + 134), 'First-time setup', 'welcome_open', size=11)
        # SteamVR
        v = (L[0], c[3] + 16, L[1], c[3] + 16 + 200)
        self.card(v, 'SteamVR input')
        mode = s['input_mode']
        self.segmented((v[0] + 18, v[1] + 46, v[2] - 18, v[1] + 82), (('Actions', 'set:input_mode:actions', mode == 'actions'), ('Legacy', 'set:input_mode:legacy', mode == 'legacy')))
        for n, line in enumerate(cd._wrap('Actions unlocks every button on the controllers. Legacy is the fallback for older SteamVR setups. Applies the next time controls start.', 13, 'body', colw - 36)[:2]):
            self.text(v[0] + 18, v[1] + 104 + n * 18, line, 13, DIM)
        bw = (colw - 36 - 10) / 2
        self.button((v[0] + 18, v[3] - 52, round(v[0] + 18 + bw), v[3] - 18), 'Check SteamVR', 'check')
        self.button((round(v[0] + 28 + bw), v[3] - 52, v[2] - 18, v[3] - 18), 'Open log', 'log')
        # wheel spawn
        w = (L[0], v[3] + 16, L[1], y2 - 116)
        self.card(w, 'Wheel spawn', 'Press Recenter to apply')
        y = w[1] + 70
        for title, key, hint in (('In front', 'spawn_distance', 'From your eyes'), ('Below eyes', 'spawn_drop', 'From your eyes')):
            self.setting(w[0] + 18, w[2] - 190, y, title, hint)
            self.stepper(w[2] - 168, y - 15, round(float(s.get(key, 0)) * 100), key, unit='cm')
            y += 56
        # game output
        o = (R[0], y1, R[1], y1 + 150)
        self.card(o, 'Game output', 'Applies the next time controls start')
        choice = panel_ui.output_choice(s)
        self.segmented((o[0] + 18, o[1] + 46, o[2] - 18, o[1] + 82), (('Wheel', 'out:wheel', choice == 'wheel'), ('Gamepad', 'out:pad', choice == 'pad'),
                                                                      ('Both', 'out:both', choice == 'both'), ('None', 'out:off', choice == 'off')))
        self.fit(o[0] + 18, o[1] + 116, 'Wheel: a racing wheel for games that support one. Gamepad: an Xbox pad. Both: the game picks.', 13, DIM, 'body', 0, colw - 36)
        # performance
        p = (R[0], o[3] + 16, R[1], o[3] + 16 + 200)
        self.card(p, 'Refresh rate', '30 Hz saves power')
        y = p[1] + 66
        for title, key in (('Wheel in VR', 'wheel_rate'), ('VR panel', 'panel_rate'), ('This window', 'desktop_rate')):
            rate = s.get(key, 'full')
            self.setting(p[0] + 18, p[2] - 200, y, title)
            self.segmented((p[2] - 178, y - 16, p[2] - 18, y + 16), (('Full', f'set:{key}:full', rate != '30'), ('30 Hz', f'set:{key}:30', rate == '30')))
            y += 46
        # windows slots
        g = (R[0], p[3] + 16, R[1], y2 - 116)
        self.card(g, 'Windows controller slots')
        slots = list(m.get('slots') or [])
        while len(slots) < 4:
            slots.append(('Not connected', False))
        sw = (colw - 36 - 10) / 2
        for i in range(4):
            sx = round(g[0] + 18 + (i % 2) * (sw + 10))
            sy = g[1] + 44 + (i // 2) * 40
            text, ok = slots[i]
            self.box((sx, sy, round(sx + sw), sy + 32), S2, LINE, 8)
            self.led(sx + 14, sy + 16, 'go' if ok else None)
            self.fit(sx + 26, sy + 16, f'Slot {i + 1} · {text}', 13, WHITE if ok else DIM, 'body', 0, sw - 34)
        self.button((g[0] + 18, g[3] - 46, g[2] - 18, g[3] - 14), 'Open Windows game controllers', 'joy')
        # window layout, at the bottom: desktop only, never sent to the headset
        b = (x1, y2 - 100, x2, y2)
        self.card(b, 'Window layout', 'This window only. The headset keeps Carbon Dash.')
        current = layout_of(s)
        self.text(b[0] + 18, b[1] + 66, 'Choose how this desktop window looks.', 14, MUTE)
        self.segmented((b[2] - 360, b[1] + 48, b[2] - 18, b[1] + 84), tuple((LAYOUT_NAMES[k], f'layout:{k}', current == k) for k in LAYOUTS), 12)


# ----- the same interface as carbon_dashboard ---------------------------------------------------------

def render_panel(model):
    """Draw the Slipstream window. Returns (RGBA image, hits). A hit is a rectangle and its action (and, for a part of the
    controller drawing, the shape the click must also be in)."""
    panel = SlipPanel(model).build()
    return panel.img, list(panel.hits)


def hits_for(model):
    return list(SlipPanel(model, dry=True).build().hits)


def button_at(x, y, hits, flip=False):
    for hit in reversed(hits):
        x1, y1, x2, y2, action = hit[:5]
        if x1 <= x <= x2 and y1 <= y <= y2 and (len(hit) < 6 or controller_outline.inside(hit[5], x, y)):
            return action                                    # a hit may carry a shape (a part of the controller drawing) that the point must also be in
    return None


def layout_of(settings):
    value = (settings or {}).get('desktop_layout', 'carbon')
    return value if value in LAYOUTS else 'carbon'
