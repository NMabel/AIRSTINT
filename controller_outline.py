"""Valve's own line drawing of the Index controllers, for the Assign page's click-on-the-controller view.

SteamVR draws its binding screen from two SVG outlines (drivers/indexcontroller/resources/icons/indexcontroller_left.svg and _right.svg) and a
profile that says where each input sits on them (input/index_controller_profile.json, `binding_image_point`). They are in the person's Steam
install, so this finds them there (see controller_model.steam_roots), draws the lines itself (no browser needed: the files only use a few path
commands) and keeps the picture in %APPDATA%\\AIRSTINT\\controllers. Nothing from Valve is shipped.

outlines() is what the panel asks for: None until drawn (or when Steam / SteamVR are not found), then
    {'left': {'image': RGBA lines, 'scale': pixels per SVG unit, 'size': (w, h)}, 'right': {...}}
The pressable regions of each controller are in REGIONS, in the drawing's own units, for the left hand; the right hand is the mirror image.
"""
import json
import math
import os
import re
import threading

import controller_model

VERSION = 6                                     # invalidate cached inferred regions
WIDTH = 376.0                                   # the drawings' viewBox is 376 x 545.1 units
HEIGHT = 545.1
SUBFOLDER = os.path.join('steamapps', 'common', 'SteamVR', 'drivers', 'indexcontroller', 'resources')
OUT_WIDTH = 420                                 # pixels across one picture, drawn once; the panel scales it to fit
SUPER = 3                                       # drawn this many times larger and reduced, for smooth lines

# Where things are on the LEFT hand's drawing, in units of the drawing; each is ('ellipse', cx, cy, rx, ry, degrees) or ('poly', [(x, y), ...]).
# Worked out from the drawing and Valve's own input positions; the right hand mirrors them.
REGIONS = {
    'stick': ('ellipse', 259.0, 104.0, 21.0, 17.0, 0.0),
    'pad': ('ellipse', 278.0, 134.0, 39.0, 19.0, -24.0),
    'b': ('ellipse', 314.0, 136.0, 12.0, 9.0, -15.0),
    'a': ('ellipse', 283.0, 155.5, 12.0, 9.0, -15.0),
    'trigger': ('ellipse', 335.0, 210.0, 15.0, 23.0, 12.0),
    'grip': ('poly', [(291, 233), (285, 220), (271, 211), (255, 212), (240, 222), (217, 246), (196, 276), (174, 314), (157, 356), (150, 383), (152, 398), (160, 408), (176, 421), (194, 378), (214, 333), (234, 292), (253, 263), (273, 245)]),
}
# Points to hang the labels of the pills that are not a part of the controller (slide, finger curl, hard curl) on: where each one belongs.
ANCHORS = {'slide': (292.0, 124.0), 'curl': (222.0, 330.0), 'tight': (210.0, 372.0)}
PILLS = {'slide': (322.0, 40.0), 'curl': (320.0, 330.0), 'tight': (320.0, 374.0)}        # where the pills sit on the left drawing (the right one mirrors)


# ---------------------------------------------------------------------------------------------- reading the drawing
_TOKEN = re.compile(r'-?\d*\.?\d+(?:[eE][-+]?\d+)?|[A-Za-z]')


def _bezier(p0, p1, p2, p3, steps=14):
    out = []
    for i in range(1, steps + 1):
        t = i / steps
        u = 1 - t
        out.append((u ** 3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t ** 3 * p3[0],
                    u ** 3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t ** 3 * p3[1]))
    return out


