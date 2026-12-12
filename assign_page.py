"""The logic behind the Buttons > Assign page (see design/vr-dashboard/v5-assign-by-wheel): what each click does, with no drawing in it.

The page shows the wheel and the two controllers. A person picks a wheel control, then the controller input that should press it.
What they pick is saved in the settings key `input_profiles` (input_map.py: every profile, which one is active, which one is the
default). Two kinds of action reach this module, so the desktop window and the headset panel behave the same:

    asg:...    which part of the page is showing (selected wheel control, open stick, layer...). Panel state only: it is never saved.
    bind:...   a change to the profile: assign / clear / mode / xbox / shift / profile switching. This one is saved.

    asg:sub:<assign|list>            asg:w:<control>:<slot>      asg:slot:<slot>        asg:g:<side>_<group>     asg:back
    asg:layer:<0|1>                  asg:shiftpick               asg:done
    bind:set:<layer>:<input>:<control>:<slot>:<next slot>        bind:clear:<layer>:<input>
    bind:mode:<layer>:<input>:<hold|toggle>                      bind:xbox:<layer>:<input>:<next|none>
    bind:shift:<input|none>          bind:prof:<next|new|default|starter>        bind:start:<left|right>:<directions|axes|next>
    (a function is assigned like a wheel control: bind:set:<layer>:<input>:<function>:fn:fn)
"""
import copy

import controller_model
import controller_outline
import essentials
import input_map as im

SUBS = ('assign', 'list', 'tune', 'hold')
GROUPS = ('a', 'b', 'trigger', 'stick', 'pad', 'slide', 'grip', 'curl', 'tight')          # the things on a controller that can send inputs
SAFE = frozenset('abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_')


def _safe(text, limit=64):
    return isinstance(text, str) and 0 < len(text) <= limit and all(c in SAFE for c in text)


def new_state():
    return {'sub': 'assign', 'wsel': None, 'slot': None, 'ing': None, 'layer': 0, 'hand': 'right',
            'picking': None, 'tune_tab': 'general', 'guide': None, 'ess': None}


def group_inputs(side, group):
    """The input names a controller part sends: A and B one each, the stick five, the pad five."""
    if group in ('a', 'b'):
        return [f'{side}_{group}', f'{side}_{group}_touch']
    if group == 'trigger':                                  # the click at the end of the pull and a resting finger; the pull itself is the pedal
        return [f'{side}_trigger_click', f'{side}_trigger_touch']
    if group == 'grip':                                     # the squeeze that holds the wheel stays as it is; a resting hand and a hard squeeze are free
        return [f'{side}_grip_touch', f'{side}_grip_hard', f'{side}_grip_tap']
    if group == 'curl':                                     # each finger curled past its level (the sensors in the grip and strap)
        return [f'{side}_{f}_curl' for f in im.FINGERS]
    if group == 'tight':                                    # each finger curled past its harder level
        return [f'{side}_{f}_hard' for f in im.FINGERS]
    if group == 'slide':                                    # a thumb sliding on the pad, one step per stretch of travel
        return [f'{side}_pad_slide_{n}' for n in ('up', 'left', 'right', 'down')]
    if group == 'stick':
        return [f'{side}_stick_{n}' for n in ('click', 'up', 'left', 'right', 'down', 'touch')]
    return [f'{side}_pad_{n}' for n in ('press', 'up', 'left', 'right', 'down', 'touch', 'touch_up', 'touch_left', 'touch_right', 'touch_down', 'hard')]


# ---------------------------------------------------------------------------------------------- press to bind
CAPTURE_WAIT = 0.15                       # seconds to collect what comes on together, so a click on the pad binds the click and not the touch that began it


def capture_rank(key):
    """How firmly an input says 'this is the one': a resting touch is the weakest (it comes before every press), a hard press the strongest."""
    name = key.partition('_')[2]
    if name.endswith('_touch'):
        return 0
    if name.startswith('pad_touch_'):
        return 1
    if name.endswith('_hard'):
        return 3
    return 2


def _filled(profile, layer, control, slot):
    if control['kind'] == 'function':
        return im.function_input(profile, layer, control['id'])
    return im.slot_input(profile, layer, control['id'], slot)


