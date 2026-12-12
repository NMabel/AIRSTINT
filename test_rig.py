import json
import os
import tempfile
import unittest
from array import array

import mesh_import as mi
import rig


def part(node, pivot=(0.0, 0.0, 0.0)):
    return mi.Part(array('f', [0, 0, 0, 1, 0, 0, 0, 1, 0]), array('f', [0, 0, 1] * 3), array('f', [0] * 6), array('I', [0, 1, 2]),
                   name='Cube.001', node=node, pivot=pivot)


def wheel():
    return mi.Mesh([part('Rim | grip'), part('Left X | bezel', (-.2, .1, .1)), part('Left X | cap', (-.2, .1, .11)), part('Left X | mark', (-.2, .1, .12)),
                    part('Right paddle | shift', (.1, 0, -.03)), part('Right paddle | mount', (.1, 0, -.03)), part('Right paddle | legend', (.1, 0, -.03)),
                    part('Left rotary encoder | knurled body'), part('Left rotary encoder | flute 01'), part('Left encoder | face insert'),
                    part('Rev LED 02', (-.02, .2, .1)), part('Rev LED 01', (-.04, .2, .1)), part('Rev LED 03', (0, .2, .1)),
                    part('Status LED | lens'), part('Status LED | surround')])


class ScanTests(unittest.TestCase):
    def setUp(self):
        self.rig = rig.scan(wheel())
        self.by_id = {c['id']: c for c in self.rig['controls']}

    def test_groups_the_objects_of_each_control(self):
        self.assertEqual(set(self.by_id), {'left_x', 'right_paddle', 'left_encoder', 'rev_led_01', 'rev_led_02', 'rev_led_03', 'status_led'})
        self.assertEqual(self.by_id['left_x']['kind'], 'button')
        self.assertEqual(len(self.by_id['left_x']['parts']), 2)          # cap and its printed mark move together
        self.assertEqual(len(self.by_id['left_x']['static']), 1)         # the bezel stays
        self.assertEqual(self.by_id['right_paddle']['kind'], 'paddle')
        self.assertEqual(len(self.by_id['right_paddle']['parts']), 2)    # blade and legend
        self.assertEqual(self.by_id['left_encoder']['kind'], 'encoder')
        self.assertEqual(len(self.by_id['left_encoder']['parts']), 2)
        self.assertEqual(self.rig['unmatched'], 1)                        # only the rim

    def test_rev_lights_light_in_order(self):
        self.assertEqual([self.by_id[f'rev_led_0{n}']['fraction'] for n in (1, 2, 3)], [1 / 3, 2 / 3, 1.0])

    def test_names_can_use_underscores_and_short_sides(self):
        mesh = mi.Mesh([part('R_BTN_cap'), part('R_BTN.bezel')])
        self.assertEqual({c['id'] for c in rig.scan(mesh)['controls']}, {'right_btn'})

    def test_a_model_without_the_convention_just_has_no_controls(self):
        mesh = mi.Mesh([part('Cube.001'), part('Cylinder'), part('')])
        self.assertEqual(rig.scan(mesh)['controls'], [])
        self.assertEqual(rig.summary(rig.scan(mesh)), 'no controls found')

    def test_summary_counts_by_kind(self):
        self.assertIn('1 button', rig.summary(self.rig))
        self.assertIn('3 rev leds', rig.summary(self.rig))


class CacheTests(unittest.TestCase):
    def test_stored_once_and_hand_edits_survive(self):
        with tempfile.TemporaryDirectory() as folder:
            model = os.path.join(folder, 'w.glb')
            open(model, 'wb').write(b'x')
            cache = os.path.join(folder, 'cache')
            first = rig.load_or_scan(model, wheel(), cache)
            files = os.listdir(cache)
            self.assertEqual(len(files), 1)
            path = os.path.join(cache, files[0])
            data = json.load(open(path))
            data['overrides'] = {'left_x': {'motion': {'travel_mm': 3.0}}, 'right_paddle': {'disabled': True}}
            json.dump(data, open(path, 'w'))
            second = rig.load_or_scan(model, wheel(), cache)
            by_id = {c['id']: c for c in second['controls']}
            self.assertEqual(by_id['left_x']['motion']['travel_mm'], 3.0)
            self.assertNotIn('right_paddle', by_id)
            self.assertEqual(len(second['controls']), len(first['controls']) - 1)

    def test_broken_cache_is_replaced_and_no_cache_dir_is_fine(self):
        with tempfile.TemporaryDirectory() as folder:
            model = os.path.join(folder, 'w.glb')
            open(model, 'wb').write(b'x')
            cache = os.path.join(folder, 'cache')
            os.makedirs(cache)
            open(os.path.join(cache, rig.cache_key(model) + '.json'), 'w').write('{not json')
            self.assertEqual(len(rig.load_or_scan(model, wheel(), cache)['controls']), 7)
        self.assertEqual(len(rig.load_or_scan('w.glb', wheel(), None)['controls']), 7)


