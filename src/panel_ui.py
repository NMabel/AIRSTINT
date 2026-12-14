"""AIRSTINT panel logic shared by the desktop window and the SteamVR dashboard.

One place decides what every key on the panel does, so the two surfaces cannot drift.
Pure Python: no GUI, no SteamVR. The panel only ever speaks in small action strings:

    nav:<page>  grp:<0-1>  pick:<action>  ustep:<1|5>  asg:...                       (panel only; asg: see assign_page.py)
    set:<key>:<value>   inc:<key>:<n>   off:<x|y|z>:<cm>   seg:<meter>:<index>
    tog:<key>   btn:<action>:wheel:<n>   btn:<action>:set:<n>   btn:<action>:pad:next
    bind:...                                                   (a change to the input profile; see assign_page.py)
    out:<wheel|pad|both|off>                                   (which game outputs run: sets wheel_output and gamepad together)
    reset:position                                             (change a setting)
    recenter  pause  bindings                                  (VR commands)
    start  stop  check  log  joy                               (desktop only)
"""
import copy
import os

import assign_page
import controls
import essentials
import input_map
import mesh_render
from input_sources import MAPPABLE, GAMEPAD_BUTTONS

PAGES = ('drive', 'wheel', 'feel', 'buttons', 'setup')

# Everything the panel can read or change. The bridge keeps this dict while controls run and
# the desktop launcher keeps it in settings.json, so both always show the same numbers.
SETTING_KEYS = ('wheel_style', 'mode', 'steering_range', 'deadzone', 'smoothing', 'swap_pedals', 'wheel_visible',
                'wheel_width', 'wheel_opacity', 'offset_x', 'offset_y', 'offset_z', 'tilt', 'yaw',
                'wheel_dynamics', 'resistance_strength', 'wheel_damping', 'ffb_strength',
                'reverse_force', 'held_response', 'wheel_inertia', 'steer_curve', 'curve_points',
                'button_map', 'input_profiles', 'spawn_distance', 'spawn_drop', 'input_mode', 'wheel_output', 'gamepad',
                'wheel_rate', 'panel_rate', 'desktop_rate', 'status_style', 'desktop_text',
                'wheel_model', 'model_axis', 'model_flip', 'model_roll', 'wheel_3d', 'model_scale', 'model_on', 'game_rev', 'wheel_shading', 'rev_lights', 'rev_glow', 'rev_bloom', 'visual_linear', 'hand_markers', 'intro')

# The game outputs as one choice: (racing wheel, Xbox gamepad). 'both' runs the two together.
OUTPUTS = {'wheel': (True, False), 'pad': (False, True), 'both': (True, True), 'off': (False, False)}


def output_choice(s):
    return next((name for name, flags in OUTPUTS.items() if flags == (bool(s.get('wheel_output')), bool(s.get('gamepad')))), 'off')


# Settings that only take effect the next time controls start.
NEXT_START_KEYS = ('input_mode', 'wheel_output', 'gamepad')

# Set from the desktop window only (a file picker), never through a panel action: the path is not a panel value.
DESKTOP_ONLY_KEYS = ('wheel_model',)

BOOL_KEYS = ('swap_pedals', 'wheel_visible', 'wheel_dynamics', 'reverse_force',
             'wheel_output', 'gamepad', 'model_flip', 'wheel_3d', 'model_on', 'game_rev', 'rev_lights', 'visual_linear', 'hand_markers', 'intro')
CHOICES = {
    'wheel_style': ('airstint', 'legacy'),
    'mode': ('hold', 'toggle'),
    'held_response': ('Direct hands', 'Game resistance'),
    'steer_curve': ('linear', 'soft', 'sharp', 'custom'),   # how the hands' position becomes the game's (controls.CURVES; custom uses curve_points)
    'input_mode': ('actions', 'legacy'),
    # Refresh rate of each surface: 'full' follows the display, '30' caps it to 30 Hz (performance mode).
    'wheel_rate': ('full', '30'), 'panel_rate': ('full', '30'), 'desktop_rate': ('full', '30'),
    'status_style': ('colour', 'shape'),
    'desktop_text': ('normal', 'large', 'extra'),
    'wheel_shading': ('lit', 'flat'),          # the 3D wheel: lit by a fixed room light, or its plain texture (cheaper)
    'model_axis': ('auto', 'x', 'y', 'z'),     # which direction of the model is the steering axis
}

