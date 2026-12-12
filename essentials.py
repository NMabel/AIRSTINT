"""Essentials: a short, guided first setup for the things every driver needs, asked one question at a time.

Throttle and brake (which trigger is which), shifting gears, the menu's Confirm and Back, and a D-pad for moving around menus. The page asks
(web/controls.js draws what view() describes), the choices are kept in ui['ess'], and nothing is written until the last screen's Apply:
`bind:ess:apply:<pedals>:<shift>:<confirm>:<back>:<layout>:<dpad>:<replace>` runs apply() on the active profile.

One rule for menus, because games read different devices: Confirm and Back each send a wheel button *and* an Xbox button, and the D-pad is the
wheel's Hat 1 (which AIRSTINT also mirrors as the Xbox pad's D-pad). A game takes whichever device it reads. Pure Python: no GUI, no SteamVR.
"""
import copy

import input_map as im

STEPS = ('pedals', 'shift', 'menu', 'dpad', 'review')
FACE = {'la': 'left_a', 'lb': 'left_b', 'ra': 'right_a', 'rb': 'right_b'}
SIDE = {'l': 'left', 'r': 'right'}

PEDALS = ('std', 'swap')
# What each shifting choice is: (what it is called, {input: 'up' or 'down'}), written for what the person does.
SHIFTS = {
    'sl_v': ('Left stick: push up / down', {'left_stick_up': 'up', 'left_stick_down': 'down'}, 'left'),
    'sl_h': ('Left stick: push right / left', {'left_stick_right': 'up', 'left_stick_left': 'down'}, 'left'),
    'sr_v': ('Right stick: push up / down', {'right_stick_up': 'up', 'right_stick_down': 'down'}, 'right'),
    'sr_h': ('Right stick: push right / left', {'right_stick_right': 'up', 'right_stick_left': 'down'}, 'right'),
    'f_r': ('Right hand: A up, B down', {'right_a': 'up', 'right_b': 'down'}, None),
    'f_l': ('Left hand: A up, B down', {'left_a': 'up', 'left_b': 'down'}, None),
    'f_a': ('Both A buttons: right up, left down', {'right_a': 'up', 'left_a': 'down'}, None),
    'f_b': ('Both B buttons: right up, left down', {'right_b': 'up', 'left_b': 'down'}, None),
    'grip': ('Hard grip squeeze: right up, left down', {'right_grip_hard': 'up', 'left_grip_hard': 'down'}, None),
}
SHIFT_CHOICES = tuple(SHIFTS) + ('none',)
LAYOUTS = {'west': ('A confirms, B goes back', 'A', 'B'), 'jp': ('B confirms, A goes back', 'B', 'A')}     # Xbox buttons (confirm, back)
# The menu D-pad: a stick (turned into directions), a trackpad's four click directions, or its four touch directions.
DPADS = {
    'sl': ('Left stick', 'left', 'stick_{d}', 'left'), 'sr': ('Right stick', 'right', 'stick_{d}', 'right'),
    'pl': ('Left trackpad (click)', 'left', 'pad_{d}', None), 'pr': ('Right trackpad (click)', 'right', 'pad_{d}', None),
    'tl': ('Left trackpad (touch)', 'left', 'pad_touch_{d}', None), 'tr': ('Right trackpad (touch)', 'right', 'pad_touch_{d}', None),
}
DPAD_CHOICES = tuple(DPADS) + ('none',)
MENU_INPUTS = tuple(FACE) + ('none',)
DIRECTIONS = ('up', 'down', 'left', 'right')

DEFAULTS = {'pedals': 'std', 'shift': 'sr_v', 'confirm': 'ra', 'back': 'rb', 'layout': 'west', 'dpad': 'sl', 'replace': '0'}
# Where the controllers are Index controllers until the app can tell otherwise: every option below exists on them.
CONTROLLER = {'kind': 'index', 'name': 'Valve Index controllers', 'drawn': True}


def new_state():
    return {'step': 'pedals', 'c': None}                              # the answers are filled in from the profile the first time the page asks (view)


def _active(store):
    return im.find(store, store.get('active')) or im.find(store, store.get('default')) or store['profiles'][0]


