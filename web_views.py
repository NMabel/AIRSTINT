"""What each page of the web window shows, as plain data.

The Python app already knows how every page behaves (slipstream_ui.py, slipstream_assign.py, slipstream_controls.py draw them). This module
reuses that same logic and hands the browser the result as JSON instead of pixels: values, which choices are lit, which keys are disabled and
the action string each key sends. The page (web/app.js) only draws it, so a setting can never behave differently in the web window.
"""
import hashlib
import io
import json

import assign_page
import carbon_dashboard as cd
import controller_art
import controller_outline
import controls
import input_map
import input_sources
import panel_ui
import rig as rig_module
import slipstream_assign as sa
import slipstream_palette
import slipstream_ui as su
import slipstream_welcome as sw
import window_layout

# every setting a page shows (the profile store and the model path are handled separately)
SETTING_KEYS = ('mode', 'steering_range', 'deadzone', 'smoothing', 'swap_pedals', 'wheel_visible', 'wheel_width', 'wheel_opacity', 'offset_x',
                'offset_y', 'offset_z', 'tilt', 'yaw', 'wheel_dynamics', 'resistance_strength', 'wheel_damping', 'ffb_strength', 'reverse_force',
                'held_response', 'wheel_inertia', 'steer_curve', 'curve_points', 'spawn_distance', 'spawn_drop', 'input_mode', 'wheel_output', 'gamepad',
                'wheel_rate', 'panel_rate', 'desktop_rate', 'status_style', 'desktop_text', 'model_axis', 'model_flip', 'model_roll', 'wheel_3d',
                'model_scale', 'model_on', 'game_rev', 'wheel_shading', 'rev_lights', 'rev_glow', 'rev_bloom', 'visual_linear')
UI_KEYS = ('page', 'sub', 'tune_tab', 'hand', 'layer', 'wsel', 'slot', 'ing', 'picking', 'wtab', 'wpage', 'wpart', 'step', 'grp', 'pick',
           'feel_cmp', 'welcome_step', 'profiles_view', 'guide', 'ess')
FEEL_ENABLED = ('held_response', 'reverse_force', 'resistance_strength', 'wheel_damping', 'wheel_inertia', 'smoothing')
PEDAL = {'throttle', 'brake'}
GLOW = 'go'


def png(image):
    out = io.BytesIO()
    image.save(out, 'PNG')
    return out.getvalue()


def settings_of(s):
    out = {k: s[k] for k in SETTING_KEYS if k in s}
    out['has_model'] = bool(s.get('wheel_model'))
    out['output'] = panel_ui.output_choice(s)
    out['en'] = {k: bool(panel_ui.key_enabled(s, k)) for k in FEEL_ENABLED}
    out['meters'] = {}
    for name in panel_ui.METERS:
        key, low, high, step, count = panel_ui.meter_info(name)
        out['meters'][name] = {'key': key, 'lit': panel_ui.meter_lit(name, s[key]), 'count': count}
    return out


# ------------------------------------------------------------------------------------------------- profiles
def profiles_of(s):
    store = s.get('input_profiles') or input_map.new_store()
    active = assign_page.active(store)
    out = []
    for index, profile in enumerate(store['profiles']):
        values = s if profile is active else (profile.get('setup') or {}).get('settings', {})
        ok = all(type(values.get(k)) in (int, float) and 0 < values[k] < 1000 for k in ('steering_range', 'wheel_width'))
        out.append({'i': index, 'name': profile['name'], 'active': profile is active, 'default': store.get('default') == profile['name'],
                    'bindings': sum(len(layer) for layer in profile['layers']),
                    'size': round(values['wheel_width'] * 100) if ok else None, 'lock': round(values['steering_range'] * 2) if ok else None})
    return {'list': out, 'full': len(out) >= 24, 'active': active['name']}


