"""Load a user's own wheel model (.glb or .obj) into plain triangle data, and fit it to the wheel overlay.

No mesh is shipped with AIRSTINT; the user points at their own file. Everything here is pure Python (struct/array),
so the importer adds no dependencies. glTF (.glb) is the main format; Wavefront .obj (+ .mtl, texture) is the second.
FBX is deliberately not supported: it is a proprietary format. Convert it to .glb in Blender.
"""
import io
import json
import math
import os
import struct
from array import array

from PIL import Image

MAX_FILE_BYTES = 256 * 1024 * 1024
MAX_TRIANGLES = 2_000_000
SUPPORTED = ('.glb', '.obj')


class MeshError(ValueError):
    """A model that cannot be used; the message is meant to be shown to the user as is."""


class Part:
    """One drawable piece: flat float arrays plus its material. Winding is counter-clockwise when seen from outside."""
    def __init__(self, positions, normals, uvs, indices, color=(0.8, 0.8, 0.8, 1.0), image=None, name='', node='', pivot=None):
        self.positions, self.normals, self.uvs, self.indices = positions, normals, uvs, indices
        self.color, self.image, self.name = color, image, name
        self.node = node            # the name of the object in the file (Blender's object name); what the wheel rig reads
        self.pivot = pivot          # where that object's origin is (x, y, z); a button or paddle moves about this point

    @property
    def triangles(self):
        return len(self.indices) // 3


class Mesh:
    def __init__(self, parts, source=''):
        self.parts, self.source = parts, source
        self.real_diameter = None       # set by fit(): the wheel's width in metres at the size the file was made at
        self.radius = None              # set by fit(): the farthest any point is from the middle, with the wheel's width = 1

    @property
    def triangles(self):
        return sum(p.triangles for p in self.parts)

    def bounds(self):
        lo, hi = [math.inf] * 3, [-math.inf] * 3
        for part in self.parts:
            pos = part.positions
            for axis in range(3):
                column = pos[axis::3]
                if column:
                    lo[axis], hi[axis] = min(lo[axis], min(column)), max(hi[axis], max(column))
        if lo[0] == math.inf:
            raise MeshError('the model has no geometry')
        return tuple(lo), tuple(hi)


# ---------------------------------------------------------------------------------------------- shared helpers
def _normalize(v):
    length = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])
    return (v[0] / length, v[1] / length, v[2] / length) if length > 1e-12 else (0.0, 0.0, 1.0)


def compute_normals(positions, indices):
    """Smooth vertex normals (area weighted) for files that ship without any."""
    acc = [0.0] * len(positions)
    for t in range(0, len(indices) - 2, 3):
        a, b, c = indices[t] * 3, indices[t + 1] * 3, indices[t + 2] * 3
        ux, uy, uz = positions[b] - positions[a], positions[b + 1] - positions[a + 1], positions[b + 2] - positions[a + 2]
        vx, vy, vz = positions[c] - positions[a], positions[c + 1] - positions[a + 1], positions[c + 2] - positions[a + 2]
        nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
        for base in (a, b, c):
            acc[base] += nx
            acc[base + 1] += ny
            acc[base + 2] += nz
    out = array('f')
    for i in range(0, len(acc), 3):
        out.extend(_normalize((acc[i], acc[i + 1], acc[i + 2])))
    return out


def _check_size(path):
    try:
        size = os.path.getsize(path)
    except OSError as error:
        raise MeshError(f'cannot open the model file: {error.strerror or error}') from None
    if size > MAX_FILE_BYTES:
        raise MeshError(f'the model file is {size // (1024 * 1024)} MB; the limit is {MAX_FILE_BYTES // (1024 * 1024)} MB')


def _check_triangles(count):
    if count > MAX_TRIANGLES:
        raise MeshError(f'the model has {count:,} triangles; the limit is {MAX_TRIANGLES:,}. Decimate it in Blender first')


# ---------------------------------------------------------------------------------------------- glTF / GLB
_COMPONENT = {5120: ('b', 1), 5121: ('B', 1), 5122: ('h', 2), 5123: ('H', 2), 5125: ('I', 4), 5126: ('f', 4)}
_TYPE_SIZE = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4, 'MAT4': 16}
_UNSUPPORTED_EXT = ('KHR_draco_mesh_compression', 'EXT_meshopt_compression', 'KHR_mesh_quantization')
_IDENTITY = (1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1)


