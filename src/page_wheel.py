"""The Wheel page of the 16:9 window (Wheel.dc.html): the size and place of the wheel in the headset, and the wheel model.

Everything the old Wheel page did is still here. The mockup has no room for the model's flip, axis, roll and scale or the 3D switch,
so they sit in a Model options row in the free space at the bottom right.
"""
from PIL import Image

import carbon_dashboard as cd
import window_layout as wl


def _side_view(self, width_cm, y_cm, z_cm, tilt):
    self.lbl(184, 161, 'Side view', 19, cd.DIM)
    self.chip((184, 185, 744, 516))
    if not self.dry:
        view = cd._side_view(width_cm, y_cm, z_cm, tilt)
        scale = min(556 / view.width, 327 / view.height)
        shown = view.resize((round(view.width * scale), round(view.height * scale)), Image.Resampling.LANCZOS)
        self.img.alpha_composite(shown, (184 + (560 - shown.width) // 2, 185 + (331 - shown.height) // 2))


def _model_card(self):
    m, s = self.m, self.s
    self.lbl(184, 553, 'Wheel model', 19, cd.DIM)
    wl.card(self, (184, 577, 744, 991))
    preview = m.get('model_preview')
    title, detail, bad = m.get('model_status') or ('Built-in wheel', 'Or load your own .glb or .obj model. Buttons, dials, paddles and LEDs are found for you.', False)
    custom = preview is not None
    controls = int(m.get('model_controls') or 0)
    self.chip((211, 596, 401, 786))
    if not self.dry:
        picture = (preview if custom else cd._builtin_preview()).resize((170, 170), Image.Resampling.LANCZOS)
        self.img.alpha_composite(picture, (221, 606))
    self.fit(425, 611, str(title).upper(), 30, cd.WHITE, 'display', .05, 292, 'l', minimum=18)
    for n, line in enumerate(cd._wrap(str(detail), 18, 'body', 292)[:4]):
        self.text(425, 645 + n * 23, line, 18, cd.RED if bad else cd.DIM)
    self.key((425, 736, 717, 780), 'RESET TO BUILT-IN', 'model_clear', size=17, em=.1, disabled=not (custom or bad or s.get('wheel_model')))
    if not custom:                                                  # the built-in wheel has nothing to inspect, light or animate: show only what works
        self.key((211, 798, 717, 874), 'CHOOSE FILE', 'model', size=28)
        return
    self.key((211, 798, 459, 874), 'CHOOSE FILE', 'model', size=28)
    self.key((469, 798, 717, 874), 'INSPECT 3D', 'inspect', size=28)
    self.selector((('REV LIGHTS', None, 'tog:game_rev', bool(s.get('game_rev'))), ('ANIMATE', None, 'rig_demo', bool(m.get('rig_demo'))),
                   ('SHADE ' + str(s.get('wheel_shading', 'lit')).upper(), None, 'cyc:wheel_shading', s.get('wheel_shading', 'lit') == 'lit')),
                  886, 86, 211, 506, 10, None, size=24, disabled=not controls)


def _size(self, width_cm, model_size):
    self.lbl(800, 161, 'Wheel size', 19, cd.DIM)
    if model_size:
        self.fit(1872, 161, 'From your wheel model: use Scale', 16, cd.DIM, 'body', 0, 380, 'r', minimum=11)
    self.num(800, 234, str(width_cm), 104, cd.WHITE, 'l', unit='cm')
    self.key((1706, 196, 1782, 272), '−', 'inc:wheel_width:-1', size=44, em=0, disabled=bool(model_size))
    self.key((1796, 196, 1872, 272), '+', 'inc:wheel_width:1', size=44, em=0, disabled=bool(model_size))
    items = tuple((name, f'{cm} CM', f'set:wheel_width:{cm / 100:.2f}', width_cm == cm and not model_size)
                  for name, cm in (('FORMULA', 28), ('GT', 32), ('ROAD', 37), ('TRUCK', 45)))
    self.selector(items, 297, 86, 800, 1072, 10, None, disabled=bool(model_size))


def _position(self):
    s, ui = self.s, self.ui
    x_cm, y_cm, z_cm = (round(float(s[k]) * 100) for k in ('offset_x', 'offset_y', 'offset_z'))
    step = int(ui['step'])
    self.lbl(800, 428, 'Position from your hands', 19, cd.DIM)
    for rect, glyph, action in (((884, 454, 960, 530), 'up', f'off:y:{step}'), ((800, 538, 876, 614), 'left', f'off:x:-{step}'),
                                ((968, 538, 1044, 614), 'right', f'off:x:{step}'), ((884, 622, 960, 698), 'down', f'off:y:-{step}')):
        self.key(rect, None, action)
        if not self.dry:
            self._arrow(rect, glyph, action)
    self.key((884, 538, 960, 614), 'RESET', 'reset:position', size=17, em=.1)
    self.key((1084, 454, 1274, 530), 'CLOSER', f'off:z:{step}', size=28)
    self.key((1084, 538, 1274, 614), 'FARTHER', f'off:z:-{step}', size=28)
    self.selector((('1 CM', None, 'ustep:1', step == 1), ('5 CM', None, 'ustep:5', step == 5)), 630, 76, 1084, 190, 10, None, size=24)
    for i, (label, value, plus, minus) in enumerate((('Left / right', x_cm, 'right', 'left'), ('Up / down', y_cm, 'up', 'down'),
                                                      ('Near / far', z_cm, 'closer', 'farther'))):
        y = 467 + i * 78.5
        self.lbl(1314, y, label, 19, cd.DIM)
        unit = 'cm' if value == 0 else f'cm {plus if value > 0 else minus}'
        self.num(1314, y + 32, str(abs(value)), 34, cd.WHITE, 'l', unit=unit)


def _angles(self):
    s = self.s
    yaw, tilt, opacity = float(s.get('yaw', 0.)), float(s['tilt']), float(s['wheel_opacity'])
    self.line((800, 742), (1872, 742), cd.LINE, 1)
    for x, label, hint, action, value, unit in (
            (800, 'Yaw', 'Faces ahead' if yaw == 0 else ('Right side toward you' if yaw > 0 else 'Left side toward you'), 'yaw', f'{yaw:g}', 'deg'),
            (1168, 'Tilt', 'Upright' if tilt == 0 else ('Top toward you' if tilt > 0 else 'Top away from you'), 'tilt', f'{tilt:g}', 'deg'),
            (1536, 'Opacity', 'See-through' if opacity < .95 else 'Solid', 'wheel_opacity', f'{round(opacity * 100)}', '%')):
        self.lbl(x, 780, f'{label} · {hint}', 19, cd.DIM)
        wl.stepper(self, x, 800, action, value, unit)


def _model_options(self):
    s = self.s
    custom = self.m.get('model_preview') is not None
    mine, three_d = bool(s.get('model_on', True)), bool(s.get('wheel_3d'))
    self.lbl(800, 915, 'Model options', 19, cd.DIM)
    if not custom:
        self.text(800, 950, 'Load your own wheel model to flip, turn and scale it here.', 20, cd.DIM)
        return
    keys = (('MINE', 'tog:model_on', mine and custom, True), ('3D BETA', 'tog:wheel_3d', three_d and custom, True),
            ('FLIP', 'tog:model_flip', bool(s.get('model_flip')), True), ('AXIS ' + str(s.get('model_axis', 'auto')).upper(), 'cyc:model_axis', False, False))
    x = 800
    for label, action, on, pip in keys:
        width = 150 if label.startswith('AXIS') else 130
        self.key((x, 936, x + width, 1012), label, action, on=on, pip=pip, size=24)
        x += width + 10
    for x_group, label, key, shown, unit in ((1388, 'Roll', 'model_roll', f"{float(s.get('model_roll', 0.)):g}", 'deg'),
                                             (1640, 'Scale', 'model_scale', f"{round(float(s.get('model_scale', 100.)))}", '%')):
        self.lbl(x_group, 915, label, 19, cd.DIM)
        wl.stepper(self, x_group, 936, key, shown, unit, width=232, size=36)


def wheel_new(self):
    s = self.s
    model_size = self.m.get('model_diameter')                       # a wheel model of your own sets its own size (its file size x Scale)
    width_cm = round(float(model_size) * 100) if model_size else round(float(s['wheel_width']) * 100)
    y_cm, z_cm = (round(float(s[k]) * 100) for k in ('offset_y', 'offset_z'))
    _side_view(self, width_cm, y_cm, z_cm, float(s['tilt']))
    _model_card(self)
    _size(self, width_cm, model_size)
    _position(self)
    _angles(self)
    _model_options(self)


def register():
    wl.PAGE_BUILDERS['wheel'] = wheel_new