# ------------------------------------------------------------------------------------------------- feel
def feel_view(model, panel):
    s, ui = model['s'], model['ui']
    base = ui.get('feel_base') or {}
    changed = any(base.get(k) is not None and base[k] != s.get(k) for k in panel_ui.FEEL_KEYS)
    dead, curve = float(s['deadzone']), s.get('steer_curve', 'linear')
    xs = [i / 60 - 1 for i in range(121)]
    points = controls.clean_points(s.get('curve_points'))
    now = [round(controls.response(x, dead, curve, points), 3) for x in xs]
    saved = None
    if ui.get('feel_cmp') and base.get('deadzone') is not None:
        saved = [round(controls.response(x, float(base['deadzone']), base.get('steer_curve') or 'linear', base.get('curve_points')), 3) for x in xs]
    half = max(1., float(s['steering_range']))
    hand = max(-1., min(1., cd.shown_angle(model) / half))
    return {'cmp': bool(ui.get('feel_cmp')), 'changed': bool(changed), 'now': now, 'saved': saved, 'hand': round(hand, 3),
            'dot': round(controls.response(hand, dead, curve, points), 3), 'points': list(points),
            'forces': panel_ui.forces_on(s), 'resist': panel_ui.game_resistance(s)}


# ------------------------------------------------------------------------------------------------- wheel
def _rig_file(model, assets):
    """The wheel's working parts for the 3D view (what moves, about which axis and pivot, in the fitted model's units) and the move from the
    raw model to those units. A file of its own (img/rig.json) because it is big and changes only with the model. Returns its cache key."""
    rig, fitted = model.get('model_rig'), model.get('model_fitted')
    matrix = getattr(fitted, 'fit_matrix', None)
    if not rig or fitted is None or not matrix:
        return None
    key = f'{id(rig)}-{len(rig.get("controls", ()))}'
    if assets.get('rig.json', (None, None))[0] != key:
        controls = []
        for c in rig['controls']:
            motion = dict(c.get('motion') or {})
            controls.append({'id': c['id'], 'kind': c['kind'], 'motion': motion, 'pivot': c.get('pivot'), 'fraction': c.get('fraction'),
                             'names': [fitted.parts[i].node or fitted.parts[i].name for i in c.get('parts', ()) if i < len(fitted.parts)]})
        assets['rig.json'] = (key, json.dumps({'fit': matrix, 'mpu': model.get('model_mpu') or 0.3, 'controls': controls}).encode('utf-8'))
    return key


def wheel_view(model, assets):
    s, ui = model['s'], model['ui']
    preview = model.get('model_preview')
    custom = preview is not None
    status = model.get('model_status')
    title, detail, bad = status or ('Built-in wheel', '', False)
    size = model.get('model_diameter')
    path = str(s.get('wheel_model') or '')
    glb = custom and path.lower().endswith('.glb')
    parts = []
    mapped = {}
    for entry in (s.get('button_map') or {}).values():
        if isinstance(entry, dict) and entry.get('part') and entry.get('wheel'):
            mapped.setdefault(entry['part'], []).append(int(entry['wheel']))
    for pid, label, kind in model.get('model_parts') or ():
        parts.append({'id': pid, 'label': label, 'kind': kind, 'numbers': sorted(mapped.get(pid, ()))})
    rev = int(model.get('model_rev') or 0)
    rig_controls = (model.get('model_rig') or {}).get('controls', ())
    leds = sum(1 for c in rig_controls if c.get('kind') == 'rev_led')
    near = [] if leds or not custom or model.get('model_fitted') is None else rig_module.light_candidates(model['model_fitted'], model.get('model_rig'))
    if not custom and 'builtin-wheel.png' not in assets:
        from wheel_mesh import render_wheel
        assets['builtin-wheel.png'] = ('builtin', png(render_wheel(0, 540).convert('RGBA')))
    if custom:
        key = f'model-{rev}'
        if assets.get('model.png', (None, None))[0] != key:
            assets['model.png'] = (key, png(preview.convert('RGBA')))
    return {'custom': custom, 'title': str(title), 'detail': str(detail), 'bad': bool(bad), 'controls': int(model.get('model_controls') or 0),
            'size_cm': round(float(size) * 100) if size else None, 'width_cm': round(float(s['wheel_width']) * 100),
            'x': round(float(s['offset_x']) * 100), 'y': round(float(s['offset_y']) * 100), 'z': round(float(s['offset_z']) * 100),
            'can_reset': custom or bool(bad) or bool(path), 'parts': parts, 'rev': rev,
            'rev_leds': leds, 'rev_near': near, 'glb': glb, 'image': custom and not (glb and _rig_file(model, assets)), 'rigkey': _rig_file(model, assets), 'rig_demo': bool(model.get('rig_demo'))}