def _mat_mul(a, b):
    """Column-major 4x4 product a*b (glTF layout)."""
    return tuple(sum(a[k * 4 + r] * b[c * 4 + k] for k in range(4)) for c in range(4) for r in range(4))


def _node_matrix(node):
    if 'matrix' in node:
        m = node['matrix']
        if len(m) != 16:
            raise MeshError('a node has a malformed transform matrix')
        return tuple(float(x) for x in m)
    tx, ty, tz = node.get('translation', (0, 0, 0))
    qx, qy, qz, qw = node.get('rotation', (0, 0, 0, 1))
    sx, sy, sz = node.get('scale', (1, 1, 1))
    n = math.sqrt(qx * qx + qy * qy + qz * qz + qw * qw) or 1.0
    qx, qy, qz, qw = qx / n, qy / n, qz / n, qw / n
    r = ((1 - 2 * (qy * qy + qz * qz), 2 * (qx * qy + qz * qw), 2 * (qx * qz - qy * qw)),
         (2 * (qx * qy - qz * qw), 1 - 2 * (qx * qx + qz * qz), 2 * (qy * qz + qx * qw)),
         (2 * (qx * qz + qy * qw), 2 * (qy * qz - qx * qw), 1 - 2 * (qx * qx + qy * qy)))   # r[col][row]
    return (r[0][0] * sx, r[0][1] * sx, r[0][2] * sx, 0, r[1][0] * sy, r[1][1] * sy, r[1][2] * sy, 0,
            r[2][0] * sz, r[2][1] * sz, r[2][2] * sz, 0, tx, ty, tz, 1)


def _inverse_transpose3(m):
    """Normal matrix: inverse transpose of the upper 3x3 of a column-major 4x4. Returns rows."""
    a, b, c = m[0], m[4], m[8]
    d, e, f = m[1], m[5], m[9]
    g, h, i = m[2], m[6], m[10]
    det = a * (e * i - f * h) - b * (d * i - f * g) + c * (d * h - e * g)
    if abs(det) < 1e-18:
        return ((1, 0, 0), (0, 1, 0), (0, 0, 1))
    inv = ((e * i - f * h, c * h - b * i, b * f - c * e),
           (f * g - d * i, a * i - c * g, c * d - a * f),
           (d * h - e * g, b * g - a * h, a * e - b * d))
    return tuple(tuple(x / det for x in row) for row in zip(*inv))


class _Gltf:
    def __init__(self, doc, binary):
        self.doc, self.bin = doc, binary
        self._images = {}

    def view_bytes(self, index):
        views = self.doc.get('bufferViews', [])
        if not 0 <= index < len(views):
            raise MeshError('the file points at a data block that is missing')
        view = views[index]
        if view.get('buffer', 0) != 0 or self.bin is None:
            raise MeshError('this .glb refers to external data; export it again as a single .glb with everything embedded')
        start = view.get('byteOffset', 0)
        end = start + view['byteLength']
        if end > len(self.bin):
            raise MeshError('the file is truncated or damaged')
        return self.bin[start:end], view.get('byteStride')

    def accessor(self, index):
        """Returns (values, components): a flat list of numbers."""
        accessors = self.doc.get('accessors', [])
        if not 0 <= index < len(accessors):
            raise MeshError('the file points at a data accessor that is missing')
        acc = accessors[index]
        if 'sparse' in acc:
            raise MeshError('sparse glTF accessors are not supported; re-export the model without morph targets')
        fmt, size = _COMPONENT[acc['componentType']]
        comps = _TYPE_SIZE[acc['type']]
        count = acc['count']
        if 'bufferView' not in acc:
            return [0.0] * (count * comps), comps
        data, stride = self.view_bytes(acc['bufferView'])
        offset = acc.get('byteOffset', 0)
        element = size * comps
        stride = stride or element
        if offset + (count - 1) * stride + element > len(data) if count else False:
            raise MeshError('the file is truncated or damaged')
        if stride == element:
            raw = bytes(data[offset:offset + count * element])
            values = list(struct.unpack('<%d%s' % (count * comps, fmt), raw))
        else:
            values = []
            unpack = struct.Struct('<%d%s' % (comps, fmt)).unpack_from
            for n in range(count):
                values.extend(unpack(data, offset + n * stride))
        if acc.get('normalized'):
            scale = {'b': 127.0, 'B': 255.0, 'h': 32767.0, 'H': 65535.0}.get(fmt)
            if scale:
                values = [max(v / scale, -1.0) for v in values]
        return values, comps

    def image(self, texture_index):
        if texture_index in self._images:
            return self._images[texture_index]
        result = None
        try:
            texture = self.doc['textures'][texture_index]
            image = self.doc['images'][texture['source']]
            if 'bufferView' in image:
                data, _ = self.view_bytes(image['bufferView'])
                result = Image.open(io.BytesIO(bytes(data)))
                result.load()
                result = result.convert('RGBA')
        except (KeyError, IndexError, OSError, MeshError):
            result = None      # a missing or unreadable texture only costs the texture, not the whole model
        self._images[texture_index] = result
        return result