def _idle(binding):
    return not (binding or {}).get('control') and not (binding or {}).get('function')


def default_choices(store=None, rig=None):
    """The starting answers: what the profile already does for shifting if it does, else the first shifting choice whose inputs are free;
    Confirm and Back on a free pair of face buttons; the D-pad on the stick that is not shifting."""
    c = dict(DEFAULTS)
    if store:
        layer0 = _active(store)['layers'][0]
        up, down = gear_controls(rig)
        order = ('sr_v', 'sl_v', 'sr_h', 'sl_h', 'f_r', 'f_l', 'grip')
        doing = next((v for v in SHIFTS if up and all((layer0.get(k) or {}).get('control') in (up, down) for k in SHIFTS[v][1])), None)
        free = next((v for v in order if all(_idle(layer0.get(k)) for k in SHIFTS[v][1])), None)
        c['shift'] = doing or free or 'sr_v'
    taken = set(SHIFTS[c['shift']][1])
    c['confirm'], c['back'] = next(((a, b) for a, b in (('ra', 'rb'), ('la', 'lb'), ('rb', 'ra'), ('lb', 'la')) if FACE[a] not in taken and FACE[b] not in taken), ('ra', 'rb'))
    c['dpad'] = other_stick(c['shift']) or 'sl'
    return c


def other_stick(shift):
    side = SHIFTS.get(shift, ('', {}, None))[2]
    return None if side is None else ('sr' if side == 'left' else 'sl')


def valid_choices(c):
    """True when every answer is one this module knows (the form the apply action carries)."""
    return (isinstance(c, dict) and c.get('pedals') in PEDALS and c.get('shift') in SHIFT_CHOICES and c.get('confirm') in MENU_INPUTS
            and c.get('back') in MENU_INPUTS and c.get('layout') in LAYOUTS and c.get('dpad') in DPAD_CHOICES and c.get('replace') in ('0', '1'))


def problems(c):
    """What stops these answers going together (a list of sentences; empty when they do)."""
    out = []
    if c['confirm'] != 'none' and c['confirm'] == c['back']:
        out.append('Confirm and Back need two different buttons.')
    shifting = set(SHIFTS.get(c['shift'], ('', {}, None))[1])
    for what, key in (('Confirm', c['confirm']), ('Back', c['back'])):
        if key != 'none' and FACE[key] in shifting:
            out.append(f'{what} and shifting both use {im.label(FACE[key])}.')
    stick = DPADS.get(c['dpad'], ('', '', '', None))[3]
    if stick and SHIFTS.get(c['shift'], ('', {}, None))[2] == stick:
        out.append(f'The {stick} stick cannot shift and move around menus at once.')
    return out


def dpad_inputs(choice):
    """{direction: input} for a D-pad choice, or {}."""
    if choice not in DPADS:
        return {}
    _, side, pattern, _stick = DPADS[choice]
    return {d: f'{side}_{pattern.format(d=d)}' for d in DIRECTIONS}


# ---------------------------------------------------------------------------------------------- finding the wheel's controls
def gear_controls(rig):
    """(gear up id, gear down id) on this wheel, or (None, None): the generic wheel's two gear controls, else the right and left paddles."""
    ids = {c['id']: c for c in (rig or im.generic_rig()).get('controls', [])}
    if 'gear_up' in ids and 'gear_down' in ids:
        return 'gear_up', 'gear_down'
    paddles = [i for i, c in ids.items() if c.get('kind') == 'paddle']
    up = next((i for i in paddles if 'right' in i), None)
    down = next((i for i in paddles if 'left' in i), None)
    return (up, down) if up and down else (None, None)


def _free_buttons(profile, rig, count=2):
    """The first `count` wheel buttons nothing is sending (on either layer), else the first ones."""
    buttons = [c['id'] for c in (rig or im.generic_rig()).get('controls', []) if c.get('kind') == 'button' and 'press' in im.slots_for(c)]
    free = [b for b in buttons if not any(im.slot_input(profile, layer, b, 'press') for layer in (0, 1))]
    return (free + [b for b in buttons if b not in free])[:count]


