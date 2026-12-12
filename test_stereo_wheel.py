import math
import unittest

import launcher
import panel_ui
import stereo_wheel as sw


def unit(v):
    n = math.sqrt(sw.dot(v, v))
    return [x / n for x in v]


class BillboardTests(unittest.TestCase):
    def test_frame_is_orthonormal_right_handed_and_level(self):
        for head in ([0, 0, 1], [1, .5, .5], [0, 1, .2], [-.5, -.4, .8], [.3, -1, 0]):
            r, u, n, keep = sw.billboard_frame((0, 0, 0), head)
            for a, b in ((r, u), (r, n), (u, n)):
                self.assertAlmostEqual(sw.dot(a, b), 0, places=9)
            for v in (r, u, n):
                self.assertAlmostEqual(sw.dot(v, v), 1, places=9)
            self.assertAlmostEqual(sw.dot(sw.cross(r, u), n), 1, places=9)
            self.assertAlmostEqual(r[1], 0, places=9)                      # no roll: the sides stay level with the horizon
            self.assertGreater(sw.dot(n, unit(head)), .999)                # and it faces the head

    def test_straight_above_keeps_the_previous_sides(self):
        r, u, n, keep = sw.billboard_frame((0, 0, 0), (0, 1.0, 0.0), last_right=(0, 0, -1))
        self.assertEqual(r, [0, 0, -1])
        self.assertIsNone(sw.billboard_frame((1, 1, 1), (1, 1, 1.01)))      # head on the centre: nothing sensible to face

    def test_eye_in_window_coordinates(self):
        frame = ([1, 0, 0], [0, 1, 0], [0, 0, 1])
        self.assertEqual(sw.to_window((.1, .2, .7), (0, 0, 0), frame), (.1, .2, .7))
        turned = ([0, 0, -1], [0, 1, 0], [1, 0, 0])                         # window turned to face a viewer standing on +X
        x, y, z = sw.to_window((.7, .2, 0), (0, 0, 0), turned)
        self.assertAlmostEqual(z, .7)
        self.assertAlmostEqual(y, .2)
        self.assertAlmostEqual(x, 0)

    def test_the_wheel_keeps_its_direction_in_the_room(self):
        axes = ([1, 0, 0], [0, 1, 0], [0, 0, 1])
        m = sw.orientation(axes, ([1, 0, 0], [0, 1, 0], [0, 0, 1]))
        self.assertEqual(m, [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1])
        turned = ([0, 0, -1], [0, 1, 0], [1, 0, 0])
        m = sw.orientation(axes, turned)          # the wheel's face (+Z) seen by a viewer on +X is edge-on to the window
        face = m[8:11]
        self.assertAlmostEqual(face[2], 0)

    def test_window_corners_land_on_the_picture_edges(self):
        for eye in ((0, 0, .7), (.2, -.1, .5), (-.3, .25, 1.2)):
            m = sw.off_axis(eye, .4, .4)
            for x, y in ((-.4, -.4), (.4, -.4), (-.4, .4), (.4, .4)):
                v = [x, y, 0, 1]
                clip = [sum(m[c * 4 + r] * v[c] for c in range(4)) for r in range(4)]
                self.assertAlmostEqual(abs(clip[0] / clip[3]), 1, places=6)
                self.assertAlmostEqual(abs(clip[1] / clip[3]), 1, places=6)

    def test_window_is_big_enough_for_the_wheel(self):
        self.assertGreaterEqual(sw.window_size(.4), .4 * 1.09)

    def test_window_grows_with_how_far_the_model_reaches_and_stays_within_limits(self):
        flat, deep, absurd = sw.window_size(.3, .5), sw.window_size(.3, .65), sw.window_size(.3, 50)
        self.assertGreater(deep, flat)
        self.assertGreaterEqual(flat, .3 * sw.MIN_WINDOW)
        self.assertAlmostEqual(absurd, .3 * sw.MAX_WINDOW)
        self.assertGreater(sw.window_size(.3, .5), sw.window_size(.3, .1))       # never below the minimum for tiny models


class SettingTests(unittest.TestCase):
    def test_3d_setting_defaults_off_and_reaches_the_bridge_only_with_a_model(self):
        s = launcher.validate(dict(launcher.DEFAULTS))
        self.assertFalse(s['wheel_3d'])
        self.assertNotIn('--wheel-3d', launcher.command(s, 'stop'))
        s.update(wheel_3d=True)
        self.assertNotIn('--wheel-3d', launcher.command(launcher.validate(s), 'stop'))      # nothing to show in 3D yet
        s.update(wheel_model=r'C:\m\wheel.glb')
        self.assertIn('--wheel-3d', launcher.command(launcher.validate(s), 'stop'))
        with self.assertRaises(ValueError):
            launcher.validate({**launcher.DEFAULTS, 'wheel_3d': 'yes'})

    def test_panel_toggle(self):
        self.assertEqual(panel_ui.reduce(dict(launcher.DEFAULTS), 'tog:wheel_3d'), {'wheel_3d': True})
        self.assertTrue(panel_ui.is_valid_action('tog:wheel_3d'))


if __name__ == '__main__':
    unittest.main()


class ShadingDirectionTests(unittest.TestCase):
    def test_light_stays_in_the_room_while_the_wheel_turns(self):
        import math
        turned = sw.mat_mul(sw.rotate_z(90.0), sw.scale(0.4))
        light, view = sw.model_directions(turned)
        unturned_light, _ = sw.model_directions(sw.scale(0.4))
        self.assertAlmostEqual(math.hypot(*light[:2]), math.hypot(*unturned_light[:2]), places=5)
        self.assertNotAlmostEqual(light[0], unturned_light[0], places=3)      # the light moved in the model's axes
        self.assertAlmostEqual(view[2], 1.0, places=5)                         # facing the viewer is still the model's front
