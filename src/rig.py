"""Finds the working parts of a wheel model (buttons, paddles, rotary encoders, rev lights) from the names of its objects.

A wheel model is a set of named objects. This module reads those names once, groups the objects that belong to one control and
describes how each control should look when used. The result (a "rig") is plain data, so it can be cached, edited by hand and
shared between models.

NAMING CONVENTION (the same for every model; see docs/wheel-model-naming.md)
    <Group> | <part>          e.g.  "Left X | cap",  "Right paddle | shift",  "Rev LED 03",  "Status LED | lens"
    The group names ONE control. The part says what that object is. '|' may also be written '_' or '.' in new models.
    Words are case-insensitive; "L"/"R" mean left/right; "rotary" and "switch" are ignored.
    Parts that MOVE with the control:  cap button key shift blade lever knob knurled flute indicator mark legend lens
    Parts that STAY put:               bezel recess base mount pod housing surround inset insert ring label
    A group is a PADDLE if it says "paddle", an ENCODER if it says "encoder", a REV LED if it says "rev led <n>" (or "rpm led"),
    a STATUS LED if it says "status led", and a BUTTON if one of its parts is a cap/button/key.

Models that do not follow the convention simply get fewer controls; nothing breaks. Units: positions are in the fitted
model's units (the wheel's width is 1.0), +Z is the front of the wheel (towards the driver).
"""
import hashlib
import json
import math
import os
import re

VERSION = 4          # 2: encoders turn about the axis found from their shape; 3: paddles on an arm hinge at the screwed end; 4: rev lights by the wider naming law

MOVING = {'cap', 'button', 'key', 'shift', 'blade', 'lever', 'knob', 'knurled', 'flute', 'indicator', 'mark', 'legend', 'lens', 'led'}
STATIC = {'bezel', 'recess', 'base', 'mount', 'pod', 'housing', 'surround', 'inset', 'insert', 'ring', 'label', 'panel', 'spoke'}
IGNORED_WORDS = {'rotary', 'switch', 'auxiliary'}
SIDES = {'l': 'left', 'r': 'right', 'left': 'left', 'right': 'right'}

# How each kind of control shows use, in millimetres/degrees at a real wheel's size (scaled to the model by the renderer).
DEFAULT_MOTION = {
    'button': {'type': 'push', 'axis': (0.0, 0.0, -1.0), 'travel_mm': 1.5, 'flash': (0.65, 0.65, 0.68)},
    'paddle': {'type': 'pull', 'axis': (0.0, 0.0, 1.0), 'travel_mm': 8.0},
    'encoder': {'type': 'twist', 'axis': (0.0, 0.0, 1.0), 'degrees': 15.0},
    'dpad': {'type': 'push', 'axis': (0.0, 0.0, -1.0), 'travel_mm': 1.5, 'flash': (0.65, 0.65, 0.68)},
    'rev_led': {'type': 'light'},
    'status_led': {'type': 'light'},
}


def _tokens(text):
    return [t for t in re.split(r'[^a-z0-9]+', text.lower()) if t]


def split_name(name):
    """('left x', 'cap') from "Left X | cap"; the part is '' when the name has no separator."""
    if '|' in name:
        group, part = name.split('|', 1)
    else:
        match = re.match(r'^(.*?)[_.](cap|button|key|shift|blade|lever|knob|knurled|flute|indicator|mark|legend|lens|bezel|recess|base|mount|pod|housing|surround|inset|insert|ring|label)(?:[_. ]?\d+)?$', name, re.I)
        group, part = (match.group(1), match.group(2)) if match else (name, '')
    group_tokens = [SIDES.get(t, t) for t in _tokens(group) if t not in IGNORED_WORDS]
    return ' '.join(group_tokens), ' '.join(_tokens(part))


REV_WORDS = {'rev', 'rpm', 'shift'}            # what the light is for
LAMP_WORDS = {'led', 'leds', 'light', 'lights', 'lamp'}


def is_rev_light(group):
    """THE RULE for a rev (RPM) light, on a group name that split_name made: a word for what it is for (rev, rpm or shift) and a word for a light
    (led, light or lamp), ending in its number: "Rev LED 03", "rpm_light_3", "Shift LED 1", "RPM LED05". "RPM 7" alone also counts: nothing else is called that.
    The number is the light's place in the row, 1 first; the lights come on in that order as the revs rise."""
    if not re.search(r'\d+$', group):
        return False
    words = {re.sub(r'\d+$', '', w) for w in group.split()}
    return bool((words & REV_WORDS and words & LAMP_WORDS) or 'rpm' in words)


