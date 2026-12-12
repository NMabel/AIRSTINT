import os
import tempfile
import unittest
from unittest import mock

import rig
import rig_motion as rm
import wheel_profile as wp
from test_rig import wheel


def control(rig_, control_id):
    return next(c for c in rig_['controls'] if c['id'] == control_id)


class ApplyTests(unittest.TestCase):
    def setUp(self):
        self.mesh = wheel()
        self.scanned = rig.scan(self.mesh)

    def test_with_no_changes_a_control_keeps_what_the_scan_found(self):
        out = wp.apply(self.scanned, self.mesh, 'plain.glb', {})
        x = control(out, 'left_x')
        self.assertEqual((x['type'], x['kind'], x['label']), ('button', 'button', 'Left X'))
        self.assertEqual(x['numbers'], {'press': None})
        self.assertEqual(control(out, 'left_encoder')['type'], 'dial')

    def test_a_name_and_numbers_are_kept_and_numbers_outside_1_to_128_are_dropped(self):
        out = wp.apply(self.scanned, self.mesh, 'plain.glb', {'left_x': {'name': 'Pit limiter', 'numbers': {'press': 17}},
                                                            'left_encoder': {'numbers': {'cw': 0, 'ccw': 129, 'push': '5'}}})
        self.assertEqual((control(out, 'left_x')['label'], control(out, 'left_x')['numbers']), ('Pit limiter', {'press': 17}))
        self.assertEqual(control(out, 'left_encoder')['numbers'], {'cw': None, 'ccw': None, 'push': 5})

    def test_choosing_a_dial_type_makes_a_button_turn_and_the_numbers_follow_the_type(self):
        out = wp.apply(self.scanned, self.mesh, 'plain.glb', {'left_x': {'type': 'dial', 'numbers': {'cw': 3, 'ccw': 4, 'push': 5, 'press': 9}}})
        x = control(out, 'left_x')
        self.assertEqual((x['kind'], x['motion']['type'], x['detected']), ('encoder', 'twist', 'button'))
        self.assertEqual(set(x['numbers']), {'cw', 'ccw', 'push'})

    def test_choosing_paddle_gives_a_hinge_and_dpad_presses_like_a_button(self):
        out = wp.apply(self.scanned, self.mesh, 'plain.glb', {'left_x': {'type': 'paddle'}, 'left_encoder': {'type': 'dpad'}})
        self.assertIn(control(out, 'left_x')['motion']['type'], ('swing', 'pull'))
        pad = control(out, 'left_encoder')
        self.assertEqual((pad['kind'], pad['motion']['type'], pad['numbers']), ('dpad', 'push', {}))
        animator = rm.Animator(out)
        animator.press('left_encoder', 1.0)
        for _ in range(30):
            animator.step(.02)
        self.assertIn(pad['parts'][0], animator.parts(self.mesh, .3))

    def test_not_a_control_stays_listed_but_never_moves(self):
        out = wp.apply(self.scanned, self.mesh, 'plain.glb', {'left_x': {'type': 'none'}})
        x = control(out, 'left_x')
        self.assertEqual((x['kind'], x['type']), ('none', 'none'))
        animator = rm.Animator(out)
        animator.press('left_x', 1.0)
        animator.step(1.0)
        self.assertEqual(animator.parts(self.mesh, .3), {})
        self.assertNotIn('left_x', rig.choices(out))

    def test_lights_are_not_given_a_type(self):
        out = wp.apply(self.scanned, self.mesh, 'plain.glb', {})
        self.assertNotIn('type', control(out, 'rev_led_01'))