def path_points(d):
    """The polylines of one SVG path (M L H V C S and their lower-case forms, Z): [[(x, y), ...], ...]."""
    tokens = _TOKEN.findall(d)
    lines, current, pos, start, command, last_control = [], [], (0.0, 0.0), (0.0, 0.0), None, None
    i = 0

    def number():
        nonlocal i
        value = float(tokens[i])
        i += 1
        return value
    while i < len(tokens):
        if tokens[i].isalpha():
            command = tokens[i]
            i += 1
            if command in 'Zz':
                if current:
                    current.append(start)
                    lines.append(current)
                current, pos = [], start
                continue
        relative = command.islower()
        kind = command.upper()
        ox, oy = pos if relative else (0.0, 0.0)
        if kind == 'M':
            if len(current) > 1:
                lines.append(current)
            pos = (ox + number(), oy + number())
            start, current = pos, [pos]
            command = 'l' if relative else 'L'                # further pairs after a move are lines
            last_control = None
        elif kind == 'L':
            pos = (ox + number(), oy + number())
            current.append(pos)
            last_control = None
        elif kind == 'H':
            pos = (ox + number(), pos[1])
            current.append(pos)
            last_control = None
        elif kind == 'V':
            pos = (pos[0], oy + number())
            current.append(pos)
            last_control = None
        elif kind == 'C':
            c1 = (ox + number(), oy + number())
            c2 = (ox + number(), oy + number())
            end = (ox + number(), oy + number())
            current += _bezier(pos, c1, c2, end)
            pos, last_control = end, c2
        elif kind == 'S':
            c1 = (2 * pos[0] - last_control[0], 2 * pos[1] - last_control[1]) if last_control else pos
            c2 = (ox + number(), oy + number())
            end = (ox + number(), oy + number())
            current += _bezier(pos, c1, c2, end)
            pos, last_control = end, c2
        else:
            raise ValueError(f'unsupported path command {command}')
    if len(current) > 1:
        lines.append(current)
    return lines


def strokes(svg):
    """[(line width, [(x, y), ...]), ...] for every line, path and polyline in an SVG text."""
    widths = {name: float(width) for name, width in re.findall(r'\.(st\d+)\{[^}]*?stroke-width:([\d.]+)', svg)}
    out = []
    for tag in re.findall(r'<(?:line|path|polyline)\b[^>]*>', svg, flags=re.S):
        width = widths.get((re.search(r'class="(\w+)"', tag) or [None, None])[1], 1.0)
        attr = lambda name: (re.search(name + r'="([^"]*)"', tag) or [None, None])[1]
        if tag.startswith('<line'):
            out.append((width, [(float(attr('x1')), float(attr('y1'))), (float(attr('x2')), float(attr('y2')))]))
        elif tag.startswith('<polyline'):
            numbers = [float(v) for v in re.findall(r'-?\d*\.?\d+', attr('points') or '')]
            out.append((width, list(zip(numbers[0::2], numbers[1::2]))))
        elif attr('d'):
            out += [(width, line) for line in path_points(attr('d'))]
    return out


def draw(svg, width=OUT_WIDTH, colour=(214, 222, 232), super_sample=SUPER):
    """The lines as an RGBA picture `width` pixels across (transparent background)."""
    from PIL import Image, ImageDraw
    scale = width / WIDTH
    height = int(round(HEIGHT * scale))
    big = Image.new('L', (width * super_sample, height * super_sample), 0)
    d = ImageDraw.Draw(big)
    k = scale * super_sample
    for line_width, points in strokes(svg):
        pixels = [(x * k, y * k) for x, y in points]
        w = max(1, int(round(max(line_width, 0.7) * k * 0.9)))
        d.line(pixels, fill=255, width=w, joint='curve')
    alpha = big.resize((width, height), Image.Resampling.LANCZOS)
    image = Image.new('RGBA', (width, height), colour + (0,))
    image.putalpha(alpha)
    return image


# ---------------------------------------------------------------------------------------------- the regions
def mirrored(shape):
    """A region of the left drawing as it is on the right one."""
    if shape[0] == 'ellipse':
        _, cx, cy, rx, ry, degrees = shape
        return ('ellipse', WIDTH - cx, cy, rx, ry, -degrees)
    return ('poly', [(WIDTH - x, y) for x, y in shape[1]])


def region(side, part):
    shape = REGIONS[part]
    return shape if side == 'left' else mirrored(shape)


def anchor(side, part):
    x, y = ANCHORS[part]
    return (x if side == 'left' else WIDTH - x, y)


def pill(side, part):
    x, y = PILLS[part]
    return (x if side == 'left' else WIDTH - x, y)


