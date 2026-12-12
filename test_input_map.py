import json
import os
import tempfile
import unittest

import input_map as im


def ctl(control_id, kind, **numbers):
    return {'id': control_id, 'kind': kind, 'label': control_id, 'numbers': numbers, 'parts': []}


RIG = {'controls': [ctl('x', 'button', press=2), ctl('y', 'button', press=4), ctl('l2', 'button', press=8), ctl('dial', 'encoder', cw=22, ccw=23, push=24),
                    ctl('pad', 'dpad'), ctl('up_paddle', 'paddle')]}


def profile():
    return im.new_profile('Test')


class CatalogueTests(unittest.TestCase):
    def test_two_controllers_give_80_inputs_read_from_fifteen_steamvr_actions(self):
        self.assertEqual(len(im.INPUTS), 80)
        self.assertEqual(len(im.ACTIONS), 15)
        self.assertEqual({im.RAW[a] for a in ('in_stick', 'in_pad')}, {'vector2'})
        self.assertEqual({im.RAW[a] for a in ('in_pad_force', 'in_grip_force')}, {'vector1'})
        self.assertEqual({im.RAW[a] for a in ('in_a', 'in_b', 'in_trigger_click', 'in_stick_click', 'in_pad_click')}, {'boolean'})

    def test_every_stick_direction_can_be_assigned_and_only_real_inputs_can(self):
        self.assertTrue(im.assignable('left_stick_up'))
        self.assertTrue(im.assignable('left_stick_click'))
        self.assertTrue(im.assignable('right_stick_up'))
        self.assertFalse(im.assignable('right_pad_press', reserved=('right_pad_press',)))
        self.assertFalse(im.assignable('left_grip'))

    def test_names_for_a_message(self):
        self.assertEqual(im.label('left_a'), 'Left A')
        self.assertEqual(im.label('right_stick_click'), 'Right stick click')
        self.assertEqual(im.label('right_stick_left'), 'Right stick left')
        self.assertEqual(im.label('left_pad_up'), 'Left pad press up')
        self.assertEqual((im.short_label('left_a'), im.short_label('right_stick_up'), im.short_label('left_pad_press'), im.short_label('left_pad_down')),
                         ('L A', 'R STICK UP', 'L PAD CLICK', 'L PAD DOWN'))

    def test_slots_follow_the_kind_of_control(self):
        self.assertEqual(im.slots_for(ctl('d', 'encoder')), ('cw', 'ccw', 'push'))
        self.assertEqual(im.slots_for(ctl('p', 'dpad')), ('up', 'right', 'down', 'left'))
        self.assertEqual(im.slots_for(ctl('b', 'button')), ('press',))
        self.assertEqual(im.slots_for(ctl('l', 'rev_led')), ())
        self.assertEqual(im.number_for(ctl('d', 'encoder', cw=22), 'cw'), 22)
        self.assertIsNone(im.number_for(ctl('d', 'encoder', cw=22), 'ccw'))

    def test_a_wheel_without_parts_gets_numbered_buttons_and_two_paddles(self):
        rig = im.generic_rig()
        self.assertEqual(len(rig['controls']), 34)
        self.assertEqual(im.number_for(next(c for c in rig['controls'] if c['id'] == 'wheel_button_7'), 'press'), 7)


class DecoderTests(unittest.TestCase):
    def test_buttons_and_clicks_pass_straight_through_per_hand(self):
        d = im.Decoder()
        self.assertEqual(d.update({'left': {'a': True, 'stick_click': True}, 'right': {'b': True}}), {'left_a', 'left_stick_click', 'right_b'})
        self.assertEqual(d.update({'right': {'trigger_click': True}}), {'right_trigger_click'})              # the click at the end of a trigger pull
        self.assertEqual(d.update({}), set())
        self.assertEqual(d.update(None), set())

    def test_a_stick_direction_needs_a_firm_push_and_holds_until_nearly_centred(self):
        d = im.Decoder()
        self.assertEqual(d.update({'right': {'stick': (0.5, 0.0)}}), set())               # not far enough
        self.assertEqual(d.update({'right': {'stick': (0.7, 0.1)}}), {'right_stick_right'})
        self.assertEqual(d.update({'right': {'stick': (0.5, 0.0)}}), {'right_stick_right'})   # eased off but still past the lower threshold
        self.assertEqual(d.update({'right': {'stick': (0.4, 0.0)}}), set())
        self.assertEqual(d.update({'right': {'stick': (0.0, -0.9)}}), {'right_stick_down'})
        self.assertEqual(d.update({'right': {'stick': (-0.9, 0.3)}}), {'right_stick_left'})
        self.assertEqual(d.update({'left': {'stick': (0.0, 0.9)}}), {'left_stick_up'})     # (the left stick's moves are ignored later: they are fixed)

    def test_the_two_sticks_are_independent(self):
        d = im.Decoder()
        self.assertEqual(d.update({'left': {'stick': (0.9, 0)}, 'right': {'stick': (-0.9, 0)}}), {'left_stick_right', 'right_stick_left'})

    def test_a_pad_press_is_judged_where_the_finger_was_when_it_started(self):
        d = im.Decoder()
        self.assertEqual(d.update({'left': {'pad': (0.1, 0.8)}}), set())                   # touching is not pressing
        self.assertEqual(d.update({'left': {'pad': (0.1, 0.8), 'pad_click': True}}), {'left_pad_up'})
        self.assertEqual(d.update({'left': {'pad': (0.9, 0.0), 'pad_click': True}}), {'left_pad_up'})   # slid while pressing: unchanged
        self.assertEqual(d.update({'left': {'pad': (0.9, 0.0)}}), set())
        self.assertEqual(d.update({'left': {'pad': (0.9, 0.0), 'pad_click': True}}), {'left_pad_right'})
        d.update({})
        self.assertEqual(d.update({'left': {'pad': (0.1, -0.2), 'pad_click': True}}), {'left_pad_press'})     # near the middle: the plain press
        d.update({})
        self.assertEqual(d.update({'right': {'pad': (-0.7, 0.2), 'pad_click': True}}), {'right_pad_left'})
        d.update({})
        self.assertEqual(d.update({'right': {'pad': (0.0, -0.6), 'pad_click': True}}), {'right_pad_down'})

    def test_every_decoded_name_is_a_real_input(self):
        d = im.Decoder()
        raw = {s: {'a': True, 'b': True, 'stick_click': True, 'stick': (0.9, 0), 'pad_click': True, 'pad': (0, 0.9)} for s in im.SIDES}
        self.assertTrue(d.update(raw) <= set(im.INPUTS))


