"""The 16:9 window (DESIGN-SYSTEM.md): the frame every page shares, and the registry the pages join.

One surface, WIDTH x HEIGHT = 1920 x 1080, is shown by the desktop window and by the headset panel, so the two can never drift apart.
Pages not yet moved to this layout are still drawn by carbon_dashboard at their old 1600 x 1000 size and shown in the middle of it
(carbon_dashboard.render_panel). Each page that has moved lives in its own module (page_*.py) and registers its builder in PAGE_BUILDERS.

Every position here is a pixel taken from the mockups (design/next-window/*.dc.html, measured in a browser at 1920 x 1080).
`install()` adds this module's methods to carbon_dashboard.Panel and imports the pages.
"""
from functools import lru_cache

from PIL import Image, ImageDraw

import carbon_dashboard as cd
import assign_page
import input_map

RAIL_W, HEADER_H = 136, 120
NAV_KEY = (14, 112, 107, 128)            # x, y, width, height of the first rail key
NAV_PITCH = 140
RAIL_LABELS = {'buttons': 'INPUTS'}      # the page called Buttons is the Inputs page of the new design
PAGE_BUILDERS = {}                       # page name -> function(panel): the pages drawn in this layout
PAGE_PREWARM = []
LIVE_SPECS = {}                          # page name -> function(model): what moves on that page every frame (drawn by the GPU)                        # functions(max_angle, pause) that build a page's sprites ahead of time


def prewarm(max_angle=200, pause=0.0):
    for function in PAGE_PREWARM:
        function(max_angle, pause)


# ----- why the output is neutral ---------------------------------------------------------------------------------------------
def neutral_state(m):
    """None while the output is live (or controls are stopped); otherwise what the Drive page's banner says:
    {'headline', 'hint', 'chips': [(text, led state or None)], 'status'}."""
    if not m.get('run'):
        return None
    left, right = m.get('tracking') or (False, False)
    lost = [name for name, ok in (('L hand', left), ('R hand', right)) if not ok]
    paused = bool(m.get('paused'))
    menu = bool(m.get('dashboard_open'))
    recentering = bool(m.get('recenter_pending'))
    if not (lost or paused or menu or recentering):
        return None
    if lost:
        if len(lost) == 1:
            side = 'left' if lost[0] == 'L hand' else 'right'
            headline, hint = f'{side.capitalize()} hand not tracked', f'Bring your {side} controller back into view, '
        else:
            headline, hint = 'Both hands not tracked', 'Bring both controllers back into view, '
        hint += 'let go of both grips, then squeeze again to take the wheel.'
    elif recentering:
        headline, hint = 'Recentering', 'Close the SteamVR dashboard to start the countdown.'
        if not menu:
            hint = 'Look where you want the wheel to appear.'
    elif paused:
        headline, hint = 'Output is paused', 'Press Resume output on this page to give the wheel back to the game.'
    else:
        headline, hint = 'Wheel released', 'The game sees a centred wheel and idle pedals. Close SteamVR’s dashboard to take the wheel again.'
    chips = [(f'Tracking lost: {", ".join(lost)}', 'stop') if lost else ('Tracking ok', None),
             ('Release grips to re-engage', 'warn') if lost else ('Grips free', None),
             ('Dashboard open', 'warn') if menu else ('Dashboard closed', None),
             ('Paused', 'warn') if paused else ('Not paused', None)]
    return {'headline': headline, 'hint': hint, 'chips': chips, 'status': 'Output neutral. The game sees a centred wheel.'}


# ----- the status text, the rail and the header ------------------------------------------------------------------------------
def _status_new(self):
    m = self.m
    if m.get('msg'):
        return m['msg'], 'go'
    if m.get('status'):
        return m['status'], 'warn'
    if not m.get('run') and m.get('starting'):
        return m['starting'], None
    if 'profiles_view' in self.ui:
        return f'{_profile_name(self)} is active. Changes save to it.', 'go'
    if not self.run:
        return 'Controls stopped. Start them on Drive or Setup.', None
    neutral = neutral_state(m)
    if neutral:
        return neutral['status'], 'warn'
    if self.ui.get('page') == 'feel':
        return 'Changes apply live. Try them on the trace.', 'go'
    if self.ui.get('page') == 'buttons':
        if self.ui.get('sub') == 'hold':
            return 'Choose what counts as holding the wheel.', 'go'
        if self.ui.get('sub') == 'tune':
            if self.ui.get('tune_tab') == 'fingers':
                return 'Curl your fingers to see the live bars.', 'go'
            return 'Squeeze and touch to see the live bars.', 'go'
    return 'Wheel placed. Output live.', 'go'