# (min, max, step) for every number a key can change.
RANGES = {
    'steering_range': (10., 720., 5.),     # each way; the panel shows lock to lock (twice this)
    'deadzone': (0., .10, .01),
    'smoothing': (0., .95, .05),
    'wheel_width': (.2, 1.5, .01),
    'wheel_opacity': (.05, 1., .05),
    'offset_x': (-1., 1., .01), 'offset_y': (-1., 1., .01), 'offset_z': (-1., 1., .01),
    'spawn_distance': (.2, 1.0, .05),     # metres in front of the eyes when the wheel appears or is recentered
    'spawn_drop': (0., .7, .05),          # metres below the eyes
    'tilt': (-80., 80., 5.),
    'yaw': (-180., 180., 5.),             # degrees the wheel is turned about the vertical axis from where it spawned
    'resistance_strength': (0., 1., .05),
    'wheel_damping': (1., 30., 1.),
    'ffb_strength': (0., 1., .05),
    'wheel_inertia': (0., 100., 10.),
    'model_scale': (25., 200., 5.),       # percent of the size the model file was made at
    'model_roll': (-180., 180., 15.),     # degrees the imported model is turned about its steering axis
    'rev_glow': (0., 300., 10.),          # percent: how strongly the model's rev lights glow
    'rev_bloom': (0., 100., 10.),         # percent: the halo around a lit rev light (the preview on the Wheel page)
}
# Hard limits used when a value is typed in (wider than what the segmented meters show).
LIMITS = dict(RANGES)
LIMITS.update(deadzone=(0., .89, .01), smoothing=(0., .99, .01), steering_range=(10., 720., 1.))

METERS = {  # meter name -> setting key
    'dead': 'deadzone', 'smooth': 'smoothing', 'weight': 'wheel_inertia',
    'resist': 'resistance_strength', 'vib': 'ffb_strength',
}
CYCLE_KEYS = ('model_axis', 'wheel_shading')          # choices a single key steps through
DEFAULT_POSITION = {'offset_x': 0.0, 'offset_y': 0.0, 'offset_z': 0.0}

COMMANDS = ('recenter', 'cancel_recenter', 'pause', 'bindings', 'rig_demo')

# The desktop window tells a running bridge which wheel model file to show: 'modelfile:<absolute path>' ('' = built-in).
# It is its own command because a path can be longer than a panel action may be.
MODEL_FILE_PREFIX = 'modelfile:'
RIG_HIGHLIGHT_PREFIX = 'righighlight:'
PROFILE_FILE_PREFIX = 'profilefile:'
MODEL_EXTENSIONS = ('.glb', '.obj')


def model_file_ok(path):
    import os
    return path == '' or (len(path) <= 1024 and chr(0) not in path and os.path.isabs(path) and path.lower().endswith(MODEL_EXTENSIONS))

# The controls of the wheel model on show (ids from rig.choices), so a button's "shows on the wheel" key can cycle through them.
# Each process (headset bridge, desktop window) sets this when its own copy of the model's rig is ready.
PART_CHOICES = []


def set_part_choices(ids):
    PART_CHOICES[:] = [str(i) for i in ids]


# The wheel's rig, so 'start from this wheel's usual layout' knows which controls exist. Set like PART_CHOICES.
ASSIGN_RIG = [None]


def set_assign_rig(rig):
    ASSIGN_RIG[0] = rig


DESKTOP_COMMANDS = ('start', 'stop', 'check', 'log', 'joy', 'model', 'model_clear', 'inspect', 'profile_import', 'profile_export',
                    'welcome_open', 'welcome_finish')

# Buttons page: rows per screen (two columns of six).
ROWS_PER_PAGE = 12


DEMO_DEFAULTS = {'run': True, 'left': True, 'right': True, 'menu': False, 'paused': False, 'driving': False}


def new_ui():
    ui = {'page': 'drive', 'grp': 0, 'pick': None, 'step': 1}
    ui.update(assign_page.new_state())
    return ui


def _round(value, places=4):
    return round(float(value), places)


def meter_info(name):
    key = METERS[name]
    low, high, step = RANGES[key]
    return key, low, high, step, int(round((high - low) / step))


def meter_lit(name, value):
    key, low, high, step, count = meter_info(name)
    return sum(1 for i in range(count) if low + (i + 1) * step <= float(value) + 1e-6)