class EditTests(unittest.TestCase):
    def test_assigning_replaces_the_input_and_the_slot_and_says_what_it_replaced(self):
        p = profile()
        self.assertIsNone(im.assign(p, 0, 'left_a', 'x', 'press'))
        replaced = im.assign(p, 0, 'left_a', 'y', 'press')
        self.assertEqual(replaced, {'input': 'left_a', 'control': 'x', 'slot': 'press'})
        im.assign(p, 0, 'left_b', 'y', 'press')                                   # the same slot moves to the new input
        self.assertNotIn('left_a', p['layers'][0])
        self.assertEqual(im.slot_input(p, 0, 'y', 'press'), 'left_b')
        self.assertIsNone(im.slot_input(p, 1, 'y', 'press'))

    def test_a_fixed_or_reserved_input_cannot_be_assigned(self):
        p = profile()
        with self.assertRaises(ValueError):
            im.assign(p, 0, 'left_grip', 'x', 'press')
        with self.assertRaises(ValueError):
            im.assign(p, 0, 'right_pad_press', 'x', 'press', reserved=('right_pad_press',))
        with self.assertRaises(ValueError):
            im.assign(p, 0, 'left_a', 'x', 'sideways')

    def test_mode_is_kept_when_an_input_is_reassigned_and_xbox_can_stand_alone(self):
        p = profile()
        im.assign(p, 0, 'left_a', 'x', 'press', mode='toggle')
        im.assign(p, 0, 'left_a', 'y', 'press')
        self.assertEqual(p['layers'][0]['left_a']['mode'], 'toggle')
        im.set_xbox(p, 0, 'right_b', 'B')
        self.assertEqual(p['layers'][0]['right_b'], {'control': None, 'slot': None, 'mode': 'hold', 'xbox': 'B', 'function': None})
        im.set_xbox(p, 0, 'right_b', None)
        self.assertNotIn('right_b', p['layers'][0])
        with self.assertRaises(ValueError):
            im.set_xbox(p, 0, 'left_a', 'Z')
        with self.assertRaises(ValueError):
            im.set_mode(p, 0, 'left_a', 'sometimes')

    def test_the_shift_input_loses_its_bindings_and_counts_of_unassigned_cover_both_layers(self):
        p = profile()
        im.assign(p, 0, 'left_stick_click', 'x', 'press')
        im.set_shift(p, 'left_stick_click')
        self.assertEqual(p['layers'][0], {})
        with self.assertRaises(ValueError):
            im.set_shift(p, 'left_grip')
        missing = im.unassigned(p, RIG)
        self.assertIn(('x', 'press'), missing)                                    # it lost its input when that became the shift input
        im.assign(p, 1, 'left_a', 'x', 'press')
        self.assertNotIn(('x', 'press'), im.unassigned(p, RIG))                   # a binding on the second layer counts
        self.assertIn(('dial', 'cw'), im.unassigned(p, RIG))
        self.assertEqual(len([m for m in im.unassigned(p, RIG) if m[0] == 'pad']), 4)

    def test_the_starter_profile_uses_the_controls_the_rig_has(self):
        rs50 = {'controls': [ctl('left_button_2', 'button', press=2), ctl('left_encoder', 'encoder', cw=22, ccw=23, push=24)]}
        p = im.starter_profile(rs50)
        self.assertEqual(p['layers'][0]['left_a']['control'], 'left_button_2')
        self.assertEqual(p['layers'][0]['left_pad_right'], {'control': 'left_encoder', 'slot': 'cw', 'mode': 'hold', 'xbox': None, 'function': None})
        self.assertEqual(p['layers'][0]['right_pad_press']['function'], 'wheel_toggle')     # the wheel toggle starts on the right pad press
        self.assertNotIn('right_a', p['layers'][0])                              # that control is not on this rig
        generic = im.starter_profile(im.generic_rig())
        self.assertEqual(generic['layers'][0]['right_b']['control'], 'wheel_button_4')
        self.assertEqual(generic['layers'][0]['right_stick_left']['control'], 'gear_up')
        self.assertEqual(generic['layers'][0]['left_a']['xbox'], 'X')