def load_glb(path):
    _check_size(path)
    with open(path, 'rb') as handle:
        blob = handle.read()
    if len(blob) < 20 or blob[:4] != b'glTF':
        raise MeshError('this is not a .glb file (it does not start with the glTF header). Export it from Blender as "glTF Binary (.glb)"')
    version, total = struct.unpack_from('<II', blob, 4)
    if version != 2:
        raise MeshError(f'glTF version {version} is not supported; export version 2')
    doc, binary, pos = None, None, 12
    while pos + 8 <= min(len(blob), total):
        length, kind = struct.unpack_from('<II', blob, pos)
        body = blob[pos + 8:pos + 8 + length]
        if kind == 0x4E4F534A:
            try:
                doc = json.loads(body.decode('utf-8'))
            except ValueError:
                raise MeshError('the glTF description inside the file is damaged') from None
        elif kind == 0x004E4942 and binary is None:
            binary = body
        pos += 8 + ((length + 3) & ~3)
    if doc is None:
        raise MeshError('the file has no glTF description')
    for ext in doc.get('extensionsRequired', []):
        if ext in _UNSUPPORTED_EXT:
            hint = ' Export without Draco compression.' if 'draco' in ext else ''
            raise MeshError(f'the model uses {ext}, which is not supported.{hint}')
    gltf = _Gltf(doc, binary)
    scene = doc.get('scenes', [{}])[doc.get('scene', 0)] if doc.get('scenes') else {}
    roots = scene.get('nodes') or list(range(len(doc.get('nodes', []))))
    parts = []

    def visit(index, parent, depth):
        nodes = doc.get('nodes', [])
        if depth > 64 or not 0 <= index < len(nodes):
            return
        node = nodes[index]
        matrix = _mat_mul(parent, _node_matrix(node))
        if 'mesh' in node:
            _add_mesh(gltf, node['mesh'], matrix, parts, node.get('name', ''))
        for child in node.get('children', []):
            visit(child, matrix, depth + 1)

    for root in roots:
        visit(root, _IDENTITY, 0)
    if not parts:
        raise MeshError('the model has no triangle geometry')
    mesh = Mesh(parts, os.path.basename(path))
    _check_triangles(mesh.triangles)
    return mesh