class PresetTests(unittest.TestCase):
    def fake_rs50(self):
        ids = list(wp.RS50)
        return {'controls': [{'id': i, 'kind': wp.KIND_OF_TYPE[wp.RS50[i][1]], 'label': i, 'parts': [], 'pivot': [0, 0, 0],
                              'motion': dict(rig.DEFAULT_MOTION.get(wp.KIND_OF_TYPE[wp.RS50[i][1]]) or {'type': 'push'})} for i in ids]}

    def test_the_rs50_numbers_come_from_logitechs_pc_table(self):
        out = wp.apply(self.fake_rs50(), None, 'VC_RS50_Wheel_rigged.glb', {})
        numbers = {c['label']: c['numbers'] for c in out['controls']}
        self.assertEqual(numbers['A'], {'press': 1})
        self.assertEqual(numbers['X'], {'press': 2})
        self.assertEqual(numbers['B'], {'press': 3})
        self.assertEqual(numbers['Y'], {'press': 4})
        self.assertEqual((numbers['R2'], numbers['L2'], numbers['R3'], numbers['L3']), ({'press': 7}, {'press': 8}, {'press': 11}, {'press': 12}))
        self.assertEqual((numbers['GL']['press'], numbers['GR']['press'], numbers['Logo (PS / G1)']['press']), (29, 30, 28))
        self.assertEqual(numbers['Left dial'], {'cw': 22, 'ccw': 23, 'push': 24})
        self.assertEqual(numbers['Right dial'], {'cw': 25, 'ccw': 26, 'push': 27})
        self.assertEqual(numbers['D-pad'], {})

    def test_no_two_rs50_controls_share_a_number(self):
        out = wp.apply(self.fake_rs50(), None, 'VC_RS50_Wheel_rigged.glb', {})
        used = [n for c in out['controls'] for n in c['numbers'].values() if n]
        self.assertEqual(len(used), len(set(used)))
        self.assertEqual(wp.clashes(out, 'left_button_1'), [])

    def test_a_change_beats_the_preset_and_another_model_gets_no_preset(self):
        out = wp.apply(self.fake_rs50(), None, 'VC_RS50_Wheel_rigged.glb', {'left_button_1': {'name': 'Boost', 'numbers': {'press': 40}}})
        self.assertEqual((control(out, 'left_button_1')['label'], control(out, 'left_button_1')['numbers']), ('Boost', {'press': 40}))
        other = wp.apply(self.fake_rs50(), None, 'something_else.glb', {})
        self.assertEqual(control(other, 'left_button_1')['label'], 'left_button_1')

    def test_a_shared_number_is_reported(self):
        out = wp.apply(self.fake_rs50(), None, 'VC_RS50_Wheel_rigged.glb', {'left_button_1': {'numbers': {'press': 1}}})
        self.assertEqual(wp.clashes(out, 'left_button_1'), [(1, 'A')])


class FileTests(unittest.TestCase):
    def test_the_profile_is_saved_beside_the_model_and_read_back(self):
        with tempfile.TemporaryDirectory() as tmp:
            model = os.path.join(tmp, 'wheel.glb')
            self.assertEqual(wp.load(model), {})
            self.assertEqual(wp.save(model, {'a': {'name': 'One'}}), model + '.airstint.json')
            self.assertEqual(wp.load(model), {'a': {'name': 'One'}})

    def test_when_the_folder_cannot_be_written_the_apps_data_folder_is_used(self):
        import paths
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as data:
            open(os.path.join(tmp, 'notafolder'), 'w').close()
            model = os.path.join(tmp, 'notafolder', 'wheel.glb')        # the model's "folder" is a file, so nothing can be written there
            with mock.patch.object(paths, 'DATA', Path(data)), mock.patch.object(paths, '_done', True):
                used = wp.save(model, {'a': {'name': 'One'}})
                self.assertTrue(used.startswith(os.path.join(data, 'profiles')))
                self.assertEqual(wp.load(model), {'a': {'name': 'One'}})

    def test_a_damaged_file_is_ignored(self):
        with tempfile.TemporaryDirectory() as tmp:
            model = os.path.join(tmp, 'wheel.glb')
            with open(model + '.airstint.json', 'w') as handle:
                handle.write('{ not json')
            self.assertEqual(wp.load(model), {})



