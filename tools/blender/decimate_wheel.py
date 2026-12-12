"""Make lower-polygon copies of the RS50 wheel for AIRSTINT, keeping everything the rig depends on.

Run with Blender in the background (nothing is opened or changed on screen):

    blender -b --factory-startup --python tools/blender/decimate_wheel.py -- <source.glb> <output folder> [tier ...]

Each tier writes <output folder>/<tier>/<source name>.glb (+ the part profile sidecar, so the copy behaves like the original).
The source file is only read. Object names, pivots (origins), parents, materials and the texture are kept as they are: AIRSTINT
finds the moving parts by name and shape, so a part has to keep both. Only the number of triangles changes.

How a part is reduced: flat areas are merged first (planar dissolve: free, nothing visible changes), then what is left is collapsed
edge by edge to the part's budget (Blender's Decimate, collapse), and the shading is rebuilt with sharp edges where the surface turns
by more than SHARP degrees, so round parts stay smooth and machined edges stay crisp.
"""
import json
import math
import os
import shutil
import sys

import bmesh
import bpy

SHARP = 38.0                           # degrees: a bigger turn between two faces is a crisp edge

# triangle budgets for the parts that hold almost all of the triangles (matched on the object's name); every other part
# keeps `rest` of its triangles (never fewer than `floor`)
TIERS = {
    'medium': {'hub': 16000, 'rim': 8500, 'spokes': 2600, 'encoder': 1500, 'paddle': 1000, 'rest': 0.55, 'floor': 48},
    'low':    {'hub': 4800,  'rim': 2600, 'spokes': 900,  'encoder': 450,  'paddle': 320,  'rest': 0.35, 'floor': 24},
}


def kind_of(name):
    n = name.lower()
    if 'rs wheel hub' in n:
        return 'hub'
    if 'round wheel' in n and 'metal' in n:
        return 'spokes'
    if 'round wheel' in n:
        return 'rim'
    if 'encoder' in n and 'knurled' in n:
        return 'encoder'
    if 'paddle' in n:
        return 'paddle'
    return None


def triangles(obj):
    obj.data.calc_loop_triangles()
    return len(obj.data.loop_triangles)


THIN = 0.05                            # a material under this share of a part's triangles is a detail (a light strip, a marking, a bezel ring)


def protect_thin_features(obj, limit):
    """Put the vertices of the small material areas in a vertex group called 'keep', so collapsing leaves them alone.
    Returns how many triangles they hold, or 0 (and protects nothing) if that is more than `limit`."""
    mesh = obj.data
    if len(mesh.materials) < 2:
        return 0
    mesh.calc_loop_triangles()
    counts = {}
    for tri in mesh.loop_triangles:
        counts[tri.material_index] = counts.get(tri.material_index, 0) + 1
    total = sum(counts.values()) or 1
    thin = {index for index, count in counts.items() if count / total < THIN}
    if not thin or sum(counts[i] for i in thin) > limit:
        return 0
    if 'keep' in obj.vertex_groups:
        obj.vertex_groups.remove(obj.vertex_groups['keep'])
    group = obj.vertex_groups.new(name='keep')
    members = set()
    for polygon in mesh.polygons:
        if polygon.material_index in thin:
            members.update(polygon.vertices)
    group.add(sorted(members), 1.0, 'REPLACE')
    return sum(counts[i] for i in thin)


def reduce(obj, target):
    """Bring one mesh object down to about `target` triangles."""
    bpy.context.view_layer.objects.active = obj
    for other in bpy.context.selected_objects:
        other.select_set(False)
    obj.select_set(True)
    before = triangles(obj)
    if before <= target:
        return before, before
    planar = obj.modifiers.new('planar', 'DECIMATE')
    planar.decimate_type = 'DISSOLVE'
    planar.angle_limit = math.radians(1.0)
    planar.delimit = {'MATERIAL', 'UV', 'SHARP'}
    bpy.ops.object.modifier_apply(modifier=planar.name)
    now = triangles(obj)
    if now > target:
        protected = protect_thin_features(obj, target * 0.35)
        collapse = obj.modifiers.new('collapse', 'DECIMATE')
        collapse.decimate_type = 'COLLAPSE'
        collapse.use_collapse_triangulate = True
        if protected:                                       # the ratio is of what is left to collapse, so make up for what is held back
            collapse.vertex_group = 'keep'
            collapse.invert_vertex_group = True                # the group is what is protected
            collapse.vertex_group_factor = 1.0
            movable = max(1, now - protected)
            collapse.ratio = max(0.001, min(1.0, (target - protected * 0.6) / movable))
        else:
            collapse.ratio = max(0.001, min(1.0, target / now))
        bpy.ops.object.modifier_apply(modifier=collapse.name)
    return before, triangles(obj)


def reshade(obj):
    """Smooth faces, with crisp edges only where the surface really turns."""
    mesh = obj.data
    for polygon in mesh.polygons:
        polygon.use_smooth = True
    bm = bmesh.new()
    bm.from_mesh(mesh)
    limit = math.radians(SHARP)
    for edge in bm.edges:
        if len(edge.link_faces) == 2:
            edge.smooth = edge.calc_face_angle(0.0) <= limit
        else:
            edge.smooth = False
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()


def build(source, folder, tier):
    budget = TIERS[tier]
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=source)
    rows, total_before, total_after = [], 0, 0
    for obj in list(bpy.data.objects):
        if obj.type != 'MESH':
            continue
        before = triangles(obj)
        kind = kind_of(obj.name)
        target = budget[kind] if kind else max(budget['floor'], int(before * budget['rest']))
        done_before, done_after = reduce(obj, target)
        reshade(obj)
        rows.append((obj.name, done_before, done_after))
        total_before += done_before
        total_after += triangles(obj)
    out = os.path.join(folder, tier)
    os.makedirs(out, exist_ok=True)
    name = os.path.basename(source)
    path = os.path.join(out, name)
    bpy.ops.export_scene.gltf(filepath=path, export_format='GLB', export_apply=False, export_image_format='AUTO',
                              export_texcoords=True, export_normals=True, export_materials='EXPORT', export_yup=True)
    sidecar = source + '.airstint.json'
    if os.path.isfile(sidecar):                                           # the same part profile, for the copy's own name
        with open(sidecar, encoding='utf-8') as handle:
            profile = json.load(handle)
        profile['model'] = name
        with open(path + '.airstint.json', 'w', encoding='utf-8') as handle:
            json.dump(profile, handle, indent=1)
    print(f'RESULT {tier}: {total_before} -> {total_after} triangles ({100 * total_after / max(1, total_before):.1f}%), {os.path.getsize(path) / 1e6:.2f} MB')
    for name_, a, b in sorted(rows, key=lambda r: -r[1])[:8]:
        print(f'RESULT   {a:7d} -> {b:6d}  {name_}')
    return path


if __name__ == '__main__':
    args = sys.argv[sys.argv.index('--') + 1:]
    source, folder = args[0], args[1]
    for tier in (args[2:] or list(TIERS)):
        build(source, folder, tier)
