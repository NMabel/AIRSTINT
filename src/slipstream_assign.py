"""Controls > Assign in the Slipstream window: pick a wheel control, pick the controller input that presses it, tune that input.

The same flow and the same actions as Carbon Dash's Assign page (carbon_dashboard.Panel.assign: asg:*, bind:*), drawn natively
in three cards and a drawer: 1 Pick on the wheel, 2 Pick on the controller, 3 Tune, and below them what the chosen part can do.
"""
import math

from PIL import Image, ImageDraw

import assign_page
import carbon_dashboard as cd
import controller_art
import controller_outline
import input_map

_PICTURE = {}


def _fit(panel, x, y, text, size, fill, kind='body', width=None, align='l', sp=0.0, minimum=9):
    panel.fit(x, y, text, size, fill, kind, sp, width, align, minimum)


class _Assign:
    """Everything one draw of the Assign page needs, so the pieces can share it."""

    def __init__(self, panel, extras=False):
        import slipstream_ui as su
        self.su, self.p = su, panel
        m, s, ui = panel.m, panel.s, panel.ui
        view = m.get('assign') or {'controls': assign_page.controls_for(None), 'spots': {}, 'picture': None}
        self.controls, self.spots, self.picture = view['controls'], view['spots'], view.get('picture')
        self.functions = view.get('functions') or assign_page.function_controls()
        if extras:
            self.functions = self.functions + [f for f in assign_page.function_controls(True) if f['id'] in input_map.EXTRA_FUNCTIONS or f['id'] in input_map.HAT_FUNCTIONS]
        self.st = cd._assign_state(s, ui, self.controls + self.functions)
        st = self.st
        self.profile, self.layer, self.wsel, self.slot, self.used, self.by_id = st['profile'], st['layer'], st['wsel'], st['slot'], st['used'], st['by_id']
        self.hand = ui.get('hand', 'right')
        self.picking = ui.get('picking')
        self.opened = ui.get('ing')
        self.outline = view.get('outlines')

    # state of one input and what pressing it does (the same rules as Carbon Dash's Assign page)
    def slot_key(self, control, slot, layer=None):
        return cd._slot_input(self.profile, self.layer if layer is None else layer, control, slot)

    def first_slot(self, c):
        return next((sl for sl in c['slots'] if not self.slot_key(c, sl)), c['slots'][0])

    def next_slot(self, c, now):
        return next((sl for sl in c['slots'] if sl != now and not self.slot_key(c, sl)), now)

    def input_state(self, key):
        if key in input_map.FIXED:
            return 'fixed', 'FIXED'
        if key == self.profile.get('shift'):
            return 'shift', 'SHIFT'
        if key in self.used:
            c = self.by_id.get(self.used[key][0])
            return 'used', (c['short'] if c else '?')
        return 'free', ''

    def input_action(self, key):
        kind = self.input_state(key)[0]
        if kind in ('fixed', 'res') or (kind == 'shift' and self.picking != 'shift'):
            return None
        if self.picking == 'shift':
            return f'bind:shift:{key}'
        if self.wsel:
            return f'bind:set:{self.layer}:{key}:{self.wsel["id"]}:{self.slot}:{self.next_slot(self.wsel, self.slot)}'
        if key in self.used:
            return f'asg:w:{self.used[key][0]}:{self.used[key][1]}'
        return None

    def part_info(self, side, grp):
        """(state, label, sub, action) of one pressable part of a controller."""
        keys = assign_page.group_inputs(side, grp)
        st, wsel, picking, opened = self.st, self.wsel, self.picking, self.opened
        if len(keys) == 1:
            kind, text = self.input_state(keys[0])
            state = {'fixed': 'fixed', 'res': 'res', 'used': 'set', 'shift': 'set'}.get(kind) or ('cand' if (wsel or picking) else 'idle')
            if st['mine'] == keys[0] or (picking == 'shift' and self.profile.get('shift') == keys[0]):
                state = 'sel'
            return state, (grp.upper() if not text else text), None, self.input_action(keys[0])
        kinds = [self.input_state(k)[0] for k in keys]
        count = sum(1 for k in kinds if k in ('used', 'shift'))
        state = 'sel' if opened == f'{side}_{grp}' else 'link' if st['mine'] in keys else 'set' if count else \
            'cand' if ((wsel or picking) and 'free' in kinds) else 'idle'
        return state, {'tight': 'HARD'}.get(grp, grp.upper()), (str(count) if count else None), f'asg:g:{side}_{grp}'