class MotionTuningTests(unittest.TestCase):
    def setUp(self):
        self.mesh = wheel()
        self.scanned = rig.scan(self.mesh)

    def tuned(self, control_id, motion):
        return control(wp.apply(self.scanned, self.mesh, 'plain.glb', {control_id: {'motion': motion}}), control_id)

    def test_untouched_parts_move_as_the_scan_found_them(self):
        out = wp.apply(self.scanned, self.mesh, 'plain.glb', {})
        self.assertEqual(control(out, 'right_paddle')['motion'], control(self.scanned, 'right_paddle')['motion'])
        self.assertEqual(control(out, 'right_paddle')['motion_override'], {})

    def test_a_paddles_swing_degrees_and_hinge_can_be_tuned_and_the_scan_is_left_alone(self):
        before = control(self.scanned, 'right_paddle')['motion']['pivot']
        paddle = self.tuned('right_paddle', {'degrees': 12, 'pivot_offset': [0.01, -0.02, 0.0]})
        self.assertEqual(paddle['motion']['degrees'], 12.0)
        self.assertEqual(paddle['motion']['pivot'], (before[0] + 0.01, before[1] - 0.02, before[2]))
        self.assertEqual(control(self.scanned, 'right_paddle')['motion']['degrees'], 5.0)        # the scanned rig is not changed
        self.assertEqual(control(self.scanned, 'right_paddle')['motion']['pivot'], before)

    def test_flip_reverses_the_direction_for_every_kind_of_movement(self):
        self.assertEqual(self.tuned('right_paddle', {'flip': True})['motion']['degrees'], -5.0)
        self.assertEqual(self.tuned('left_x', {'flip': True})['motion']['axis'], (-0.0, -0.0, 1.0))
        self.assertEqual(self.tuned('left_encoder', {'flip': True, 'degrees': 20})['motion']['degrees'], -20.0)
        up = rm.part_transform(self.tuned('right_paddle', {})['motion'] and self.tuned('right_paddle', {}), 1.0, 0.3)
        down = rm.part_transform(self.tuned('right_paddle', {'flip': True}), 1.0, 0.3)
        self.assertNotEqual(up, down)

    def test_a_buttons_travel_changes_how_far_it_pushes(self):
        short = rm.part_transform(self.tuned('left_x', {'travel_mm': 1.0}), 1.0, 0.3)
        far = rm.part_transform(self.tuned('left_x', {'travel_mm': 4.0}), 1.0, 0.3)
        self.assertAlmostEqual(far[14] / short[14], 4.0, places=4)                  # the push distance is in the matrix's z translation

    def test_a_dials_axis_centre_moves_with_the_offset(self):
        before = control(self.scanned, 'left_encoder')['pivot']
        dial = self.tuned('left_encoder', {'pivot_offset': [0.0, 0.03, 0.0]})
        self.assertEqual(dial['pivot'], (before[0], before[1] + 0.03, before[2]))

    def test_tuning_that_does_not_fit_the_movement_or_is_out_of_range_is_dropped(self):
        self.assertEqual(wp.clean_motion({'degrees': 12, 'pivot_offset': [0, 0, 0.1]}, 'push'), {})
        self.assertEqual(wp.clean_motion({'travel_mm': 3, 'pivot_offset': [0, 0, 0.1]}, 'swing'), {'pivot_offset': [0.0, 0.0, 0.1]})
        self.assertEqual(wp.clean_motion({'degrees': 500}, 'swing'), {'degrees': 60.0})
        self.assertEqual(wp.clean_motion({'degrees': -8}, 'twist'), {'degrees': 8.0})        # always positive: flip is the direction
        self.assertEqual(wp.clean_motion({'travel_mm': 0}, 'push'), {'travel_mm': 0.2})
        self.assertEqual(wp.clean_motion({'pivot_offset': [9, 0, 0]}, 'swing'), {'pivot_offset': [0.5, 0.0, 0.0]})
        self.assertEqual(wp.clean_motion({'pivot_offset': [0, 0, 0]}, 'swing'), {})
        self.assertEqual(wp.clean_motion({'degrees': 'many', 'flip': 'yes', 'pivot_offset': 'x'}, 'swing'), {})
        self.assertEqual(wp.clean_motion('nope', 'swing'), {})
        self.assertEqual(wp.clean_motion({'flip': True}, 'light'), {})

    def test_changing_the_type_starts_from_that_types_own_movement(self):
        out = wp.apply(self.scanned, self.mesh, 'plain.glb', {'left_x': {'type': 'dial', 'motion': {'travel_mm': 9}}})
        self.assertEqual(control(out, 'left_x')['motion']['degrees'], 15.0)                # a dial has no travel to tune
        self.assertEqual(control(out, 'left_x')['motion_override'], {})


if __name__ == '__main__':
    unittest.main()
