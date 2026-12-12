"""What each control on a wheel model IS: its name, its type (button, D-pad, dial, paddle) and the Windows button numbers it sends.

rig.py finds the moving parts of a model by their names and shapes. This module lets a person correct and complete that, and keeps
the result as a small profile beside the model file ("<model>.glb.airstint.json"; if that folder cannot be written, in
the app's data\\profiles folder instead). The type decides how the part moves (a dial turns, a button pushes in, a paddle swings, a
D-pad is pressed like a button for now), so choosing a type is all it takes to teach AIRSTINT how a part of a new model behaves.

The profile stores only what the person changed. Known wheels (the Logitech RS50 file made by tools/blender/split_hub_into_controls.py)
come with a preset taken from Logitech's own PC button table, so a profile on top of it holds just the corrections.
"""
import copy
import hashlib
import json
import os

import rig as rigmod

VERSION = 1
TYPES = ('button', 'dpad', 'dial', 'paddle', 'none')
TYPE_WORDS = {'button': 'Button', 'dpad': 'D-pad (POV hat)', 'dial': 'Dial', 'paddle': 'Paddle', 'none': 'Not a control'}
KIND_OF_TYPE = {'button': 'button', 'dpad': 'dpad', 'dial': 'encoder', 'paddle': 'paddle', 'none': 'none'}
TYPE_OF_KIND = {kind: kind_type for kind_type, kind in KIND_OF_TYPE.items()}
SLOTS = {'button': ('press',), 'paddle': ('press',), 'dial': ('cw', 'ccw', 'push'), 'dpad': ()}
SLOT_WORDS = {'press': 'Pressed', 'cw': 'Turn right', 'ccw': 'Turn left', 'push': 'Pushed in'}
MAX_NUMBER = 128                      # DirectInput has 128 buttons

# Logitech RS50, PC button numbers from its setup guide (page 9), by the control ids the RS50 split gives. The dial directions
# (22/23 and 25/26) are read from arrow icons and still need checking against joy.cpl.
RS50 = {
    'left_button_1': ('Y', 'button', {'press': 4}),
    'left_button_2': ('X', 'button', {'press': 2}),
    'right_button_1': ('A', 'button', {'press': 1}),
    'right_button_2': ('B', 'button', {'press': 3}),
    'left_button_3': ('L2', 'button', {'press': 8}),
    'left_button_5': ('L3', 'button', {'press': 12}),
    'right_button_3': ('R2', 'button', {'press': 7}),
    'right_button_4': ('R3', 'button', {'press': 11}),
    'left_button_4': ('D-pad', 'dpad', {}),
    'left_button_6': ('GL', 'button', {'press': 29}),
    'right_button_5': ('GR', 'button', {'press': 30}),
    'left_button_7': ('View / Create', 'button', {'press': 9}),
    'right_button_6': ('Menu / Options', 'button', {'press': 10}),
    'centre_button_1': ('Logo (PS / G1)', 'button', {'press': 28}),
    'left_encoder': ('Left dial', 'dial', {'cw': 22, 'ccw': 23, 'push': 24}),
    'right_encoder': ('Right dial', 'dial', {'cw': 25, 'ccw': 26, 'push': 27}),
    'left_paddle': ('Gear down paddle', 'paddle', {'press': 6}),
    'right_paddle': ('Gear up paddle', 'paddle', {'press': 5}),
}
PRESETS = {'rs50': RS50}


def preset_for(model_name, rig):
    """{control id: {'name', 'type', 'numbers'}} for a model AIRSTINT knows, limited to ids this rig really has."""
    name = (model_name or '').lower()
    ids = {c['id'] for c in (rig or {}).get('controls', [])}
    for key, table in PRESETS.items():
        if key in name:
            return {i: {'name': n, 'type': t, 'numbers': dict(nums)} for i, (n, t, nums) in table.items() if i in ids}
    return {}