class ResolverTests(unittest.TestCase):
    def setUp(self):
        self.p = profile()
        im.assign(self.p, 0, 'left_a', 'x', 'press')
        im.assign(self.p, 0, 'right_a', 'y', 'press', mode='toggle')
        im.assign(self.p, 0, 'left_pad_right', 'dial', 'cw')
        im.assign(self.p, 0, 'left_pad_left', 'dial', 'ccw')
        im.assign(self.p, 0, 'left_pad_down', 'dial', 'push')
        im.assign(self.p, 0, 'right_stick_up', 'pad', 'up')
        im.assign(self.p, 0, 'right_stick_right', 'pad', 'right')
        im.set_xbox(self.p, 0, 'left_a', 'X')
        im.assign(self.p, 1, 'left_a', 'l2', 'press')
        im.set_shift(self.p, 'left_b')
        self.r = im.Resolver(self.p, RIG, reserved=('right_pad_press',))

    def test_a_held_input_sends_its_wheel_number_xbox_button_and_animates_its_part(self):
        out = self.r.update({'left_a'})
        self.assertEqual((out.wheel, out.xbox, out.parts), ({2}, {'X'}, {'x': 1.0}))
        out = self.r.update(set())
        self.assertEqual((out.wheel, out.xbox, out.parts), (set(), set(), {}))

    def test_a_toggle_latches_on_the_first_press_and_off_on_the_second(self):
        self.assertEqual(self.r.update({'right_a'}).wheel, {4})
        self.assertEqual(self.r.update(set()).wheel, {4})                         # still on after letting go
        self.assertEqual(self.r.update({'right_a'}).wheel, set())                 # pressed again: off
        self.assertEqual(self.r.update(set()).wheel, set())
        self.r.update({'right_a'})
        self.r.forget()
        self.assertEqual(self.r.update(set()).wheel, set())

    def test_a_dial_steps_once_per_press_and_its_push_is_a_button(self):
        self.assertEqual(self.r.update({'left_pad_right'}).turns, {'dial': 1})
        self.assertEqual(self.r.update({'left_pad_right'}).turns, {})             # held: one step, not one per frame
        self.assertEqual(self.r.update({'left_pad_left'}).turns, {'dial': -1})
        self.assertEqual(self.r.update({'left_pad_right'}).wheel, {22})           # the turn also sends its button while held
        self.assertEqual(self.r.update({'left_pad_down'}).wheel, {24})
        self.assertEqual(self.r.update({'left_pad_down'}).parts, {'dial': 1.0})
        self.assertEqual(self.r.update({'left_pad_right'}).parts, {})             # a turn is shown by turning, not by pressing

    def test_the_dpad_gives_hat_directions_and_no_button_number(self):
        out = self.r.update({'right_stick_up', 'right_stick_right'})
        self.assertEqual(out.hat, frozenset({'up', 'right'}))
        self.assertEqual(out.wheel, set())
        self.assertEqual(out.parts, {'pad': 1.0})

    def test_the_shift_input_gives_the_second_layer_and_sends_nothing_itself(self):
        out = self.r.update({'left_b', 'left_a'})
        self.assertEqual((out.wheel, out.xbox), ({8}, set()))                     # layer 1: L2, and layer 1 has no Xbox button for A
        self.assertEqual(self.r.update({'left_b'}).wheel, set())                  # A let go: nothing held, and the shift input sends nothing
        out = self.r.update(set())
        self.assertEqual(out.wheel, set())

    def test_letting_go_of_shift_mid_press_never_leaves_a_button_stuck(self):
        self.r.update({'left_b', 'left_a'})
        out = self.r.update({'left_a'})                                           # shift released first: the press keeps the binding it started with
        self.assertEqual(out.wheel, {8})
        out = self.r.update(set())
        self.assertEqual(out.wheel, set())
        self.assertEqual(self.r.update({'left_a'}).wheel, {2})                    # and a new press now uses layer 0

    def test_reserved_fixed_and_unknown_inputs_send_nothing(self):
        im.assign(self.p, 0, 'right_b', 'y', 'press')
        out = self.r.update({'right_pad_press', 'left_stick_up', 'nonsense'})
        self.assertEqual((out.wheel, out.xbox, out.parts, out.hat), (set(), set(), {}, frozenset()))

    def test_an_input_bound_to_a_control_this_rig_lacks_is_ignored(self):
        p = profile()
        im.assign(p, 0, 'left_a', 'gone', 'press')
        self.assertEqual(im.Resolver(p, RIG).update({'left_a'}).wheel, set())

    def test_an_xbox_only_input_sends_only_the_xbox_button(self):
        p = profile()
        im.set_xbox(p, 0, 'right_b', 'B')
        out = im.Resolver(p, RIG).update({'right_b'})
        self.assertEqual((out.wheel, out.xbox), (set(), {'B'}))


