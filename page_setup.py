"""Setup controls on the shared desktop and SteamVR surface."""
import carbon_dashboard as cd
import input_sources
import pacing
import panel_ui
import window_layout as wl


def _rates(panel):
    x, width = 768, 528
    panel.lbl(x, 176, 'Refresh rate', 19, cd.DIM)
    for index, (title, key, display) in enumerate((
        ('Wheel in VR', 'wheel_rate', 'headset'),
        ('VR panel', 'panel_rate', 'headset'),
        ('Desktop window', 'desktop_rate', 'monitor'),
    )):
        y = 210 + index * 192
        capped = panel.s.get(key) == '30'
        wl.card(panel, (x, y, x + width, y + 176))
        panel.fit(x + 22, y + 30, title, 30, cd.WHITE, max_width=310, align='l')
        hz = panel.m.get('hmd_hz' if display == 'headset' else 'desktop_hz')
        if type(hz) in (int, float) and hz > 0:
            rate = pacing.effective_hz(hz, panel.s.get(key, 'full'))
            panel.num(x + width - 22, y + 30, round(rate), 36, cd.WHITE, 'r', unit='Hz')
        panel.text(x + 22, y + 66, f'Full follows your {display}.', 20, cd.DIM)
        panel.selector((
            ('FULL', None, f'set:{key}:full', not capped),
            ('30 HZ', None, f'set:{key}:30', capped),
        ), y + 88, 68, x + 22, width - 44, 10, None, size=24)


def setup_new(self):
    if 'welcome_step' in self.ui:
        from page_welcome import welcome_new
        welcome_new(self)
        return
    if self.ui.get('setup_view') == 'display':
        display_new(self)
        return
    if self.ui.get('setup_view') == 'advanced_feel':
        from page_feel import advanced_feel
        advanced_feel(self)
        return
    s = self.s
    # Three columns follow Setup.dc.html: outputs and pedals, refresh rates,
    # then Windows and SteamVR. Additional AIRSTINT controls stay in these
    # columns so the page remains useful without changing the reference frame.
    left, middle, right = 184, 752, 1320
    colw = 520

    self.lbl(left, 160, 'Game output', 19, cd.DIM)
    for y, title, detail, key, enabled in (
            (188, 'Virtual racing wheel', 'A DirectInput wheel with pedals, 32 buttons and force feedback.', 'wheel_output', bool(s['wheel_output'])),
            (376, 'Virtual Xbox controller', 'A fallback for games that want a gamepad.', 'gamepad', bool(s['gamepad']))):
        wl.card(self, (left, y, left + colw, y + 166))
        self.fit(left + 22, y + 36, title, 34, cd.WHITE, max_width=476, align='l')
        for i, line in enumerate(cd._wrap(detail, 21, 'body', 474)[:2]):
            self.text(left + 22, y + 74 + i * 23, line, 19, cd.DIM)
        running = self.run and bool(self.m.get(key, enabled))
        self.led(left + 30, y + 139, 'go' if running else None)
        state = 'Running' if running else 'Ready to start' if enabled else 'Off'
        self.fit(left + 52, y + 139, state, 20, cd.SILVER, 'small', .04, 170, 'l')
        self.selector((('ON', None, f'set:{key}:1', enabled), ('OFF', None, f'set:{key}:0', not enabled)),
                      y + 103, 58, left + 250, 248, 8, None, size=20)
    self.text(left, 570, 'Output changes apply the next time controls start.', 18, cd.DIM)

    self.lbl(left, 608, 'Pedals', 19, cd.DIM)
    wl.card(self, (left, 636, left + colw, 806))
    swap = bool(s['swap_pedals'])
    for i, (label, action) in enumerate((('Throttle', 'pedal_throttle'), ('Brake', 'pedal_brake'))):
        y = 675 + i * 46
        if swap:
            label = 'Brake' if label == 'Throttle' else 'Throttle'
        self.fit(left + 22, y, label, 25, cd.WHITE, max_width=125, align='l')
        self.fit(left + colw - 20, y, self._source(action) or input_sources.label(action), 21, cd.SILVER,
                 'body', 0, 336, 'r')
    self.key((left + 22, 754, left + colw - 22, 796), 'FLIP THROTTLE / BRAKE', 'tog:swap_pedals', on=swap, size=20)

    self.lbl(left, 830, 'Wheel spawn', 19, cd.DIM)
    for i, (label, key) in enumerate((('In front', 'spawn_distance'), ('Below eyes', 'spawn_drop'))):
        x = left + i * 263
        wl.card(self, (x, 858, x + 248, 976))
        self.fit(x + 14, 883, label, 23, cd.WHITE, max_width=220, align='l')
        self.num(x + 14, 938, round(float(s.get(key, 0)) * 100), 30, cd.SILVER, 'l', unit='cm')
        self.key((x + 120, 904, x + 176, 960), '−', f'inc:{key}:-1', size=30, em=0, disabled=float(s.get(key, 0)) <= panel_ui.RANGES[key][0])     # 56 px: the smallest a laser can hit
        self.key((x + 184, 904, x + 240, 960), '+', f'inc:{key}:1', size=30, em=0, disabled=float(s.get(key, 0)) >= panel_ui.RANGES[key][1])
    self.text(left, 1003, 'Press Recenter to apply.', 17, cd.DIM)

    self.lbl(middle, 160, 'Refresh rate', 19, cd.DIM)
    for index, (title, key, display) in enumerate((
            ('Wheel in VR', 'wheel_rate', 'headset'),
            ('VR panel', 'panel_rate', 'headset'),
            ('Desktop window', 'desktop_rate', 'monitor'))):
        y = 188 + index * 194
        capped = s.get(key) == '30'
        hz = self.m.get('hmd_hz' if display == 'headset' else 'desktop_hz')
        wl.card(self, (middle, y, middle + colw, y + 174))
        self.fit(middle + 22, y + 34, title, 32, cd.WHITE, max_width=340, align='l')
        if type(hz) in (int, float) and hz > 0:
            rate = pacing.effective_hz(hz, s.get(key, 'full'))
            self.num(middle + colw - 20, y + 37, round(rate), 32, cd.WHITE, 'r', unit='Hz')
        self.text(middle + 22, y + 68, f'Full follows your {display}.', 19, cd.DIM)
        self.selector((('FULL', None, f'set:{key}:full', not capped), ('30 HZ', None, f'set:{key}:30', capped)),
                      y + 96, 62, middle + 22, colw - 44, 8, None, size=21)
    self.key((middle, 790, middle + colw, 858), 'DISPLAY & ACCESSIBILITY', 'setup:display', size=22)
    self.key((middle, 874, middle + colw, 942), 'FIRST-TIME SETUP', 'welcome_open', size=22)
    self.key((middle, 958, middle + colw, 1026), 'ADVANCED WHEEL FEEL', 'setup:advanced_feel', size=22)

    self.lbl(right, 160, 'Windows and SteamVR', 19, cd.DIM)
    wl.card(self, (right, 188, right + colw, 430))
    slots = (list(self.m.get('slots') or ()) + [('Not connected', False)] * 4)[:4]
    for index, (name, connected) in enumerate(slots):
        y = 220 + index * 48
        self.led(right + 24, y, 'go' if connected else None)
        self.fit(right + 48, y, f'Slot {index + 1}', 19, cd.DIM, 'small', .04, 85, 'l')
        self.fit(right + colw - 18, y, name, 23, cd.WHITE, 'display', 0, 335, 'r')
    self.key((right, 446, right + colw, 514), 'OPEN WINDOWS GAME CONTROLLERS', 'joy', size=21)

    self.lbl(right, 554, 'SteamVR input', 19, cd.DIM)
    mode = s['input_mode']
    self.selector((('ACTIONS', None, 'set:input_mode:actions', mode == 'actions'),
                   ('LEGACY', None, 'set:input_mode:legacy', mode == 'legacy')),
                  582, 68, right, colw, 8, None, size=22)
    self.text(right, 669, 'Applies the next time controls start.', 18, cd.DIM)
    self.key((right, 700, right + colw, 768), 'CHECK STEAMVR', 'check', size=22)
    self.key((right, 784, right + colw, 852), 'OPEN STEAMVR BINDINGS', 'bindings', size=22, disabled=not self.run)
    if self.m.get('status'):
        for i, line in enumerate(cd._wrap(str(self.m['status']), 20, 'body', colw)):
            if i >= 3:
                break
            self.text(right, 895 + i * 24, line, 18, cd.DIM)


