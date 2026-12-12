import os
import tempfile
import unittest

os.environ['AIRSTINT_NO_PICTURES'] = '1'                  # tests never draw from the real Steam install unless they say so

from PIL import Image

import carbon_dashboard
import controller_outline as co
import test_assign_page as tap

MINI = '''<svg viewBox="0 0 376 545.1"><style>.st0{fill:none;stroke:#FEFEFE;stroke-width:0.4252;}.st1{fill:none;stroke:#FFFFFF;stroke-width:1.5;}</style>
<g><line class="st0" x1="10" y1="10" x2="110" y2="10"/></g>
<g><path class="st1" d="M20,50c10,0,20,10,30,10s20-10,30-10l0,40z"/></g>
<polyline class="st0" points="200,200 250,220 300,200"/></svg>'''


def outlines_for_test():
    return {side: {'image': Image.new('RGBA', (co.OUT_WIDTH, round(co.OUT_WIDTH * co.HEIGHT / co.WIDTH)), (200, 210, 220, 60)), 'scale': co.OUT_WIDTH / co.WIDTH, 'size': (co.OUT_WIDTH, 590)}
            for side in ('left', 'right')}


class DrawingTests(unittest.TestCase):
    def test_paths_are_read_with_absolute_and_relative_curves_and_closing(self):
        lines = co.path_points('M20,50c10,0,20,10,30,10s20-10,30-10l0,40z')
        self.assertEqual(len(lines), 1)
        line = lines[0]
        self.assertEqual(line[0], (20.0, 50.0))
        self.assertAlmostEqual(line[14][0], 50.0)                               # the first curve ends 30 right of and 10 below its start
        self.assertAlmostEqual(line[14][1], 60.0)
        self.assertAlmostEqual(line[28][0], 80.0)                               # the smooth curve that follows ends 30 further on
        self.assertEqual(line[-1], (20.0, 50.0))                                # z closes it
        with self.assertRaises(ValueError):
            co.path_points('M0,0 A5,5 0 0 1 10,10')

    def test_lines_paths_and_polylines_are_all_collected_with_their_widths(self):
        found = co.strokes(MINI)
        self.assertEqual(len(found), 3)
        widths = sorted(w for w, _ in found)
        self.assertEqual(widths, [0.4252, 0.4252, 1.5])

    def test_the_lines_draw_into_a_transparent_picture(self):
        image = co.draw(MINI, width=188)
        self.assertEqual(image.size, (188, round(545.1 * 188 / 376)))
        alpha = image.getchannel('A')
        self.assertGreater(alpha.getbbox()[2], 40)
        self.assertEqual(alpha.getpixel((187, 270)), 0)                         # away from any line: transparent

    def test_the_drawing_is_kept_and_redrawn_only_when_the_file_changes(self):
        with tempfile.TemporaryDirectory() as folder, tempfile.TemporaryDirectory() as cache:
            path = os.path.join(folder, 'indexcontroller_left.svg')
            with open(path, 'w') as handle:
                handle.write(MINI)
            first = co.load_or_draw('left', path, cache)
            self.assertTrue(os.path.exists(os.path.join(cache, 'outline-left.png')))
            marker = os.path.getmtime(os.path.join(cache, 'outline-left.png'))
            second = co.load_or_draw('left', path, cache)
            self.assertEqual(os.path.getmtime(os.path.join(cache, 'outline-left.png')), marker)      # the second came from the cache
            self.assertEqual(second['image'].size, first['image'].size)
            with open(path, 'w') as handle:
                handle.write(MINI + '\n<!-- more -->')
            co.load_or_draw('left', path, cache)
            self.assertGreaterEqual(os.path.getmtime(os.path.join(cache, 'outline-left.png')), marker)

    def test_without_steam_there_is_simply_no_drawing(self):
        outlines = co.Outlines(roots=[])
        self.assertIsNone(outlines.get())                                       # the test switch is on: nothing starts
        outlines._make()
        self.assertIsNone(outlines._value)
        self.assertIn('not found', outlines.error)

    def test_steams_own_drawings_draw_when_it_has_them(self):
        paths = {side: co.svg_path(side) for side in ('left', 'right')}
        if not all(paths.values()):
            self.skipTest('SteamVR controller drawings not installed')
        for side, path in paths.items():
            with open(path, encoding='utf-8', errors='replace') as handle:
                image = co.draw(handle.read(), width=300)
            self.assertGreater(image.getchannel('A').getbbox()[2], 250)