# ------------------------------------------------------------------------------------------------- controls
def _levels(model):
    levels = model.get('assign_levels') or ()
    return [None if v is None else round(float(v), 3) for v in levels] if len(levels) == 28 else [None] * 28


def _meter_marks(tuning, key, sensor):
    index, label, name = sensor
    return {'index': index, 'label': label, 'key': name}


def _step(tuning, key):
    steps = input_map.TUNING_STEPS[key]
    value = tuning[key]
    return {'key': key, 'value': value, 'down': value != steps[0], 'up': value != steps[-1]}


def _poly(points):
    return [[round(x, 1), round(y, 1)] for x, y in points]


def model_3d(model, assets):
    """What the page needs to load the wheel in 3D (the same fields the Wheel page gets): whether it is a .glb, its revision and its rig file's key."""
    custom = model.get('model_preview') is not None
    glb = custom and str(model['s'].get('wheel_model') or '').lower().endswith('.glb')
    return {'custom': custom, 'glb': glb, 'rev': int(model.get('model_rev') or 0), 'rigkey': _rig_file(model, assets) if custom else None}


def assign_view(model, panel, assets):
    a = sa._Assign(panel, extras=True)
    p, s = panel, model['s']
    wsel, controls_, spots, picture = a.wsel, a.controls, a.spots, a.picture
    linked = set()
    if a.opened and not wsel:
        side, _, grp = a.opened.partition('_')
        linked = {a.used[k][0] for k in assign_page.group_inputs(side, grp) if k in a.used}
    wheel = {'layer': a.layer, 'spots': [], 'buttons': [], 'image': None, 'note': '', 'model': model_3d(model, assets), 'items': []}
    for c in controls_:                                    # every control with where it stands: the 3D view puts a badge on each (spots below are the picture's own places)
        state = 'sel' if wsel and wsel['id'] == c['id'] else 'link' if c['id'] in linked else             'set' if any(a.slot_key(c, sl, l) for l in (0, 1) for sl in c['slots']) else 'empty'
        wheel['items'].append({'id': c['id'], 'short': c['short'], 'label': c['label'], 'kind': c['kind'], 'state': state, 'action': f'asg:w:{c["id"]}:{a.first_slot(c)}'})
    if spots and picture is not None:
        # the whole front picture of the wheel, with each control's badge laid over it where the control is (as in the mockup); sizes are in a 470 px box
        size = 470.
        key = hashlib.md5(repr((id(picture), 'full')).encode()).hexdigest()[:10]
        if assets.get('assign-wheel.png', (None, None))[0] != key:
            shown = picture.convert('RGBA')
            if shown.width > 960:
                shown = shown.resize((960, max(1, round(960 * shown.height / shown.width))))
            assets['assign-wheel.png'] = (key, png(shown))
        wheel['image'] = f'img/assign-wheel.png?k={key}'
        wheel['aspect'] = round(picture.width / picture.height, 4)
        points = {cid: (px * size, py * size * picture.height / picture.width) for cid, (px, py) in spots.items()}
        box_h = size * picture.height / picture.width
        paddles = {c['id'] for c in controls_ if c['kind'] == 'paddle'}
        for c in controls_:
            if c['id'] not in points:
                continue
            cx, cy = points[c['id']]
            near = min((((cx - ox) ** 2 + (cy - oy) ** 2) ** .5 for oid, (ox, oy) in points.items() if oid != c['id'] and oid not in paddles), default=50)
            w, h = {'dial': (40., 24.), 'paddle': (26., 56.)}.get(c['kind'], (24., 24.))
            if c['kind'] not in ('dial', 'paddle'):
                w = h = max(14., min(24., .9 * near))
            state = 'sel' if wsel and wsel['id'] == c['id'] else 'link' if c['id'] in linked else                 'set' if any(a.slot_key(c, sl, l) for l in (0, 1) for sl in c['slots']) else 'empty'
            wheel['spots'].append({'id': c['id'], 'short': c['short'], 'label': c['label'], 'kind': c['kind'], 'x': round(cx / size, 4), 'y': round(cy / box_h, 4),
                                   'w': round(w / size, 4), 'h': round(h / box_h, 4), 'state': state, 'action': f'asg:w:{c["id"]}:{a.first_slot(c)}'})
    else:
        wheel['note'] = ('Your wheel model has no named buttons: use the numbers.' if model.get('model_preview') is not None else 'Built-in wheel, its buttons by number.')
        for c in controls_:
            bound = any(a.slot_key(c, sl, l) for l in (0, 1) for sl in c['slots'])
            wheel['buttons'].append({'id': c['id'], 'label': c['label'].replace('Wheel button ', ''), 'on': bool(wsel and wsel['id'] == c['id']) or bound,
                                     'action': f'asg:w:{c["id"]}:{a.first_slot(c)}'})
    words = {'stick_left_axes': 'Axes · left', 'stick_right_axes': 'Axes · right', 'wheel_toggle': 'Show / hide', 'steer_toggle': 'Steer toggle', 'place_wheel': 'Place wheel'}
    def fn_label(f):                                          # a stick's chip says how that stick works now, so it can be read at a glance
        side = input_map.STICK_FUNCTIONS.get(f['id'])
        if side:
            return f'{side.title()} stick · ' + ('analog axes' if a.profile['stick_start'][side] == 'axes' else 'D-pad directions')
        return words.get(f['id'], f['label'])
    listed = [{'id': f['id'], 'label': fn_label(f), 'on': bool(a.slot_key(f, 'fn')) or bool(wsel and wsel['id'] == f['id']),
               'sel': bool(wsel and wsel['id'] == f['id']), 'action': f'asg:w:{f["id"]}:fn'} for f in a.functions]
    wheel['functions'] = [f for f in listed if f['id'] not in input_map.EXTRA_FUNCTIONS and f['id'] not in input_map.HAT_FUNCTIONS]
    wheel['extras'] = [{**f, 'label': f['label'].replace('Button ', '')} for f in listed if f['id'] in input_map.EXTRA_FUNCTIONS]
    wheel['hats'] = [{**f, 'label': f['label'].replace('Hat ', 'H')} for f in listed if f['id'] in input_map.HAT_FUNCTIONS]

    outline = a.outline

    def hand_view(hand):
        pedal = 'brake' if (hand == 'left') != bool(s.get('swap_pedals')) else 'throttle'
        ctl = {'hand': hand, 'pedal': pedal.upper(), 'parts': [], 'pills': [], 'image': None, 'box': None, 'live': 'off'}
        if outline and hand in outline:
            image = outline[hand]['image']
            key = hashlib.md5(repr((id(image), hand)).encode()).hexdigest()[:10]
            if assets.get(f'ctl-{hand}.png', (None, None))[0] != key:
                assets[f'ctl-{hand}.png'] = (key, png(image))
            ctl.update(image=f'img/ctl-{hand}.png?k={key}', box=[controller_outline.WIDTH, controller_outline.HEIGHT])
            trigger = controller_outline.region(hand, 'trigger')
            ctl['pull'] = [round(trigger[1], 1), round(trigger[2] + 33, 1)]
            for part in ('grip', 'trigger', 'stick', 'pad', 'b', 'a'):
                shape = (outline[hand].get('regions') or {}).get(part) or controller_outline.region(hand, part)
                state, label, sub, action = a.part_info(hand, part)
                ctl['parts'].append({'part': part, 'state': state, 'label': label, 'sub': sub, 'action': action, 'poly': _poly(controller_outline.outline_polygon(shape))})
            for part in ('slide', 'curl', 'tight'):
                cx, cy = controller_outline.pill(hand, part)
                ax, ay = controller_outline.anchor(hand, part)
                state, label, sub, action = a.part_info(hand, part)
                ctl['pills'].append({'part': part, 'state': state, 'label': label, 'sub': sub, 'action': action, 'x': round(cx, 1), 'y': round(cy, 1), 'ax': round(ax, 1), 'ay': round(ay, 1)})
        else:
            art = controller_art.fallback_image(hand)
            key = hashlib.md5(repr((id(art), hand)).encode()).hexdigest()[:10]
            if assets.get(f'ctl-{hand}.png', (None, None))[0] != key:
                assets[f'ctl-{hand}.png'] = (key, png(art.convert('RGBA')))
            ctl.update(image=f'img/ctl-{hand}.png?k={key}', box=[528, 580])
            for group in ('stick', 'pad', 'b', 'a', 'trigger', 'grip'):
                shape = controller_art.fallback_regions(hand, (0, 0), 1.0).get(group)
                if shape:
                    state, label, sub, action = a.part_info(hand, group)
                    ctl['parts'].append({'part': group, 'state': state, 'label': label, 'sub': sub, 'action': action, 'poly': _poly(controller_outline.outline_polygon(shape))})
        ctl['live'] = 'stopped' if not p.run else 'active' if model.get('assign_live') else 'inactive'
        return ctl

    ctls = {side: hand_view(side) for side in ('left', 'right')}          # both controllers are drawn at once, side by side
    ctl = ctls[a.hand]

    return {'wheel': wheel, 'ctl': ctl, 'ctls': ctls, 'tune': _tune_view(a, p), 'drawer': _drawer_view(a, p), 'capture': _capture_view(a, p),
            'wsel': {'id': wsel['id'], 'label': wsel['label']} if wsel else None, 'layer': a.layer}