# ----- which controls are available -------------------------------------------------------------

def forces_on(s):
    return bool(s.get('wheel_dynamics'))


def game_resistance(s):
    return forces_on(s) and s.get('held_response') == 'Game resistance'


def key_enabled(s, key):
    """The same rules the old Feel page applied, now used for every surface."""
    if key in ('held_response', 'reverse_force', 'resistance_strength', 'wheel_damping'):
        return forces_on(s)
    if key == 'wheel_inertia':
        return game_resistance(s)
    if key == 'smoothing':
        return not game_resistance(s)
    return True


# ----- actions ------------------------------------------------------------------------------------

def is_ui_action(action):
    return isinstance(action, str) and action.split(':', 1)[0] in ('nav', 'grp', 'pick', 'ustep', 'asg', 'ess', 'feel', 'setup', 'profiles', 'welcome', 'wview', 'wtab', 'wpage', 'palette', 'demo', 'orbit', 'rig')


def apply_ui(ui, action):
    """Change which page or drawer is showing. Returns True when the action was a panel action.
    A `bind:` action returns False (it still has to change the settings) but moves the page on first, e.g. to the next slot."""
    if isinstance(action, str) and action.startswith('bind:'):
        if assign_page.valid_bind(action[5:]):
            assign_page.after_bind(ui, action[5:])
        return False
    if not is_ui_action(action):
        return False
    op, _, value = action.partition(':')
    if op == 'asg':
        return assign_page.apply_asg(ui, value)
    if op == 'ess':
        return essentials.apply_ui(ui, value)
    if op == 'nav' and value in PAGES:
        ui.update(page=value, pick=None)
        ui.pop('setup_view', None)
        ui.pop('welcome_step', None)
        ui.pop('profiles_view', None)
        if value != 'buttons':
            ui['grp'] = 0
    elif op == 'setup' and value in ('display', 'main', 'advanced_feel'):
        ui.update(page='setup', setup_view=value)
    elif op == 'welcome' and value in ('0', '1', '2', '3', '4'):
        ui.update(page='setup', welcome_step=int(value))
    elif op == 'profiles' and value.isdigit() and len(value) <= 2:
        ui.update(page='buttons', profiles_view=int(value))
    elif op == 'grp' and value in ('0', '1'):
        ui.update(grp=int(value), pick=None)
    elif op == 'pick':
        ui['pick'] = value if value in MAPPABLE else None
    elif op == 'ustep' and value in ('1', '5'):
        ui['step'] = int(value)
    elif op == 'demo':                              # the Slipstream preview: pretend states, drawn over the real ones and never sent anywhere
        if value == 'open':
            ui['demo'] = dict(DEMO_DEFAULTS)
        elif value == 'close':
            ui.pop('demo', None)
        elif value in DEMO_DEFAULTS and 'demo' in ui:
            ui['demo'][value] = not ui['demo'][value]
    elif op == 'palette':                           # the Slipstream command palette: open or close it (what an entry does is the launcher's: palette:go:<n>)
        if value == 'open':
            ui['palette'] = {'q': '', 'sel': 0}
        elif value == 'close':
            ui.pop('palette', None)
    elif op == 'wtab' and value in ('options', 'parts'):
        ui['wtab'] = value                              # the Slipstream Wheel page: the model's options, or the parts found on it
        ui['wpage'] = 0
    elif op == 'wpage' and value.isdigit() and len(value) <= 2:
        ui['wpage'] = int(value)
    elif op == 'wview' and value in ('front', 'side', 'back', 'top'):
        ui['wview'] = value                             # which side of the loaded wheel model the Slipstream Wheel page shows
        ui['orbit'] = list(mesh_render.VIEW_ANGLES[value])
        ui['zoom'] = 1.
    elif op == 'rig':                               # click a part in the Parts list: it is chosen (again: let go); the launcher also tells the wheel in the headset to play it
        kind, _, part = value.partition(':')
        if kind == 'part' and part and all(c.isalnum() or c in '_-' for c in part):
            ui['wpart'] = None if ui.get('wpart') == part else part
    elif op == 'orbit':                             # the desktop 3D view: drag to turn (orbit:turn:<dx>:<dy> in pixels), scroll to zoom (orbit:zoom:1 or -1)
        kind, _, rest = value.partition(':')
        if kind == 'turn':
            try:
                dx, dy = (max(-300, min(300, int(v))) for v in rest.split(':'))
            except ValueError:
                return True
            yaw, pitch = ui.get('orbit') or [0, 0]
            ui['orbit'] = [(yaw + dx * .6) % 360, max(-90., min(90., pitch + dy * .6))]
            ui['wview'] = 'free'
        elif kind == 'zoom' and rest in ('1', '-1'):
            ui['zoom'] = max(.5, min(3., round(float(ui.get('zoom', 1.)) * (1.15 if rest == '1' else 1 / 1.15), 3)))
    elif op == 'feel' and value == 'cmp':
        ui['feel_cmp'] = not ui.get('feel_cmp')
    elif op == 'feel' and value == 'keep':
        ui.pop('feel_base', None)                     # the next draw remembers the feel as it is now
    return True


