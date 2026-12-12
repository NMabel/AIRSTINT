import unittest

import controls
import panel_ui
import web_ui
from test_slipstream_ui import model


class CustomCurveTests(unittest.TestCase):
    def test_a_straight_set_of_handles_is_a_straight_line(self):
        for x in (0, .1, .25, .5, .73, 1):
            self.assertAlmostEqual(controls.custom_shape(x, controls.CURVE_DEFAULT), x, places=2)

    def test_the_curve_runs_corner_to_corner_and_never_turns_back_wherever_the_handles_go(self):
        import itertools
        corners = (0., .3, 1.)
        for points in itertools.product(corners, repeat=4):
            self.assertEqual((controls.custom_shape(0, points), controls.custom_shape(1, points)), (0.0, 1.0))
            samples = [controls.custom_shape(i / 200, points) for i in range(201)]
            self.assertTrue(all(b >= a - 1e-9 for a, b in zip(samples, samples[1:])), points)
            self.assertTrue(all(0.0 <= v <= 1.0 for v in samples))

    def test_the_handles_bend_the_curve_the_way_they_look(self):
        soft = (.5, 0., 1., 1.)                      # first handle flat along the bottom: the centre is gentle
        sharp = (0., .5, .5, 1.)                     # first handle straight up: the centre is quick
        self.assertLess(controls.custom_shape(.25, soft), .25)
        self.assertGreater(controls.custom_shape(.25, sharp), .25)

    def test_left_is_the_mirror_of_right_and_the_dead_zone_still_comes_first(self):
        points = (.1, .3, .6, .85)
        for h in (.2, .5, .9):
            self.assertAlmostEqual(controls.response(-h, .05, 'custom', points), -controls.response(h, .05, 'custom', points))
        self.assertEqual(controls.response(.04, .05, 'custom', points), 0.0)
        self.assertAlmostEqual(controls.response(1.0, .05, 'custom', points), 1.0)

    def test_points_are_held_inside_the_box_and_bad_text_is_refused(self):
        self.assertEqual(controls.clean_points('0.5,-1,2,0.7'), (.5, 0., 1., .7))
        self.assertEqual(controls.clean_points(None), controls.CURVE_DEFAULT)
        for bad in ('1,2,3', 'a,b,c,d', 'nan,0,0,0', '1,2,3,4,5'):
            with self.assertRaises(ValueError):
                controls.clean_points(bad)

    def test_the_ready_made_curves_are_unchanged_and_the_page_presets_fit_them(self):
        self.assertAlmostEqual(controls.response(.5, 0., 'soft'), .5 ** 1.7)
        self.assertAlmostEqual(controls.response(.5, 0., 'sharp'), .5 ** .65)
        self.assertEqual(controls.response(.5, 0., 'linear'), .5)
        for pts, power in (((.477, .04, .994, 1.), 1.7), ((0., .064, .092, .411), .65)):      # what Custom starts from, as web/feel.js PRESETS
            for x in (.1, .25, .5, .75, .9):
                self.assertAlmostEqual(controls.custom_shape(x, pts), x ** power, delta=.03)

    def test_steering_uses_the_custom_curve(self):
        s = controls.Steering(curve='custom', points='0.5,0,1,1')
        self.assertEqual(s.points, (.5, 0., 1., 1.))
        self.assertLess(controls.response(.5, s.deadzone, s.curve, s.points), .5)


class CustomCurveSettingTests(unittest.TestCase):
    def test_the_panel_action_sets_and_cleans_the_heights(self):
        settings = model('feel')['s']
        self.assertEqual(panel_ui.reduce(settings, 'set:curve_points:0.1,0.3,0.6,0.9'), {'curve_points': '0.1,0.3,0.6,0.9'})
        self.assertEqual(panel_ui.reduce(settings, 'set:curve_points:0.9,-0.1,5,0.7')['curve_points'], '0.9,0,1,0.7')
        self.assertEqual(panel_ui.reduce(settings, 'set:curve_points:nonsense'), {})
        self.assertEqual(panel_ui.reduce(settings, 'set:steer_curve:custom'), {'steer_curve': 'custom'})
        self.assertTrue(panel_ui.is_valid_action('set:curve_points:0.1,0.3,0.6,0.9'))
        self.assertFalse(panel_ui.is_valid_action('set:curve_points:1,2'))

    def test_a_profile_and_compare_keep_the_custom_curve_with_the_feel(self):
        self.assertIn('curve_points', panel_ui.FEEL_KEYS)
        import input_map
        self.assertIn('curve_points', input_map.PROFILE_SETTINGS)

    def test_the_page_may_send_it_and_is_told_the_curve(self):
        self.assertTrue(web_ui.valid_action('set:curve_points:0.1,0.3,0.6,0.9'))
        m = model('feel')
        m['s'].update(steer_curve='custom', curve_points='0.5,0,1,1')
        feel = web_ui.snapshot(m, {})['feel']
        self.assertEqual(feel['points'], [.5, 0., 1., 1.])
        self.assertEqual(len(feel['now']), 121)
        self.assertLess(feel['now'][90], controls.response(.5, m['s']['deadzone'], 'linear'))


if __name__ == '__main__':
    unittest.main()