def _ess_view(model, ui, av):
    """Essentials (essentials.py) while it is asking: the questions, and the controller drawings (from the Assign page's) to light up."""
    import essentials
    import panel_ui
    store = model['s'].get('input_profiles') or input_map.new_store(None)
    view = essentials.view(model, ui, store, panel_ui.ASSIGN_RIG[0])
    if view is None:
        return None
    view['art'] = {side: {'image': c['image'], 'box': c['box'], 'parts': [{'part': p['part'], 'poly': p['poly']} for p in c['parts']]}
                   for side, c in av['ctls'].items() if c.get('image')}
    return view


def _capture_view(a, p):
    """The banner above the Assign page: what is waiting for a press on the controller, and where a guided run is."""
    wsel, guide = a.wsel, p.ui.get('guide')
    live = bool(p.m.get('assign_live'))
    out = {'live': live, 'waiting': None, 'guide': None, 'last': p.m.get('capture_note') or ''}
    if a.picking == 'shift':
        out['waiting'] = 'Press the input to use as Shift'
    elif wsel:
        word = '' if len(wsel['slots']) == 1 else ' · ' + cd._SLOT_WORDS.get(a.slot, a.slot)
        out['waiting'] = f'Press an input on the controller for {wsel["label"]}{word}'
    if guide:
        ids = [i for i in guide['ids'] if i in a.by_id]
        out['guide'] = {'at': ids.index(guide['at']) + 1 if guide['at'] in ids else 0, 'of': len(ids), 'done': guide.get('done', 0)}
    return out