class FunctionTests(unittest.TestCase):
    def setUp(self):
        self.p = profile()
        im.assign(self.p, 0, 'left_stick_up', 'x', 'press')
        im.assign(self.p, 0, 'left_stick_right', 'y', 'press')
        im.assign(self.p, 0, 'right_a', 'stick_left_axes', 'fn', mode='hold')
        self.r = im.Resolver(self.p, RIG)

    def test_a_function_sits_on_one_input_and_moves_when_assigned_again(self):
        self.assertEqual(im.function_input(self.p, 0, 'stick_left_axes'), 'right_a')
        replaced = im.assign(self.p, 0, 'right_b', 'stick_left_axes', 'fn')
        self.assertIsNone(replaced)
        self.assertEqual(im.function_input(self.p, 0, 'stick_left_axes'), 'right_b')
        self.assertNotIn('right_a', self.p['layers'][0])                                  # it left its old input
        replaced = im.assign(self.p, 0, 'right_b', 'x', 'press')                        # an input given a wheel control lets go of the function
        self.assertEqual(replaced['control'], 'stick_left_axes')
        self.assertIsNone(self.p['layers'][0]['right_b']['function'])

    def test_a_stick_starts_in_directions_and_holding_the_function_switches_it_to_analog_while_held(self):
        self.assertEqual(self.r.update({'left_stick_up'}).wheel, {2})
        out = self.r.update({'left_stick_up', 'right_a'})
        self.assertEqual((out.axes, out.wheel), ({'left': True, 'right': False}, set()))     # analog: the direction lets go
        out = self.r.update({'right_a'})
        self.assertEqual(out.axes['left'], True)
        out = self.r.update({'left_stick_right'})                                           # released: back to directions
        self.assertEqual((out.axes['left'], out.wheel), (False, {4}))

    def test_a_direction_pushed_while_the_stick_is_analog_does_nothing(self):
        self.r.update({'right_a'})
        out = self.r.update({'right_a', 'left_stick_right'})
        self.assertEqual((out.axes['left'], out.wheel, out.parts), (True, set(), {}))

    def test_toggle_flips_the_stick_each_press_and_start_mode_sets_where_it_begins(self):
        im.set_mode(self.p, 0, 'right_a', 'toggle')
        self.assertEqual(self.r.update({'right_a'}).axes['left'], True)
        self.assertEqual(self.r.update(set()).axes['left'], True)                           # stays after letting go
        self.assertEqual(self.r.update({'right_a'}).axes['left'], False)
        self.r.update(set())
        im.set_stick_start(self.p, 'left', 'axes')
        self.r.forget()
        self.assertEqual(self.r.update(set()).axes['left'], True)                           # begins in analog
        self.assertEqual(self.r.update({'right_a'}).axes['left'], False)                    # and the toggle switches it to directions
        with self.assertRaises(ValueError):
            im.set_stick_start(self.p, 'left', 'diagonal')

    def test_the_two_sticks_switch_independently(self):
        im.assign(self.p, 0, 'right_b', 'stick_right_axes', 'fn', mode='hold')
        out = self.r.update({'right_b'})
        self.assertEqual(out.axes, {'left': False, 'right': True})

    def test_the_wheel_toggle_acts_once_per_press(self):
        im.assign(self.p, 0, 'right_pad_press', 'wheel_toggle', 'fn')
        self.assertEqual(self.r.update({'right_pad_press'}).events, {'wheel_toggle'})
        self.assertEqual(self.r.update({'right_pad_press'}).events, set())
        self.r.update(set())
        self.assertEqual(self.r.update({'right_pad_press'}).events, {'wheel_toggle'})

    def test_functions_survive_cleaning_a_saved_profile(self):
        saved = json.loads(json.dumps(self.p))
        saved['stick_start'] = {'left': 'axes', 'right': 'sideways'}
        saved['layers'][1]['left_a'] = {'function': 'not_a_function', 'mode': 'hold'}
        clean = im.validate_profile(saved)
        self.assertEqual(clean['layers'][0]['right_a']['function'], 'stick_left_axes')
        self.assertEqual(clean['stick_start'], {'left': 'axes', 'right': 'directions'})
        self.assertNotIn('left_a', clean['layers'][1])


