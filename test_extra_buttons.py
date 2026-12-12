"""Extra Windows buttons for grip, curl and hard inputs; the 5 % grip minimum; numbered RS50 paddles."""
import unittest

import input_map as im
import wheel_profile as wp


def rig_with(*ids):
    return {'controls': [{'id': i, 'kind': 'paddle', 'label': i, 'numbers': {'press': n}, 'parts': []} for i, n in ids]}


class GripMinimum(unittest.TestCase):
    def test_grip_hard_goes_down_to_five_percent(self):
        self.assertEqual(im.TUNING_STEPS['grip_hard'][0], 0.05)
        t = im.clean_tuning({'grip_hard': 0.3})
        for _ in range(8):
            t = im.step_tuning(t, 'grip_hard', -1)
        self.assertEqual(t['grip_hard'], 0.05)
        self.assertEqual(im.clean_tuning({'grip_hard': 0.05})['grip_hard'], 0.05)

    def test_a_light_squeeze_is_a_hard_press_and_a_quick_one_a_tap(self):
        clock = [0.0]
        d = im.Decoder(clock=lambda: clock[0])
        tuning = {'grip_hard': 0.05, 'tap_ms': 250}
        clock[0] = 0.0
        self.assertEqual(d.update({'right': {'grip_force': 0.06}}, tuning), {'right_grip_hard'})
        clock[0] = 0.1
        d.update({'right': {'grip_force': 0.0}}, tuning)
        clock[0] = 0.11
        self.assertIn('right_grip_tap', d.update({'right': {'grip_force': 0.0}}, tuning))


class ExtraButtons(unittest.TestCase):
    def store(self):
        store = im.new_store(None)
        store['profiles'][0]['layers'][0]['right_grip_tap'] = {'control': 'gear_up', 'slot': 'press', 'mode': 'hold', 'xbox': None, 'function': None}
        return store

    def test_numbers_avoid_the_rs50_and_are_unique(self):
        used = {n for _, _, nums in wp.RS50.values() for n in nums.values()}
        self.assertFalse(used & set(im.EXTRA_NUMBERS))
        self.assertEqual(len(set(im.EXTRA_NUMBERS)), len(im.EXTRA_NUMBERS))
        self.assertGreaterEqual(len(im.EXTRA_NUMBERS), 26)
        self.assertEqual(len(im.EXTRA_INPUTS), 26)

    def auto_store(self):
        """What the first extras build produced: every free input on the next extra number, flagged True."""
        store = self.store()
        layer = store['profiles'][0]['layers'][0]
        numbers = iter(im.EXTRA_NUMBERS)
        for key in im.EXTRA_INPUTS:
            if key not in layer:
                layer[key] = {'control': None, 'slot': None, 'mode': 'hold', 'xbox': None, 'function': f'extra_{next(numbers)}'}
        store['extras'] = True
        return store

    def test_a_fresh_store_sends_nothing_for_unbound_inputs(self):
        store = self.store()
        im.map_extras(store)
        layer = store['profiles'][0]['layers'][0]
        self.assertFalse([k for k, b in layer.items() if (b.get('function') or '').startswith('extra_')])
        res = im.Resolver(store['profiles'][0], rig_with(('gear_up', 5)))
        self.assertEqual(res.update({'left_index_curl', 'right_grip_hard', 'left_grip_touch'}).wheel, set())

    def test_the_automatic_bindings_of_the_first_build_are_taken_out_once(self):
        store = self.auto_store()
        self.assertTrue(im.map_extras(store))
        layer = store['profiles'][0]['layers'][0]
        self.assertFalse([k for k, b in layer.items() if (b.get('function') or '').startswith('extra_')])
        self.assertEqual(layer['right_grip_tap']['control'], 'gear_up')            # a real binding stays
        self.assertEqual(store['extras'], 2)
        self.assertFalse(im.map_extras(store))
        layer['left_index_curl'] = {'control': None, 'slot': None, 'mode': 'hold', 'xbox': None, 'function': 'extra_20'}
        self.assertFalse(im.map_extras(store))                                    # what a person binds later stays

    def test_a_hand_made_extra_binding_survives_the_clean_up(self):
        store = self.auto_store()
        layer = store['profiles'][0]['layers'][0]
        layer['left_thumb_curl'] = {'control': None, 'slot': None, 'mode': 'hold', 'xbox': None, 'function': 'extra_21'}      # moved off its automatic number
        im.map_extras(store)
        self.assertEqual(layer['left_thumb_curl']['function'], 'extra_21')

    def test_the_flag_survives_cleaning(self):
        store = self.store()
        im.map_extras(store)
        self.assertEqual(im.clean_store(store)['extras'], 2)

    def test_a_held_input_sends_its_wheel_button_and_lets_go(self):
        store = self.store()
        profile = store['profiles'][0]
        im.assign(profile, 0, 'left_grip_hard', 'extra_15', 'fn')
        im.assign(profile, 0, 'right_index_hard', 'extra_40', 'fn')
        res = im.Resolver(profile, rig_with(('gear_up', 5)))
        self.assertEqual(sorted(res.update({'left_grip_hard', 'left_grip_touch'}).wheel), [15])
        self.assertEqual(res.update({'right_index_hard'}).wheel, {40})
        self.assertEqual(res.update(set()).wheel, set())

    def test_the_assign_page_lists_them_and_can_bind_one(self):
        import assign_page
        names = {f['id'] for f in assign_page.function_controls(True)}
        self.assertTrue(set(im.EXTRA_FUNCTIONS) <= names)
        self.assertFalse(set(im.EXTRA_FUNCTIONS) & {f['id'] for f in assign_page.function_controls()})     # the Tk pages keep their short list
        profile = im.new_profile()
        im.assign(profile, 0, 'left_ring_curl', 'extra_20', 'fn')
        self.assertEqual(profile['layers'][0]['left_ring_curl']['function'], 'extra_20')


