"""Cuts the working controls (buttons, rotary knobs, paddles) out of an UNSPLIT wheel hub and names them for AIRSTINT.

Run inside Blender, headless, from a .blend that contains the hub as one mesh:

    blender -b --factory-startup wheel.blend --python split_hub_into_controls.py

Environment variables (all optional):
    SPLIT_OUT     output folder (default: next to the .blend, "rigged/")
    SPLIT_HUB     start of the hub object's name (default "RS Wheel Hub")
    SPLIT_ASSEMBLY  name of the collection to export (default "WHEEL | export assembly")
    SPLIT_PREVIEW 1 (default) to render a colour-coded preview picture

How it decides (nothing here needs the person to label anything):
  * a hub is made of many loose pieces (connected parts of the mesh). Every piece is measured.
  * a mirrored left/right pair of mid-size pieces at the back, away from the centre, is a pair of PADDLES.
  * a mirrored pair of chunky roughly-cubic pieces is a pair of rotary KNOBS (encoders).
  * big plates and mid-size trim stay as the static housing.
  * the small round pieces are BUTTONS; pieces that touch are one control (a cap with its ring); the piece standing
    furthest towards the driver is the moving cap, the rest stay put.
  * names come from where the control is: "Left button 2 | cap" (side, then top-to-bottom order), per docs/wheel-model-naming.md.
Every guess is a plain number at the top of this file, and the picture shows what was decided.
"""
import colorsys
import json
import math
import os
import sys

import bmesh
import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
import rig as airstint_rig          # the same "which way does this knob turn" maths AIRSTINT uses when it loads the model

# ---- what counts as what (metres) ------------------------------------------------------------------------------------
BODY_EXTENT = 0.060            # wider than this (in the wheel plane): a plate of the housing
PADDLE_EXTENT = (0.050, 0.120)  # a paddle blade's size in the wheel plane
PADDLE_MIN_VERTS = 800
PADDLE_MIN_OFFSET = 0.050      # paddles sit this far from the centre line...
PADDLE_BACK_Y = 0.030          # ...and behind the face (the face looks towards -Y)
KNOB_EDGE = (0.018, 0.045)     # a knob is roughly cubic and this big
KNOB_MIN_VERTS = 2000
TRIM_EXTENT = 0.030            # mid-size static pieces (pods, bezels)
BUTTON_SIZE = (0.008, 0.032)   # a round button's diameter
BUTTON_ROUNDNESS = (0.6, 1.7)  # width/height of a round-ish piece
MIN_HEIGHT = 0.0009            # thinner than this is printing/legend, not a part
CLUSTER_GAP = 0.0008           # pieces closer than this belong to one control
MIRROR_TOLERANCE = 0.0025
SIDE_CENTRE = 0.020            # |x| below this is "Centre"
FACE_DEPTH = 0.025             # a button sits within this of the face; anything deeper (paddle switches at the back) is not one
KNOB_REACH = 0.030             # pieces on the knob's own axis within this of its middle turn with it (end cap, shaft)
DRIVER_SIDE = -1               # the face looks towards -Y in Blender (+Z in glTF)

OUT = os.environ.get('SPLIT_OUT') or os.path.join(os.path.dirname(bpy.data.filepath), 'rigged')
HUB = os.environ.get('SPLIT_HUB', 'RS Wheel Hub')
ASSEMBLY = os.environ.get('SPLIT_ASSEMBLY', 'WHEEL | export assembly')
os.makedirs(OUT, exist_ok=True)


class Piece:
    def __init__(self, index, vert_ids, face_ids, lo, hi):
        self.index, self.verts, self.faces, self.lo, self.hi = index, vert_ids, face_ids, lo, hi
        self.n = len(vert_ids)
        self.size = hi - lo
        self.centre = (lo + hi) / 2
        self.kind = 'small'
        self.mirror = None

    @property
    def plane_extent(self):
        return max(self.size.x, self.size.z)


def measure(hub):
    mesh = hub.data
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bm.verts.ensure_lookup_table()
    bm.faces.ensure_lookup_table()
    world = hub.matrix_world
    parent = list(range(len(bm.verts)))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a
    for e in bm.edges:
        a, b = find(e.verts[0].index), find(e.verts[1].index)
        if a != b:
            parent[a] = b
    verts_of, faces_of = {}, {}
    for v in bm.verts:
        verts_of.setdefault(find(v.index), []).append(v.index)
    for f in bm.faces:
        faces_of.setdefault(find(f.verts[0].index), []).append(f.index)
    pieces = []
    for number, (root, ids) in enumerate(sorted(verts_of.items(), key=lambda kv: -len(kv[1]))):
        points = [world @ bm.verts[i].co for i in ids]
        lo = Vector((min(p[k] for p in points) for k in range(3)))
        hi = Vector((max(p[k] for p in points) for k in range(3)))
        pieces.append(Piece(number, ids, faces_of.get(root, []), lo, hi))
        pieces[-1].world_points = {i: tuple(world @ bm.verts[i].co) for i in ids} if 1500 < len(ids) < 20000 else {}
    return bm, pieces