# ---------------------------------------------------------------------------------------------- applying
def apply(store, rig, c, settings=None):
    """Writes the answers into the active profile of `store` (changed in place). Returns (report, setting changes): the report is
    [{'what', 'how', 'state': 'ok' | 'kept' | 'skip', 'note'}] for the review, the changes are what is not in the store (swap_pedals, gamepad)."""
    profile = _active(store)
    layer0 = profile['layers'][0]
    replace = c['replace'] == '1'
    settings = settings or {}
    report, changes = [], {}

    def line(what, how, state='ok', note=''):
        report.append({'what': what, 'how': how, 'state': state, 'note': note})

    def free_for(key, owner):
        """Whether `key` may take a new job: nothing on it, or it is already doing this very job, or the person said to replace."""
        mine = layer0.get(key)
        return replace or not mine or not (mine.get('control') or mine.get('function')) or owner(mine)

    def give(key, control, slot, owner, notes):
        if not free_for(key, owner):
            notes.append(f'{im.label(key)} already sends {_name(layer0[key])}, so it was left alone.')
            return False
        if profile.get('shift') == key:
            notes.append(f'{im.label(key)} is your Shift input.')
            return False
        im.assign(profile, 0, key, control, slot)
        return True

    def _name(binding):
        return binding.get('control') or binding.get('function') or 'something'

    # throttle and brake
    swap = c['pedals'] == 'swap'
    if bool(settings.get('swap_pedals')) != swap:
        changes['swap_pedals'] = swap
    line('Throttle and brake', 'Left trigger is throttle, right is brake' if swap else 'Right trigger is throttle, left is brake')

    # shifting gears
    up, down = gear_controls(rig)
    if c['shift'] == 'none':
        line('Shifting', 'Not set up')
    elif not up:
        line('Shifting', SHIFTS[c['shift']][0], 'skip', 'This wheel has no gear controls to send.')
    else:
        name, inputs, stick = SHIFTS[c['shift']]
        notes = []
        ok = all([give(key, up if way == 'up' else down, 'press', lambda b, g=(up, down): b.get('control') in g, notes) for key, way in inputs.items()])
        if stick:
            im.set_stick_start(profile, stick, 'directions')
            if ok:
                notes.append(f'The {stick} stick now sends buttons, not analog movement.')
        line('Shifting', name, 'ok' if ok else 'kept', ' '.join(notes))

    # menu: Confirm and Back send a wheel button and an Xbox button
    layout = LAYOUTS[c['layout']]
    spare = iter(_free_buttons(profile, rig))
    if replace:                                                   # one Xbox button, one job
        for key, binding in layer0.items():
            if binding.get('xbox') in (layout[1], layout[2]):
                binding['xbox'] = None
    for what, choice, pad in (('Confirm', c['confirm'], layout[1]), ('Back', c['back'], layout[2])):
        if choice == 'none':
            line(what, 'Not set up')
            continue
        key = FACE[choice]
        binding = layer0.get(key) or {}
        if not (binding.get('control') or binding.get('function')):
            wheel = next(spare, None)
            if wheel is None:
                line(what, im.label(key), 'skip', 'No free wheel button to send.')
                continue
            im.assign(profile, 0, key, wheel, 'press')
            sends = f'wheel button + Xbox {pad}'
        else:
            sends = f'its wheel button + Xbox {pad}'
        im.set_xbox(profile, 0, key, pad)
        line(what, f'{im.label(key)} sends {sends}')
    if (c['confirm'] != 'none' or c['back'] != 'none') and not settings.get('gamepad'):
        changes['gamepad'] = True
        line('Xbox pad', 'Turned on so Confirm and Back reach the game', note='Takes effect the next time the controls start.')

    # menu D-pad: the wheel's Hat 1
    if c['dpad'] == 'none':
        line('Menu D-pad', 'Not set up')
    else:
        name, side, _pattern, stick = DPADS[c['dpad']]
        notes = []
        results = [give(key, f'hat1_{d}', 'fn', lambda b, h=f'hat1_{d}': b.get('function') == h, notes) for d, key in dpad_inputs(c['dpad']).items()]
        if stick:
            im.set_stick_start(profile, stick, 'directions')
            if all(results):
                notes.append(f'The {stick} stick now sends directions, not analog movement.')
        line('Menu D-pad', f"{name} moves the wheel's D-pad", 'ok' if all(results) else 'kept', ' '.join(notes))
    return report, changes


