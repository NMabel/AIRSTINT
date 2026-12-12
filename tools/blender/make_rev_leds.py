"""Adds a numbered row of RPM (rev) lights to the open Blender scene, named the way AIRSTINT looks for them.

Run it in Blender (Scripting tab > Open > make_rev_leds.py > Run Script), or headless:

    blender -b wheel.blend --python make_rev_leds.py

Then move the row to where the lights sit on your wheel (select the empty "Rev LEDs", move and rotate it: the lights follow), and
export a .glb as usual. Nothing else is needed: the names are the whole rule (docs/wheel-model-naming.md).

Environment variables (all optional):
    LED_COUNT   how many lights (default 10)
    LED_WIDTH   the width of the whole row in metres (default 0.09)
    LED_SIZE    the width of one light in metres (default 0.006)
    LED_SAVE    1 to save the .blend after (headless runs)

The lights come on in number order as the revs rise, so number 1 is the one that lights first. The colours go green, yellow, red, and
the colour of each material is the colour AIRSTINT shows when that light is lit: change a material's Base Color to change it.
"""
import os

import bpy

COUNT = max(1, int(os.environ.get('LED_COUNT', 10)))
WIDTH = float(os.environ.get('LED_WIDTH', 0.09))
SIZE = float(os.environ.get('LED_SIZE', 0.006))
# the first share of the row is green, the middle yellow, the last red (as on a real wheel)
GREEN, YELLOW, RED = (0.10, 0.85, 0.20, 1.0), (1.00, 0.75, 0.05, 1.0), (0.95, 0.10, 0.08, 1.0)


def colour(position, count):
    share = position / max(1, count - 1)
    return GREEN if share < 0.4 else YELLOW if share < 0.75 else RED


def material(name, rgba):
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get('Principled BSDF')
    if bsdf:
        bsdf.inputs['Base Color'].default_value = rgba
        for key in ('Emission Color', 'Emission'):
            if key in bsdf.inputs:
                bsdf.inputs[key].default_value = rgba
                break
        if 'Emission Strength' in bsdf.inputs:
            bsdf.inputs['Emission Strength'].default_value = 1.0
    mat.diffuse_color = rgba
    return mat


def main():
    for old in [o for o in bpy.data.objects if o.name.startswith('Rev LED') or o.name == 'Rev LEDs']:
        bpy.data.objects.remove(old, do_unlink=True)                       # running it again replaces the row
    parent = bpy.data.objects.new('Rev LEDs', None)
    bpy.context.collection.objects.link(parent)
    step = WIDTH / max(1, COUNT - 1) if COUNT > 1 else 0.0
    for i in range(COUNT):
        bpy.ops.mesh.primitive_cylinder_add(vertices=24, radius=SIZE / 2, depth=SIZE * 0.35, location=(-WIDTH / 2 + i * step if COUNT > 1 else 0.0, 0.0, 0.0), rotation=(1.5708, 0, 0))
        led = bpy.context.active_object
        led.name = f'Rev LED {i + 1:02d}'                                   # THE RULE: Rev + LED + its number, first light first
        led.data.name = led.name
        led.data.materials.clear()
        led.data.materials.append(material(f'{led.name} material', colour(i, COUNT)))
        led.parent = parent
        led.matrix_parent_inverse = parent.matrix_world.inverted()
        bpy.ops.object.shade_smooth()
    print(f'Added {COUNT} rev lights, "Rev LED 01" to "Rev LED {COUNT:02d}", under the empty "Rev LEDs". Move that empty to put the row on the wheel.')
    if os.environ.get('LED_SAVE') == '1' and bpy.data.filepath:
        bpy.ops.wm.save_mainfile()


main()
