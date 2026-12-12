"""A real picture of the Valve Index controllers for the Assign page, drawn from the models SteamVR already has on this computer.

SteamVR ships a 3D model of each controller (drivers/indexcontroller/resources/rendermodels/valve_controller_knu_1_0_left and _right).
AIRSTINT does not ship those files: it finds them in the person's own Steam install, draws each controller once from above (the side with the
thumbstick, the trackpad and the A and B buttons), and keeps the two pictures in %APPDATA%\\AIRSTINT\\controllers so the next start is instant.
Where each part sits in the picture comes from the model's own component positions. When Steam or SteamVR cannot be found, nothing is
drawn here and the page keeps its plain drawn controllers.

pictures() is what the panel asks for each frame: None until the pictures are ready, then
    {'left': {'image': RGBA picture, 'spots': {'stick': (x, y), 'pad', 'a', 'b', 'sys', 'trigger', 'grip', 'curl', 'tight'}, 'scale': pixels per metre}, 'right': {...}}
"""
import json
import math
import os
import re
import threading
from array import array

VERSION = 3                                # 3: the .obj texture is no longer upside down
SIDES = ('left', 'right')
VIEW_PITCH = 75.0                          # turned this far from edge-on to face the thumb side, a little tipped so the parts have depth
OUT_W, OUT_H = 296, 400                    # the finished picture of one controller, in panel pixels
FACE_SPAN = 98.0                          # how many pixels the face (stick to the A button) should be
RENDER = 1600
PARTS = {'stick': 'thumbstick', 'pad': 'trackpad', 'a': 'button_a', 'b': 'button_b', 'sys': 'sys_button', 'trigger': 'trigger', 'squeeze': 'squeeze'}
SUBFOLDER = os.path.join('steamapps', 'common', 'SteamVR', 'drivers', 'indexcontroller', 'resources', 'rendermodels')


# ---------------------------------------------------------------------------------------------- finding the models
def steam_roots():
    """Steam folders that may hold SteamVR: the registry's one, the usual place, and every library Steam lists."""
    roots = []
    try:
        import winreg
        for hive, key, name in ((winreg.HKEY_CURRENT_USER, r'Software\Valve\Steam', 'SteamPath'), (winreg.HKEY_LOCAL_MACHINE, r'SOFTWARE\WOW6432Node\Valve\Steam', 'InstallPath')):
            try:
                with winreg.OpenKey(hive, key) as handle:
                    roots.append(str(winreg.QueryValueEx(handle, name)[0]))
            except OSError:
                continue
    except ImportError:
        pass
    for base in (os.environ.get('ProgramFiles(x86)'), os.environ.get('ProgramFiles')):
        if base:
            roots.append(os.path.join(base, 'Steam'))
    for root in list(roots):
        try:
            with open(os.path.join(root, 'steamapps', 'libraryfolders.vdf'), encoding='utf-8', errors='replace') as handle:
                roots += [m.replace('\\\\', '\\') for m in re.findall(r'"path"\s+"([^"]+)"', handle.read())]
        except OSError:
            continue
    seen, out = set(), []
    for root in roots:
        key = os.path.normcase(os.path.abspath(root))
        if key not in seen and os.path.isdir(root):
            seen.add(key)
            out.append(root)
    return out


def model_folder(side, roots=None):
    """The folder with this hand's controller model in a Steam install, or None."""
    name = f'valve_controller_knu_1_0_{side}'
    for root in (roots if roots is not None else steam_roots()):
        folder = os.path.join(root, SUBFOLDER, name)
        if os.path.isfile(os.path.join(folder, name + '.obj')) and os.path.isfile(os.path.join(folder, name + '.json')):
            return folder
    return None


# ---------------------------------------------------------------------------------------------- drawing
def _rotation_x(degrees):
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    return ((1, 0, 0), (0, c, -s), (0, s, c))


def _apply(r, v):
    return tuple(sum(r[i][k] * v[k] for k in range(3)) for i in range(3))


def _turned(mesh, r):
    """The mesh turned by r and sized to one unit across, as mesh_render wants it. Returns (mesh, centre x, centre y, scale)."""
    import mesh_import
    turned = []
    for part in mesh.parts:
        pos, nor = array('f'), array('f')
        for i in range(0, len(part.positions), 3):
            pos.extend(_apply(r, part.positions[i:i + 3]))
        for i in range(0, len(part.normals), 3):
            nor.extend(_apply(r, part.normals[i:i + 3]))
        turned.append((part, pos, nor))
    xs = [v for _, pos, _n in turned for v in pos[0::3]]
    ys = [v for _, pos, _n in turned for v in pos[1::3]]
    cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    scale = 1.0 / max(max(xs) - min(xs), max(ys) - min(ys))
    parts = []
    for part, pos, nor in turned:
        fitted = array('f')
        for i in range(0, len(pos), 3):
            fitted.extend(((pos[i] - cx) * scale, (pos[i + 1] - cy) * scale, pos[i + 2] * scale))
        parts.append(mesh_import.Part(fitted, nor, part.uvs, part.indices, part.color, part.image, part.name))
    return mesh_import.Mesh(parts), cx, cy, scale


def _feathered(image, edge=26):
    """The picture fading out at its sides and bottom, so the crop does not show as a hard-edged box on the panel."""
    from PIL import Image, ImageChops
    width, height = image.size
    column = [min(1.0, x / edge, (width - 1 - x) / edge) for x in range(width)]
    row = [min(1.0, (height - 1 - y) / edge) for y in range(height)]
    mask = Image.new('L', image.size)
    mask.putdata([int(255 * min(c, r)) for r in row for c in column])
    red, green, blue, alpha = image.split()
    return Image.merge('RGBA', (red, green, blue, ImageChops.multiply(alpha, mask)))