def light_candidates(mesh, rig):
    """Names of objects that look like lights (they say led, light, lamp or rpm) but are not a rev light under the rule: what to rename.
    At most 8, without repeats. A model with a rev light row has none worth showing."""
    taken = {i for c in (rig or {}).get('controls', ()) for i in list(c.get('parts', ())) + list(c.get('static', ()))}
    out = []
    for index, part in enumerate(mesh.parts):
        name = (part.node or part.name or '').strip()
        if index in taken or not name:
            continue
        if {re.sub(r'\d+$', '', t) for t in _tokens(name)} & (LAMP_WORDS | {'rpm'}) and name not in out:
            out.append(name)
    return out[:8]


def _kind_of(group, parts):
    words = set(group.split())
    if 'paddle' in words:
        return 'paddle'
    if 'encoder' in words:
        return 'encoder'
    if is_rev_light(group):
        return 'rev_led'
    if 'led' in words and 'status' in words:
        return 'status_led'
    if any(set(p.split()) & {'cap', 'button', 'key'} for p in parts):
        return 'button'
    return None


def _moving(part_text):
    words = set(part_text.split())
    return bool(words & MOVING) and not (words & STATIC & {'bezel', 'recess', 'base', 'mount', 'pod', 'housing', 'surround', 'inset', 'insert', 'ring'})


def scan(mesh):
    """Reads a fitted Mesh and returns {'controls': [...], 'unmatched': n}. Cheap: it only looks at names and pivots."""
    groups = {}
    for index, part in enumerate(mesh.parts):
        name = (part.node or part.name or '').strip()
        if not name:
            continue
        group, text = split_name(name)
        if group:
            groups.setdefault(group, []).append((index, text, part.pivot))
    controls = []
    claimed = 0
    for group, items in sorted(groups.items()):
        kind = _kind_of(group, [text for _, text, _ in items])
        if kind is None:
            continue
        if kind in ('rev_led', 'status_led'):
            moving = [i for i, text, _ in items] if kind == 'status_led' else [i for i, _, _ in items]
            static = []
            # a status light has a lens (lit) and a surround (static)
            if kind == 'status_led':
                moving = [i for i, text, _ in items if 'lens' in text.split() or not text]
                static = [i for i, text, _ in items if i not in moving]
        else:
            moving = [i for i, text, _ in items if _moving(text)]
            static = [i for i, text, _ in items if i not in moving]
        if not moving:
            continue
        pivots = [p for i, _, p in items if i in moving and p is not None]
        pivot = [sum(p[k] for p in pivots) / len(pivots) for k in range(3)] if pivots else [0.0, 0.0, 0.0]
        control = {'id': group.replace(' ', '_'), 'kind': kind, 'label': group.title(), 'parts': moving, 'static': static,
                   'pivot': pivot, 'motion': dict(DEFAULT_MOTION[kind])}
        if kind == 'rev_led':
            control['index'] = int(re.search(r'(\d+)$', group).group(1))
        if kind == 'encoder':
            spin = spin_axis([max((mesh.parts[i] for i in moving), key=lambda p: len(p.positions))])      # the knob itself: its biggest moving piece
            if spin:                                       # a knob that is not facing straight out turns about its own axis
                control['motion'] = {**control['motion'], 'axis': spin['axis']}
                control['pivot'] = spin['pivot']
        if kind == 'paddle':
            swing = _swing([max((mesh.parts[i] for i in moving), key=lambda p: len(p.positions))])        # the blade itself, not its printed legend
            if swing:
                control['motion'] = {**control['motion'], 'type': 'swing', 'degrees': 5.0, **swing}
        controls.append(control)
        claimed += len(moving) + len(static)
    leds = sorted((c for c in controls if c['kind'] == 'rev_led'), key=lambda c: c['index'])
    for position, led in enumerate(leds):
        led['fraction'] = (position + 1) / len(leds)         # lights up once the revs pass this share of the range
    return {'version': VERSION, 'controls': controls, 'unmatched': len(mesh.parts) - claimed}


