"""The wheel you see can follow the hands exactly while the game gets the response curve."""
import unittest

import controls
import input_map
import launcher
import panel_ui
import web_views


class TheSetting(unittest.TestCase):
    def test_on_by_default_and_validated(self):
        self.assertIs(launcher.DEFAULTS['visual_linear'], True)
        good = dict(launcher.DEFAULTS)
        launcher.validate(dict(good))
        with self.assertRaises(ValueError):
            launcher.validate({**good, 'visual_linear': 'yes'})

    def test_the_bridge_is_told_only_when_it_is_off(self):
        self.assertNotIn('--visual-curved', launcher.command(dict(launcher.DEFAULTS), 'stop.flag'))
        self.assertIn('--visual-curved', launcher.command({**launcher.DEFAULTS, 'visual_linear': False}, 'stop.flag'))

    def test_the_pages_and_profiles_carry_it(self):
        self.assertIn('visual_linear', panel_ui.SETTING_KEYS)
        self.assertIn('visual_linear', panel_ui.BOOL_KEYS)
        self.assertIn('visual_linear', web_views.SETTING_KEYS)
        self.assertIn('visual_linear', input_map.PROFILE_SETTINGS)
        self.assertEqual(panel_ui.reduce({'visual_linear': True}, 'set:visual_linear:0'), {'visual_linear': False})


class TheCurve(unittest.TestCase):
    def test_a_curve_still_bends_what_the_game_gets(self):
        # what the bridge does with the forces on: the dead zone first, then the curve
        hands = 0.5
        after_deadzone = (hands - .03) / (1 - .03)
        self.assertAlmostEqual(controls.shape(after_deadzone, 'sharp'), controls.response(hands, .03, 'sharp'))
        self.assertNotAlmostEqual(controls.shape(after_deadzone, 'sharp'), after_deadzone)

    def test_the_steering_keeps_the_raw_hand_position(self):
        steering = controls.Steering(curve='sharp', deadzone=.03)
        steering.raw = .5
        self.assertEqual(steering.raw, .5)


if __name__ == '__main__':
    unittest.main()