def find_mirrors(pieces):
    for p in pieces:
        if abs(p.centre.x) < 0.03:
            continue
        for q in pieces:
            if q is p or q.centre.x * p.centre.x >= 0:
                continue
            if (abs(q.centre.x + p.centre.x) < MIRROR_TOLERANCE and abs(q.centre.y - p.centre.y) < MIRROR_TOLERANCE
                    and abs(q.centre.z - p.centre.z) < MIRROR_TOLERANCE and abs(q.n - p.n) <= max(2, p.n * 0.03)):
                p.mirror = q
                break


def classify(pieces):
    for p in pieces:
        e = p.plane_extent
        edges = sorted((p.size.x, p.size.y, p.size.z))
        if (p.mirror and p.n >= PADDLE_MIN_VERTS and PADDLE_EXTENT[0] <= e <= PADDLE_EXTENT[1]
                and abs(p.centre.x) >= PADDLE_MIN_OFFSET and (p.centre.y * -DRIVER_SIDE) >= PADDLE_BACK_Y):
            p.kind = 'paddle'
        elif p.mirror and p.n >= KNOB_MIN_VERTS and KNOB_EDGE[0] <= edges[0] and edges[2] <= KNOB_EDGE[1]:
            p.kind = 'knob'
        elif e > BODY_EXTENT:
            p.kind = 'body'
        elif e > TRIM_EXTENT:
            p.kind = 'trim'
        elif p.size.y < MIN_HEIGHT and e < TRIM_EXTENT:
            p.kind = 'print'
        else:
            p.kind = 'small'


def cluster_small(pieces):
    small = [p for p in pieces if p.kind == 'small']
    group = list(range(len(small)))

    def gfind(a):
        while group[a] != a:
            group[a] = group[group[a]]
            a = group[a]
        return a
    for i in range(len(small)):
        for j in range(i + 1, len(small)):
            a, b = small[i], small[j]
            if all(a.lo[k] - CLUSTER_GAP <= b.hi[k] and b.lo[k] - CLUSTER_GAP <= a.hi[k] for k in range(3)):
                gi, gj = gfind(i), gfind(j)
                if gi != gj:
                    group[gi] = gj
    clusters = {}
    for i, p in enumerate(small):
        clusters.setdefault(gfind(i), []).append(p)
    return list(clusters.values())


def is_button(parts):
    lo = Vector((min(p.lo[k] for p in parts) for k in range(3)))
    hi = Vector((max(p.hi[k] for p in parts) for k in range(3)))
    size = hi - lo
    diameter = max(size.x, size.z)
    if not (BUTTON_SIZE[0] <= diameter <= BUTTON_SIZE[1]) or size.y < MIN_HEIGHT:
        return False
    ratio = size.x / size.z if size.z else 0
    return BUTTON_ROUNDNESS[0] <= ratio <= BUTTON_ROUNDNESS[1]


def side_of(x):
    return 'Centre' if abs(x) < SIDE_CENTRE else ('Left' if x < 0 else 'Right')     # the driver's left is -X