FEEL_KEYS = ('steering_range', 'deadzone', 'smoothing', 'steer_curve', 'curve_points')


def remember_feel(ui, settings):
    """The Feel page compares your feel with how it was when you opened the page (or last pressed Keep changes). Call once per draw."""
    if ui.get('page') != 'feel':
        ui.pop('feel_base', None)
        ui.pop('feel_cmp', None)
    elif 'feel_base' not in ui:
        ui['feel_base'] = {key: settings.get(key) for key in FEEL_KEYS}


def _clamp(key, value):
    low, high, _ = LIMITS[key]
    return min(high, max(low, value))


def _coerce_set(key, raw):
    if key in BOOL_KEYS:
        if raw not in ('0', '1'):
            raise ValueError(key)
        return raw == '1'
    if key in CHOICES:
        if raw not in CHOICES[key]:
            raise ValueError(key)
        return raw
    if key == 'curve_points':                          # the custom curve: a Bezier's two control points, "x1,y1,x2,y2" (controls.clean_points)
        return controls.format_points(raw)
    if key in LIMITS:
        value = float(raw)
        if value != value or value in (float('inf'), float('-inf')):
            raise ValueError(key)
        return _round(_clamp(key, value), 4)
    raise ValueError(key)


def reduce(settings, action):
    """Work out what an action changes. Returns {setting: new value}; empty when nothing changes
    (unknown action, disabled control, value already there)."""
    try:
        changes = _reduce(settings, str(action))
    except (ValueError, KeyError, IndexError, TypeError):
        return {}
    return {key: value for key, value in changes.items() if settings.get(key) != value}


def profile_snapshot(settings, store):
    return {
        'settings': {key: settings[key] for key in input_map.PROFILE_SETTINGS if key in settings},
        'tuning': input_map.clean_tuning(store.get('tuning')),
        'hold': input_map.clean_hold(store.get('hold')),
    }


def _load_profile(store, selected, fallback):
    """Makes 'selected' the active profile and returns the changes that put its saved settings, hold rules and tuning to work.
    'fallback' is what to use when the profile never saved a setup (the current settings, so nothing jumps)."""
    store['active'] = selected['name']
    saved = selected.get('setup', fallback)
    values = {}
    for key, value in saved['settings'].items():
        if key in input_map.PROFILE_SETTINGS:
            try:
                raw = str(int(value)) if type(value) is bool else str(value)
                values[key] = _coerce_set(key, raw)
            except ValueError:
                continue
    store.update(hold=input_map.clean_hold(saved.get('hold')), tuning=input_map.clean_tuning(saved.get('tuning')))
    return {'input_profiles': store, **values}


def clean_profile_name(name):
    """A profile name as typed: printable characters only, trimmed, at most 40 long. Empty when nothing usable is left."""
    return ''.join(ch for ch in str(name) if ch.isprintable()).strip()[:40]