class RegionTests(unittest.TestCase):
    def test_a_point_is_in_a_rotated_ellipse_or_a_polygon_only_when_it_really_is(self):
        ellipse = ('ellipse', 100.0, 100.0, 40.0, 10.0, 45.0)
        self.assertTrue(inside := co.inside(ellipse, 100, 100))
        self.assertTrue(co.inside(ellipse, 120, 120))                           # along the tilted long axis
        self.assertFalse(co.inside(ellipse, 120, 80))                           # the same distance across it
        triangle = ('poly', [(0, 0), (10, 0), (0, 10)])
        self.assertTrue(co.inside(triangle, 2, 2))
        self.assertFalse(co.inside(triangle, 8, 8))

    def test_the_right_hand_is_the_mirror_of_the_left(self):
        left, right = co.region('left', 'pad'), co.region('right', 'pad')
        self.assertAlmostEqual(left[1] + right[1], co.WIDTH)
        self.assertEqual(left[5], -right[5])
        grip_l, grip_r = co.region('left', 'grip'), co.region('right', 'grip')
        self.assertEqual([(co.WIDTH - x, y) for x, y in grip_l[1]], grip_r[1])
        self.assertAlmostEqual(co.anchor('left', 'slide')[0] + co.anchor('right', 'slide')[0], co.WIDTH)

    def test_every_part_and_pill_has_a_place_inside_the_drawing(self):
        for side in ('left', 'right'):
            for part in co.REGIONS:
                for x, y in co.outline_polygon(co.region(side, part)):
                    self.assertTrue(0 <= x <= co.WIDTH and 0 <= y <= co.HEIGHT, (side, part, x, y))
            for part in co.PILLS:
                x, y = co.pill(side, part)
                self.assertTrue(30 <= x <= co.WIDTH - 30 and 15 <= y <= co.HEIGHT - 15, (side, part))


class PanelTests(unittest.TestCase):
    def setUp(self):
        self.tc = tap.PageDrawingTests()

    def model(self, **ui):
        m = self.tc.model(**ui)
        m['assign']['outlines'] = outlines_for_test()
        return m

    def test_every_group_of_both_controllers_can_be_clicked_and_the_shapes_travel_with_the_hits(self):
        for side in ('left', 'right'):                                     # the window shows one controller at a time: the Hand switch picks it
            _, hits = carbon_dashboard.render_panel(self.model(wsel='x', slot='press', hand=side))
            actions = {h[4] for h in hits}
            for group in ('a', 'b', 'trigger', 'stick', 'pad', 'slide', 'grip'):
                self.assertIn(f'asg:g:{side}_{group}', actions, (side, group))
            shaped = {h[4] for h in hits if len(h) == 6}
            self.assertEqual(shaped, {f'asg:g:{side}_{g}' for g in ('a', 'b', 'trigger', 'stick', 'pad', 'grip')})
            plain = {h[4] for h in carbon_dashboard.render_panel(self.tc.model(wsel='x', slot='press', hand=side))[1]}
            self.assertLessEqual({a for a in plain if a.startswith('asg:g:')}, {a for a in actions if a.startswith('asg:g:')})       # the drawn outline adds the finger pills

    def test_the_pointer_only_counts_inside_the_shape_not_the_box_around_it(self):
        _, hits = carbon_dashboard.render_panel(self.model(hand='left'))
        pad = next(h for h in hits if h[4] == 'asg:g:left_pad')
        x1, y1, x2, y2, _, shape = pad
        cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
        self.assertEqual(carbon_dashboard.button_at(cx, cy, hits, flip=False), 'asg:g:left_pad')
        corner = (x1 + 1, y1 + 1)                                                 # inside the box, outside the tilted oval
        self.assertNotEqual(carbon_dashboard.button_at(*corner, hits, flip=False), 'asg:g:left_pad')

    def test_a_small_part_wins_over_the_bigger_one_it_overlaps(self):
        _, hits = carbon_dashboard.render_panel(self.model(hand='left'))
        a = next(h for h in hits if h[4] == 'asg:g:left_a')
        self.assertEqual(carbon_dashboard.button_at((a[0] + a[2]) / 2, (a[1] + a[3]) / 2, hits, flip=False), 'asg:g:left_a')

    def test_hovering_and_every_state_draw_without_trouble_and_stay_inside_the_panel(self):
        for ui, hover in (({}, 'asg:g:left_pad'), (dict(wsel='x', slot='press'), 'asg:g:right_grip'), (dict(wsel='x', slot='press', ing='right_pad'), 'asg:g:right_curl'),
                          (dict(picking='shift'), 'asg:g:left_stick')):
            m = self.model(**ui)
            m['hovered'] = hover
            image, hits = carbon_dashboard.render_panel(m)
            self.assertEqual(image.size, (carbon_dashboard.WIDTH, carbon_dashboard.HEIGHT))
            for hit in hits:
                self.assertTrue(0 <= hit[0] <= hit[2] <= carbon_dashboard.WIDTH and 0 <= hit[1] <= hit[3] <= carbon_dashboard.HEIGHT, hit)

    def test_hovering_a_part_changes_the_picture(self):
        plain, _ = carbon_dashboard.render_panel(self.model())
        m = self.model(hand='left')
        m['hovered'] = 'asg:g:left_pad'
        lit, _ = carbon_dashboard.render_panel(m)
        self.assertNotEqual(carbon_dashboard.render_panel(self.model(hand='left'))[0].tobytes(), lit.tobytes())