def plan(pieces):
    """The list of controls to cut out: {'group', 'kind', 'moving': [pieces], 'static': [pieces]}."""
    controls = []
    paddles = sorted((p for p in pieces if p.kind == 'paddle'), key=lambda p: p.centre.x)
    for p in paddles:
        controls.append({'group': f'{side_of(p.centre.x)} paddle', 'kind': 'paddle', 'moving': [p], 'static': [], 'moving_name': 'shift'})
    knobs = sorted((p for p in pieces if p.kind == 'knob'), key=lambda p: p.centre.x)
    for p in knobs:
        controls.append({'group': f'{side_of(p.centre.x)} encoder', 'kind': 'encoder', 'moving': [p], 'static': [], 'moving_name': 'knurled'})
    buttons = []
    knob_lines = []
    for c in controls:
        if c['kind'] != 'encoder':
            continue
        knob = c['moving'][0]

        class Shape:
            positions = [v for i in knob.verts for v in knob.world_points[i]]
        spin = airstint_rig.spin_axis([Shape])
        if spin:
            knob_lines.append((c, Vector(spin['pivot']), Vector(spin['axis']), max(knob.size) / 2))
            print('KNOB', c['group'], 'turns about', [round(v, 2) for v in spin['axis']])

    def on_a_knob(parts):
        centre = sum((p.centre for p in parts), Vector()) / len(parts)
        for control, pivot, axis, radius in knob_lines:
            along = (centre - pivot).dot(axis)
            off = ((centre - pivot) - axis * along).length
            if abs(along) <= KNOB_REACH and off <= radius * 0.35 and max(max(p.size) for p in parts) <= radius * 2.2:
                return control
        return None

    for parts in cluster_small(pieces) + [[p] for p in pieces if p.kind == 'trim']:
        owner = on_a_knob(parts)
        if owner is not None:                         # the knob's own end cap / shaft: it turns with the knob
            owner['moving'].extend(parts)
            for p in parts:
                p.kind = 'knob'
            continue
        if parts[0].kind == 'trim':
            continue
        centre_y = sum(p.centre.y for p in parts) / len(parts)
        if centre_y * -DRIVER_SIDE > FACE_DEPTH or not is_button(parts):       # too far behind the face, or the wrong shape
            for p in parts:
                p.kind = 'print' if p.size.y < 0.002 else 'trim'
            continue
        cap = min(parts, key=lambda p: (p.lo.y, -p.n)) if DRIVER_SIDE < 0 else max(parts, key=lambda p: (p.hi.y, p.n))      # the piece standing out towards the driver
        buttons.append({'kind': 'button', 'moving': [cap], 'static': [p for p in parts if p is not cap], 'moving_name': 'cap',
                        'centre': sum((p.centre for p in parts), Vector()) / len(parts)})
    # name buttons by where they are: side, then top to bottom, then left to right
    for side in ('Left', 'Centre', 'Right'):
        mine = sorted((b for b in buttons if side_of(b['centre'].x) == side), key=lambda b: (-round(b['centre'].z, 3), b['centre'].x))
        for n, b in enumerate(mine, 1):
            b['group'] = f'{side} button {n}'
            controls.append(b)
    return controls


def extract(hub, bm_source, face_ids, name, collections):
    """A new object holding only `face_ids` of the hub, origin at the centre of what it holds."""
    keep = set(face_ids)
    obj = hub.copy()
    obj.data = hub.data.copy()
    obj.name = name
    obj.data.name = name
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bm.faces.ensure_lookup_table()
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.index not in keep], context='FACES')
    loose = [v for v in bm.verts if not v.link_faces]
    if loose:
        bmesh.ops.delete(bm, geom=loose, context='VERTS')
    points = [v.co.copy() for v in bm.verts]
    centre = sum(points, Vector()) / len(points)
    for v in bm.verts:
        v.co -= centre
    bm.to_mesh(obj.data)
    bm.free()
    obj.location = hub.matrix_world @ centre if hub.parent is None else hub.location + centre
    for coll in collections:
        coll.objects.link(obj)
    if hub.parent is not None:
        obj.parent = hub.parent
        obj.matrix_parent_inverse = hub.matrix_parent_inverse.copy()
    return obj