class FitKeepsNamesTests(unittest.TestCase):
    def test_fit_carries_node_names_and_moves_the_pivots_with_the_wheel(self):
        mesh = mi.Mesh([mi.Part(array('f', [-1, -1, 0, 1, -1, 0, 0, 1, 0]), array('f', [0, 0, 1] * 3), array('f', [0] * 6), array('I', [0, 1, 2]),
                                node='Left X | cap', pivot=(1.0, -1.0, 0.0))])
        fitted = mi.fit(mesh)
        part = fitted.parts[0]
        self.assertEqual(part.node, 'Left X | cap')
        self.assertAlmostEqual(part.pivot[0], .5)           # the same corner of the same triangle, after centring and scaling to width 1
        self.assertAlmostEqual(part.pivot[1], -.5)


class SpinAxisTests(unittest.TestCase):
    """A knob turns about the direction it is round about, wherever it points."""

    class Shape:
        def __init__(self, points): self.positions = [v for p in points for v in p]

    def cylinder(self, axis, radius=0.05, length=0.05, centre=(0.2, -0.1, 0.03)):
        import math
        n = math.sqrt(sum(v * v for v in axis)); a = [v / n for v in axis]
        h = (1, 0, 0) if abs(a[0]) < 0.9 else (0, 1, 0)
        u = [a[1] * h[2] - a[2] * h[1], a[2] * h[0] - a[0] * h[2], a[0] * h[1] - a[1] * h[0]]
        m = math.sqrt(sum(v * v for v in u)); u = [v / m for v in u]
        w = [a[1] * u[2] - a[2] * u[1], a[2] * u[0] - a[0] * u[2], a[0] * u[1] - a[1] * u[0]]
        points = []
        for ring in range(9):
            t = (ring / 8 - 0.5) * length
            for k in range(48):
                ang = k / 48 * 2 * math.pi
                r = radius * (1.0 if k % 2 else 0.96)            # knurling
                points.append(tuple(centre[i] + a[i] * t + (u[i] * math.cos(ang) + w[i] * math.sin(ang)) * r for i in range(3)))
        return self.Shape(points), a

    def test_a_tilted_knob_turns_about_its_own_axis(self):
        shape, axis = self.cylinder((-0.85, -0.53, 0.0))
        found = rig.spin_axis([shape])
        self.assertIsNotNone(found)
        self.assertGreater(abs(sum(found['axis'][k] * axis[k] for k in range(3))), 0.995)
        for got, want in zip(found['pivot'], (0.2, -0.1, 0.03)):
            self.assertAlmostEqual(got, want, places=2)

    def test_a_square_on_knob_is_exactly_square_on(self):
        shape, _ = self.cylinder((0.02, -0.03, 1.0))
        self.assertEqual(rig.spin_axis([shape])['axis'], [0.0, 0.0, 1.0])

    def test_a_shape_that_is_not_round_keeps_the_default(self):
        import itertools
        box = self.Shape([(x * 0.05, y * 0.03, z * 0.02) for x, y, z in itertools.product([i / 5 - 1 for i in range(11)], repeat=3)
                          if max(abs(x), abs(y), abs(z)) == 1])
        self.assertIsNone(rig.spin_axis([box]))
        self.assertIsNone(rig.spin_axis([self.Shape([(0, 0, 0), (1, 0, 0)])]))


if __name__ == '__main__':
    unittest.main()