class StoreTests(unittest.TestCase):
    def test_a_missing_file_gives_one_starter_profile(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = im.load_store(os.path.join(tmp, 'nothing.json'), RIG)
            self.assertEqual((store['default'], [p['name'] for p in store['profiles']]), ('Everyday', ['Everyday']))

    def test_profiles_survive_a_round_trip_and_the_default_is_remembered(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, 'sub', 'profiles.json')
            store = im.new_store(RIG)
            copy = im.copy_profile(store, 'Everyday')
            self.assertEqual(copy['name'], 'Everyday 2')
            im.assign(copy, 0, 'left_a', 'x', 'press', mode='toggle')
            im.make_default(store, 'Everyday 2')
            im.make_default(store, 'No such profile')
            self.assertTrue(im.save_store(store, path))
            self.assertEqual([f for f in os.listdir(os.path.dirname(path))], ['profiles.json'])      # no temp file left behind
            again = im.load_store(path)
            self.assertEqual(again['default'], 'Everyday 2')
            self.assertEqual(im.find(again, 'Everyday 2')['layers'][0]['left_a']['mode'], 'toggle')
            self.assertEqual(again['profiles'][1]['layers'][0], store['profiles'][1]['layers'][0])

    def test_damaged_content_is_cleaned_not_trusted(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, 'p.json')
            bad = {'default': 'Missing', 'profiles': [
                {'name': 'Same', 'shift': 'left_stick_up', 'layers': [{'left_a': {'control': 'x', 'slot': 'press', 'mode': 'weird', 'xbox': 'Z'},
                                                                         'left_stick_up': {'control': 'x', 'slot': 'press'}, 'bogus': {}, 'left_b': {'control': 'bad name!', 'slot': 'press', 'xbox': 'A'}}]},
                {'name': 'Same', 'layers': 'nope'}, 'junk']}
            with open(path, 'w') as handle:
                json.dump(bad, handle)
            store = im.load_store(path)
            self.assertEqual([p['name'] for p in store['profiles']], ['Same', 'Same 2', 'Everyday'])
            first = store['profiles'][0]
            self.assertEqual(first['layers'][0], {'left_a': {'control': 'x', 'slot': 'press', 'mode': 'hold', 'xbox': None, 'function': None},
                                                  'left_b': {'control': None, 'slot': None, 'mode': 'hold', 'xbox': 'A', 'function': None}})
            self.assertEqual(first['shift'], 'left_stick_up')          # (the shift input loses its own bindings)
            self.assertEqual(store['default'], 'Same')
            with open(path, 'w') as handle:
                handle.write('not json')
            self.assertEqual(im.load_store(path)['default'], 'Everyday')



class TouchAndPressTests(unittest.TestCase):
    def decoder(self):
        self.t = [10.0]
        return im.Decoder(clock=lambda: self.t[0])

    def test_a_touch_counts_only_after_the_delay_and_zero_is_instant(self):
        d = self.decoder()
        tuning = {'touch_delay_ms': 100}
        self.assertEqual(d.update({'left': {'a_touch': True}}, tuning), set())
        self.t[0] += 0.05
        self.assertEqual(d.update({'left': {'a_touch': True}}, tuning), set())
        self.t[0] += 0.06
        self.assertEqual(d.update({'left': {'a_touch': True}}, tuning), {'left_a_touch'})
        self.assertEqual(d.update({'left': {}}, tuning), set())                           # letting go is immediate
        self.assertEqual(self.decoder().update({'right': {'pad_touch': True}}, {'touch_delay_ms': 0}), {'right_pad_touch'})

    def test_a_touch_is_silent_while_the_same_part_is_pressed_or_pushed(self):
        d = self.decoder()
        zero = {'touch_delay_ms': 0}
        self.assertEqual(d.update({'left': {'a_touch': True, 'a': True}}, zero), {'left_a'})
        self.assertEqual(d.update({'right': {'stick_touch': True, 'stick': (0.9, 0.0)}}, zero), {'right_stick_right'})
        self.assertEqual(d.update({'right': {'pad_touch': True, 'pad_click': True, 'pad': (0.0, 0.0)}}, zero), {'right_pad_press'})
        self.assertEqual(d.update({'left': {'a_touch': True}, 'right': {'b': True, 'b_touch': True}}, zero), {'left_a_touch', 'right_b'})   # another part does not silence it

    def test_a_hard_press_comes_on_at_its_level_and_lets_go_a_little_below(self):
        d = self.decoder()
        tuning = {'pad_hard': 0.6, 'grip_hard': 0.8}
        self.assertEqual(d.update({'left': {'pad_force': 0.5}}, tuning), set())
        self.assertEqual(d.update({'left': {'pad_force': 0.65}}, tuning), {'left_pad_hard'})
        self.assertEqual(d.update({'left': {'pad_force': 0.55}}, tuning), {'left_pad_hard'})     # above 85% of 0.6: still held
        self.assertEqual(d.update({'left': {'pad_force': 0.45}}, tuning), set())
        self.assertEqual(d.update({'right': {'grip_force': 0.79}}, tuning), set())
        self.assertEqual(d.update({'right': {'grip_force': 0.8}}, tuning), {'right_grip_hard'})

    def test_tuning_is_cleaned_stepped_and_saved_with_the_profiles(self):
        self.assertEqual(im.clean_tuning(None), im.TUNING)
        self.assertEqual(im.clean_tuning({'touch_delay_ms': 62, 'pad_hard': 'x', 'grip_hard': 5})['touch_delay_ms'], 50)
        self.assertEqual(im.clean_tuning({'grip_hard': 5})['grip_hard'], 0.95)
        t = im.step_tuning(im.TUNING, 'touch_delay_ms', -1)
        self.assertEqual(t['touch_delay_ms'], 30)
        for _ in range(20):
            t = im.step_tuning(t, 'touch_delay_ms', -1)
        self.assertEqual(t['touch_delay_ms'], 0)
        store = im.clean_store({'profiles': [im.new_profile('X')], 'tuning': {'touch_delay_ms': 100}})
        self.assertEqual(store['tuning']['touch_delay_ms'], 100)
        self.assertEqual(im.new_store(None)['tuning'], im.TUNING)



class SlideTests(unittest.TestCase):
    def setUp(self):
        self.t = [10.0]
        self.d = im.Decoder(clock=lambda: self.t[0])
        self.tune = {'touch_delay_ms': 0, 'slide_step': 0.2}

    def at(self, x, y=0.0, touch=True, click=False, side='right'):
        return self.d.update({side: {'pad_touch': touch, 'pad': (x, y), 'pad_click': click}}, self.tune)

    @staticmethod
    def slides(held):
        return {k for k in held if '_slide_' in k}

    def run_for(self, seconds, **where):
        seen = []
        for _ in range(int(seconds / 0.01)):
            self.t[0] += 0.01
            seen.append(self.at(**where))
        return seen

    def test_a_slide_gives_one_step_for_each_stretch_of_travel_in_the_way_it_moves(self):
        self.at(-0.5)                                         # the finger arrives: nothing yet
        self.at(-0.2)                                         # 0.3 right: one step of 0.2, the rest carries over
        frames = self.run_for(0.5, x=-0.2)
        pulses = sum(1 for before, now in zip([set()] + frames, frames) if 'right_pad_slide_right' in now and 'right_pad_slide_right' not in before)
        self.assertEqual(pulses, 1)
        self.at(-0.05)                                        # 0.15 more + 0.1 carried = 0.25: a second step
        frames = self.run_for(0.5, x=-0.05)
        self.assertEqual(sum(1 for before, now in zip([set()] + frames, frames) if 'right_pad_slide_right' in now and 'right_pad_slide_right' not in before), 1)

    def test_each_step_is_a_short_press_with_a_gap_so_a_game_sees_every_one(self):
        self.at(0.0)
        self.at(0.5)                                          # 0.5 / 0.2 = two steps at once
        on = [bool('right_pad_slide_right' in f) for f in self.run_for(0.3, x=0.5)]
        edges = sum(1 for a, b in zip([False] + on, on) if b and not a)
        self.assertEqual(edges, 2)
        longest = max(len(list(g)) for k, g in __import__('itertools').groupby(on) if k)
        self.assertTrue(3 <= longest <= 5)                    # about 40 ms at 10 ms frames

    def test_directions_up_down_and_left_and_a_drift_across_the_way_of_travel_adds_nothing(self):
        self.at(0.0, 0.0)
        got = set(self.at(0.05, 0.45))                        # mostly up, a little right
        self.t[0] += 0.01
        got |= set(self.at(0.05, 0.45))
        self.assertIn('right_pad_slide_up', got)
        self.assertNotIn('right_pad_slide_right', got)
        d = im.Decoder(clock=lambda: self.t[0])
        d.update({'left': {'pad_touch': True, 'pad': (0.0, 0.0)}}, self.tune)
        out = d.update({'left': {'pad_touch': True, 'pad': (-0.3, 0.0)}}, self.tune)
        self.assertIn('left_pad_slide_left', out)

    def test_lifting_or_clicking_restarts_the_count_and_a_jump_to_a_new_touch_is_not_a_slide(self):
        self.at(0.0)
        self.at(0.1)
        self.at(0.9, touch=False)                             # lifted
        self.assertEqual(self.slides(self.at(-0.8)), set())                # arrives somewhere else: counting starts here
        self.assertEqual(self.slides(self.at(-0.7)), set())                # 0.1 of travel is under a step
        self.at(0.0, click=True)
        self.assertEqual(self.slides(self.at(0.7)), set())

    def test_a_resting_touch_is_silent_while_and_just_after_sliding(self):
        self.at(0.0)
        self.assertIn('right_pad_touch', self.at(0.0))
        out = self.at(0.4)
        self.assertNotIn('right_pad_touch', out)
        self.t[0] += 0.1
        self.assertNotIn('right_pad_touch', self.at(0.4))
        self.t[0] += 0.3
        self.assertIn('right_pad_touch', self.at(0.4))

    def test_a_resting_thumb_holds_a_touch_direction_and_each_direction_binds_on_its_own(self):
        for where, want in (((0.0, 0.8), 'up'), ((0.0, -0.8), 'down'), ((-0.8, 0.0), 'left'), ((0.8, 0.0), 'right')):
            d = im.Decoder(clock=lambda: 10.0)
            out = d.update({'right': {'pad_touch': True, 'pad': where, 'pad_click': False}}, self.tune)
            self.assertIn(f'right_pad_touch_{want}', out)
            self.assertEqual({k for k in out if k.startswith('right_pad_touch_')}, {f'right_pad_touch_{want}'})
        d = im.Decoder(clock=lambda: 10.0)
        self.assertFalse({k for k in d.update({'right': {'pad_touch': True, 'pad': (0.1, 0.1)}}, self.tune) if k.startswith('right_pad_touch_')})
        p = im.new_profile()
        im.assign(p, 0, 'right_pad_touch_up', 'dpad_1', 'up')
        im.assign(p, 0, 'right_pad_touch_right', 'dpad_1', 'right')
        self.assertEqual({k for k, b in p['layers'][0].items() if b['control'] == 'dpad_1'}, {'right_pad_touch_up', 'right_pad_touch_right'})

    def test_the_slide_inputs_turn_a_dial_through_the_resolver(self):
        profile = im.new_profile('S')
        im.assign(profile, 0, 'right_pad_slide_right', 'dial', 'cw')
        r = im.Resolver(profile, RIG)
        self.at(0.0)
        self.assertEqual(r.update(self.at(0.3)).turns, {'dial': 1})



class HoldTests(unittest.TestCase):
    def setUp(self):
        self.t = [5.0]
        self.h = im.Holder(clock=lambda: self.t[0])

    def go(self, raw, touched=(), rules=None, tuning=None, force_bound=True, legacy=None):
        return self.h.update(raw, frozenset(touched), rules, tuning, force_bound, legacy or {})

    def test_the_default_is_the_grip_squeeze_at_two_percent_letting_go_at_one(self):
        self.assertEqual(self.go({'left': {'grip_force': 0.01}}), {'left': False, 'right': False})
        self.assertEqual(self.go({'left': {'grip_force': 0.03}}), {'left': True, 'right': False})
        self.assertEqual(self.go({'left': {'grip_force': 0.012}}), {'left': True, 'right': False})
        self.assertEqual(self.go({'left': {'grip_force': 0.005}}), {'left': False, 'right': False})

    def test_a_combo_needs_all_its_conditions_and_any_combo_will_do(self):
        rules = {'left': [['squeeze', 'pad_touch'], ['grip_touch']], 'right': [['squeeze']]}
        squeeze = {'left': {'grip_force': 0.5}}
        self.assertFalse(self.go(squeeze, (), rules)['left'])
        self.assertTrue(self.go(squeeze, ('left_pad_touch',), rules)['left'])
        self.assertFalse(self.go({'left': {}}, ('left_pad_touch',), rules)['left'])
        self.assertTrue(self.go({'left': {}}, ('left_grip_touch',), rules)['left'])
        self.assertFalse(self.go({'left': {}}, ('right_grip_touch',), rules)['left'])         # the other hand's touch is not this hand's

    def test_the_squeeze_level_is_a_setting_and_an_empty_combo_never_holds(self):
        self.assertFalse(self.go({'left': {'grip_force': 0.3}}, tuning={'hold_squeeze': 0.5})['left'])
        self.assertTrue(self.go({'left': {'grip_force': 0.6}}, tuning={'hold_squeeze': 0.5})['left'])
        self.assertFalse(self.go({'left': {'grip_force': 0.9}}, rules={'left': [[]], 'right': [[]]})['left'])

    def test_it_lets_go_after_the_delay(self):
        tuning = {'hold_release_ms': 100}
        self.assertTrue(self.go({'left': {'grip_force': 0.5}}, tuning=tuning)['left'])
        self.t[0] += 0.05
        self.assertTrue(self.go({'left': {}}, tuning=tuning)['left'])
        self.t[0] += 0.06
        self.assertFalse(self.go({'left': {}}, tuning=tuning)['left'])

    def test_without_grip_force_from_steamvr_the_squeeze_is_steamvrs_own_grab(self):
        self.assertTrue(self.go({'left': {}}, force_bound=False, legacy={'left': True})['left'])
        self.assertFalse(self.go({'left': {'grip_force': 0.9}}, force_bound=False, legacy={'left': False})['left'])

    def test_hold_rules_are_cleaned_and_edited_safely(self):
        self.assertEqual(im.clean_hold(None), {'left': [['squeeze']], 'right': [['squeeze']]})
        self.assertEqual(im.clean_hold({'left': [['pad_touch', 'nonsense', 'squeeze', 'pad_touch']], 'right': []}),
                         {'left': [['squeeze', 'pad_touch']], 'right': [['squeeze']]})
        hold = im.hold_toggle(None, 'right', 0, 'grip_touch')
        self.assertEqual(hold['right'], [['squeeze', 'grip_touch']])
        self.assertEqual(im.hold_toggle(hold, 'right', 0, 'grip_touch')['right'], [['squeeze']])
        hold = im.hold_add(im.hold_add(im.hold_add(hold, 'right'), 'right'), 'right')
        self.assertEqual(len(hold['right']), im.HOLD_COMBOS)
        self.assertEqual(len(im.hold_remove(im.hold_remove(hold, 'right', 0), 'right', 0)['right']), 1)
        self.assertEqual(len(im.hold_remove(im.clean_hold(None), 'left', 0)['left']), 1)       # the last combo stays
        self.assertEqual(im.clean_store({'profiles': [im.new_profile('X')], 'hold': hold})['hold'], hold)



class FingerTests(unittest.TestCase):
    def setUp(self):
        self.d = im.Decoder(clock=lambda: 1.0)

    def curls(self, *values, side='left', tuning=None):
        return self.d.update({side: {'curl': list(values)}}, tuning)

    def test_each_finger_has_a_curl_and_a_harder_input_with_its_own_level(self):
        self.assertEqual(self.curls(0.0, 0.0, 0.0, 0.0, 0.0), set())
        self.assertEqual(self.curls(0.0, 0.0, 0.6, 0.0, 0.0), {'left_middle_curl'})
        self.assertEqual(self.curls(0.0, 0.0, 0.9, 0.0, 0.0), {'left_middle_curl', 'left_middle_hard'})
        self.assertEqual(self.curls(0.0, 0.55, 0.9, 0.0, 0.7), {'left_index_curl', 'left_middle_curl', 'left_middle_hard', 'left_pinky_curl'})

    def test_levels_are_per_finger_and_a_finger_lets_go_a_little_below_its_level(self):
        tuning = {'middle_curl': 0.8, 'index_curl': 0.3}
        self.assertEqual(self.curls(0.0, 0.35, 0.7, 0.0, 0.0, tuning=tuning), {'left_index_curl'})
        self.assertEqual(self.curls(0.0, 0.0, 0.81, 0.0, 0.0, tuning=tuning), {'left_middle_curl'})
        self.assertEqual(self.curls(0.0, 0.0, 0.7, 0.0, 0.0, tuning=tuning), {'left_middle_curl'})         # above 85 % of 0.8: still held
        self.assertEqual(self.curls(0.0, 0.0, 0.6, 0.0, 0.0, tuning=tuning), set())

    def test_no_data_means_no_fingers_and_the_other_hand_is_its_own(self):
        self.assertEqual(self.d.update({'left': {'curl': None}}), set())
        self.assertEqual(self.d.update({'right': {'curl': [0.0, 0.0, 0.9, 0.0, 0.0]}}), {'right_middle_curl', 'right_middle_hard'})
        self.assertEqual(self.d.update({'left': {'curl': [0.0, 0.0]}}), set())                                # a short list is ignored

    def test_a_finger_can_drive_a_wheel_button_through_the_resolver(self):
        profile = im.new_profile('F')
        im.assign(profile, 0, 'left_middle_curl', 'x', 'press')
        r = im.Resolver(profile, RIG)
        self.assertEqual(r.update(self.curls(0.0, 0.0, 0.9, 0.0, 0.0)).wheel, {2})
        self.assertEqual(r.update(self.curls(0.0, 0.0, 0.0, 0.0, 0.0)).wheel, set())

    def test_finger_levels_are_cleaned_and_stepped(self):
        t = im.clean_tuning({'middle_curl': 0.73, 'ring_hard': 7})
        self.assertEqual((t['middle_curl'], t['ring_hard']), (0.75, 0.95))
        self.assertEqual(im.step_tuning(im.TUNING, 'thumb_hard', 1)['thumb_hard'], 0.9)
        self.assertEqual(im.label('left_middle_curl'), 'Left middle curl')
        self.assertEqual(im.short_label('right_pinky_hard'), 'R PINKY HARD')



class TapAndSettleTests(unittest.TestCase):
    def setUp(self):
        self.t = [20.0]
        self.d = im.Decoder(clock=lambda: self.t[0])

    def frame(self, raw, tuning=None, advance=0.01):
        self.t[0] += advance
        return self.d.update(raw, tuning)

    def squeeze(self, level, side='right', tuning=None, advance=0.01):
        return self.frame({side: {'grip_force': level}}, tuning, advance)

    def taps(self, frames):
        return sum(1 for before, now in zip([set()] + frames, frames) if 'right_grip_tap' in now and 'right_grip_tap' not in before)

    def test_a_quick_hard_squeeze_is_one_tap_and_a_long_one_is_not(self):
        frames = [self.squeeze(0.1) for _ in range(3)] + [self.squeeze(0.95) for _ in range(10)] + [self.squeeze(0.1) for _ in range(30)]
        self.assertEqual(self.taps(frames), 1)
        self.assertTrue(any('right_grip_hard' in f for f in frames))                  # the hard squeeze itself is still there while it lasts
        long_one = [self.squeeze(0.95) for _ in range(40)] + [self.squeeze(0.1) for _ in range(30)]       # 0.4 s: past the 250 ms tap time
        self.assertEqual(self.taps(long_one), 0)

    def test_the_tap_time_is_a_setting_and_a_tap_is_a_press_a_game_can_see(self):
        tuning = {'tap_ms': 500}
        frames = [self.squeeze(0.95, tuning=tuning) for _ in range(40)] + [self.squeeze(0.1, tuning=tuning) for _ in range(30)]
        self.assertEqual(self.taps(frames), 1)
        on = [('right_grip_tap' in f) for f in frames]
        self.assertTrue(9 <= sum(on) <= 11)                                             # about 100 ms at 10 ms frames

    def test_the_tap_time_can_go_down_to_ten_milliseconds(self):
        t = im.clean_tuning({'tap_ms': 10})
        self.assertEqual(t['tap_ms'], 10)
        self.assertEqual(im.step_tuning(t, 'tap_ms', -1)['tap_ms'], 10)                 # the lowest step
        self.assertEqual(im.step_tuning(t, 'tap_ms', 1)['tap_ms'], 20)
        self.assertEqual(im.TUNING['tap_ms'], 250)
        tuning = {'tap_ms': 10}
        frames = [self.squeeze(0.95, tuning=tuning) for _ in range(3)] + [self.squeeze(0.1, tuning=tuning) for _ in range(20)]     # 30 ms: too long for a 10 ms tap
        self.assertEqual(self.taps(frames), 0)
        frames = [self.squeeze(0.95, tuning=tuning)] + [self.squeeze(0.1, tuning=tuning, advance=0.008)] + [self.squeeze(0.1, tuning=tuning) for _ in range(20)]   # let go 8 ms later
        self.assertEqual(self.taps(frames), 1)

    def test_each_quick_squeeze_in_turn_gives_its_own_tap(self):
        frames = []
        for _ in range(3):
            frames += [self.squeeze(0.95) for _ in range(8)] + [self.squeeze(0.1) for _ in range(12)]
        self.assertEqual(self.taps(frames), 3)

    def test_the_light_click_waits_for_the_hard_press_when_the_wait_is_on(self):
        tuning = {'hard_settle_ms': 60, 'pad_hard': 0.6}
        pad = lambda force, click=True: self.frame({'left': {'pad_click': click, 'pad': (0.0, 0.0), 'pad_force': force}}, tuning)
        frames = [pad(0.3) for _ in range(3)] + [pad(0.9) for _ in range(10)] + [pad(0.0, False) for _ in range(3)]
        self.assertFalse(any('left_pad_press' in f for f in frames))                    # it went hard inside the wait: only the hard press fired
        self.assertTrue(any('left_pad_hard' in f for f in frames))
        light = [pad(0.3) for _ in range(3)]
        self.assertNotIn('left_pad_press', light[0])                                    # waiting
        light += [pad(0.3) for _ in range(8)]
        self.assertIn('left_pad_press', light[-1])                                      # no hard press came: the click fires, a little late
        pad(0.0, False)

    def test_with_the_wait_off_the_click_fires_at_once_as_before(self):
        out = self.frame({'left': {'pad_click': True, 'pad': (0.0, 0.0), 'pad_force': 0.9}}, {'hard_settle_ms': 0})
        self.assertEqual(out, {'left_pad_press', 'left_pad_hard'})

    def test_a_finger_curl_waits_for_its_harder_level_too(self):
        tuning = {'hard_settle_ms': 60}
        curl = lambda v: self.frame({'left': {'curl': [0.0, 0.0, v, 0.0, 0.0]}}, tuning)
        frames = [curl(0.6) for _ in range(3)] + [curl(0.95) for _ in range(10)]
        self.assertFalse(any('left_middle_curl' in f for f in frames))
        self.assertTrue(any('left_middle_hard' in f for f in frames))
        for _ in range(3):
            curl(0.0)
        slow = [curl(0.6) for _ in range(10)]
        self.assertNotIn('left_middle_curl', slow[0])
        self.assertIn('left_middle_curl', slow[-1])


if __name__ == '__main__':
    unittest.main()