def _add_mesh(gltf, mesh_index, matrix, parts, node_name=''):
    meshes = gltf.doc.get('meshes', [])
    if not 0 <= mesh_index < len(meshes):
        return
    normal_rows = _inverse_transpose3(matrix)
    for primitive in meshes[mesh_index].get('primitives', []):
        if primitive.get('mode', 4) != 4:
            continue       # only plain triangle lists; lines and points are not part of a wheel
        attrs = primitive.get('attributes', {})
        if 'POSITION' not in attrs:
            continue
        raw, _ = gltf.accessor(attrs['POSITION'])
        positions = array('f')
        m = matrix
        for i in range(0, len(raw), 3):
            x, y, z = raw[i], raw[i + 1], raw[i + 2]
            positions.extend((m[0] * x + m[4] * y + m[8] * z + m[12], m[1] * x + m[5] * y + m[9] * z + m[13],
                              m[2] * x + m[6] * y + m[10] * z + m[14]))
        count = len(positions) // 3
        if 'indices' in primitive:
            idx, _ = gltf.accessor(primitive['indices'])
            indices = array('I', (int(v) for v in idx))
        else:
            indices = array('I', range(count))
        if len(indices) % 3 or (indices and max(indices) >= count):
            raise MeshError('the model has broken triangle indices')
        if matrix[0] * (matrix[5] * matrix[10] - matrix[6] * matrix[9]) - matrix[4] * (matrix[1] * matrix[10] - matrix[2] * matrix[9]) \
                + matrix[8] * (matrix[1] * matrix[6] - matrix[2] * matrix[5]) < 0:
            for t in range(0, len(indices), 3):          # a mirrored node flips the winding
                indices[t + 1], indices[t + 2] = indices[t + 2], indices[t + 1]
        if 'NORMAL' in attrs:
            n_raw, _ = gltf.accessor(attrs['NORMAL'])
            normals = array('f')
            r0, r1, r2 = normal_rows
            for i in range(0, len(n_raw), 3):
                x, y, z = n_raw[i], n_raw[i + 1], n_raw[i + 2]
                normals.extend(_normalize((r0[0] * x + r0[1] * y + r0[2] * z, r1[0] * x + r1[1] * y + r1[2] * z,
                                           r2[0] * x + r2[1] * y + r2[2] * z)))
        else:
            normals = compute_normals(positions, indices)
        uvs = array('f')
        if 'TEXCOORD_0' in attrs:
            uv_raw, _ = gltf.accessor(attrs['TEXCOORD_0'])
            uvs.extend(uv_raw)
        else:
            uvs.extend([0.0] * (count * 2))
        color, image = (0.8, 0.8, 0.8, 1.0), None
        material_index = primitive.get('material')
        materials = gltf.doc.get('materials', [])
        if material_index is not None and 0 <= material_index < len(materials):
            pbr = materials[material_index].get('pbrMetallicRoughness', {})
            factor = pbr.get('baseColorFactor')
            if factor and len(factor) == 4:
                color = tuple(float(c) for c in factor)
            texture = pbr.get('baseColorTexture')
            if texture is not None:
                image = gltf.image(texture.get('index', 0))
        parts.append(Part(positions, normals, uvs, indices, color, image, meshes[mesh_index].get('name', ''),
                          node_name or meshes[mesh_index].get('name', ''), (matrix[12], matrix[13], matrix[14])))


# ---------------------------------------------------------------------------------------------- Wavefront OBJ
def _parse_mtl(path):
    """Returns {material name: (diffuse rgb, texture path or None)}."""
    materials, current = {}, None
    try:
        with open(path, 'r', encoding='utf-8', errors='replace') as handle:
            for line in handle:
                words = line.strip().split(None, 1)
                if len(words) < 2:
                    continue
                key, rest = words[0].lower(), words[1].strip()
                if key == 'newmtl':
                    current = rest
                    materials[current] = [(0.8, 0.8, 0.8), None]
                elif current is not None and key == 'kd':
                    try:
                        r, g, b = (float(x) for x in rest.split()[:3])
                        materials[current][0] = (r, g, b)
                    except ValueError:
                        pass
                elif current is not None and key == 'map_kd':
                    materials[current][1] = rest.split()[-1]       # drop options such as -s 1 1 1
    except OSError:
        pass
    return materials