def empty_slots(profile, layer, control):
    return [sl for sl in control['slots'] if not _filled(profile, layer, control, sl)]


def capture_action(profile, ui, by_id, keys):
    """(bind: action, the input it uses) for inputs that came on together while a wheel control (or the shift pick) is waiting, else (None, None).
    The firmest input wins; the first one among equals."""
    keys = [k for k in keys if k in im.INPUTS and im.assignable(k)]
    if not keys:
        return None, None
    key = max(keys, key=lambda k: (capture_rank(k), -keys.index(k)))
    if ui.get('picking') == 'shift':
        return f'bind:shift:{key}', key
    wsel = by_id.get(ui.get('wsel'))
    if not wsel or key == profile.get('shift'):
        return None, None
    layer = int(ui.get('layer') or 0)
    slot = ui.get('slot') if ui.get('slot') in wsel['slots'] else next(iter(empty_slots(profile, layer, wsel)), wsel['slots'][0])
    after = next((sl for sl in wsel['slots'] if sl != slot and not _filled(profile, layer, wsel, sl)), slot)
    return f'bind:set:{layer}:{key}:{wsel["id"]}:{slot}:{after}', key


def guide_next(profile, layer, controls, order, current=None, step=1):
    """The next wheel control in `order` (ids) after `current` that still has a slot without an input; with step -1, the one before. None at the end."""
    by_id = {c['id']: c for c in controls}
    ids = [i for i in order if i in by_id]
    at = ids.index(current) if current in ids else (-1 if step > 0 else len(ids))
    rng = range(at + 1, len(ids)) if step > 0 else range(at - 1, -1, -1)
    for i in rng:
        if empty_slots(profile, layer, by_id[ids[i]]):
            return ids[i]
    return None


# ---------------------------------------------------------------------------------------------- panel state
def apply_asg(ui, value):
    """`asg:` actions. Always True once recognised (the caller then stops: nothing is saved)."""
    op, _, rest = value.partition(':')
    if op == 'sub' and rest in SUBS:
        ui['sub'] = rest
    elif op == 'w':
        control, _, slot = rest.partition(':')
        if _safe(control) and (not slot or _safe(slot, 8)):
            same = ui.get('wsel') == control
            ui.update(wsel=None if same else control, slot=None if same else (slot or None), ing=None, picking=None)
    elif op == 'slot' and _safe(rest, 8):
        ui['slot'] = rest
    elif op == 'hand' and rest in im.SIDES:
        ui.update(hand=rest, ing=None)
    elif op == 'g':
        side, _, group = rest.partition('_')
        if side in im.SIDES and group in GROUPS:
            ui['ing'] = None if ui.get('ing') == rest else rest
    elif op == 'tunetab' and rest in ('general', 'fingers'):
        ui.update(sub='tune', tune_tab=rest)
    elif op == 'back':
        ui.update(ing=None, picking=None)
    elif op == 'done':
        ui.update(wsel=None, slot=None, ing=None, picking=None)
    elif op == 'layer' and rest in ('0', '1'):
        ui.update(layer=int(rest), ing=None)
    elif op == 'shiftpick':
        ui.update(picking='shift', wsel=None, slot=None, ing=None)
    return True


def after_bind(ui, rest):
    """What a `bind:` action does to the page as well: after an assignment the page moves on to the next slot, and a shift pick is over."""
    kind, _, tail = rest.partition(':')
    if kind == 'set':
        parts = tail.split(':')
        if len(parts) >= 5 and _safe(parts[4], 8):
            ui['slot'] = parts[4]
        ui['ing'] = None
    elif kind == 'shift':
        ui.update(picking=None, ing=None)
    elif kind == 'prof':
        ui.update(wsel=None, slot=None, ing=None, picking=None)
    elif kind == 'ess':                                       # Essentials is over (applied or put aside): on to the Assign page
        ui.update(ess='off', sub='assign', wsel=None, slot=None, ing=None, picking=None)


# ---------------------------------------------------------------------------------------------- saving a change
def active(store):
    return im.find(store, store.get('active')) or im.find(store, store.get('default')) or store['profiles'][0]