# ----- drawing the parts ---------------------------------------------------------------------------

def _spot(panel, cx, cy, rx, ry, state, label, action, size=14):
    rect = (round(cx - rx), round(cy - ry), round(cx + rx), round(cy + ry))
    panel.hit(rect, action)
    if panel.dry:
        return
    import slipstream_ui as su
    hovered = bool(action) and panel.m.get('hovered') == action and state in ('idle', 'set', 'empty', 'cand')
    sprite = cd._spot_sprite(int(rx), int(ry), 'hover' if hovered else state)
    panel.put(sprite, round(cx - rx) - 4, round(cy - ry) - 4)
    color = su.INK if state == 'sel' else su.WHITE if hovered else su.SILVER if state != 'fixed' else '#59606B'
    if label:
        panel.fit(cx, cy, label, size, color, 'small', .04, 2 * rx - 6, 'c', 9)


def _tooltip(panel, cx, bottom, text):
    import slipstream_ui as su
    width = int(cd._width(text, 13, 'small', .9)) + 20
    x1 = int(max(su.CONTENT[0], min(su.CONTENT[2] - width, cx - width / 2)))
    y1 = int(bottom - 26)
    panel.box((x1, y1, x1 + width, y1 + 24), '#0B0D10', su.SILVER, 12)
    panel.text(x1 + width / 2, y1 + 12, text, 13, su.WHITE, 'small', .9, 'c')