def load_obj(path):
    _check_size(path)
    folder = os.path.dirname(os.path.abspath(path))
    positions_src, normals_src, uvs_src = [], [], []
    materials, current_material = {}, None
    groups = {}          # material name -> {'keys': {}, 'pos': array, 'nor': array, 'uv': array, 'idx': array}
    order = []
    has_normals = True
    triangles = 0

    def group_for(name):
        if name not in groups:
            groups[name] = {'keys': {}, 'pos': array('f'), 'nor': array('f'), 'uv': array('f'), 'idx': array('I')}
            order.append(name)
        return groups[name]

    def resolve(ref, size):
        i = int(ref)
        i = i - 1 if i > 0 else size + i
        if not 0 <= i < size:
            raise MeshError('the .obj refers to a vertex that does not exist')
        return i

    try:
        handle = open(path, 'r', encoding='utf-8', errors='replace')
    except OSError as error:
        raise MeshError(f'cannot open the model file: {error.strerror or error}') from None
    with handle:
        for line in handle:
            if line[:2] == 'v ':
                try:
                    positions_src.append(tuple(float(x) for x in line.split()[1:4]))
                except ValueError:
                    raise MeshError('the .obj has a malformed vertex line') from None
            elif line[:3] == 'vn ':
                normals_src.append(tuple(float(x) for x in line.split()[1:4]))
            elif line[:3] == 'vt ':
                parts = line.split()[1:3]
                uvs_src.append((float(parts[0]), 1.0 - (float(parts[1]) if len(parts) > 1 else 0.0)))      # an .obj measures v from the bottom of the picture, the renderers from the top
            elif line[:2] == 'f ':
                refs = line.split()[1:]
                if len(refs) < 3:
                    continue
                group = group_for(current_material)
                corner = []
                for ref in refs:
                    bits = ref.split('/')
                    try:
                        vi = resolve(bits[0], len(positions_src))
                        ti = resolve(bits[1], len(uvs_src)) if len(bits) > 1 and bits[1] else -1
                        ni = resolve(bits[2], len(normals_src)) if len(bits) > 2 and bits[2] else -1
                    except MeshError:
                        raise
                    except ValueError:
                        raise MeshError('the .obj has a malformed face line') from None
                    if ni < 0:
                        has_normals = False
                    key = (vi, ti, ni)
                    slot = group['keys'].get(key)
                    if slot is None:
                        slot = len(group['pos']) // 3
                        group['keys'][key] = slot
                        group['pos'].extend(positions_src[vi])
                        group['nor'].extend(normals_src[ni] if ni >= 0 else (0.0, 0.0, 0.0))
                        group['uv'].extend(uvs_src[ti] if ti >= 0 else (0.0, 0.0))
                    corner.append(slot)
                for k in range(1, len(corner) - 1):          # fan triangulation of quads and n-gons
                    group['idx'].extend((corner[0], corner[k], corner[k + 1]))
                    triangles += 1
                _check_triangles(triangles)
            elif line.startswith('usemtl'):
                current_material = line[6:].strip() or None
            elif line.startswith('mtllib'):
                materials.update(_parse_mtl(os.path.join(folder, line[6:].strip())))
    parts = []
    for name in order:
        g = groups[name]
        if not g['idx']:
            continue
        normals = g['nor']
        if not has_normals or not any(normals):
            normals = compute_normals(g['pos'], g['idx'])
        color, image = (0.8, 0.8, 0.8, 1.0), None
        if name in materials:
            kd, texture = materials[name]
            color = (kd[0], kd[1], kd[2], 1.0)
            if texture:
                try:
                    image = Image.open(os.path.join(folder, texture.replace('\\', os.sep))).convert('RGBA')
                    color = (1.0, 1.0, 1.0, 1.0)
                except (OSError, ValueError):
                    image = None
        parts.append(Part(g['pos'], normals, g['uv'], g['idx'], color, image, name or ''))
    if not parts:
        raise MeshError('the .obj has no faces')
    return Mesh(parts, os.path.basename(path))


def load_model(path):
    ext = os.path.splitext(path)[1].lower()
    if ext == '.glb':
        return load_glb(path)
    if ext == '.obj':
        return load_obj(path)
    if ext in ('.fbx', '.gltf', '.stl', '.dae', '.blend', '.3ds'):
        raise MeshError(f'{ext} files are not supported. Export the model from Blender as .glb (recommended) or .obj')
    raise MeshError('choose a .glb or .obj file')


# ---------------------------------------------------------------------------------------------- fit to the wheel
SPIN_AXES = ('auto', 'x', 'y', 'z')


