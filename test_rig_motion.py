import unittest
from array import array

import mesh_import as mi
import rig
import rig_motion as rm
from test_rig import wheel


def point(matrix, p):
    return [sum(matrix[k * 4 + r] * (list(p) + [1.0])[k] for k in range(4)) for r in range(3)]


class TransformTests(unittest.TestCase):
    def test_rotation_keeps_the_pivot_still_and_turns_a_point_about_it(self):
        m = rm.rotation_about((0, 0, 1), 90, (1, 0, 0))
        self.assertAlmostEqual(point(m, (1, 0, 0))[0], 1.0)
        moved = point(m, (2, 0, 0))
        self.assertAlmostEqual(moved[0], 1.0)
        self.assertAlmostEqual(moved[1], 1.0)

    def test_a_button_pushes_into_the_face_by_millimetres_of_the_shown_wheel(self):
        control = {'motion': {'type': 'push', 'axis': (0, 0, -1), 'travel_mm': 3.0}, 'pivot': (0, 0, 0)}
        m = rm.part_transform(control, 1.0, 0.30)              # a 30 cm wheel: 3 mm = 0.01 of its width
        self.assertAlmostEqual(point(m, (0, 0, 0))[2], -0.01)
        self.assertTrue(rm.is_identity(rm.part_transform(control, 0.0, 0.30)))

    def test_encoder_turns_about_its_own_centre(self):
        control = {'motion': {'type': 'twist', 'axis': (0, 0, 1), 'degrees': 90.0}, 'pivot': (.5, .5, 0)}
        self.assertAlmostEqual(point(rm.part_transform(control, 1.0, .3), (.5, .5, 0))[0], .5)


class AnimatorTests(unittest.TestCase):
    def setUp(self):
        self.mesh = wheel()
        self.rig = rig.scan(self.mesh)
        self.anim = rm.Animator(self.rig)

    def test_a_pressed_button_moves_its_cap_and_mark_and_flashes_then_fades(self):
        self.anim.press('left_x', 1.0)
        for _ in range(10):
            self.anim.step(.02)
        moving = self.anim.parts(self.mesh, .3)
        cap = self.rig['controls'][[c['id'] for c in self.rig['controls']].index('left_x')]['parts']
        self.assertEqual(set(cap) & set(moving), set(cap))
        self.assertIsNotNone(moving[cap[0]][0])
        self.assertIsNotNone(moving[cap[0]][1])                 # grey glow while held
        self.anim.press('left_x', 0.0)
        for _ in range(8):
            self.anim.step(.02)
        after = self.anim.parts(self.mesh, .3)
        self.assertTrue(after[cap[0]][0] is None or rm.is_identity(after[cap[0]][0]) or cap[0] not in after)
        self.assertIn(cap[0], after)                            # back at rest but still glowing: the flash outlasts the press
        for _ in range(30):
            self.anim.step(.02)
        self.assertEqual(self.anim.parts(self.mesh, .3), {})    # and then everything is at rest

    def test_rev_lights_follow_the_revs(self):
        by_id = {c['id']: c['parts'][0] for c in self.rig['controls'] if c['kind'] == 'rev_led'}
        self.anim.rev = 0.5                                            # three lights: they come on at 1/3, 2/3 and the top
        lit = self.anim.parts(self.mesh, .3)
        self.assertIn(by_id['rev_led_01'], lit)
        self.assertNotIn(by_id['rev_led_02'], lit)
        self.anim.rev = 0.0
        self.assertEqual(self.anim.parts(self.mesh, .3), {})
        self.anim.rev = 1.0
        self.assertTrue(set(by_id.values()) <= set(self.anim.parts(self.mesh, .3)))

    def test_demo_plays_without_error_and_unknown_controls_are_ignored(self):
        self.anim.press('nope')
        for step in range(200):
            rm.demo(self.anim, step * .05)
            self.anim.step(.05)
            self.anim.parts(self.mesh, .3)

    def test_empty_rig(self):
        anim = rm.Animator(None)
        anim.step(.1)
        self.assertEqual(anim.parts(self.mesh, .3), {})