def valid_bind(rest):
    """True for a `bind:` action that is well formed (it may still change nothing)."""
    kind, _, tail = rest.partition(':')
    parts = tail.split(':')
    try:
        if kind == 'set':
            return len(parts) in (4, 5) and parts[0] in ('0', '1') and parts[1] in im.INPUTS and _safe(parts[2]) and _safe(parts[3], 8) and (len(parts) == 4 or _safe(parts[4], 8))
        if kind == 'ess':
            return essentials.valid_bind(tail)
        if kind == 'clear':
            return len(parts) == 2 and parts[0] in ('0', '1') and parts[1] in im.INPUTS
        if kind == 'mode':
            return len(parts) == 3 and parts[0] in ('0', '1') and parts[1] in im.INPUTS and parts[2] in im.MODES
        if kind == 'xbox':
            return len(parts) == 3 and parts[0] in ('0', '1') and parts[1] in im.INPUTS and parts[2] in ('next', 'none')
        if kind == 'shift':
            return len(parts) == 1 and (parts[0] == 'none' or parts[0] in im.INPUTS)
        if kind == 'prof':
            return len(parts) == 1 and parts[0] in ('next', 'new', 'default', 'starter')
        if kind == 'start':
            return len(parts) == 2 and parts[0] in im.SIDES and parts[1] in im.STICK_MODES + ('next',)
        if kind == 'tune':
            return len(parts) == 2 and parts[0] in im.TUNING and parts[1] in ('up', 'down')
        if kind == 'hold':
            return len(parts) == 3 and parts[0] in im.SIDES and parts[1] in ('0', '1', '2') and parts[2] in im.HOLD_CONDITIONS
        if kind == 'holdadd':
            return len(parts) == 1 and parts[0] in im.SIDES
        if kind == 'holddel':
            return len(parts) == 2 and parts[0] in im.SIDES and parts[1] in ('0', '1', '2')
        if kind == 'holdreset':
            return len(parts) == 1 and parts[0] in ('all',) + im.SIDES
    except (IndexError, TypeError):
        return False
    return False


def reduce_bind(settings, rest, rig=None):
    """The change a `bind:` action makes: {'input_profiles': new store} or {} when nothing changes. The settings are never modified in place."""
    if not valid_bind(rest):
        return {}
    store = copy.deepcopy(settings.get('input_profiles') or im.new_store(rig))
    profile = active(store)
    kind, _, tail = rest.partition(':')
    parts = tail.split(':')
    if kind == 'ess':
        return essentials.reduce_apply(settings, tail, rig)
    try:
        if kind == 'set':
            im.assign(profile, int(parts[0]), parts[1], parts[2], parts[3])
        elif kind == 'clear':
            im.clear(profile, int(parts[0]), parts[1])
        elif kind == 'mode':
            im.set_mode(profile, int(parts[0]), parts[1], parts[2])
        elif kind == 'xbox':
            binding = profile['layers'][int(parts[0])].get(parts[1]) or {}
            options = (None,) + im.XBOX
            at = options.index(binding.get('xbox')) if binding.get('xbox') in options else 0
            im.set_xbox(profile, int(parts[0]), parts[1], None if parts[2] == 'none' else options[(at + 1) % len(options)])
        elif kind == 'shift':
            im.set_shift(profile, None if parts[0] == 'none' else parts[0])
        elif kind == 'start':
            now = profile['stick_start'][parts[0]]
            im.set_stick_start(profile, parts[0], im.STICK_MODES[(im.STICK_MODES.index(now) + 1) % 2] if parts[1] == 'next' else parts[1])
        elif kind == 'hold':
            store['hold'] = im.hold_toggle(store.get('hold'), parts[0], int(parts[1]), parts[2])
        elif kind == 'holdadd':
            store['hold'] = im.hold_add(store.get('hold'), parts[0])
        elif kind == 'holddel':
            store['hold'] = im.hold_remove(store.get('hold'), parts[0], int(parts[1]))
        elif kind == 'holdreset':
            fresh = im.clean_hold(None)
            store['hold'] = {side: (fresh[side] if parts[0] in ('all', side) else im.clean_hold(store.get('hold'))[side]) for side in im.SIDES}
        elif kind == 'tune':
            store['tuning'] = im.step_tuning(im.clean_tuning(store.get('tuning')), parts[0], 1 if parts[1] == 'up' else -1)
        elif kind == 'prof':
            names = [p['name'] for p in store['profiles']]
            if parts[0] == 'next':
                store['active'] = names[(names.index(profile['name']) + 1) % len(names)]
            elif parts[0] == 'new':
                store['active'] = im.copy_profile(store, profile['name'])['name']
            elif parts[0] == 'default':
                im.make_default(store, profile['name'])
            elif parts[0] == 'starter':
                fresh = im.starter_profile(rig, profile['name'])
                profile.update(layers=fresh['layers'], shift=fresh['shift'])
    except ValueError:
        return {}
    store['active'] = store.get('active') or profile['name']
    return {'input_profiles': store} if store != settings.get('input_profiles') else {}