def main():
    hub = next(o for o in bpy.data.objects if o.type == 'MESH' and o.name.startswith(HUB))
    if any(abs(v - 1) > 1e-6 for v in hub.scale) or any(abs(v) > 1e-6 for v in hub.rotation_euler):
        print('WARNING: the hub has its own scale/rotation; apply transforms first (Ctrl+A) or the cut-out pieces will sit in the wrong place')
    bm, pieces = measure(hub)
    find_mirrors(pieces)
    classify(pieces)
    controls = plan(pieces)
    claimed = set()
    for c in controls:
        for p in c['moving'] + c['static']:
            claimed.update(p.faces)
    print(f'SPLIT pieces={len(pieces)} controls={len(controls)} ' +
          ' '.join(f"{k}={sum(1 for c in controls if c['kind'] == k)}" for k in ('button', 'encoder', 'paddle')))
    collections = list(hub.users_collection)
    report = []
    created = []
    for c in controls:
        jobs = [(c['moving_name'], c['moving'][:1])] + [('cap', [p]) for p in c['moving'][1:]] + [('bezel' if c['kind'] == 'button' else 'base', c['static'])]
        for part_name, parts in jobs:
            if not parts:
                continue
            faces = [f for p in parts for f in p.faces]
            obj = extract(hub, bm, faces, f"{c['group']} | {part_name}", collections)
            created.append(obj)
            report.append({'name': obj.name, 'kind': c['kind'], 'moving': part_name in (c['moving_name'], 'cap'), 'faces': len(faces),
                           'centre_mm': [round(v * 1000, 1) for v in obj.location]})
    # what is left of the hub is the static housing
    bm.faces.ensure_lookup_table()
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.index in claimed], context='FACES')
    loose = [v for v in bm.verts if not v.link_faces]
    if loose:
        bmesh.ops.delete(bm, geom=loose, context='VERTS')
    bm.to_mesh(hub.data)
    bm.free()
    json.dump(report, open(os.path.join(OUT, 'controls.json'), 'w'), indent=1)
    for line in report:
        print('PART', line['name'], line['centre_mm'])

    if os.environ.get('SPLIT_PREVIEW', '1') == '1':
        preview(hub, pieces, controls, created)

    assembly = bpy.data.collections.get(ASSEMBLY)
    bpy.ops.object.select_all(action='DESELECT')
    for ob in (assembly.objects if assembly else bpy.data.objects):
        if ob.type == 'MESH' or ob.type == 'EMPTY':
            ob.select_set(True)
    root = next((o for o in bpy.data.objects if o.name == 'VC_Wheel_ROOT'), None)
    if root:
        bpy.context.view_layer.objects.active = root
    glb = os.path.join(OUT, 'VC_RS50_Wheel_rigged.glb')
    bpy.ops.export_scene.gltf(filepath=glb, export_format='GLB', use_selection=True, export_apply=True, export_yup=True,
                              export_animations=False, export_extras=True, export_cameras=False, export_lights=False)
    print('EXPORTED', glb)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, 'VC_RS50_Wheel_rigged.blend'), copy=True)


def preview(hub, pieces, controls, created):
    """A picture of what was decided, from the driver's side: buttons green, knobs orange, paddles blue, everything else grey."""
    scene = bpy.context.scene
    keep = set(created) | {hub}
    colours = {'button': (0.2, 0.85, 0.35), 'encoder': (1.0, 0.55, 0.1), 'paddle': (0.25, 0.5, 1.0)}
    for o in list(bpy.data.objects):
        if o.type in ('LIGHT', 'CAMERA') or o.name.startswith('Studio'):
            bpy.data.objects.remove(o, do_unlink=True)
    for o in bpy.data.objects:
        if o.type != 'MESH':
            continue
        o.color = (0.45, 0.45, 0.5, 1)
        for c in controls:
            if o.name.startswith(c['group'] + ' |'):
                moving = o.name.endswith('| ' + c['moving_name'])
                r, g, b = colours[c['kind']]
                o.color = (r, g, b, 1) if moving else (r * 0.45, g * 0.45, b * 0.45, 1)
    cam_data = bpy.data.cameras.new('prev')
    cam_data.type = 'ORTHO'
    cam_data.ortho_scale = 0.26
    cam = bpy.data.objects.new('prev', cam_data)
    scene.collection.objects.link(cam)
    scene.camera = cam
    scene.render.engine = 'BLENDER_WORKBENCH'
    scene.display.shading.light = 'FLAT'
    scene.display.shading.color_type = 'OBJECT'
    scene.display.shading.show_object_outline = True
    res = 1400
    scene.render.resolution_x = scene.render.resolution_y = res
    world = scene.world or bpy.data.worlds.new('w')
    scene.world = world
    world.color = (0.03, 0.03, 0.035)
    from bpy_extras.object_utils import world_to_camera_view
    labels = {}
    for name, loc, rot in (('face', (0, -1, 0), (90, 0, 0)), ('back', (0, 1, 0), (90, 0, 180))):
        cam.location = loc
        cam.rotation_euler = tuple(math.radians(a) for a in rot)
        bpy.context.view_layer.update()
        scene.render.filepath = os.path.join(OUT, f'preview_{name}.png')
        bpy.ops.render.render(write_still=True)
        labels[name] = {}
        for o in bpy.data.objects:
            if o.type == 'MESH' and ' | ' in o.name and not o.name.startswith(('Hub', 'RS ', 'VC finish')) and o.name.split(' | ')[0] in {c['group'] for c in controls}:
                co = world_to_camera_view(scene, cam, o.matrix_world.translation)
                labels[name][o.name] = [round(co.x * res, 1), round((1 - co.y) * res, 1)]
    json.dump(labels, open(os.path.join(OUT, 'preview_labels.json'), 'w'))


if __name__ == '__main__':
    main()