def _tune_view(a, p):
    st = a.st
    selected = st['mine'] or a.opened
    title = input_map.label(selected) if selected else 'the input'
    assigned = st['mine']
    side, _, name = (assigned or a.opened or '').partition('_') if assigned else (a.opened or '').partition('_')
    hand = int(side == 'right')
    rows, sensor, finger = (), None, None
    if name in ('grip', 'grip_hard', 'grip_tap'):
        rows, sensor = (('grip_hard', 'Hard squeeze', '%'), ('tap_ms', 'Tap window', 'ms')), (1 + hand * 2, 'Grip', 'grip_hard')
    elif name == 'slide' or name.startswith('pad_slide_'):
        rows = (('slide_step', 'Slide step', '/ pad'),)
    elif name == 'pad' or (name.startswith('pad_') and not name.startswith('pad_touch')):
        rows, sensor = (('pad_hard', 'Hard press', '%'), ('hard_settle_ms', 'Light vs hard wait', 'ms')), (hand * 2, 'Pad', 'pad_hard')
    elif name.endswith('_touch') or name.startswith('pad_touch_'):
        rows = (('touch_delay_ms', 'Touch delay', 'ms'),)
    else:
        finger_name, _, threshold = name.partition('_')
        if finger_name in input_map.FINGERS and threshold in ('curl', 'hard'):
            finger = finger_name
            rows = ((f'{finger}_curl', 'Curl level', '%'), (f'{finger}_hard', 'Hard curl', '%'))
            sensor = (18 + hand * 5 + input_map.FINGERS.index(finger), 'Curl', f'{finger}_curl')
    tuning = input_map.clean_tuning(st['store'].get('tuning'))
    out = {'title': title, 'empty': not rows, 'name': a.wsel['label'] if a.wsel else 'Choose a wheel control',
           'hint': 'Select a controller input to see its settings.' if not selected else 'This input has no tuning adjustments.', 'rows': [], 'sensor': None}
    if rows:
        for key, label, unit in rows:
            value = tuning[key]
            shown = f'{round(value * 100)} %' if unit == '%' else f'{value / 1000:g} s' if unit == 'ms' else f'{round(2 / value)} / pad'
            out['rows'].append({'label': label, 'shown': shown, **_step(tuning, key)})
        if sensor:
            index, label, key = sensor
            marks = [{'at': tuning[key], 'color': 'warn'}]
            if label == 'Curl':
                marks.append({'at': tuning[f'{finger}_hard'], 'color': 'stop'})
            out['sensor'] = {'index': index, 'label': {'Grip': 'Squeeze now', 'Pad': 'Press now', 'Curl': 'Curl now'}[label], 'marks': marks}
    summary = ([a.wsel] if a.wsel else []) + [c for c in a.controls if c != a.wsel and any(a.slot_key(c, sl) for sl in c['slots'])]
    bound = []
    for control in summary[:3]:
        sl = a.slot if control == a.wsel else next(sl for sl in control['slots'] if a.slot_key(control, sl))
        source = a.slot_key(control, sl)
        bound.append({'label': control['label'], 'source': input_map.short_label(source).upper() if source else 'NOT BOUND', 'on': bool(source)})
    out['bound'], out['layer_name'] = bound, 'Shifted' if a.layer else 'Normal'
    return out