class PaddleShapeTests(unittest.TestCase):
    def test_a_curved_blade_hangs_from_its_top_and_its_bottom_swings_towards_the_driver(self):
        pts = [(.3, y / 10, -.1) for y in range(-2, 4)] + [(.3 + .01, y / 10, -.1) for y in range(-2, 4)]
        flat = []
        for x, y, z in pts:
            flat += [x, y, z]
        part = mi.Part(array('f', flat), array('f', [0, 0, 1] * len(pts)), array('f', [0] * 2 * len(pts)), array('I', [0, 1, 2]), node='Right paddle | shift')
        swing = rig._swing([part])
        self.assertAlmostEqual(swing['pivot'][1], .3)                  # top end
        control = {'motion': {'type': 'swing', 'degrees': 10.0, **swing}, 'pivot': (0, 0, 0)}
        bottom = point(rm.part_transform(control, 1.0, .3), (.3, -.2, -.1))
        self.assertGreater(bottom[2], -.1)                              # moved towards +Z

    def test_a_paddle_on_an_arm_hinges_where_the_arm_is_screwed_on_and_its_blade_comes_towards_the_driver(self):
        for side in (1, -1):
            arm = [(side * x / 100, y / 100, -.08) for x in range(13, 30) for y in (0, 6)]            # arm from near the hub outwards
            blade = [(side * x / 100, y / 100, -.12) for x in (30, 39) for y in range(-7, 19)]        # tall blade at its far end
            pts = arm + blade
            flat = [v for p in pts for v in p]
            part = mi.Part(array('f', flat), array('f', [0, 0, 1] * len(pts)), array('f', [0] * 2 * len(pts)), array('I', [0, 1, 2]), node='paddle | shift')
            swing = rig._swing([part])
            self.assertLess(abs(swing['pivot'][0]), .16)                # at the screws, not out at the blade
            self.assertAlmostEqual(swing['pivot'][2], -.08, places=3)
            control = {'motion': {'type': 'swing', 'degrees': 10.0, **swing}, 'pivot': (0, 0, 0)}
            tip = point(rm.part_transform(control, 1.0, .3), (side * .39, .05, -.12))
            self.assertGreater(tip[2], -.12 + .02)                      # the blade moved a good way towards +Z
            root = point(rm.part_transform(control, 1.0, .3), (side * .13, .03, -.08))
            self.assertAlmostEqual(root[2], -.08, delta=.005)           # the screwed end stays put


if __name__ == '__main__':
    unittest.main()


class PartMappingTests(unittest.TestCase):
    def setUp(self):
        import panel_ui
        self.panel_ui = panel_ui
        self.rig = rig.scan(wheel())
        panel_ui.set_part_choices(rig.choices(self.rig))
        self.addCleanup(panel_ui.set_part_choices, [])

    def settings(self):
        import input_sources
        return {'button_map': input_sources.default_button_map(), 'gamepad': False}

    def test_choices_list_paddles_then_buttons_then_encoders(self):
        self.assertEqual(rig.choices(self.rig), ['right_paddle', 'left_x', 'left_encoder'])

    def test_gear_shifts_default_to_their_own_side_paddle(self):
        import input_sources
        entry = input_sources.default_button_map()['shift_up']
        self.assertEqual(rig.part_for('shift_up', entry, self.rig), 'right_paddle')
        self.assertEqual(rig.part_for('shift_down', {'wheel': 6, 'gamepad': 'None'}, self.rig), '')       # no left paddle in this test wheel
        self.assertEqual(rig.part_for('button_01', {'wheel': 1, 'gamepad': 'None', 'part': 'left_x'}, self.rig), 'left_x')
        self.assertEqual(rig.part_for('button_01', {'wheel': 1, 'gamepad': 'None', 'part': 'gone'}, self.rig), '')

    def test_the_key_cycles_through_the_parts_and_back_to_none(self):
        s = self.settings()
        seen = []
        for _ in range(5):
            s['button_map'] = self.panel_ui.reduce(s, 'btn:button_01:part:1')['button_map']
            seen.append(s['button_map']['button_01']['part'])
        self.assertEqual(seen, ['right_paddle', 'left_x', 'left_encoder', '', 'right_paddle'])
        self.assertTrue(self.panel_ui.is_valid_action('btn:button_01:part:-1'))
        self.assertFalse(self.panel_ui.is_valid_action('btn:button_01:part:5'))

    def test_nothing_to_cycle_without_a_model_with_parts(self):
        self.panel_ui.set_part_choices([])
        self.assertEqual(self.panel_ui.reduce(self.settings(), 'btn:button_01:part:1'), {})

    def test_the_saved_map_accepts_a_part_and_rejects_nonsense(self):
        import input_sources
        ok = input_sources.validate_button_map({'button_01': {'wheel': 1, 'gamepad': 'None', 'part': 'left_x'}})
        self.assertEqual(ok['button_01']['part'], 'left_x')
        for bad in ({'wheel': 1, 'gamepad': 'None', 'part': 5}, {'wheel': 1, 'gamepad': 'None', 'part': 'a b'}, {'wheel': 1, 'gamepad': 'None', 'x': 1}):
            with self.assertRaises(ValueError):
                input_sources.validate_button_map({'button_01': bad})