def display_new(panel):
    panel.key((184, 136, 386, 212), 'BACK TO SETUP', 'setup:main', size=22)
    headings = ('Status lights', 'Desktop text', 'Status preview')
    for index, title in enumerate(headings):
        x = 184 + index * 576
        wl.card(panel, (x, 244, x + 536, 745))
        panel.text(x + 24, 273, title, 38, cd.WHITE, 'display')

    style = panel.s.get('status_style', 'colour')
    panel.selector((('COLOUR', None, 'set:status_style:colour', style == 'colour'),
                    ('COLOUR + SHAPE', None, 'set:status_style:shape', style == 'shape')),
                   362, 86, 208, 488, 10, None, size=22)
    for index, line in enumerate(('Shapes show the state alongside', 'the colour and its label.')):
        panel.text(208, 487 + index * 36, line, 24, cd.SILVER)

    scale = panel.s.get('desktop_text', 'normal')
    panel.selector(tuple((name.upper(), None, f'set:desktop_text:{name}', name == scale)
                         for name in ('normal', 'large', 'extra')), 362, 86, 784, 488, 10, None, size=22)
    panel.fit(784, 500, 'Desktop preview', 36, cd.WHITE, max_width=488, align='l')
    for index, line in enumerate(('Large uses 125% text.', 'Extra uses 150% text.', 'SteamVR keeps its text size.')):
        panel.text(784, 565 + index * 39, line, 23, cd.SILVER)

    for index, (label, state) in enumerate((('Ready', 'go'), ('Check required', 'warn'), ('Stopped', 'stop'), ('Off', None))):
        y = 363 + index * 82
        panel.chip((1360, y - 31, 1848, y + 31))
        panel.led(1390, y, state)
        panel.fit(1420, y, label, 26, cd.WHITE, max_width=390, align='l')


def register():
    wl.PAGE_BUILDERS['setup'] = setup_new