def _btn(label, action, sub=None, on=False, disabled=False, primary=False):
    return {'label': label, 'action': action if not disabled else None, 'sub': sub, 'on': bool(on), 'disabled': bool(disabled), 'primary': bool(primary)}


def _drawer_view(a, p):
    st, profile, layer, wsel, slot, used, by_id = a.st, a.profile, a.layer, a.wsel, a.slot, a.used, a.by_id
    s = p.s
    if a.picking == 'shift':
        return {'kind': 'shift', 'eyebrow': 'Second layer', 'title': 'Shift input', 'note': 'Touch the input you will hold to reach the Shifted layer.',
                'keys': [_btn('No shift', 'bind:shift:none'), _btn('Cancel', 'asg:back')]}
    if a.opened:
        side, _, grp = a.opened.partition('_')
        keys = []
        compact = {'wheel_toggle': 'SHOW/HIDE', 'steer_toggle': 'STEER TOG.', 'place_wheel': 'PLACE', 'stick_left_axes': 'L AXES', 'stick_right_axes': 'R AXES'}
        for key in assign_page.group_inputs(side, grp):
            last = key.rsplit('_', 1)[-1]
            word = {'a': 'Press', 'b': 'Press', 'press': 'Click'}.get(last, last)
            if 'touch' in key.split('_')[1:-1] and key.split('_')[1] == 'pad': word = 'touch ' + last
            if last in ('curl', 'hard') and key.split('_')[1] in input_map.FINGERS:
                word = key.split('_')[1]
            kind, _text = a.input_state(key)
            sub = {'free': 'free', 'fixed': 'fixed', 'res': 'wheel toggle', 'shift': 'shift'}.get(kind) or (compact.get(used[key][0]) or (by_id[used[key][0]]['label'] if used[key][0] in by_id else '?'))
            action = a.input_action(key)
            keys.append(_btn(word.capitalize(), action, sub, on=st['mine'] == key, disabled=action is None and kind != 'free'))
        return {'kind': 'group', 'eyebrow': f'For {wsel["label"].split(":")[0]}' if wsel else 'What this does',
                'title': f'{side} {"hard curl" if grp == "tight" else "finger curl" if grp == "curl" else grp}'.capitalize(), 'keys': keys, 'back': _btn('Back', 'asg:back')}
    if wsel:
        mine = st['mine']
        binding = profile['layers'][layer].get(mine) if mine else None
        is_function = wsel['kind'] == 'function'
        out = {'kind': 'function' if is_function else 'wheel', 'eyebrow': 'Function' if is_function else 'Wheel control', 'title': wsel['label'],
               'mine': input_map.label(mine) if mine else None, 'done': _btn('Done', 'asg:done', primary=True),
               'clear': _btn('Clear', f'bind:clear:{layer}:{mine}' if mine else None, disabled=not mine), 'extra': []}
        if is_function:
            side = input_map.STICK_FUNCTIONS.get(wsel['id'])
            if side:
                out['extra'].append(_btn(f'Starts · {profile["stick_start"][side]}', f'bind:start:{side}:next', 'press to change'))
                for mode in ('hold', 'toggle'):
                    out['extra'].append(_btn(mode, f'bind:mode:{layer}:{mine}:{mode}' if mine else None, on=bool(binding and binding.get('mode') == mode), disabled=not mine))
            out['note'] = {'stick_left_axes': 'Hold or toggle to switch the left stick', 'stick_right_axes': 'Hold or toggle to switch the right stick',
                           'wheel_toggle': 'Press to show or hide the wheel', 'steer_toggle': 'Press to grab or release the wheel (toggle mode)',
                           'place_wheel': 'Hold to move, tilt or carry the wheel'}.get(wsel['id'], '') or (
                f'Sends Windows button {wsel["short"]} while the input is held' if wsel['id'] in input_map.EXTRA_FUNCTIONS else
                f'Held: {wsel["label"].lower()} on the wheel\'s POV hat {wsel["id"][3]}' if wsel['id'] in input_map.HAT_FUNCTIONS else '')
            return out
        gamepad = bool(s.get('gamepad'))
        out['xbox'] = _btn(f"Xbox · {(binding or {}).get('xbox') or 'none'}", f'bind:xbox:{layer}:{mine}:next' if mine else None,
                           None if not mine else ('press to change' if gamepad else 'Xbox pad off'), disabled=not mine or not gamepad)
        if len(wsel['slots']) == 1 or wsel['kind'] == 'dpad':
            for mode in ('hold', 'toggle'):
                out['extra'].append(_btn(mode, f'bind:mode:{layer}:{mine}:{mode}' if mine else None, on=bool(binding and binding.get('mode') == mode), disabled=not mine))
        if len(wsel['slots']) > 1:
            out['slots'] = []
            for sl in wsel['slots']:
                here = a.slot_key(wsel, sl)
                number = wsel['numbers'].get(sl)
                sub = (input_map.short_label(here) if here else 'not set') + (f' · {number}' if number else '')
                out['slots'].append(_btn(cd._SLOT_WORDS[sl], f'asg:slot:{sl}', sub, on=sl == slot))
        else:
            number = wsel['numbers'].get(slot)
            out['number'] = f'Wheel button {number}' if number else 'No wheel number yet'
        return out
    shift = profile.get('shift')
    keys = [_btn('Switch', 'bind:prof:next', f"{len(st['store']['profiles'])} saved"), _btn('New', 'bind:prof:new', 'copy of this one'),
            _btn('Default' if st['default'] else 'Set as default', 'bind:prof:default', 'loads at start', disabled=st['default']),
            _btn('Start over', 'bind:prof:starter', 'usual layout'), _btn('Shift', 'asg:shiftpick', input_map.label(shift) if shift else 'none'), _btn('Manage', 'profiles:0', 'all profiles')]
    return {'kind': 'profile', 'eyebrow': 'Profile', 'title': profile['name'] + (' · default' if st['default'] else ''), 'keys': keys}


