import io
import json
import math
import os
import struct
import tempfile
import unittest

from PIL import Image

import mesh_import as mi
import mesh_render as mr


def png_bytes(color=(200, 40, 40, 255), size=(4, 4)):
    buffer = io.BytesIO()
    Image.new('RGBA', size, color).save(buffer, 'PNG')
    return buffer.getvalue()


def ring_triangles(radius=0.5, depth=0.1, steps=24):
    """A thin flat ring (a wheel-like disc) in the XY plane, thickness along Z. Returns (positions, indices)."""
    positions, indices = [], []
    for i in range(steps):
        a = 2 * math.pi * i / steps
        for r in (radius * 0.8, radius):
            for z in (-depth / 2, depth / 2):
                positions.append((r * math.cos(a), r * math.sin(a), z))
    for i in range(steps):
        j = (i + 1) % steps
        for k in range(4):
            pass
        o, n = i * 4, j * 4
        # front face (z=+): vertices 1 (inner) and 3 (outer)
        indices += [o + 1, o + 3, n + 3, o + 1, n + 3, n + 1]
        indices += [o + 0, n + 2, o + 2, o + 0, n + 0, n + 2]        # back face
    return positions, indices


def make_glb(positions, indices, nodes=None, material=None, image=None, extensions_required=None, truncate=False):
    pos = b''.join(struct.pack('<3f', *p) for p in positions)
    idx = struct.pack('<%dH' % len(indices), *indices)
    uv = b''.join(struct.pack('<2f', p[0] + .5, p[1] + .5) for p in positions)
    chunks = [pos, idx, uv]
    if image:
        chunks.append(image)
    blob, views, cursor = b'', [], 0
    for chunk in chunks:
        pad = (-len(chunk)) % 4
        views.append({'buffer': 0, 'byteOffset': cursor, 'byteLength': len(chunk)})
        blob += chunk + b'\0' * pad
        cursor += len(chunk) + pad
    lo = [min(p[i] for p in positions) for i in range(3)]
    hi = [max(p[i] for p in positions) for i in range(3)]
    doc = {'asset': {'version': '2.0'}, 'scene': 0, 'scenes': [{'nodes': [0]}],
           'nodes': nodes or [{'mesh': 0}],
           'meshes': [{'name': 'wheel', 'primitives': [{'attributes': {'POSITION': 0, 'TEXCOORD_0': 2}, 'indices': 1, 'material': 0}]}],
           'materials': [material or {'pbrMetallicRoughness': {'baseColorFactor': [0.2, 0.4, 0.6, 1.0]}}],
           'accessors': [{'bufferView': 0, 'componentType': 5126, 'count': len(positions), 'type': 'VEC3', 'min': lo, 'max': hi},
                         {'bufferView': 1, 'componentType': 5123, 'count': len(indices), 'type': 'SCALAR'},
                         {'bufferView': 2, 'componentType': 5126, 'count': len(positions), 'type': 'VEC2'}],
           'bufferViews': views[:3], 'buffers': [{'byteLength': len(blob)}]}
    if image:
        doc['bufferViews'].append(views[3])
        doc['images'] = [{'bufferView': 3, 'mimeType': 'image/png'}]
        doc['textures'] = [{'source': 0}]
        doc['materials'] = [{'pbrMetallicRoughness': {'baseColorTexture': {'index': 0}}}]
    if extensions_required:
        doc['extensionsRequired'] = extensions_required
    js = json.dumps(doc).encode()
    js += b' ' * ((-len(js)) % 4)
    data = struct.pack('<II', len(js), 0x4E4F534A) + js + struct.pack('<II', len(blob), 0x004E4942) + blob
    out = struct.pack('<4sII', b'glTF', 2, 12 + len(data)) + data
    return out[:len(out) // 2] if truncate else out


def write(folder, name, data):
    path = os.path.join(folder, name)
    with open(path, 'wb' if isinstance(data, bytes) else 'w') as handle:
        handle.write(data)
    return path


class GlbTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.positions, self.indices = ring_triangles()

    def path(self, data, name='wheel.glb'):
        return write(self.tmp.name, name, data)

    def test_loads_geometry_and_material(self):
        mesh = mi.load_glb(self.path(make_glb(self.positions, self.indices)))
        self.assertEqual(len(mesh.parts), 1)
        self.assertEqual(mesh.triangles, len(self.indices) // 3)
        self.assertEqual(len(mesh.parts[0].positions), len(self.positions) * 3)
        self.assertEqual(len(mesh.parts[0].normals), len(self.positions) * 3)
        for got, want in zip(mesh.parts[0].color, (.2, .4, .6, 1.0)):
            self.assertAlmostEqual(got, want, places=5)

    def test_node_transform_is_baked_in(self):
        nodes = [{'mesh': 0, 'translation': [10, 0, 0], 'scale': [2, 2, 2]}]
        mesh = mi.load_glb(self.path(make_glb(self.positions, self.indices, nodes=nodes)))
        lo, hi = mesh.bounds()
        self.assertAlmostEqual((lo[0] + hi[0]) / 2, 10, places=4)
        self.assertAlmostEqual(hi[0] - lo[0], 2.0, places=3)            # the ring is 1.0 wide, scaled by 2

    def test_embedded_texture(self):
        mesh = mi.load_glb(self.path(make_glb(self.positions, self.indices, image=png_bytes())))
        self.assertIsNotNone(mesh.parts[0].image)
        self.assertEqual(mesh.parts[0].image.getpixel((0, 0)), (200, 40, 40, 255))

    def test_missing_normals_are_computed_and_unit_length(self):
        mesh = mi.load_glb(self.path(make_glb(self.positions, self.indices)))
        n = mesh.parts[0].normals
        for i in range(0, len(n), 3):
            self.assertAlmostEqual(math.sqrt(n[i] ** 2 + n[i + 1] ** 2 + n[i + 2] ** 2), 1.0, places=4)

    def test_rejects_non_glb(self):
        with self.assertRaisesRegex(mi.MeshError, 'not a .glb'):
            mi.load_glb(self.path(b'definitely not glTF data at all, just text'))

    def test_rejects_truncated(self):
        with self.assertRaises(mi.MeshError):
            mi.load_glb(self.path(make_glb(self.positions, self.indices, truncate=True)))

    def test_rejects_draco(self):
        with self.assertRaisesRegex(mi.MeshError, 'Draco'):
            mi.load_glb(self.path(make_glb(self.positions, self.indices, extensions_required=['KHR_draco_mesh_compression'])))

    def test_missing_file(self):
        with self.assertRaisesRegex(mi.MeshError, 'cannot open'):
            mi.load_model(os.path.join(self.tmp.name, 'nope.glb'))

    def test_fbx_gets_a_helpful_message(self):
        with self.assertRaisesRegex(mi.MeshError, 'Export the model from Blender'):
            mi.load_model(self.path(b'x', 'wheel.fbx'))
        with self.assertRaisesRegex(mi.MeshError, '.glb or .obj'):
            mi.load_model(self.path(b'x', 'wheel.xyz'))


OBJ = """# test wheel
mtllib wheel.mtl
v -0.5 -0.5 0
v 0.5 -0.5 0
v 0.5 0.5 0
v -0.5 0.5 0
vt 0 0
vt 1 0
vt 1 1
vt 0 1
usemtl red
f 1/1 2/2 3/3 4/4
usemtl plain
f -4 -3 -2
"""
MTL = """newmtl red
Kd 0.5 0.25 0.1
map_Kd tex.png
newmtl plain
Kd 0.1 0.2 0.3
"""


class ObjTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def test_quad_is_triangulated_and_materials_split(self):
        write(self.tmp.name, 'wheel.mtl', MTL)
        write(self.tmp.name, 'tex.png', png_bytes((10, 200, 10, 255)))
        mesh = mi.load_obj(write(self.tmp.name, 'wheel.obj', OBJ))
        self.assertEqual(len(mesh.parts), 2)
        red, plain = mesh.parts
        self.assertEqual(red.triangles, 2)                                  # the quad became two triangles
        self.assertEqual(plain.triangles, 1)                                # negative indices resolved
        self.assertIsNotNone(red.image)
        self.assertEqual(red.color, (1.0, 1.0, 1.0, 1.0))                   # textured parts are not tinted
        self.assertEqual(plain.color, (0.1, 0.2, 0.3, 1.0))
        self.assertTrue(any(plain.normals))                                 # computed when the file has none

    def test_missing_texture_only_loses_the_texture(self):
        write(self.tmp.name, 'wheel.mtl', MTL)
        mesh = mi.load_obj(write(self.tmp.name, 'wheel.obj', OBJ))
        self.assertIsNone(mesh.parts[0].image)
        self.assertEqual(mesh.triangles, 3)

    def test_bad_vertex_reference(self):
        with self.assertRaisesRegex(mi.MeshError, 'does not exist'):
            mi.load_obj(write(self.tmp.name, 'bad.obj', 'v 0 0 0\nf 1 2 3\n'))

    def test_empty(self):
        with self.assertRaisesRegex(mi.MeshError, 'no faces'):
            mi.load_obj(write(self.tmp.name, 'empty.obj', 'v 0 0 0\n'))

    def test_an_obj_texture_is_not_upside_down(self):
        text = 'v 0 0 0\nv 1 0 0\nv 0 1 0\nvt 0.25 0.1\nvt 0.75 0.1\nvt 0.25 0.9\nf 1/1 2/2 3/3\n'
        mesh = mi.load_obj(write(self.tmp.name, 'uv.obj', text))
        uvs = list(mesh.parts[0].uvs)
        pairs = [(round(uvs[i], 3), round(uvs[i + 1], 3)) for i in range(0, len(uvs), 2)]
        self.assertEqual(sorted(pairs), sorted([(0.25, 0.9), (0.75, 0.9), (0.25, 0.1)]))   # v is measured from the top of the picture: 1 - v

    def test_glb_and_obj_of_the_same_ring_agree(self):
        positions, indices = ring_triangles()
        glb = mi.load_glb(write(self.tmp.name, 'a.glb', make_glb(positions, indices)))
        lines = ''.join('v %f %f %f\n' % p for p in positions)
        lines += ''.join('f %d %d %d\n' % (indices[i] + 1, indices[i + 1] + 1, indices[i + 2] + 1) for i in range(0, len(indices), 3))
        obj = mi.load_obj(write(self.tmp.name, 'a.obj', lines))
        self.assertEqual(glb.triangles, obj.triangles)
        for a, b in zip(glb.bounds()[0] + glb.bounds()[1], obj.bounds()[0] + obj.bounds()[1]):
            self.assertAlmostEqual(a, b, places=4)


class FitTests(unittest.TestCase):
    def ring(self, plane):
        positions, indices = ring_triangles()
        if plane == 'xz':                       # disc lying in XZ: thin along Y
            positions = [(x, z, y) for x, y, z in positions]
        elif plane == 'yz':                     # thin along X
            positions = [(z, x, y) for x, y, z in positions]
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        return mi.load_glb(write(tmp.name, 'r.glb', make_glb(positions, indices)))

    def test_the_wheel_keeps_the_size_it_was_made_at(self):
        fitted = mi.fit(self.ring('xy'))
        self.assertAlmostEqual(fitted.real_diameter, 1.0)       # the test ring is 1 unit across: a glb unit is a metre
        self.assertGreaterEqual(fitted.radius, 0.5)

    def test_obj_units_are_guessed_from_how_big_the_wheel_is(self):
        self.assertEqual(mi._unit_in_metres(0.3), 1.0)          # metres
        self.assertEqual(mi._unit_in_metres(30.0), 0.01)        # centimetres
        self.assertEqual(mi._unit_in_metres(300.0), 0.001)      # millimetres

    def test_every_orientation_ends_up_face_on(self):
        for plane in ('xy', 'xz', 'yz'):
            lo, hi = mi.fit(self.ring(plane)).bounds()
            extents = [hi[i] - lo[i] for i in range(3)]
            self.assertAlmostEqual(max(extents[:2]), 1.0, places=3, msg=plane)       # widest extent is 1.0, in X/Y
            self.assertLess(extents[2], 0.3, plane)                                  # thin along Z
            for i in range(3):
                self.assertAlmostEqual(lo[i] + hi[i], 0.0, places=3, msg=plane)      # centred

    def test_explicit_axis_and_flip(self):
        ring = self.ring('xy')
        a = mi.fit(ring, 'z')
        b = mi.fit(ring, 'z', flip=True)
        self.assertAlmostEqual(a.parts[0].positions[2], -b.parts[0].positions[2], places=5)     # z mirrored
        self.assertAlmostEqual(a.parts[0].normals[2], -b.parts[0].normals[2], places=5)

    def test_roll_turns_about_spin_axis(self):
        ring = self.ring('xy')
        base = mi.fit(ring, 'z').parts[0].positions
        rolled = mi.fit(ring, 'z', roll=90).parts[0].positions
        self.assertAlmostEqual(rolled[0], -base[1], places=5)
        self.assertAlmostEqual(rolled[1], base[0], places=5)
        self.assertAlmostEqual(rolled[2], base[2], places=5)


class RenderTests(unittest.TestCase):
    def fitted(self):
        positions, indices = ring_triangles()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        return mi.fit(mi.load_glb(write(tmp.name, 'r.glb', make_glb(positions, indices))))

    def check(self, image):
        alpha = image.getchannel('A')
        w, h = image.size
        self.assertEqual(alpha.getpixel((2, 2)), 0)                          # transparent corner
        self.assertEqual(alpha.getpixel((w // 2, h // 2)), 0)                # the ring's hole is open
        self.assertGreater(alpha.getpixel((w // 2, int(h * (.5 - .45 * .9 * 0.95)))), 0)   # the rim is drawn near the top

    def test_soft_render(self):
        self.check(mr.render_soft(self.fitted(), 128))

    def test_gpu_render_matches_soft_layout(self):
        try:
            image = mr.render_gpu(self.fitted(), 256)
        except Exception as error:
            self.skipTest(f'no GL context: {error}')
        self.check(image)
        self.assertEqual(image.size, (256, 256))

    def test_render_mesh_names_its_backend(self):
        image, backend = mr.render_mesh(self.fitted(), 128)
        self.assertIn(backend, ('gpu', 'soft'))
        self.assertEqual(image.mode, 'RGBA')


if __name__ == '__main__':
    unittest.main()


class RimCentreTests(unittest.TestCase):
    def test_a_long_shaft_does_not_move_the_wheel_off_its_centre(self):
        positions, indices = ring_triangles()
        # a thin shaft along +Z (behind a wheel that faces +Z?): points near the axis, far in z
        base = len(positions)
        positions += [(0.0, 0.0, 0.9), (0.02, 0.0, 0.9), (0.0, 0.02, 0.9)]
        indices += [base, base + 1, base + 2]
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        fitted = mi.fit(mi.load_glb(write(tmp.name, 's.glb', make_glb(positions, indices))), 'z')
        rim = [fitted.parts[0].positions[i * 3 + 2] for i in range(len(ring_triangles()[0]))]
        self.assertAlmostEqual((min(rim) + max(rim)) / 2, 0.0, places=4)     # the rim sits on z = 0, the shaft sticks out one side
        self.assertGreater(max(fitted.parts[0].positions[2::3]), 0.5)