# ---------------------------------------------------------------------------------------------- files
def profile_paths(model_path):
    import paths
    key = hashlib.sha1(os.path.abspath(model_path).lower().encode('utf-8')).hexdigest()[:16]
    return [str(model_path) + '.airstint.json', paths.data_dir('profiles', key + '.json')]


def load(model_path):
    """The saved changes, {control id: {...}}; empty when there are none or the file is unreadable."""
    for file in profile_paths(model_path):
        try:
            with open(file, encoding='utf-8') as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            continue
        controls = data.get('controls') if isinstance(data, dict) else None
        if isinstance(controls, dict):
            return {k: v for k, v in controls.items() if isinstance(v, dict)}
    return {}


def save(model_path, saved):
    """Writes the profile beside the model (or in the app's data folder if that is not allowed). Returns the file used, or '' on failure."""
    body = {'version': VERSION, 'model': os.path.basename(model_path), 'controls': saved}
    for file in profile_paths(model_path):
        try:
            os.makedirs(os.path.dirname(file), exist_ok=True)
            with open(file, 'w', encoding='utf-8') as handle:
                json.dump(body, handle, indent=1)
            return file
        except OSError:
            continue
    return ''


# ---------------------------------------------------------------------------------------------- applying
def clean_numbers(numbers, kind_type):
    """Only the slots this type has, each a whole number 1..128 or None."""
    out = {}
    for slot in SLOTS.get(kind_type, ()):
        value = (numbers or {}).get(slot)
        try:
            value = int(value)
        except (TypeError, ValueError):
            value = None
        out[slot] = value if value is not None and 1 <= value <= MAX_NUMBER else None
    return out


# How a part moves, as the person tuned it: stored with the control's other changes as 'motion'. Only what was changed is kept.
MOTION_LIMITS = {'travel_mm': (0.2, 30.0), 'degrees': (1.0, 60.0)}
PIVOT_LIMIT = 0.5                                  # how far the hinge may be moved, in model units (the wheel is 1.0 wide)


def _number(value, low, high):
    try:
        value = float(value)
    except (TypeError, ValueError):
        return None
    return round(min(high, max(low, value)), 4) if value == value and abs(value) != float('inf') else None


def clean_motion(value, motion_type):
    """Only the tuning that fits the way this part moves: how far it travels (push, pull), how many degrees it swings or turns (swing, twist),
    which way (flip) and where the hinge or axis sits (swing, twist; as a move away from where the scan found it)."""
    out = {}
    if not isinstance(value, dict):
        return out
    if motion_type in ('push', 'pull'):
        travel = _number(value.get('travel_mm'), *MOTION_LIMITS['travel_mm']) if 'travel_mm' in value else None
        if travel is not None:
            out['travel_mm'] = travel
    if motion_type in ('swing', 'twist'):
        degrees = _number(value.get('degrees'), -MOTION_LIMITS['degrees'][1], MOTION_LIMITS['degrees'][1]) if 'degrees' in value else None
        degrees = max(MOTION_LIMITS['degrees'][0], abs(degrees)) if degrees is not None else None       # always positive; `flip` is the direction
        if degrees is not None:
            out['degrees'] = degrees
        offset = value.get('pivot_offset')
        if isinstance(offset, (list, tuple)) and len(offset) == 3:
            cleaned = [_number(v, -PIVOT_LIMIT, PIVOT_LIMIT) for v in offset]
            if None not in cleaned and any(cleaned):
                out['pivot_offset'] = cleaned
    if motion_type in ('push', 'pull', 'swing', 'twist') and value.get('flip') is True:
        out['flip'] = True
    return out