@lru_cache(maxsize=12)
def rail_icon(name, color):
    """A 44 x 44 page icon (the mockup's own strokes), antialiased."""
    S = 5
    k = 44 * S / 24
    sheet = Image.new('RGBA', (44 * S, 44 * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(sheet)
    width = round(2.4 * k)

    def line(*pts):
        d.line([(x * k, y * k) for x, y in pts], fill=color, width=width, joint='curve')
        for x, y in (pts[0], pts[-1]):
            d.ellipse((x * k - width / 2, y * k - width / 2, x * k + width / 2, y * k + width / 2), fill=color)

    def circle(cx, cy, r):
        d.ellipse(((cx - r) * k, (cy - r) * k, (cx + r) * k, (cy + r) * k), outline=color, width=width)

    if name == 'drive':
        circle(12, 12, 9)
        circle(12, 12, 2.5)
        line((3.5, 10.5), (10, 11.5))
        line((20.5, 10.5), (14, 11.5))
        line((12, 14.5), (12, 21))
    elif name == 'wheel':
        line((12, 3), (12, 21))
        line((3, 12), (21, 12))
        line((9, 6), (12, 3), (15, 6))
        line((9, 18), (12, 21), (15, 18))
        line((6, 9), (3, 12), (6, 15))
        line((18, 9), (21, 12), (18, 15))
    elif name == 'feel':
        line((5, 20), (5, 10))
        line((12, 20), (12, 4))
        line((19, 20), (19, 13))
    elif name == 'buttons':                                                           # the Inputs page: a controller
        d.rounded_rectangle((3 * k, 7 * k, 21 * k, 17 * k), radius=5 * k, outline=color, width=width)
        line((8, 10), (8, 14))
        line((6, 12), (10, 12))
        circle(16, 11, 1)
        circle(18, 13, 1)
    else:
        line((4, 7), (20, 7))
        line((4, 17), (20, 17))
        circle(9, 7, 2.5)
        circle(15, 17, 2.5)
    return sheet.resize((44, 44), Image.Resampling.LANCZOS)


def _profile_name(panel):
    store = panel.s.get('input_profiles') or input_map.new_store(None)
    try:
        return str(assign_page.active(store)['name'])
    except Exception:
        return 'Default'


def chrome_new(self):
    """The page rail on the left and the header across the top."""
    m, ui = self.m, self.ui
    page = ui['page']
    profiles = 'profiles_view' in ui
    if not self.dry:
        badge = cd._asset_variant('badge', 64, 64)
        if badge:
            self.img.alpha_composite(badge, (36, 24))
    x, y0, w, h = NAV_KEY
    for i, (name, label) in enumerate(cd.NAV):
        y = y0 + i * NAV_PITCH
        active = page == name and not profiles
        self.key((x, y, x + w, y + h), None, f'nav:{name}', on=active, pip=True)
        if not self.dry:
            hover = m.get('hovered') == f'nav:{name}'
            color = cd.WHITE if (active or hover) else cd.SILVER
            shift = 2 if m.get('pressed') == f'nav:{name}' else 0
            self.img.alpha_composite(rail_icon(name, color), (round(x + w / 2 - 22), y + 25 + shift))
            self.fit(x + w / 2, y + 92 + shift, RAIL_LABELS.get(name, label), 22, color, 'display', .07, w - 8, minimum=15)
    if m.get('ctx') == 'desk':                 # the desktop window can switch to the Slipstream layout from any page (the headset cannot)
        self.key((14, 872, 121, 960), 'SLIPSTREAM', 'layout:slipstream', sub='Layout', size=16, em=.04)
    saved = m.get('saved')
    self.led(20, 1033, 'go' if saved else None)
    for n, line in enumerate(('AUTO-', 'SAVED') if saved else ('SESSION', 'ONLY')):
        self.text(34, 1026 + n * 16, line, 14, cd.DIM, 'small', 1.7)
    self.line((RAIL_W, HEADER_H - 1), (self.w, HEADER_H - 1), cd.LINE, 1)
    title = ('PROFILES' if profiles else
             'ADVANCED WHEEL FEEL' if ui.get('setup_view') == 'advanced_feel' and page == 'setup' else
             cd.TITLES.get(page, page.upper()))
    self.fit(184, 46, title, 62, cd.WHITE, 'title', .02, 850, 'l')
    text, state = _status_new(self)
    self.led(190, 94, state)
    show_log = self.m.get('ctx') == 'desk' and self.m.get('status') and 'log' in text.lower()
    self.fit(206, 94, text.upper(), 19, cd.SILVER, 'small', .16, 695 if show_log else 832, 'l')
    if show_log:
        self.key((917, 80, 1049, 110), 'OPEN LOG', 'log', size=15, em=.1)
    self.key((1067, 22, 1195, 98), None, 'profiles:0')
    self.text(1092, 43, 'PROFILE', 14, cd.DIM, 'small', 2.24)
    self.fit(1092, 69, _profile_name(self).upper(), 26, cd.SILVER, 'display', .07, 90, 'l', minimum=15)
    _tell_new(self)


def _tell_new(self):
    m, s = self.m, self.s
    self.chip((1219, 30, 1872, 90))
    left, right = m.get('tracking') or (False, False)
    output = str(m.get('output') or '').upper()
    if 'WHEEL' in output:
        out = 'WHEEL OUT'
    elif 'GAMEPAD' in output:
        out = 'GAMEPAD OUT'
    elif output:
        out = 'MONITOR ONLY'
    else:
        out = 'WHEEL OUT' if s.get('wheel_output') else 'GAMEPAD OUT' if s.get('gamepad') else 'MONITOR ONLY'
    out_on = self.run and out != 'MONITOR ONLY'
    neutral = neutral_state(m)
    items = (('L HAND', self.run and bool(left), 'go' if left else 'stop'), ('R HAND', self.run and bool(right), 'go' if right else 'stop'),
             (out, out_on, 'warn' if neutral else 'go'), ('GAME FORCES', bool(s.get('wheel_dynamics')) and self.run, 'go'))
    x = 1248
    for text, on, color in items:
        lit = on or (self.run and color == 'stop')                       # a hand that is not tracked is red, not just dark
        self.led(x + 6, 60, color if lit else None)
        width = cd._width(text, 20, 'small', 2.4)
        self.fit(x + 22, 60, text, 20, cd.WHITE if on else cd.DIM, 'small', .12, width + 18, 'l')
        x += 22 + width + 36


# ----- shared page parts ------------------------------------------------------------------------------------------------------
def card(self, rect, fill='#111317'):
    """A flat panel with a hairline border (the mockups' .card)."""
    if self.dry:
        return
    x1, y1, x2, y2 = rect
    sheet = Image.new('RGBA', (x2 - x1, y2 - y1), (0, 0, 0, 0))
    ImageDraw.Draw(sheet).rounded_rectangle((0, 0, x2 - x1 - 1, y2 - y1 - 1), radius=14, fill=fill, outline=cd.LINE, width=1)
    self.img.alpha_composite(sheet, (x1, y1))


def stepper(self, x, y, action, value, unit=None, width=336, disabled=False, size=46):
    """[-]  value  [+]: two 76 px keys with a number between them. `action` is the setting (inc:<action>:-1 / :1)."""
    self.key((x, y, x + 76, y + 76), '−', f'inc:{action}:-1', size=44, em=0, disabled=disabled)
    self.key((x + width - 76, y, x + width, y + 76), '+', f'inc:{action}:1', size=44, em=0, disabled=disabled)
    self.num(x + width / 2, y + 38, value, size, cd.WHITE, 'c', unit=unit, dim=disabled)


def install(panel_class):
    import page_drive
    import page_feel
    import page_inputs
    import page_setup
    import page_wheel

    panel_class.chrome_new = chrome_new
    PAGE_BUILDERS['buttons'] = page_inputs.inputs_new
    for page in (page_drive, page_feel, page_setup, page_wheel):
        page.register()