def _swing(parts):
    """How a paddle blade pivots, from its own shape: it hangs from its upper end and its lower end is pulled towards the driver (+Z).
    Returns {'pivot': [x, y, z], 'axis': [x, y, z]} or None if the blade has no usable shape."""
    points = [(p.positions[i], p.positions[i + 1], p.positions[i + 2]) for p in parts for i in range(0, len(p.positions), 3)]
    if len(points) < 3:
        return None
    n = len(points)
    mean = [sum(q[k] for q in points) / n for k in range(3)]
    mounted = _mounted_swing(points, mean)
    if mounted:
        return mounted
    cov =[[sum((q[a] - mean[a]) * (q[b] - mean[b]) for q in points) / n for b in range(3)] for a in range(3)]
    major = [1.0, 0.7, 0.3]
    for _ in range(30):                                    # power iteration: the blade's long direction
        major = [sum(cov[a][b] * major[b] for b in range(3)) for a in range(3)]
        length = math.sqrt(sum(v * v for v in major)) or 1.0
        major = [v / length for v in major]
    t = [sum((q[k] - mean[k]) * major[k] for k in range(3)) for q in points]
    low, high = points[t.index(min(t))], points[t.index(max(t))]
    hinge, free = (low, high) if low[1] >= high[1] else (high, low)       # hang from the upper end
    axis = [major[1] * 1.0 - major[2] * 0.0, -major[0] * 1.0, 0.0]        # major x (0, 0, 1)
    length = math.sqrt(sum(v * v for v in axis))
    if length < 1e-6:
        axis, length = [1.0, 0.0, 0.0], 1.0
    axis = [v / length for v in axis]
    d = [free[k] - hinge[k] for k in range(3)]
    if axis[0] * d[1] - axis[1] * d[0] < 0:               # (axis x d).z: make the free end swing towards +Z
        axis = [-v for v in axis]
    return {'pivot': [round(v, 5) for v in hinge], 'axis': [round(v, 5) for v in axis]}


def _mounted_swing(points, mean):
    """A paddle that reaches OUT from the hub (an arm screwed on near the wheel's centre, the blade at its far end) hinges where
    it is screwed on, not at the blade the fingers pull. Returns None for a blade that does not reach outwards (it hangs instead)."""
    reach = math.hypot(mean[0], mean[1])
    if reach < 1e-6:
        return None
    d = (mean[0] / reach, mean[1] / reach)                 # outwards from the wheel's centre through the paddle
    t = [q[0] * d[0] + q[1] * d[1] for q in points]
    near, far = min(t), max(t)
    size = max(max(q[k] for q in points) - min(q[k] for q in points) for k in range(3))
    if far - near < 0.5 * size or reach - near < 0.25 * size:      # mostly across, not outwards: no arm to hinge on
        return None
    across = [q[1] * d[0] - q[0] * d[1] for q in points]
    inner = [a for a, along in zip(across, t) if along <= near + 0.3 * (far - near)]
    if max(inner) - min(inner) > 0.5 * (max(across) - min(across)):     # as wide near the hub as at the blade: a plain blade, no arm
        return None
    root = [q for q, along in zip(points, t) if along <= near + 0.1 * (far - near)]       # the end that is screwed on
    hinge = [sum(q[k] for q in root) / len(root) for k in range(3)]
    return {'pivot': [round(v, 5) for v in hinge], 'axis': [round(d[1], 5), round(-d[0], 5), 0.0]}     # outwards x (0, 0, 1): the far end comes towards +Z


def _spread(points, centre, axis):
    """How far a shape is from being round about `axis` (0 = perfectly round): seen along the axis its outline should be a circle,
    so the outer radius is measured in 12 directions around it and the difference between the widest and narrowest is returned
    as a share of the average."""
    helper = (1.0, 0.0, 0.0) if abs(axis[0]) < 0.9 else (0.0, 1.0, 0.0)
    u = [axis[1] * helper[2] - axis[2] * helper[1], axis[2] * helper[0] - axis[0] * helper[2], axis[0] * helper[1] - axis[1] * helper[0]]
    length = math.sqrt(sum(v * v for v in u))
    u = [v / length for v in u]
    w = [axis[1] * u[2] - axis[2] * u[1], axis[2] * u[0] - axis[0] * u[2], axis[0] * u[1] - axis[1] * u[0]]
    sectors = [[] for _ in range(12)]
    for q in points:
        d = [q[k] - centre[k] for k in range(3)]
        x, y = sum(d[k] * u[k] for k in range(3)), sum(d[k] * w[k] for k in range(3))
        sectors[int((math.atan2(y, x) + math.pi) / (2 * math.pi) * 12) % 12].append(math.hypot(x, y))
    outer = []
    for radii in sectors:
        if len(radii) < 4:
            return 1.0                                     # nothing on one side: not round about this axis
        radii.sort()
        outer.append(radii[int(len(radii) * 0.9)])
    return (max(outer) - min(outer)) / (sum(outer) / len(outer))