class GripTap(unittest.TestCase):
    def squeeze(self, up, hold, down, peak=0.4, limit=0.10, tap=100, hz=90):
        """The times (ms) the grip tap is held for a squeeze that rises over `up` ms, stays, and falls over `down` ms."""
        clock = [0.0]
        d = im.Decoder(clock=lambda: clock[0])
        seen = []
        for i in range(int((up + hold + down + 400) * hz / 1000)):
            t = i * 1000 / hz
            clock[0] = t / 1000
            f = peak * t / up if t < up else peak if t < up + hold else max(0, peak * (1 - (t - up - hold) / down))
            if 'right_grip_tap' in d.update({'right': {'grip_force': f}}, {'grip_hard': limit, 'tap_ms': tap}):
                seen.append(t)
        return seen

    def test_a_quick_squeeze_is_a_tap_even_with_a_low_threshold_and_a_short_window(self):
        self.assertTrue(self.squeeze(60, 20, 60))

    def test_the_tap_is_held_long_enough_for_a_game_or_joy_cpl_to_see(self):
        seen = self.squeeze(60, 20, 60)
        self.assertGreaterEqual(seen[-1] - seen[0] + 1000 / 90, im.TAP_ON * 1000 - 1000 / 90)

    def test_a_long_squeeze_is_not_a_tap(self):
        self.assertFalse(self.squeeze(250, 400, 250, tap=250))

    def test_a_slow_fade_after_letting_go_does_not_make_a_tap_too_slow(self):
        self.assertTrue(self.squeeze(60, 20, 200, tap=200))


class TwoHats(unittest.TestCase):
    def profile(self):
        profile = im.new_profile()
        for n, side in ((1, 'left'), (2, 'right')):
            for d in im.HAT_DIRECTIONS:
                im.assign(profile, 0, f'{side}_pad_{d}', f'hat{n}_{d}', 'fn')
        return profile

    def test_each_pad_drives_its_own_hat(self):
        res = im.Resolver(self.profile(), rig_with(('gear_up', 5)))
        out = res.update({'left_pad_up', 'left_pad_right'})
        self.assertEqual((out.hat, out.hat2), (frozenset({'up', 'right'}), frozenset()))
        out = res.update({'right_pad_down'})
        self.assertEqual((out.hat, out.hat2), (frozenset(), frozenset({'down'})))
        out = res.update({'left_pad_left', 'right_pad_up'})
        self.assertEqual((out.hat, out.hat2), (frozenset({'left'}), frozenset({'up'})))

    def test_the_router_gives_the_wheel_both_hat_positions(self):
        import input_router as ir
        res = im.Resolver(self.profile(), rig_with(('gear_up', 5)))
        routed = ir.Routed(res.update({'left_pad_up', 'right_pad_right', 'right_pad_down'}), {}, False)
        self.assertEqual((routed.hat_position(), routed.hat2_position()), (1, 4))          # up; down and right is south-east

    def test_hat_functions_are_listed_for_the_assign_page_and_survive_cleaning(self):
        import assign_page
        self.assertTrue(set(im.HAT_FUNCTIONS) <= {f['id'] for f in assign_page.function_controls(True)})
        store = im.new_store(None)
        store['profiles'][0] = self.profile()
        self.assertEqual(im.clean_store(store)['profiles'][0]['layers'][0]['right_pad_up']['function'], 'hat2_up')


class UpgradeLayout(unittest.TestCase):
    def test_thumbsticks_start_as_analog_axes_once(self):
        store = im.new_store(None)
        self.assertEqual(store['profiles'][0]['stick_start'], {'left': 'directions', 'right': 'directions'})
        self.assertTrue(im.upgrade_layout(store))
        self.assertEqual(store['profiles'][0]['stick_start'], {'left': 'axes', 'right': 'axes'})
        store['profiles'][0]['stick_start']['left'] = 'directions'                       # a person's later choice stays
        self.assertFalse(im.upgrade_layout(store))
        self.assertEqual(im.clean_store(store)['axes_start'], 2)
        self.assertEqual(store['profiles'][0]['stick_start']['left'], 'directions')


class RS50Paddles(unittest.TestCase):
    def test_the_gear_paddles_have_windows_buttons(self):
        self.assertEqual(wp.RS50['right_paddle'][2], {'press': 5})
        self.assertEqual(wp.RS50['left_paddle'][2], {'press': 6})


if __name__ == '__main__':
    unittest.main()