def tune_pages(model, panel):
    store = model['s'].get('input_profiles') or input_map.new_store(None)
    tuning = input_map.clean_tuning(store.get('tuning'))
    ui = model['ui']
    out = {'tuning': tuning, 'steps': {k: list(v) for k, v in input_map.TUNING_STEPS.items()}, 'fingers': list(input_map.FINGERS)}
    hold = input_map.clean_hold(store.get('hold'))
    out['hold'] = {side: {'combos': hold[side], 'words': 'Hold while ' + input_map.hold_words(hold[side]) if any(hold[side]) else 'Choose an input to hold the wheel.'} for side in ('left', 'right')}
    out['hold_conditions'] = list(input_map.HOLD_CONDITIONS)
    out['hold_max'] = input_map.HOLD_COMBOS
    out['hold_squeeze'] = _step(tuning, 'hold_squeeze')
    out['hold_release'] = _step(tuning, 'hold_release_ms')
    steps = {}
    for key in ('touch_delay_ms', 'pad_hard', 'grip_hard', 'tap_ms', 'hard_settle_ms', 'slide_step', 'stick_dead', 'hold_squeeze', 'hold_release_ms',
                *[f'{f}_{t}' for f in input_map.FINGERS for t in ('curl', 'hard')]):
        steps[key] = _step(tuning, key)
    out['step'] = steps
    return out