def reduce_apply(settings, tail, rig=None):
    """The settings change for `bind:ess:...` (tail = what follows `ess:`). {} when nothing changes."""
    kind, _, rest = tail.partition(':')
    store = copy.deepcopy(settings.get('input_profiles') or im.new_store(rig))
    if kind == 'skip':
        if store.get('essentials'):
            return {}
        store['essentials'] = 'skipped'
        return {'input_profiles': store}
    c = parse_apply(rest)
    if kind != 'apply' or c is None:
        return {}
    _report, changes = apply(store, rig, c, settings)
    store['essentials'] = 'done'
    return {'input_profiles': store, **changes}


def apply_action(c):
    return 'bind:ess:apply:' + ':'.join(c[k] for k in ('pedals', 'shift', 'confirm', 'back', 'layout', 'dpad', 'replace'))


def parse_apply(rest):
    parts = rest.split(':')
    if len(parts) != 7:
        return None
    c = dict(zip(('pedals', 'shift', 'confirm', 'back', 'layout', 'dpad', 'replace'), parts))
    return c if valid_choices(c) and not problems(c) else None


def valid_bind(tail):
    """`ess:` part of a bind action: skip, or apply with seven known answers that go together."""
    kind, _, rest = tail.partition(':')
    return (kind == 'skip' and not rest) or (kind == 'apply' and parse_apply(rest) is not None)


# ---------------------------------------------------------------------------------------------- the page's own actions
def apply_ui(ui, value):
    """`ess:` panel actions (what the page remembers while it asks). Always True."""
    op, _, rest = value.partition(':')
    state = ui.get('ess')
    if op == 'start':
        ui['ess'] = new_state()
    elif op == 'leave':
        ui['ess'] = 'off'
        ui['sub'] = 'assign'
    elif isinstance(state, dict) and state['c'] is not None:
        if op == 'go' and rest in STEPS:
            state['step'] = rest
        elif op in ('next', 'back'):
            at = STEPS.index(state['step']) + (1 if op == 'next' else -1)
            state['step'] = STEPS[max(0, min(len(STEPS) - 1, at))]
        elif op == 'set':
            field, _, answer = rest.partition(':')
            trial = dict(state['c'], **{field: answer})
            if field in state['c'] and valid_choices(dict(DEFAULTS, **trial)):
                state['c'] = trial
                if field == 'shift':                              # the D-pad moves to the stick that is left over
                    spare = other_stick(answer)
                    if spare and DPADS.get(trial['dpad'], ('', '', '', None))[3] == SHIFTS[answer][2]:
                        state['c']['dpad'] = spare
    return True


# ---------------------------------------------------------------------------------------------- what the page draws
def _label_input(key):
    return im.label(FACE[key]) if key in FACE else 'None'


def view(model, ui, store, rig):
    """None when the page is not showing Essentials; else {'mode': 'gate' | 'step', ...} for web/controls.js."""
    state = ui.get('ess')
    if state == 'off' or (state is None and store.get('essentials')):
        return None
    if state is None:
        return {'mode': 'gate', 'controller': CONTROLLER}
    if state['c'] is None:
        state['c'] = default_choices(store, rig)
    c = state['c']
    step = state['step']
    issues = problems(c)
    out = {'mode': 'step', 'step': step, 'steps': list(STEPS), 'at': STEPS.index(step), 'c': c, 'controller': CONTROLLER, 'problems': issues,
           'pad_on': bool(model['s'].get('gamepad')), 'has_gears': gear_controls(rig)[0] is not None,
           'highlight': highlight(step, c)}
    if step == 'review':
        dry = copy.deepcopy(store)
        report, changes = apply(dry, rig, c, model['s'])
        out.update(report=report, action=None if issues else apply_action(c), existing=any((p.get('layers') or [{}])[0] for p in store.get('profiles', [])))
    out['options'] = options(step, c, store, rig)
    return out