def manage_profile(settings, op, rest):
    """Rename ('rename:<number>:<new name>') or delete ('delete:<number>') a saved profile.
    A rename keeps the default and active markers on the same profile and gives a taken name a number ('Rally 2').
    Delete refuses to remove the last profile; deleting the default makes the first one the default; deleting the active one
    loads the default profile (the deleted one is not saved first, it is gone)."""
    store = copy.deepcopy(settings.get('input_profiles') or input_map.new_store(None))
    profiles = store['profiles']
    number, _, name = rest.partition(':')
    if not number.isdigit() or int(number) >= len(profiles):
        return {}
    target = profiles[int(number)]
    old = target['name']
    if op == 'rename':
        new = clean_profile_name(name)
        if not new or new == old:
            return {}
        others = [p for p in profiles if p is not target]
        taken = {p['name'] for p in others}
        if new in taken:
            for n in range(2, 30):
                suffix = f' {n}'
                if new[:40 - len(suffix)] + suffix not in taken:
                    new = new[:40 - len(suffix)] + suffix
                    break
        target['name'] = new
        for marker in ('default', 'active'):
            if store.get(marker) == old:
                store[marker] = new
        return {'input_profiles': store}
    if len(profiles) <= 1:
        return {}
    was_active = store.get('active') == old
    profiles.remove(target)
    if store.get('default') == old or not input_map.find(store, store.get('default')):
        store['default'] = profiles[0]['name']
    if not was_active:
        return {'input_profiles': store}
    return _load_profile(store, input_map.find(store, store['default']), profile_snapshot(settings, store))


def change_profile(settings, action):
    if action.startswith(('rename:', 'delete:')):
        op, _, rest = action.partition(':')
        return manage_profile(settings, op, rest)
    store = copy.deepcopy(settings.get('input_profiles') or input_map.new_store(None))
    active = assign_page.active(store)
    profiles = store['profiles']
    op, _, index = action.partition(':')
    if op == 'next':
        index = str((profiles.index(active) + 1) % len(profiles))
        op = 'use'
    if op in ('use', 'copy') and not index.isdigit():
        return {}
    selected = profiles[int(index)] if op in ('use', 'copy') else active
    active['setup'] = profile_snapshot(settings, store)
    if op in ('new', 'copy'):
        if len(profiles) >= 24:
            return {}
        selected = input_map.copy_profile(store, selected['name'])
        if op == 'copy':
            selected.setdefault('setup', copy.deepcopy(active['setup']))
            return {'input_profiles': store}
    elif op != 'use':
        return {}
    return _load_profile(store, selected, active['setup'])


def import_profile(settings, path):
    store = copy.deepcopy(settings.get('input_profiles') or input_map.new_store())
    if len(store['profiles']) >= 24:
        raise ValueError('The profile list is full')
    profile = input_map.read_profile(path)
    profile['name'] = input_map.unique_profile_name(store, profile['name'])
    store['profiles'].append(profile)
    return store


def _reduce(s, action):
    op, _, rest = action.partition(':')
    if op == 'profilefile' and profile_file_ok(rest):
        try:
            return {'input_profiles': import_profile(s, rest)}
        except OSError:
            return {}
    if op == 'profile':
        return change_profile(s, rest)
    if action in ('bind:prof:next', 'bind:prof:new'):
        return change_profile(s, rest.split(':')[-1])
    if op == 'set':
        key, _, raw = rest.partition(':')
        if not key_enabled(s, key):
            return {}
        return {key: _coerce_set(key, raw)}
    if op == 'inc':
        key, _, raw = rest.partition(':')
        if key not in RANGES or not key_enabled(s, key):
            return {}
        low, high, step = RANGES[key]
        value = float(s[key]) + step * int(raw)
        return {key: _round(min(high, max(low, value)), 4)}
    if op == 'off':
        axis, _, raw = rest.partition(':')
        key = {'x': 'offset_x', 'y': 'offset_y', 'z': 'offset_z'}[axis]
        cm = int(raw)
        return {key: _round(_clamp(key, float(s[key]) + cm / 100.), 3)}
    if op == 'reset' and rest == 'position':
        return dict(DEFAULT_POSITION)
    if op == 'seg':
        name, _, raw = rest.partition(':')
        key, low, high, step, count = meter_info(name)
        index = int(raw)
        if not 0 <= index < count or not key_enabled(s, key):
            return {}
        return {key: _round(low + (index + 1) * step, 4)}
    if op == 'tog':
        key = rest
        if key not in BOOL_KEYS or not key_enabled(s, key):
            return {}
        return {key: not bool(s[key])}
    if op == 'cyc':
        key = rest
        if key not in CHOICES or key not in CYCLE_KEYS:
            return {}
        options = CHOICES[key]
        return {key: options[(options.index(s[key]) + 1) % len(options)]}
    if op == 'bind':
        return assign_page.reduce_bind(s, rest, ASSIGN_RIG[0])
    if op == 'out':
        if rest not in OUTPUTS:
            return {}
        wheel, pad = OUTPUTS[rest]
        return {'wheel_output': wheel, 'gamepad': pad}
    if op == 'btn':
        action, _, tail = rest.partition(':')
        if action not in MAPPABLE:
            return {}
        kind, _, raw = tail.partition(':')
        mappings = copy.deepcopy(s['button_map'])
        entry = mappings[action]
        if kind == 'wheel':
            entry['wheel'] = min(32, max(0, int(entry['wheel']) + int(raw)))
        elif kind == 'set':
            entry['wheel'] = min(32, max(0, int(raw)))
        elif kind == 'part':
            options = [''] + list(PART_CHOICES)
            if len(options) < 2:
                return {}
            current = entry.get('part', '')
            at = options.index(current) if current in options else 0
            entry['part'] = options[(at + int(raw)) % len(options)]
        elif kind == 'pad' and raw == 'next':
            if not s.get('gamepad'):
                return {}
            entry['gamepad'] = GAMEPAD_BUTTONS[(GAMEPAD_BUTTONS.index(entry['gamepad']) + 1) % len(GAMEPAD_BUTTONS)]
        else:
            return {}
        return {'button_map': mappings}
    return {}