def _rim_centre(mesh, spin, centre):
    """Where along the spin axis the wheel's rim lies. A wheel model often has a long hub or shaft on one side, so the middle
    of its bounding box is not the middle of the wheel; the rim (the points farthest from the axis) is."""
    a, b = [i for i in range(3) if i != spin]
    far = 0.0
    for part in mesh.parts:
        p = part.positions
        for i in range(0, len(p), 3):
            r = (p[i + a] - centre[a]) ** 2 + (p[i + b] - centre[b]) ** 2
            if r > far:
                far = r
    if far <= 0:
        return centre[spin]
    limit = far * 0.72 ** 2                      # points in the outer ~28% of the radius
    low, high = math.inf, -math.inf
    for part in mesh.parts:
        p = part.positions
        for i in range(0, len(p), 3):
            if (p[i + a] - centre[a]) ** 2 + (p[i + b] - centre[b]) ** 2 >= limit:
                z = p[i + spin]
                low, high = min(low, z), max(high, z)
    return (low + high) / 2 if low <= high else centre[spin]


def fit(mesh, axis='auto', flip=False, roll=0.0):
    """Returns a NEW mesh centred on the origin, scaled so its widest extent is 1.0, with the steering (spin) axis on +Z.

    axis 'auto' takes the thinnest bounding-box direction as the spin axis, which is what a wheel disc is. flip turns the
    wheel to show its other face. roll turns it about the spin axis (degrees), to put the top of the wheel upward."""
    lo, hi = mesh.bounds()
    size = [hi[i] - lo[i] for i in range(3)]
    centre = [(hi[i] + lo[i]) / 2 for i in range(3)]
    spin = {'x': 0, 'y': 1, 'z': 2}.get(axis)
    if spin is None:
        spin = min(range(3), key=lambda i: size[i])
    widest = max(size[i] for i in range(3) if i != spin) or 1.0       # the wheel's width, not a long shaft's length
    centre[spin] = _rim_centre(mesh, spin, centre)
    pick = {0: (1, 2, 0), 1: (2, 0, 1), 2: (0, 1, 2)}[spin]      # cyclic, so handedness is kept
    angle = math.radians(roll)
    c, s = math.cos(angle), math.sin(angle)

    def move(x, y, z):
        v = (x, y, z)
        a, b, d = v[pick[0]], v[pick[1]], v[pick[2]]
        if flip:
            a, d = -a, -d                  # a half turn about Y: keeps handedness, shows the back
        return (a * c - b * s, a * s + b * c, d)

    def move_n(x, y, z):
        return move(x, y, z)

    parts = []
    for part in mesh.parts:
        pos, nor = array('f'), array('f')
        p, n = part.positions, part.normals
        for i in range(0, len(p), 3):
            pos.extend(move((p[i] - centre[0]) / widest, (p[i + 1] - centre[1]) / widest, (p[i + 2] - centre[2]) / widest))
            nor.extend(move_n(n[i], n[i + 1], n[i + 2]))
        pivot = None
        if part.pivot is not None:
            pivot = move((part.pivot[0] - centre[0]) / widest, (part.pivot[1] - centre[1]) / widest, (part.pivot[2] - centre[2]) / widest)
        parts.append(Part(pos, nor, part.uvs, part.indices, part.color, part.image, part.name, part.node, pivot))
    fitted = Mesh(parts, mesh.source)
    # the same move as a 4x4 (column-major, raw model space -> fitted space), for a viewer that shows the raw model (the web window)
    cols = [move(1 / widest, 0, 0), move(0, 1 / widest, 0), move(0, 0, 1 / widest)]
    shift = move(-centre[0] / widest, -centre[1] / widest, -centre[2] / widest)
    fitted.fit_matrix = [*cols[0], 0.0, *cols[1], 0.0, *cols[2], 0.0, *shift, 1.0]
    fitted.real_diameter = widest * _unit_in_metres(widest)
    fitted.radius = max((math.sqrt(p[i] ** 2 + p[i + 1] ** 2 + p[i + 2] ** 2) for part in parts for p in [part.positions]
                         for i in range(0, len(p), 3)), default=0.5)
    return fitted


def _unit_in_metres(width):
    """glTF is always metres; an .obj has no unit, so guess from how big the wheel is: a steering wheel is 20-45 cm across."""
    if width <= 1.5:
        return 1.0
    return 0.01 if width <= 150 else 0.001