def list_view(model):
    s, ui = model['s'], model['ui']
    bound = model.get('bound') or {}
    gamepad = bool(s.get('gamepad'))
    rows = input_sources.ROWS
    per = panel_ui.ROWS_PER_PAGE
    page = min(int(ui.get('grp', 0)), (len(rows) - 1) // per)
    items = []
    for action in rows[page * per:(page + 1) * per]:
        info = action in input_sources.INFO_ACTIONS
        if model.get('run'):
            where = bound.get(action)
            where_text = str(where).upper() if where else 'NOT BOUND'
        else:
            where_text = 'START CONTROLS TO SEE'
        if info:
            value = {input_sources.TOGGLE_ACTION: 'GRAB / RELEASE · TOGGLE MODE', input_sources.PLACE_ACTION: 'MOVE · TILT · CARRY', 'pedal_throttle': 'THROTTLE', 'pedal_brake': 'BRAKE'}.get(action, '')
        else:
            entry = s['button_map'].get(action) or {}
            value = f'WHEEL {entry["wheel"]}' if entry.get('wheel') else 'OFF'
            if gamepad and entry.get('gamepad', 'None') != 'None':
                value += f' · {entry["gamepad"].upper()}'
        items.append({'id': action, 'label': input_sources.label(action), 'where': where_text, 'value': value, 'info': info,
                      'selected': ui.get('pick') == action, 'action': f'pick:{"" if ui.get("pick") == action else action}'})
    out = {'page': page, 'items': items, 'sel': None}
    picked = ui.get('pick')
    if picked:
        entry = s['button_map'][picked]
        part = str(entry.get('part') or '')
        out['sel'] = {'id': picked, 'label': input_sources.label(picked), 'wheel': int(entry.get('wheel') or 0), 'pad': entry.get('gamepad', 'None'), 'gamepad': gamepad,
                      'part': part.replace('_', ' ') or ('Auto' if picked in input_sources.SHIFT_ACTIONS else 'None'), 'has_parts': bool(model.get('model_controls'))}
    return out


# ------------------------------------------------------------------------------------------------- settings
def settings_view(model):
    slots = list(model.get('slots') or [])
    while len(slots) < 4:
        slots.append(('Not connected', False))
    svc = model.get('svc') or {}
    import input_router
    return {'flips': input_router.flips(model['s'].get('input_profiles')),
            'slots': [{'text': str(text), 'ok': bool(ok)} for text, ok in slots[:4]],
            'svc': {'state': str(svc.get('state') or 'unknown'), 'note': str(svc.get('note') or ''), 'auto': svc.get('auto', True) is not False, 'follow': svc.get('follow', True) is not False}}


# ------------------------------------------------------------------------------------------------- the whole state
def build(model, panel, assets):
    ui = model['ui']
    page = ui.get('page', 'drive')
    out = {'s': settings_of(model['s']), 'profiles': profiles_of(model['s']),
           'ui': {k: ui.get(k) for k in UI_KEYS if k in ui},
           'msg': str(model.get('msg') or ''), 'status': model.get('status'), 'recenter': bool(model.get('recenter_pending')),
           'demo': dict(ui['demo']) if ui.get('demo') else None}
    if page == 'feel':
        out['feel'] = feel_view(model, panel)
    elif page == 'wheel':
        out['wheel'] = wheel_view(model, assets)
    elif page == 'buttons':
        sub = ui.get('sub', 'assign')
        out['ctl'] = {'levels': _levels(model), **tune_pages(model, panel)}
        if 'profiles_view' in ui:
            pass
        elif sub == 'assign':
            av = assign_view(model, panel, assets)
            ess = _ess_view(model, ui, av)
            if ess:
                out['ctl']['ess'] = ess
            else:
                out['ctl'].update(av)
        elif sub == 'list':
            out['ctl']['list'] = list_view(model)
    elif page == 'setup':
        out['set'] = settings_view(model)
        if 'welcome_step' in ui:
            out['welcome'] = {'step': int(ui['welcome_step']), 'titles': list(sw.TITLES), 'steps': list(sw.STEPS), 'hints': list(sw.HINTS)}
    out['palette'] = None
    return out


def palette_entries():
    """[index, label, group] for every entry the web window offers; the index is the number palette:go:<n> runs (the window layout entry is Tk-only)."""
    return [[i, label, group] for i, (label, group, _) in enumerate(slipstream_palette.ENTRIES) if not label.startswith('Window layout')]