def apply_motion(control, override):
    """A copy of the control moving the way the person tuned it. `motion_override` keeps what was changed, for the editor."""
    control = dict(control)
    motion = copy.deepcopy(control.get('motion') or {})
    kind = motion.get('type')
    tuned = clean_motion(override, kind)
    control['motion_override'] = tuned
    if 'travel_mm' in tuned:
        motion['travel_mm'] = tuned['travel_mm']
    if 'degrees' in tuned:
        motion['degrees'] = tuned['degrees']
    if tuned.get('flip'):
        if kind == 'push':
            motion['axis'] = tuple(-v for v in motion.get('axis', (0.0, 0.0, -1.0)))
        elif kind == 'pull':
            motion['travel_mm'] = -motion.get('travel_mm', 8.0)
        else:
            motion['degrees'] = -motion.get('degrees', 10.0)
    offset = tuned.get('pivot_offset')
    if offset:
        if kind == 'swing' and motion.get('pivot') is not None:
            motion['pivot'] = tuple(a + b for a, b in zip(motion['pivot'], offset))
        elif kind == 'twist' and control.get('pivot') is not None:
            control['pivot'] = tuple(a + b for a, b in zip(control['pivot'], offset))
    control['motion'] = motion
    return control


def entry_for(control, preset, saved):
    """The settled name, type and numbers of one control: what the scan found, then the preset, then the person's changes."""
    entry = {'name': control.get('label') or control['id'], 'type': TYPE_OF_KIND.get(control['kind']), 'numbers': {}}
    for layer in (preset.get(control['id']), saved.get(control['id'])):
        if layer:
            entry.update({k: v for k, v in layer.items() if k in ('name', 'type', 'numbers', 'motion') and v is not None})
    if entry['type'] not in TYPES:
        entry['type'] = TYPE_OF_KIND.get(control['kind'])
    entry['numbers'] = clean_numbers(entry['numbers'], entry['type'])
    return entry


def _retype(control, kind, mesh):
    """Gives a control the way of moving that its new type needs."""
    control['kind'] = kind
    control['motion'] = copy.deepcopy(rigmod.DEFAULT_MOTION.get(kind) or rigmod.DEFAULT_MOTION['button'])
    if kind == 'none':
        control['motion'] = {'type': 'none'}
    if mesh is None or not control['parts'] or kind == 'none':
        return
    biggest = max((mesh.parts[i] for i in control['parts']), key=lambda p: len(p.positions))
    if kind == 'encoder':
        spin = rigmod.spin_axis([biggest])
        if spin:
            control['motion']['axis'], control['pivot'] = spin['axis'], spin['pivot']
    elif kind == 'paddle':
        swing = rigmod._swing([biggest])
        if swing:
            control['motion'] = {**control['motion'], 'type': 'swing', 'degrees': 5.0, **swing}


def apply(rig, mesh, model_name, saved):
    """A new rig with each control's name, type, numbers and tuned movement settled. A control whose type differs from what was found moves the way
    its new type does; one typed 'none' stays in the list (so it can be brought back) but never moves. Lights are left alone."""
    if not rig:
        return rig
    preset = preset_for(model_name, rig)
    controls = []
    for control in rig['controls']:
        if control['kind'] not in TYPE_OF_KIND:
            controls.append(control)
            continue
        entry = entry_for(control, preset, saved or {})
        new = dict(control)
        new['detected'] = control['kind']
        new['label'], new['type'], new['numbers'] = entry['name'], entry['type'], entry['numbers']
        if KIND_OF_TYPE[entry['type']] != control['kind']:
            _retype(new, KIND_OF_TYPE[entry['type']], mesh)
        if new.get('motion'):
            new = apply_motion(new, entry.get('motion'))
        controls.append(new)
    return {**rig, 'controls': controls}


def clashes(rig, control_id):
    """Other controls that send the same Windows button number as this one: [(number, other label)]."""
    mine = next((c for c in rig['controls'] if c['id'] == control_id), None)
    found = []
    if not mine:
        return found
    wanted = {n for n in (mine.get('numbers') or {}).values() if n}
    for other in rig['controls']:
        if other['id'] != control_id:
            for n in (other.get('numbers') or {}).values():
                if n in wanted:
                    found.append((n, other.get('label') or other['id']))
    return sorted(set(found))