def is_valid_action(action):
    """True for every action a VR command may carry. Clicks are checked against live settings
    when they are applied; this only keeps nonsense out of the command channel."""
    if isinstance(action, str) and action.startswith(MODEL_FILE_PREFIX):
        return model_file_ok(action[len(MODEL_FILE_PREFIX):])
    if isinstance(action, str) and action.startswith(PROFILE_FILE_PREFIX):
        return profile_file_ok(action[len(PROFILE_FILE_PREFIX):])
    if not isinstance(action, str) or len(action) > 120:
        return False
    if action.startswith(RIG_HIGHLIGHT_PREFIX):
        return all(char.isalnum() or char in '_-' for char in action[len(RIG_HIGHLIGHT_PREFIX):])
    if action in COMMANDS:
        return True
    op, _, rest = action.partition(':')
    try:
        if op == 'profile':
            kind, _, index = rest.partition(':')
            if kind == 'rename':
                number, _, name = index.partition(':')
                return number.isdigit() and len(number) < 3 and int(number) < 24 and bool(clean_profile_name(name))
            return rest == 'new' or (kind in ('use', 'copy', 'delete') and index.isdigit() and len(index) < 3 and int(index) < 24)
        if op == 'set':
            key, _, raw = rest.partition(':')
            _coerce_set(key, raw)
            return True
        if op == 'inc':
            key, _, raw = rest.partition(':')
            return key in RANGES and -20 <= int(raw) <= 20
        if op == 'off':
            axis, _, raw = rest.partition(':')
            return axis in ('x', 'y', 'z') and -100 <= int(raw) <= 100
        if op == 'seg':
            name, _, raw = rest.partition(':')
            return name in METERS and 0 <= int(raw) < meter_info(name)[4]
        if op == 'tog':
            return rest in BOOL_KEYS
        if op == 'cyc':
            return rest in CYCLE_KEYS
        if op == 'reset':
            return rest == 'position'
        if op == 'bind':
            return assign_page.valid_bind(rest)
        if op == 'out':
            return rest in OUTPUTS
        if op == 'btn':
            action, _, tail = rest.partition(':')
            kind, _, raw = tail.partition(':')
            if action not in MAPPABLE:
                return False
            if kind in ('wheel', 'set'):
                return -32 <= int(raw) <= 32
            return (kind == 'pad' and raw == 'next') or (kind == 'part' and raw in ('1', '-1'))
    except (ValueError, KeyError, TypeError):
        return False
    return False


def profile_file_ok(path):
    return len(path) <= 1024 and '\0' not in path and os.path.isabs(path) and path.lower().endswith('.json')


def snapshot(source, defaults=None):
    """A plain settings dict with the keys the panel needs, taken from anything mapping-like."""
    result = {}
    for key in SETTING_KEYS:
        if key in source:
            result[key] = source[key]
        elif defaults and key in defaults:
            result[key] = defaults[key]
    for key in ('button_map', 'input_profiles'):
        if key in result:
            result[key] = copy.deepcopy(result[key])
    return result