def spin_axis(parts, limit=900):
    """The axis a knob turns about, from its own shape: the direction it is round about. Returns {'axis', 'pivot'} or None when the
    shape is not clearly round about one direction (then the default, straight out of the wheel face, is used)."""
    points = [(p.positions[i], p.positions[i + 1], p.positions[i + 2]) for p in parts for i in range(0, len(p.positions), 3)]
    if len(points) < 24:
        return None
    lo = [min(q[k] for q in points) for k in range(3)]
    hi = [max(q[k] for q in points) for k in range(3)]
    centre = [(lo[k] + hi[k]) / 2 for k in range(3)]
    step = max(1, len(points) // limit)
    sample = points[::step]
    candidates = []
    count = 220                                             # directions spread evenly over half a sphere
    for i in range(count):
        z = (i + 0.5) / count
        angle = i * 2.399963229728653
        ring = math.sqrt(1 - z * z)
        candidates.append((ring * math.cos(angle), ring * math.sin(angle), z))
    scored = sorted((_spread(sample, centre, a), a) for a in candidates)
    best_score, best = scored[0]
    width = 0.12
    for _ in range(5):                                      # close in on the best direction
        improved = False
        for dx in (-width, 0, width):
            for dy in (-width, 0, width):
                for dz in (-width, 0, width):
                    trial = (best[0] + dx, best[1] + dy, best[2] + dz)
                    length = math.sqrt(sum(v * v for v in trial))
                    if length < 1e-6:
                        continue
                    trial = tuple(v / length for v in trial)
                    score = _spread(sample, centre, trial)
                    if score < best_score - 1e-9:
                        best_score, best, improved = score, trial, True
        if not improved:
            width /= 2
    across = min(score for score, a in scored if abs(sum(a[k] * best[k] for k in range(3))) < 0.5)      # how round it is the wrong way
    if best_score > 0.15 or best_score > across * 0.5:
        return None
    best = [0.0 if abs(v) < 0.06 else v for v in best]      # a knob within a few degrees of square-on is square-on
    length = math.sqrt(sum(v * v for v in best))
    return {'axis': [round(v / length, 5) for v in best], 'pivot': [round(v, 5) for v in centre]}


def choices(rig):
    """Ids a button can be shown on, in a friendly order: paddles, buttons, encoders."""
    order = {'paddle': 0, 'button': 1, 'dpad': 1, 'encoder': 2}
    found = [c for c in (rig or {}).get('controls', []) if c['kind'] in order]
    return [c['id'] for c in sorted(found, key=lambda c: (order[c['kind']], c['id']))]


def part_for(action, entry, rig):
    """The control an action lights up: the one chosen on the Buttons page, else the paddle a gear shift belongs to."""
    chosen = (entry or {}).get('part', '')
    ids = choices(rig)
    if chosen:
        return chosen if chosen in ids else ''
    side = {'shift_up': 'right', 'shift_down': 'left'}.get(action)
    if side:
        for c in rig['controls'] if rig else ():
            if c['kind'] == 'paddle' and side in c['id'].split('_'):
                return c['id']
    return ''


def summary(rig):
    kinds = {}
    for control in rig['controls']:
        kinds[control['kind']] = kinds.get(control['kind'], 0) + 1
    return ', '.join(f'{count} {kind.replace("_", " ")}{"s" if count != 1 else ""}' for kind, count in sorted(kinds.items())) or 'no controls found'


# ---------------------------------------------------------------------------------------------- the cache
def default_cache_dir():
    import paths
    return paths.data_dir('rigs')


def cache_key(path):
    try:
        stat = os.stat(path)
        stamp = f'{os.path.abspath(path).lower()}|{stat.st_size}|{int(stat.st_mtime)}'
    except OSError:
        stamp = os.path.abspath(path).lower()
    return hashlib.sha1(stamp.encode('utf-8')).hexdigest()[:16]


def load_or_scan(path, mesh, cache_dir=None):
    """The rig for the model at `path`. Read from the cache when the file has not changed, otherwise scanned and stored.
    Hand edits kept under "overrides" in the cache file survive a rescan."""
    if not cache_dir:
        return scan(mesh)
    file = os.path.join(cache_dir, cache_key(path) + '.json')
    overrides = {}
    try:
        with open(file, encoding='utf-8') as handle:
            stored = json.load(handle)
        if stored.get('version') == VERSION and stored.get('parts') == len(mesh.parts) and isinstance(stored.get('rig'), dict):
            return apply_overrides(stored['rig'], stored.get('overrides') or {})
        overrides = stored.get('overrides') or {}
    except (OSError, ValueError):
        pass
    rig = scan(mesh)
    try:
        os.makedirs(cache_dir, exist_ok=True)
        with open(file, 'w', encoding='utf-8') as handle:
            json.dump({'version': VERSION, 'model': os.path.basename(path), 'parts': len(mesh.parts), 'rig': rig, 'overrides': overrides},
                      handle, indent=1)
    except OSError:
        pass                                   # a read-only profile just means no cache
    return apply_overrides(rig, overrides)


def apply_overrides(rig, overrides):
    """overrides: {control id: {'motion': {...}, 'disabled': bool}}; unknown ids are ignored."""
    controls = []
    for control in rig['controls']:
        change = overrides.get(control['id'])
        if change and change.get('disabled'):
            continue
        if change and isinstance(change.get('motion'), dict):
            control = {**control, 'motion': {**control['motion'], **change['motion']}}
        controls.append(control)
    return {**rig, 'controls': controls}