class FindingRegionsTests(unittest.TestCase):
    def test_a_fill_stops_at_lines_and_reports_a_leak(self):
        width, height = 20, 20
        barrier = bytearray(width * height)
        for i in range(5, 15):                                   # a square ring, 10 x 10
            for x, y in ((i, 5), (i, 14), (5, i), (14, i)):
                barrier[y * width + x] = 255
        inner = co._fill(bytes(barrier), width, height, (10, 10), 1000)
        self.assertEqual(sum(1 for v in inner if v), 8 * 8)
        self.assertIsNone(co._fill(bytes(barrier), width, height, (1, 1), 50))       # outside the ring it spreads: too big, so it is dropped

    def test_the_outline_of_a_blob_comes_back_as_its_edge_and_simplifies_to_few_points(self):
        width, height = 40, 40
        mask = bytearray(width * height)
        for y in range(10, 30):
            for x in range(10, 30):
                if (x - 20) ** 2 + (y - 20) ** 2 <= 81:
                    mask[y * width + x] = 255
        edge = co._outer_boundary(bytes(mask), width, height)
        self.assertGreater(len(edge), 30)
        simple = co._simplify_closed([(float(x), float(y)) for x, y in edge], 0.5)
        self.assertLess(len(simple), len(edge) / 2)
        xs, ys = [p[0] for p in simple], [p[1] for p in simple]
        self.assertAlmostEqual((min(xs) + max(xs)) / 2, 20, delta=1.5)
        self.assertAlmostEqual(max(ys) - min(ys), 18, delta=2.5)

    def test_a_part_takes_the_shape_the_drawings_own_lines_enclose(self):
        # a 30 x 20 rounded box drawn where the left hand's pad guide is, with a smaller one inside it
        box = lambda x1, y1, x2, y2: f'<polyline class="st1" points="{x1},{y1} {x2},{y1} {x2},{y2} {x1},{y2} {x1},{y1}"/>'
        svg = '<svg viewBox="0 0 376 545.1"><style>.st1{fill:none;stroke:#FFF;stroke-width:1.5;}</style>' + box(262, 124, 292, 144) + '</svg>'
        found = co.region_polygons(svg, 'left', ['pad'])
        self.assertEqual(found['pad'][0], 'poly')
        xs, ys = [p[0] for p in found['pad'][1]], [p[1] for p in found['pad'][1]]
        self.assertAlmostEqual(min(xs), 263, delta=2.5)
        self.assertAlmostEqual(max(xs), 291, delta=2.5)
        self.assertAlmostEqual(min(ys), 125, delta=2.5)
        self.assertAlmostEqual(max(ys), 143, delta=2.5)

    def test_a_part_with_nothing_enclosing_it_keeps_its_rough_guide(self):
        found = co.region_polygons('<svg viewBox="0 0 376 545.1"></svg>', 'left', ['pad'])
        self.assertEqual(found['pad'], co.region('left', 'pad'))

    def test_a_part_missing_on_one_hand_takes_the_other_hands_shape_mirrored(self):
        poly = ('poly', [(250.0, 100.0), (270.0, 100.0), (260.0, 120.0)])
        filled = co.fill_gaps({'left': {'pad': poly}, 'right': {}})
        self.assertEqual(filled['right']['pad'], ('poly', [(co.WIDTH - x, y) for x, y in poly[1]]))
        self.assertEqual(filled['left']['pad'], poly)
        guide_only = co.fill_gaps({'left': {'pad': co.region('left', 'pad')}, 'right': {'pad': co.region('right', 'pad')}})
        self.assertEqual(guide_only['left']['pad'][0], 'ellipse')                # neither found: the guides stay


class DrawnFromFoundShapesTests(unittest.TestCase):
    def test_the_panel_uses_the_found_shape_for_what_it_draws_and_what_it_hits(self):
        tc = tap.PageDrawingTests()
        m = tc.model(hand='left')
        out = outlines_for_test()
        triangle = ('poly', [(250.0, 100.0), (290.0, 100.0), (270.0, 130.0)])
        out['left']['regions'] = {'pad': triangle}
        m['assign']['outlines'] = out
        _, hits = carbon_dashboard.render_panel(m)
        pad = next(h for h in hits if h[4] == 'asg:g:left_pad')
        k = 235 / co.WIDTH                                                     # the Assign page draws the controller 235 px across at (794, 412)
        ox, oy = 794, 412
        self.assertEqual(len(pad[5][1]), 3)
        self.assertAlmostEqual(pad[5][1][0][0], ox + 250.0 * k, delta=0.2)
        self.assertEqual(carbon_dashboard.button_at(ox + 270 * k, oy + 112 * k, hits, flip=False), 'asg:g:left_pad')
        self.assertNotEqual(carbon_dashboard.button_at(ox + 252 * k, oy + 128 * k, hits, flip=False), 'asg:g:left_pad')       # a corner of the guide the triangle does not have


if __name__ == '__main__':
    unittest.main()