def render_side(side, folder, render=RENDER):
    """One controller drawn, cropped and with the place of each part: {'image', 'spots', 'scale'}; raises when the model cannot be used."""
    import mesh_import
    import mesh_render
    from wheel_viewer import project
    from PIL import Image
    name = f'valve_controller_knu_1_0_{side}'
    mesh = mesh_import.load_obj(os.path.join(folder, name + '.obj'))
    with open(os.path.join(folder, name + '.json'), encoding='utf-8') as handle:
        components = json.load(handle)['components']
    r = _rotation_x(VIEW_PITCH)
    fitted, cx, cy, scale = _turned(mesh, r)
    picture = mesh_render.render_gpu(fitted, render)
    matrix = mesh_render._perspective_ortho(mesh_render.EYE)
    at = {}
    for key, component in PARTS.items():
        origin = components[component]['component_local']['origin']
        v = _apply(r, origin)
        point = project(matrix, ((v[0] - cx) * scale, (v[1] - cy) * scale, v[2] * scale), render)
        if point is None:
            raise ValueError(f'{component} is not in view')
        at[key] = (point[0], point[1])
    # lighter: the model's own colours are very dark, which would vanish on the dark panel
    lut = [int(round(255 * (i / 255.0) ** 0.58)) for i in range(256)]
    red, green, blue, alpha = picture.split()
    picture = Image.merge('RGBA', (red.point(lut), green.point(lut), blue.point(lut), alpha))
    face = [at[k] for k in ('stick', 'pad', 'a', 'b')]
    span = math.hypot(at['stick'][0] - at['a'][0], at['stick'][1] - at['a'][1]) or 1.0
    k = FACE_SPAN / span                                           # final pixels per render pixel
    face_x = sum(p[0] for p in face) / len(face)
    left, top = face_x - OUT_W / 2 / k, min(p[1] for p in face) - 52 / k
    box = (round(left), round(top), round(left + OUT_W / k), round(top + OUT_H / k))
    image = picture.crop(box).resize((OUT_W, OUT_H), Image.Resampling.LANCZOS)
    image = _feathered(image)
    kx, ky = OUT_W / (box[2] - box[0]), OUT_H / (box[3] - box[1])
    spots = {key: ((p[0] - box[0]) * kx, (p[1] - box[1]) * ky) for key, p in at.items()}
    centre = spots['pad'][0]
    below = spots['trigger'][1]
    spots["trigger"] = (centre, below + 8)                         # the pull-and-click spots go down the handle, in the order the fingers meet them
    spots['grip'] = (centre, below + 54)
    spots['curl'] = (centre, below + 100)
    spots['tight'] = (centre, below + 146)
    pixels_per_metre = k * render * mesh_render.FILL * scale       # the model is one unit across in the render, and a metre is `scale` units
    return {'image': image, 'spots': {key: (round(v[0], 1), round(v[1], 1)) for key, v in spots.items()}, 'scale': round(pixels_per_metre, 1)}


# ---------------------------------------------------------------------------------------------- keeping them
def cache_folder():
    import paths
    return paths.data_dir('controllers')


def _stamp(folder):
    """What the cached picture was made from: the model file's size and time, and this module's version."""
    name = os.path.basename(folder)
    path = os.path.join(folder, name + '.obj')
    stat = os.stat(path)
    return f'{VERSION}:{stat.st_size}:{int(stat.st_mtime)}'


def load_or_render(side, folder, cache=None):
    from PIL import Image
    cache = cache or cache_folder()
    png, meta = os.path.join(cache, f'{side}.png'), os.path.join(cache, f'{side}.json')
    stamp = _stamp(folder)
    try:
        with open(meta, encoding='utf-8') as handle:
            saved = json.load(handle)
        if saved.get('stamp') == stamp:
            image = Image.open(png).convert('RGBA')
            image.load()
            return {'image': image, 'spots': {k: tuple(v) for k, v in saved['spots'].items()}, 'scale': saved['scale']}
    except (OSError, ValueError, KeyError):
        pass
    result = render_side(side, folder)
    try:
        os.makedirs(cache, exist_ok=True)
        result['image'].save(png)
        with open(meta, 'w', encoding='utf-8') as handle:
            json.dump({'stamp': stamp, 'spots': result['spots'], 'scale': result['scale']}, handle)
    except OSError:
        pass
    return result


class Pictures:
    """Makes the two pictures in the background, once. get() is None until both are ready (and for good when they cannot be made)."""

    def __init__(self, roots=None, cache=None):
        self._roots, self._cache = roots, cache
        self._lock = threading.Lock()
        self._value, self._started, self.error = None, False, ''

    def get(self):
        if os.environ.get('AIRSTINT_NO_PICTURES'):             # tests: never draw from the real Steam install
            return None
        with self._lock:
            if not self._started:
                self._started = True
                threading.Thread(target=self._make, name='airstint-controller-pictures', daemon=True).start()
            return self._value

    def _make(self):
        try:
            found = {side: model_folder(side, self._roots) for side in SIDES}
            if not all(found.values()):
                self.error = 'The Valve Index controller models were not found in Steam.'
                return
            value = {side: load_or_render(side, found[side], self._cache) for side in SIDES}
        except Exception as exc:               # a picture is a nicety: never take the page down for it
            self.error = f'{type(exc).__name__}: {exc}'
            return
        with self._lock:
            self._value = value


_SHARED = Pictures()


def pictures():
    return _SHARED.get()