# ---------------------------------------------------------------------------------------------- what the page needs to draw
def short_label(label):
    """Up to three characters for a hotspot: 'L2' stays, 'Left dial' becomes 'LD', 'Gear up paddle' becomes 'GUP'."""
    text = str(label or '').strip()
    low = text.lower()
    if 'paddle' in low:
        return 'UP' if ' up' in low else 'DN' if 'down' in low else 'PD'
    words = [w for w in text.replace('/', ' ').replace('(', ' ').replace(')', ' ').replace('-', ' ').split() if w]
    if len(text) <= 3 and text:
        return text
    if len(words) == 1:
        return words[0][:3].title() if not words[0].isupper() else words[0][:3]
    return ''.join(w[0].upper() for w in words)[:3]


def controls_for(rig):
    """The wheel controls that can be given an input: what the page lists, with the slots each has."""
    out = []
    for c in (rig or im.generic_rig()).get('controls', []):
        slots = im.slots_for(c)
        if slots:
            out.append({'id': c['id'], 'label': c.get('label') or c['id'], 'short': short_label(c.get('label') or c['id']), 'kind': c['kind'],
                        'slots': list(slots), 'numbers': dict(c.get('numbers') or {})})
    return out


def function_controls(extras=False):
    """The things that are not wheel buttons but can sit on an input: each looks like a control with one slot ('fn'). `extras` adds the extra Windows buttons."""
    return [{'id': name, 'label': words[0], 'short': words[1], 'kind': 'function', 'slots': ['fn'], 'numbers': {}}
            for name, words in (im.ALL_FUNCTIONS if extras else im.FUNCTIONS).items()]


def hotspots(rig, size=1024):
    """Where each control is on the wheel's front picture, as fractions of its width and height: {control id: (x, y)}."""
    from wheel_viewer import camera, project
    matrix = camera(0.0, 0.0, 1.0)
    spots = {}
    for c in (rig or {}).get('controls', []):
        if im.slots_for(c) and c.get('pivot') is not None:
            at = project(matrix, c['pivot'], size)
            if at and 0 <= at[0] <= size and 0 <= at[1] <= size:
                spots[c['id']] = (round(at[0] / size, 4), round(at[1] / size, 4))
    return spots


class View:
    """What the panel gets about the wheel, kept up to date cheaply: one per process, asked every frame."""

    def __init__(self):
        self._key, self._value = None, {'controls': controls_for(None), 'functions': function_controls(), 'spots': {}, 'picture': None, 'rig': None}

    def get(self, wheel_model):
        value = self._wheel(wheel_model)
        extra = {}
        outlines = controller_outline.outlines()                # Valve's own line drawing of the controllers, drawn from the person's SteamVR files; None until then
        if outlines:
            extra['outlines'] = outlines
        pictures = controller_model.pictures()                 # the 3D render of the controllers, the second choice when the drawing is missing
        if pictures:
            extra['controllers'] = pictures
        return {**value, **extra} if extra else value

    def _wheel(self, wheel_model):
        key = (id(wheel_model.rig), wheel_model.rev)
        if key != self._key:
            rig = wheel_model.rig
            self._key = key
            has_picture = rig is not None and wheel_model.picture is not None
            self._value = {'controls': controls_for(rig), 'functions': function_controls(), 'spots': hotspots(rig) if has_picture else {},
                           'picture': wheel_model.picture if has_picture else None, 'rig': rig}
        return self._value