def highlight(step, c):
    """{'left': [parts], 'right': [parts]} the drawing lights up for this step."""
    both = lambda *parts: {'left': list(parts), 'right': list(parts)}
    if step == 'pedals':
        return both('trigger')
    if step == 'shift':
        inputs = SHIFTS.get(c['shift'], ('', {}, None))[1]
        lit = {'left': [], 'right': []}
        for key in inputs:
            side, _, name = key.partition('_')
            lit[side].append('stick' if name.startswith('stick') else 'grip' if name.startswith('grip') else name[0] if name[0] in 'ab' and len(name) == 1 else 'stick')
        return lit
    if step == 'menu':
        lit = {'left': [], 'right': []}
        for key in (c['confirm'], c['back']):
            if key in FACE:
                side, _, name = FACE[key].partition('_')
                lit[side].append(name)
        return lit
    if step == 'dpad':
        name, side, _pattern, stick = DPADS.get(c['dpad'], ('', None, '', None))
        return {'left': [], 'right': []} if not side else {side: ['stick' if stick else 'pad'], ('right' if side == 'left' else 'left'): []}
    return {'left': [], 'right': []}


def _busy(store, rig, inputs, c, job):
    """A sentence naming an input in `inputs` that is already doing another job (and so would be left alone), or ''. Empty when replacing."""
    if c['replace'] == '1':
        return ''
    layer0 = _active(store)['layers'][0]
    up, down = gear_controls(rig)
    for key in inputs:
        b = layer0.get(key) or {}
        mine = (b.get('control') in (up, down)) if job == 'shift' else str(b.get('function') or '').startswith('hat1_')
        if not _idle(b) and not mine:
            return f'{im.label(key)} already sends {b.get("control") or b.get("function")}: it would be left alone.'
    return ''


def options(step, c, store, rig):
    """The choices a step offers: [{'field', 'value', 'label', 'note', 'on', 'off'}]; `off` is a reason the option cannot be picked."""
    out = []

    def add(field, value, label, note='', off=''):
        out.append({'field': field, 'value': value, 'label': label, 'note': note, 'on': c.get(field) == value, 'off': off})

    if step == 'pedals':
        add('pedals', 'std', 'Right trigger throttle · left trigger brake', 'The usual layout, and what most people start with.')
        add('pedals', 'swap', 'Left trigger throttle · right trigger brake', 'Swapped. You can change this later in Settings.')
    elif step == 'shift':
        for value, (name, inputs, stick) in SHIFTS.items():
            note = {'sl_v': 'Treated as buttons: no analog movement.', 'sr_v': 'Treated as buttons: no analog movement.',
                    'sl_h': 'Treated as buttons: no analog movement.', 'sr_h': 'Treated as buttons: no analog movement.',
                    'grip': 'Index: the squeeze past the one that holds the wheel.'}.get(value, '')
            busy = _busy(store, rig, inputs, c, 'shift')
            add('shift', value, name, busy or note)
        add('shift', 'none', 'Skip shifting', 'Set up gears later on the Assign page.')
    elif step == 'menu':
        for value in ('la', 'lb', 'ra', 'rb'):
            add('confirm', value, im.label(FACE[value]))
        for value in ('la', 'lb', 'ra', 'rb'):
            add('back', value, im.label(FACE[value]))
        for value, (name, _a, _b) in LAYOUTS.items():
            add('layout', value, name, 'Western games.' if value == 'west' else 'Japanese games (circle confirms, cross goes back).')
    elif step == 'dpad':
        shifting = SHIFTS.get(c['shift'], ('', {}, None))[2]
        for value, (name, _side, _pattern, stick) in DPADS.items():
            busy = _busy(store, rig, dpad_inputs(value), c, 'dpad')
            add('dpad', value, name, busy or ('Becomes four directions, not analog.' if stick else ''), off=f'The {stick} stick is shifting.' if stick and stick == shifting else '')
        add('dpad', 'none', 'Skip the D-pad')
    return out