def _shape(panel, poly, state, label='', action=None, sub=None, size=14):
    """A pressable part of the controller drawing: it shows its state, and its name when the pointer is on it."""
    xs, ys = [p[0] for p in poly], [p[1] for p in poly]
    x1, y1, x2, y2 = int(min(xs)) - 3, int(min(ys)) - 3, int(max(xs)) + 3, int(max(ys)) + 3
    if action:
        panel.hit((x1, y1, x2, y2), action, ('poly', [(round(x, 1), round(y, 1)) for x, y in poly]))
    if panel.dry:
        return
    import slipstream_ui as su
    hovered = bool(action) and panel.m.get('hovered') == action and state != 'fixed'
    fill, line, width, ink = cd._shape_style(state, hovered)
    if fill or line:
        S = 3
        layer = Image.new('RGBA', ((x2 - x1) * S, (y2 - y1) * S), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        pts = [((x - x1) * S, (y - y1) * S) for x, y in poly]
        if fill:
            d.polygon(pts, fill=fill)
        if line:
            d.line(pts + [pts[0]], fill=line, width=width * S, joint='curve')
        panel.put(layer.resize((x2 - x1, y2 - y1), Image.Resampling.LANCZOS), x1, y1)
    cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
    roomy = (x2 - x1) >= 56 and (y2 - y1) >= 30
    if label and roomy and state in ('set', 'sel', 'link', 'res', 'cand') and not hovered:
        if sub:
            panel.fit(cx, cy - 7, label, size, ink, 'small', .04, max(20, x2 - x1 - 8), 'c', 10)
            panel.text(cx, cy + 9, sub, 12, ink, 'small', .4, 'c')
        else:
            panel.fit(cx, cy, label, size, ink, 'small', .04, max(20, x2 - x1 - 8), 'c', 10)
    if hovered and label:
        _tooltip(panel, cx, y1 - 2, f'{label} · {sub} SET' if sub else label)
    elif state == 'sel' and label and not roomy:
        _tooltip(panel, cx, y1 - 2, label)


def _pill(panel, rect, state, label, action, sub=None):
    x1, y1, x2, y2 = (round(v) for v in rect)
    panel.hit((x1, y1, x2, y2), action)
    if panel.dry:
        return
    import slipstream_ui as su
    hovered = bool(action) and panel.m.get('hovered') == action
    fill, line, width, ink = cd._shape_style(state, hovered)
    S = 3
    layer = Image.new('RGBA', ((x2 - x1 + 4) * S, (y2 - y1 + 4) * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    box = (2 * S, 2 * S, (x2 - x1 + 2) * S, (y2 - y1 + 2) * S)
    d.rounded_rectangle(box, radius=(y2 - y1) * S // 2, fill=(11, 13, 16, 255))
    if fill:
        d.rounded_rectangle(box, radius=(y2 - y1) * S // 2, fill=fill)
    d.rounded_rectangle(box, radius=(y2 - y1) * S // 2, outline=line or (89, 96, 107, 255), width=max(1, width) * S)
    panel.put(layer.resize((x2 - x1 + 4, y2 - y1 + 4), Image.Resampling.LANCZOS), x1 - 2, y1 - 2)
    panel.fit((x1 + x2) / 2, (y1 + y2) / 2, f'{label} · {sub}' if sub else label, 12, ink if state != 'idle' else su.SILVER, 'small', .06, x2 - x1 - 8, 'c', 9)


# ----- the three cards --------------------------------------------------------------------------

def _wheel_card(a, card):
    su, p = a.su, a.p
    p.card(card, '1 · Pick on the wheel')
    p.segmented((card[2] - 190, card[1] + 10, card[2] - 18, card[1] + 38), (('Normal', 'asg:layer:0', a.layer == 0), ('Shifted', 'asg:layer:1', a.layer == 1)), 11)
    wsel, controls, spots, picture = a.wsel, a.controls, a.spots, a.picture
    linked = set()
    if a.opened and not wsel:
        side, _, grp = a.opened.partition('_')
        linked = {a.used[k][0] for k in assign_page.group_inputs(side, grp) if k in a.used}
    area_y = card[1] + 52
    if spots and picture is not None:
        xs, ys = [q[0] for q in spots.values()], [q[1] for q in spots.values()]
        span = min(1.0, max(max(xs) - min(xs), max(ys) - min(ys)) + .16)
        left = max(0.0, min(1.0 - span, (min(xs) + max(xs)) / 2 - span / 2))
        top = max(0.0, min(1.0 - span, (min(ys) + max(ys)) / 2 - span / 2))
        size = 340
        x0, y0 = card[0] + (card[2] - card[0] - size) // 2, area_y
        if not p.dry:
            crop = (round(left * picture.width), round(top * picture.height), round((left + span) * picture.width), round((top + span) * picture.height))
            key = (id(picture), crop, size)
            if _PICTURE.get('key') != key:
                _PICTURE.update(key=key, image=picture.crop(crop).resize((size, size), Image.Resampling.LANCZOS).convert('RGBA'))
            p.put(_PICTURE['image'], x0, y0)
        points = {cid: (x0 + (px - left) / span * size, y0 + (py - top) / span * size) for cid, (px, py) in spots.items()}
        paddles = {c['id'] for c in controls if c['kind'] == 'paddle'}
        for c in controls:
            if c['id'] not in points:
                continue
            cx, cy = points[c['id']]
            if c['kind'] == 'paddle':
                cx = x0 + (24 if spots[c['id']][0] < left + span / 2 else size - 24)
            near = min((math.hypot(cx - ox, cy - oy) for oid, (ox, oy) in points.items() if oid != c['id'] and oid not in paddles), default=50)
            r = max(9, min({'dial': 23, 'dpad': 20, 'paddle': 20}.get(c['kind'], 17), .47 * near))
            state = 'sel' if wsel and wsel['id'] == c['id'] else 'link' if c['id'] in linked else \
                'set' if any(a.slot_key(c, sl, l) for l in (0, 1) for sl in c['slots']) else 'empty'
            _spot(p, cx, cy, r, r, state, c['short'], f'asg:w:{c["id"]}:{a.first_slot(c)}', 14 if r > 14 else 11)
    else:
        note = ('Your wheel model has no named buttons: use the numbers.' if p.m.get('model_preview') is not None
                else 'Built-in wheel: its buttons by number.')
        p.text(card[0] + 18, area_y + 12, note, 13, su.DIM)
        for i, c in enumerate(controls):
            x, y = card[0] + 18 + (i % 6) * 68, area_y + 34 + (i // 6) * 46
            bound = any(a.slot_key(c, sl, l) for l in (0, 1) for sl in c['slots'])
            p.button((x, y, x + 62, y + 40), c['label'].replace('Wheel button ', ''), f'asg:w:{c["id"]}:{a.first_slot(c)}',
                     on=bool(wsel and wsel['id'] == c['id']) or bound, size=13)
    # functions: not wheel buttons, but they can sit on any input
    words = {'stick_left_axes': 'Axes · left', 'stick_right_axes': 'Axes · right', 'wheel_toggle': 'Show / hide', 'steer_toggle': 'Steer toggle', 'place_wheel': 'Place wheel'}
    fy = card[3] - 18 - 36 * 2 - 6
    p.label(card[0] + 18, fy - 12, 'Functions', 10)
    kw = (card[2] - card[0] - 36 - 12) / 3
    for i, f in enumerate(a.functions):
        x = round(card[0] + 18 + (i % 3) * (kw + 6))
        y = fy + (i // 3) * 42
        here = a.slot_key(f, 'fn')
        p.button((x, y, round(x + kw), y + 36), words.get(f['id'], f['label']), f'asg:w:{f["id"]}:fn', on=bool(here) or bool(wsel and wsel['id'] == f['id']), size=11)


def _controller_card(a, card):
    su, p = a.su, a.p
    s, hand, outline = p.s, a.hand, a.outline
    p.card(card, '2 · Pick on the controller')
    p.segmented((card[2] - 190, card[1] + 10, card[2] - 18, card[1] + 38), (('L hand', 'asg:hand:left', hand == 'left'), ('R hand', 'asg:hand:right', hand == 'right')), 11)
    pedal = 'brake' if (hand == 'left') != bool(s.get('swap_pedals')) else 'throttle'
    if outline and hand in outline:
        ow = 300
        ox, oy = card[0] + (card[2] - card[0] - ow) // 2, card[1] + 56
        k = ow / controller_outline.WIDTH
        if not p.dry:
            p.put(cd._scaled(outline[hand]['image'], ow), ox, oy)
        trigger = controller_outline.region(hand, 'trigger')
        p.text(ox + trigger[1] * k, oy + (trigger[2] + 33) * k, f'PULL = {pedal.upper()}', 12, '#8A93A0', 'small', 1.2, 'c')
        for part in ('grip', 'trigger', 'stick', 'pad', 'b', 'a'):          # later regions win where outlines overlap
            shape = (outline[hand].get('regions') or {}).get(part) or controller_outline.region(hand, part)
            poly = [(ox + x * k, oy + y * k) for x, y in controller_outline.outline_polygon(shape)]
            state, label, sub, action = a.part_info(hand, part)
            _shape(p, poly, state, label, action, sub, 14)
        for part in ('slide', 'curl', 'tight'):
            cx, cy = controller_outline.pill(hand, part)
            ax, ay = controller_outline.anchor(hand, part)
            cx, cy, ax, ay = ox + cx * k, oy + cy * k, ox + ax * k, oy + ay * k
            p.line((cx, cy), (ax, ay), '#59606B', 1)
            if not p.dry:
                p.d.ellipse((ax - 3, ay - 3, ax + 3, ay + 3), fill='#59606B')
            state, label, sub, action = a.part_info(hand, part)
            _pill(p, (cx - 34, cy - 12, cx + 34, cy + 12), state, label, action, sub)
    else:
        scale = .62
        ox, oy = card[0] + (card[2] - card[0] - round(528 * scale)) // 2, card[1] + 56
        if not p.dry:
            art = controller_art.fallback_image(hand).resize((round(528 * scale), round(580 * scale)), Image.Resampling.LANCZOS)
            p.put(art, ox, oy)
        for group in ('stick', 'pad', 'b', 'a', 'trigger', 'grip'):
            shape = controller_art.fallback_regions(hand, (ox, oy), scale).get(group)
            if shape:
                state, label, sub, action = a.part_info(hand, group)
                _shape(p, controller_outline.outline_polygon(shape), state, label, action, sub, 13)
    legend = 'Trigger pull and grip squeeze are fixed. A stick is either directions or analog axes.'
    for n, line in enumerate(cd._wrap(legend, 12, 'body', card[2] - card[0] - 36)[:2]):
        p.text(card[0] + 18, card[3] - 56 + n * 16, line, 12, su.DIM)
    if not p.run:
        p.label(card[0] + 18, card[3] - 18, 'Start controls to see whether these choices are active', 10)
    elif p.m.get('assign_live'):
        p.label(card[0] + 18, card[3] - 18, 'Active · these choices control the wheel now', 10, su.GO)
    else:
        p.label(card[0] + 18, card[3] - 18, 'Not active · SteamVR still uses the older binding', 10, su.WARN)


def _tuning(a, card):
    """The sensor and the adjustments that belong to the chosen input (page_inputs.assigned_tuning, redrawn)."""
    su, p = a.su, a.p
    st = a.st
    x, width = card[0] + 18, card[2] - card[0] - 36
    selected = st['mine'] or a.opened
    title = input_map.label(selected) if selected else 'the input'
    p.card(card)
    _fit(p, x, card[1] + 24, f'3 · Tune {title}', 13, su.MUTE, 'small', width, 'l', 1.6, 10)
    assigned = st['mine']
    side, _, name = (assigned or a.opened or '').partition('_') if assigned else (a.opened or '').partition('_')
    hand = int(side == 'right')
    rows, sensor = (), None
    if name in ('grip', 'grip_hard', 'grip_tap'):
        rows, sensor = (('grip_hard', 'Hard squeeze', '%'), ('tap_ms', 'Tap window', 'ms')), (1 + hand * 2, 'Grip', 'grip_hard')
    elif name == 'slide' or name.startswith('pad_slide_'):
        rows = (('slide_step', 'Slide step', '/ pad'),)
    elif name == 'pad' or (name.startswith('pad_') and not name.startswith('pad_touch')):
        rows, sensor = (('pad_hard', 'Hard press', '%'), ('hard_settle_ms', 'Light vs hard wait', 'ms')), (hand * 2, 'Pad', 'pad_hard')
    elif name.endswith('_touch') or name.startswith('pad_touch_'):
        rows = (('touch_delay_ms', 'Touch delay', 'ms'),)
    else:
        finger, _, threshold = name.partition('_')
        if finger in input_map.FINGERS and threshold in ('curl', 'hard'):
            rows = ((f'{finger}_curl', 'Curl level', '%'), (f'{finger}_hard', 'Hard curl', '%'))
            sensor = (18 + hand * 5 + input_map.FINGERS.index(finger), 'Curl', f'{finger}_curl')
    import slipstream_controls as sc
    y = card[1] + 52
    if not rows:
        _fit(p, x, y + 18, a.wsel['label'] if a.wsel else 'Choose a wheel control', 20, su.WHITE, 'display', width, 'l', .3, 12)
        for n, line in enumerate(cd._wrap('Select a controller input to see its settings.' if not selected else 'This input has no tuning adjustments.', 13, 'body', width)[:2]):
            p.text(x, y + 48 + n * 18, line, 13, su.DIM)
    else:
        tuning = input_map.clean_tuning(st['store'].get('tuning'))
        if sensor:
            index, label, key = sensor
            levels = sc._levels(p)
            thresholds = [(tuning[key], su.WARN, su.GO)]
            if label == 'Curl':
                thresholds = [(tuning[key], su.WARN, su.WARN), (tuning[f'{finger}_hard'], su.STOP, su.GO)]
            level = levels[index]
            p.box((x, y, x + width, y + 84), '#060709', su.LINE, 10)
            p.label(x + 14, y + 20, {'Grip': 'Squeeze now', 'Pad': 'Press now', 'Curl': 'Curl now'}[label], 10)
            p.text(x + width - 14, y + 20, '—' if level is None else f'{round(level * 100)} %', 20, su.WHITE, 'display', 0, 'r')
            sc._meter(p, (x + 14, y + 44, x + width - 14, y + 56), level or 0, thresholds)
            p.text(x + 14, y + 72, 'The marker shows the current threshold.', 11, su.DIM)
            y += 98
        for key, label, unit in rows:
            value = tuning[key]
            shown = f'{round(value * 100)} %' if unit == '%' else f'{value / 1000:g} s' if unit == 'ms' else f'{round(2 / value)} / pad'
            p.label(x, y + 8, label, 10)
            sc._step(p, x, y + 20, width, tuning, key, shown)
            y += 70
    # what is bound on this layer
    controls, wsel, slot = a.controls, a.wsel, a.slot
    by = card[3] - 134
    p.line((x, by - 8), (card[2] - 18, by - 8))
    p.label(x, by + 8, 'Bound on ' + ('Shifted' if a.layer else 'Normal'), 10)
    summary = ([wsel] if wsel else []) + [c for c in controls if c != wsel and any(a.slot_key(c, sl) for sl in c['slots'])]
    for index, control in enumerate(summary[:3]):
        sl = slot if control == wsel else next(sl for sl in control['slots'] if a.slot_key(control, sl))
        source = a.slot_key(control, sl)
        yy = by + 34 + index * 28
        p.led(x + 6, yy, 'go' if source else None)
        p.fit(x + 20, yy, control['label'], 13, su.WHITE, 'body', 0, width * .5)
        p.fit(card[2] - 18, yy, input_map.short_label(source).upper() if source else 'NOT BOUND', 11, su.DIM, 'small', .6, width * .42, 'r', 9)
    if not summary:
        p.text(x, by + 40, 'No assignments on this layer', 13, su.DIM)


# ----- the drawer: what the chosen part can do -----------------------------------------------------

def _drawer(a, box):
    su, p = a.su, a.p
    st, profile, layer, wsel, slot, used, by_id = a.st, a.profile, a.layer, a.wsel, a.slot, a.used, a.by_id
    s = p.s
    p.card(box)
    x1, x2 = box[0] + 18, box[2] - 18
    ky, kh = box[1] + 60, 56
    title_x = x1
    if a.picking == 'shift':
        p.label(x1, box[1] + 28, 'Second layer', 10)
        p.text(x1, box[1] + 90, 'Shift input', 22, su.WHITE, 'display', .4)
        p.text(x1 + 200, box[1] + 90, 'Touch the input you will hold to reach the Shifted layer.', 14, su.SILVER)
        p.button((x2 - 270, ky, x2 - 140, ky + kh), 'No shift', 'bind:shift:none', size=13)
        p.button((x2 - 130, ky, x2, ky + kh), 'Cancel', 'asg:back', size=13)
        return
    if a.opened:
        side, _, grp = a.opened.partition('_')
        p.label(x1, box[1] + 28, f'For {wsel["label"].split(":")[0]}' if wsel else 'What this does', 10)
        p.text(x1, box[1] + 90, f'{side} {"hard curl" if grp == "tight" else "finger curl" if grp == "curl" else grp}'.capitalize(), 20, su.WHITE, 'display', .5)
        keys = assign_page.group_inputs(side, grp)
        compact = {'wheel_toggle': 'SHOW/HIDE', 'steer_toggle': 'STEER TOG.', 'place_wheel': 'PLACE', 'stick_left_axes': 'L AXES', 'stick_right_axes': 'R AXES'}
        left = x1 + 250
        width = min(120, int((x2 - 140 - left - 8 * (len(keys) - 1)) / len(keys)))
        for key in keys:
            last = key.rsplit('_', 1)[-1]
            word = {'a': 'Press', 'b': 'Press', 'press': 'Click'}.get(last, last)
            if last in ('curl', 'hard') and key.split('_')[1] in input_map.FINGERS:
                word = key.split('_')[1]
            kind, _text = a.input_state(key)
            sub = {'free': 'free', 'fixed': 'fixed', 'res': 'wheel toggle', 'shift': 'shift'}.get(kind) or (compact.get(used[key][0]) or (by_id[used[key][0]]['label'] if used[key][0] in by_id else '?'))
            action = a.input_action(key)
            p.button((left, ky, left + width, ky + kh), word, action, disabled=action is None and kind != 'free', on=st['mine'] == key, sub=cd._shorten(sub, width)[:max(4, width // 8)], size=13)
            left += width + 8
        p.button((x2 - 130, ky, x2, ky + kh), 'Back', 'asg:back', size=13)
        return
    if wsel:
        mine = st['mine']
        binding = profile['layers'][layer].get(mine) if mine else None
        is_function = wsel['kind'] == 'function'
        p.label(x1, box[1] + 28, 'Function' if is_function else 'Wheel control', 10)
        _fit(p, x1, box[1] + 90, wsel['label'], 22, su.WHITE, 'display', 220, 'l', .4, 13)
        right = x2
        p.button((right - 90, ky, right, ky + kh), 'Done', 'asg:done', primary=True, size=13)
        right -= 98
        p.button((right - 90, ky, right, ky + kh), 'Clear', f'bind:clear:{layer}:{mine}' if mine else None, disabled=not mine, size=13)
        right -= 98
        if is_function:
            side = input_map.STICK_FUNCTIONS.get(wsel['id'])
            if side:
                start = profile['stick_start'][side]
                p.button((right - 190, ky, right, ky + kh), f'Starts · {start}', f'bind:start:{side}:next', size=12, sub='press to change')
                right -= 198
                for mode in ('hold', 'toggle'):
                    p.button((right - 96, ky, right, ky + kh), mode, f'bind:mode:{layer}:{mine}:{mode}' if mine else None, disabled=not mine,
                             on=bool(binding and binding.get('mode') == mode), size=12)
                    right -= 104
            note = {'stick_left_axes': 'Hold or toggle to switch the left stick', 'stick_right_axes': 'Hold or toggle to switch the right stick',
                    'wheel_toggle': 'Press to show or hide the wheel', 'steer_toggle': 'Press to grab or release the wheel (toggle mode)',
                    'place_wheel': 'Hold to move, tilt or carry the wheel'}.get(wsel['id'], '')
            left = x1 + 250
            p.box((left, ky, right - 8, ky + kh), su.S1, su.LINE, 10)
            p.label(left + 14, ky + 16, note, 10)
            _fit(p, left + 14, ky + 38, (input_map.label(mine) if mine else 'Pick an input on a controller'), 16, su.WHITE if mine else su.SILVER, 'display', right - left - 36, 'l', .4, 11)
            return
        gamepad = bool(s.get('gamepad'))
        p.button((right - 150, ky, right, ky + kh), f"Xbox · {(binding or {}).get('xbox') or 'none'}", f'bind:xbox:{layer}:{mine}:next' if mine else None,
                 disabled=not mine or not gamepad, size=12, sub=None if not mine else ('press to change' if gamepad else 'gamepad off'))
        right -= 158
        if len(wsel['slots']) == 1 or wsel['kind'] == 'dpad':
            for mode in ('hold', 'toggle'):
                p.button((right - 96, ky, right, ky + kh), mode, f'bind:mode:{layer}:{mine}:{mode}' if mine else None, disabled=not mine,
                         on=bool(binding and binding.get('mode') == mode), size=12)
                right -= 104
        left = x1 + 250
        if len(wsel['slots']) > 1:
            width = min(180, int((right - 8 - left - 8 * (len(wsel['slots']) - 1)) / len(wsel['slots'])))
            for sl in wsel['slots']:
                here = a.slot_key(wsel, sl)
                number = wsel['numbers'].get(sl)
                sub = (input_map.short_label(here) if here else 'not set') + (f' · {number}' if number else '')
                p.button((left, ky, left + width, ky + kh), cd._SLOT_WORDS[sl], f'asg:slot:{sl}', on=sl == slot, size=12, sub=cd._shorten(sub, width))
                left += width + 8
        else:
            number = wsel['numbers'].get(slot)
            p.box((left, ky, right - 8, ky + kh), su.S1, su.LINE, 10)
            p.label(left + 14, ky + 16, f'Wheel button {number}' if number else 'No wheel number yet', 10)
            _fit(p, left + 14, ky + 38, (input_map.label(mine) if mine else 'Pick an input on a controller'), 16, su.WHITE if mine else su.SILVER, 'display', right - left - 36, 'l', .4, 11)
        return
    # nothing chosen: the binding profile
    p.label(x1, box[1] + 28, 'Binding profile', 10)
    _fit(p, x1, box[1] + 90, profile['name'] + (' · default' if st['default'] else ''), 20, su.WHITE, 'display', 230, 'l', .4, 12)
    shift = profile.get('shift')
    keys = (('Switch', f"{len(st['store']['profiles'])} saved", 'bind:prof:next', False), ('New', 'copy of this one', 'bind:prof:new', False),
            ('Default' if st['default'] else 'Set as default', 'loads at start', 'bind:prof:default', st['default']),
            ('Start over', 'usual layout', 'bind:prof:starter', False),
            ('Shift', input_map.label(shift) if shift else 'none', 'asg:shiftpick', False))
    x = x1 + 250
    width = (x2 - x - 8 * 4) / 5
    for label, sub, action, off in keys:
        p.button((round(x), ky, round(x + width), ky + kh), label, action, disabled=off, sub=sub, size=12)
        x += width + 8


def assign(panel):
    import slipstream_ui as su
    a = _Assign(panel)
    x1, y1, x2, y2 = su.CONTENT
    top, bottom = y1 + 54, y2
    drawer = (x1, bottom - 150, x2, bottom)
    row = (top, drawer[1] - 16)
    _wheel_card(a, (x1, row[0], x1 + 440, row[1]))
    _controller_card(a, (x1 + 456, row[0], x1 + 456 + 480, row[1]))
    _tuning(a, (x1 + 952, row[0], x2, row[1]))
    _drawer(a, drawer)