def inside(shape, x, y):
    """True when the point is in an ('ellipse', cx, cy, rx, ry, degrees) or ('poly', points) shape."""
    if shape[0] == 'ellipse':
        _, cx, cy, rx, ry, degrees = shape
        t = math.radians(degrees)
        dx, dy = x - cx, y - cy
        u, v = dx * math.cos(t) + dy * math.sin(t), -dx * math.sin(t) + dy * math.cos(t)
        return (u / rx) ** 2 + (v / ry) ** 2 <= 1.0
    points, hit, j = shape[1], False, len(shape[1]) - 1
    for i in range(len(points)):
        (xi, yi), (xj, yj) = points[i], points[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / ((yj - yi) or 1e-9) + xi:
            hit = not hit
        j = i
    return hit


def outline_polygon(shape, steps=28):
    """The shape as a list of points, for drawing it."""
    if shape[0] == 'poly':
        return list(shape[1])
    _, cx, cy, rx, ry, degrees = shape
    t = math.radians(degrees)
    out = []
    for n in range(steps):
        a = 2 * math.pi * n / steps
        u, v = rx * math.cos(a), ry * math.sin(a)
        out.append((cx + u * math.cos(t) - v * math.sin(t), cy + u * math.sin(t) + v * math.cos(t)))
    return out


# ---------------------------------------------------------------------------------------------- shapes from the drawing's own lines
GROW = {'stick': 3, 'a': 3, 'b': 3, 'pad': 7, 'trigger': 11}      # parts that are small on the drawing are made a little bigger to hit: this many pixels (at REGION_SCALE) across
FILL_ORDER = ('a', 'b', 'stick', 'trigger', 'pad', 'grip')      # small parts first, so the big ones do not take their places
REGION_SCALE = 2.0                              # the lines are drawn this many pixels per unit to find what they enclose


def _seeds(guide):
    """Points inside a rough guide shape to start filling from: its middle, then a ring and a grid of points around it."""
    out = []
    if guide[0] == 'ellipse':
        _, cx, cy, rx, ry, degrees = guide
        t = math.radians(degrees)
        out.append((cx, cy))
        for f in (0.5, 0.7, 0.8, 0.9, 0.95):
            for n in range(16):
                a = 2 * math.pi * n / 16
                u, v = rx * f * math.cos(a), ry * f * math.sin(a)
                out.append((cx + u * math.cos(t) - v * math.sin(t), cy + u * math.sin(t) + v * math.cos(t)))
    else:
        xs, ys = [p[0] for p in guide[1]], [p[1] for p in guide[1]]
        centre = (sum(xs) / len(xs), sum(ys) / len(ys))
        if inside(guide, *centre):
            out.append(centre)
        out += [(x, y) for x in range(int(min(xs)), int(max(xs)), 16) for y in range(int(min(ys)), int(max(ys)), 16) if inside(guide, x, y)]
    return out


def _outer_boundary(data, width, height):
    """The outline of the first white blob in a width x height mask (bytes) as pixel points (Moore-neighbour tracing)."""
    on = lambda x, y: 0 <= x < width and 0 <= y < height and data[y * width + x] > 0
    start = next(((i % width, i // width) for i, v in enumerate(data) if v), None)
    if start is None:
        return []
    ring = [(1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1)]
    path, current, entry = [start], start, 4                  # came in from the left, as the scan found it first on its row
    for _ in range(4 * (width + height) * 40):
        for n in range(8):
            k = (entry + 1 + n) % 8
            nx, ny = current[0] + ring[k][0], current[1] + ring[k][1]
            if on(nx, ny):
                entry = (k + 4) % 8
                current = (nx, ny)
                break
        else:
            return path
        if current == start and len(path) > 2:
            break
        path.append(current)
    return path


def _fill(barrier, width, height, seed, limit):
    """The pixels reachable from `seed` without crossing a barrier pixel, as a mask (bytes); None when there are more than `limit` (it leaked out)."""
    result = bytearray(width * height)
    stack, count = [seed], 0
    while stack:
        x, y = stack.pop()
        row = y * width
        if barrier[row + x] or result[row + x]:
            continue
        left = x
        while left > 0 and not barrier[row + left - 1] and not result[row + left - 1]:
            left -= 1
        right = x
        while right < width - 1 and not barrier[row + right + 1] and not result[row + right + 1]:
            right += 1
        result[row + left:row + right + 1] = b'\xff' * (right - left + 1)
        count += right - left + 1
        if count > limit:
            return None
        for ny in (y - 1, y + 1):
            if 0 <= ny < height:
                above, inside_run = ny * width, False
                for nx in range(left, right + 1):
                    free = not barrier[above + nx] and not result[above + nx]
                    if free and not inside_run:
                        stack.append((nx, ny))
                    inside_run = free
    return result


def _simplify(points, epsilon):
    """Douglas-Peucker: the same outline with far fewer points."""
    if len(points) < 3:
        return list(points)
    (x1, y1), (x2, y2) = points[0], points[-1]
    length = math.hypot(x2 - x1, y2 - y1) or 1e-9
    far, index = 0.0, 0
    for i in range(1, len(points) - 1):
        d = abs((x2 - x1) * (y1 - points[i][1]) - (x1 - points[i][0]) * (y2 - y1)) / length
        if d > far:
            far, index = d, i
    if far <= epsilon:
        return [points[0], points[-1]]
    return _simplify(points[:index + 1], epsilon)[:-1] + _simplify(points[index:], epsilon)


def _simplify_closed(points, epsilon):
    """Douglas-Peucker for a closed outline: split at the point farthest from the first, simplify each half."""
    if len(points) < 6:
        return list(points)
    far = max(range(len(points)), key=lambda i: (points[i][0] - points[0][0]) ** 2 + (points[i][1] - points[0][1]) ** 2)
    first = _simplify(points[:far + 1], epsilon)
    second = _simplify(points[far:] + [points[0]], epsilon)
    return first[:-1] + second[:-1]


def region_polygons(svg, side, parts=None):
    """{part: ('poly', [(x, y), ...])} in the drawing's units: what each rough guide in REGIONS encloses between the drawing's own lines.

    The lines are drawn to a picture and filled from points inside each guide; whatever the fill reaches is the part. A fill that leaks out
    of the part (much bigger than its guide) is dropped, and a part with nothing usable keeps its guide."""
    from PIL import Image, ImageDraw, ImageFilter
    k = REGION_SCALE
    width, height = int(WIDTH * k), int(HEIGHT * k)
    lines = Image.new('L', (width, height), 0)
    d = ImageDraw.Draw(lines)
    for line_width, points in strokes(svg):
        d.line([(x * k, y * k) for x, y in points], fill=255, width=max(2, int(round(line_width * k))), joint='curve')
    barrier = lines.filter(ImageFilter.MaxFilter(3)).tobytes()
    out = {}
    claimed = 0                                                   # what the parts found so far cover, as a number (one bit per pixel): later parts keep off it
    for part in sorted(parts or REGIONS, key=lambda name: FILL_ORDER.index(name) if name in FILL_ORDER else 99):
        guide = region(side, part)
        if part in ('a', 'b'):
            out[part] = guide
            continue
        guide_mask = Image.new('L', (width, height), 0)
        ImageDraw.Draw(guide_mask).polygon([(x * k, y * k) for x, y in outline_polygon(guide)], fill=255)
        guide_pixels = guide_mask.histogram()[255] or 1
        union = bytearray(width * height)
        seeds = _seeds(guide) if part != 'grip' else [(190 if side == 'left' else WIDTH - 190, 335)]
        if part == 'pad':
            # Valve draws two dividers across the pad. Fill its three panels from
            # their interiors; the broad guide also covers the adjacent face buttons.
            seeds = [(x if side == 'left' else WIDTH - x, y)
                     for x, y in ((251, 146), (278, 134), (300, 121))]
        for sx, sy in seeds:
            px, py = int(sx * k), int(sy * k)
            if not (0 <= px < width and 0 <= py < height) or barrier[py * width + px] or union[py * width + px]:
                continue
            filled = _fill(barrier, width, height, (px, py), int(guide_pixels * 2.2))
            if filled is None:
                continue                                                   # leaked out of the part
            if int.from_bytes(filled, 'little') & claimed:
                continue                                                   # that is another part
            union = bytearray((int.from_bytes(union, 'little') | int.from_bytes(filled, 'little')).to_bytes(len(union), 'little'))
        claimed |= int.from_bytes(union, 'little')
        grown = bytes(union)
        if GROW.get(part):
            grown = Image.frombytes('L', (width, height), grown).filter(ImageFilter.MaxFilter(GROW[part])).tobytes()
        boundary = _outer_boundary(grown, width, height)
        if len(boundary) < 12:
            out[part] = guide
            continue
        polygon = _simplify_closed([(x / k, y / k) for x, y in boundary], 0.45)
        area = abs(sum(polygon[i][0] * polygon[(i + 1) % len(polygon)][1] - polygon[(i + 1) % len(polygon)][0] * polygon[i][1] for i in range(len(polygon)))) / 2
        guide_units = guide_pixels / (k * k)
        out[part] = ('poly', [(round(x, 2), round(y, 2)) for x, y in polygon]) if 0.06 * guide_units <= area <= 2.2 * guide_units else guide
    return out


# ---------------------------------------------------------------------------------------------- finding and keeping
def svg_path(side, roots=None):
    for root in (roots if roots is not None else controller_model.steam_roots()):
        path = os.path.join(root, SUBFOLDER, 'icons', f'indexcontroller_{side}.svg')
        if os.path.isfile(path):
            return path
    return None


def load_or_draw(side, path, cache=None):
    from PIL import Image
    cache = cache or controller_model.cache_folder()
    png = os.path.join(cache, f'outline-{side}.png')
    stamp = f'{VERSION}:{os.stat(path).st_size}:{int(os.stat(path).st_mtime)}:{OUT_WIDTH}'
    stamp_file = png + '.stamp'
    try:
        with open(stamp_file, encoding='utf-8') as handle:
            if handle.read() == stamp:
                image = Image.open(png).convert('RGBA')
                image.load()
                return {'image': image, 'scale': image.width / WIDTH, 'size': image.size}
    except OSError:
        pass
    with open(path, encoding='utf-8', errors='replace') as handle:
        svg = handle.read()
    image = draw(svg)
    try:
        os.makedirs(cache, exist_ok=True)
        image.save(png)
        with open(stamp_file, 'w', encoding='utf-8') as handle:
            handle.write(stamp)
    except OSError:
        pass
    return {'image': image, 'scale': image.width / WIDTH, 'size': image.size}


def fill_gaps(found):
    """{'left': {part: shape}, 'right': {...}} where a part that only has its rough guide on one hand takes the other hand's exact shape, mirrored."""
    out = {side: dict(parts) for side, parts in found.items()}
    for side, other in (('left', 'right'), ('right', 'left')):
        for part in REGIONS:
            shape, twin = found[side].get(part), found.get(other, {}).get(part)
            if (not shape or shape[0] != 'poly') and twin and twin[0] == 'poly':
                out[side][part] = mirrored(twin)
    return out


def load_or_find_regions(side, path, cache=None):
    """The shape of each pressable part for this hand: from the cache, else found in the drawing (a few seconds) and kept."""
    cache = cache or controller_model.cache_folder()
    file = os.path.join(cache, f'regions-{side}.json')
    stamp = f'{VERSION}:{os.stat(path).st_size}:{int(os.stat(path).st_mtime)}'
    try:
        with open(file, encoding='utf-8') as handle:
            saved = json.load(handle)
        if saved.get('stamp') == stamp:
            return {part: ('poly', [tuple(p) for p in points]) for part, points in saved['regions'].items()}
    except (OSError, ValueError, KeyError, TypeError):
        pass
    with open(path, encoding='utf-8', errors='replace') as handle:
        found = region_polygons(handle.read(), side)
    try:
        os.makedirs(cache, exist_ok=True)
        with open(file, 'w', encoding='utf-8') as handle:
            json.dump({'stamp': stamp, 'regions': {part: shape[1] for part, shape in found.items() if shape[0] == 'poly'}}, handle)
    except OSError:
        pass
    return found


class Outlines:
    """Draws the two outlines in the background, once. get() is None until both are ready (and for good when they cannot be made)."""

    def __init__(self, roots=None, cache=None):
        self._roots, self._cache = roots, cache
        self._lock = threading.Lock()
        self._value, self._started, self.error = None, False, ''

    def get(self):
        if os.environ.get('AIRSTINT_NO_PICTURES'):
            return None
        with self._lock:
            if not self._started:
                self._started = True
                threading.Thread(target=self._make, name='airstint-controller-outlines', daemon=True).start()
            return self._value

    def _make(self):
        try:
            paths = {side: svg_path(side, self._roots) for side in ('left', 'right')}
            if not all(paths.values()):
                self.error = "SteamVR's controller drawings were not found."
                return
            value = {side: load_or_draw(side, paths[side], self._cache) for side in paths}
            for side in value:
                value[side]['regions'] = {}                                  # the rough guides serve until the exact shapes are found
        except Exception as exc:               # a picture is a nicety: never take the page down for it
            self.error = f'{type(exc).__name__}: {exc}'
            return
        with self._lock:
            self._value = value
        try:                                                                  # then the exact shapes, which can take a few seconds the first time
            found = fill_gaps({side: load_or_find_regions(side, paths[side], self._cache) for side in value})
            with self._lock:
                self._value = {side: {**self._value[side], 'regions': found[side]} for side in self._value}
        except Exception as exc:
            self.error = f'regions: {type(exc).__name__}: {exc}'



_SHARED = Outlines()


def outlines():
    return _SHARED.get()
