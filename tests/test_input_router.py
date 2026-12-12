import copy
import unittest

import input_map as im
import input_router as ir

RIG = {'controls': [
    {'id': 'x', 'kind': 'button', 'label': 'X', 'numbers': {'press': 2}, 'parts': []},
    {'id': 'dial', 'kind': 'encoder', 'label': 'Dial', 'numbers': {'cw': 22, 'ccw': 23, 'push': 24}, 'parts': []},
    {'id': 'pad', 'kind': 'dpad', 'label': 'D-pad', 'numbers': {}, 'parts': []}]}
BOUND = {name: True for name in im.ACTIONS}
SILENT = {name: False for name in im.ACTIONS}


def sides(**hands):
    base = {'a': False, 'b': False, 'stick_click': False, 'stick': (0.0, 0.0), 'pad_click': False, 'pad': (0.0, 0.0)}
    return {side: {**base, **hands.get(side, {})} for side in ('left', 'right')}


def store():
    profile = im.new_profile('Test')
    im.assign(profile, 0, 'left_a', 'x', 'press')
    im.set_xbox(profile, 0, 'left_a', 'A')
    im.assign(profile, 0, 'left_pad_right', 'dial', 'cw')
    im.assign(profile, 0, 'right_stick_up', 'pad', 'up')
    im.assign(profile, 0, 'right_a', 'stick_left_axes', 'fn')
    im.assign(profile, 0, 'right_b', 'place_wheel', 'fn')
    im.assign(profile, 0, 'left_b', 'steer_toggle', 'fn')
    im.assign(profile, 0, 'right_pad_press', 'wheel_toggle', 'fn')
    return {'version': 1, 'default': 'Test', 'active': 'Test', 'profiles': [profile]}


class RouterTests(unittest.TestCase):
    def setUp(self):
        self.now = [100.0]
        self.router = ir.InputRouter(clock=lambda: self.now[0])
        self.settings = {'input_profiles': store()}

    def route(self, inputs, bound=BOUND, settings=None):
        return self.router.route({'inputs': inputs, 'inputs_bound': bound}, settings or self.settings, RIG)

    def test_nothing_is_routed_until_steamvr_has_the_new_inputs_bound(self):
        self.assertIsNone(self.route(sides(left={'a': True}), bound=SILENT))
        self.assertIsNone(self.router.route({}, self.settings, RIG))
        self.assertIsNone(self.router.route(None, self.settings, RIG))
        self.assertIsNotNone(self.route(sides(), bound={**SILENT, 'in_a': True}))          # one bound action is enough

    def test_a_pressed_input_gives_wheel_xbox_and_part(self):
        out = self.route(sides(left={'a': True}))
        self.assertEqual((out.wheel, out.xbox, out.parts, out.held), ([2], {'A'}, {'x': 1.0}, ['left_a']))
        out = self.route(sides())
        self.assertEqual((out.wheel, out.xbox, out.parts), ([], set(), {}))

    def test_the_dpad_is_given_to_the_gamepad_as_its_dpad(self):
        out = self.route(sides(right={'stick': (0.0, 0.9)}))
        self.assertEqual(out.hat, frozenset({'up'}))
        self.assertEqual(out.gamepad_buttons(), {'DPAD_UP'})
        out = self.route(sides(left={'a': True}, right={'stick': (0.0, 0.9)}))
        self.assertEqual(out.gamepad_buttons(), {'A', 'DPAD_UP'})

    def test_a_dial_step_stays_visible_for_a_moment(self):
        out = self.route(sides(left={'pad_click': True, 'pad': (0.9, 0.0)}))
        self.assertEqual(out.turns, {'dial': 1})
        self.assertEqual(out.parts, {'dial': 1.0})
        self.now[0] += 0.05
        self.assertEqual(self.route(sides()).parts, {'dial': 1.0})
        self.now[0] += 0.5
        self.assertEqual(self.route(sides()).parts, {})

    def test_dial_steps_are_counted_with_their_direction_for_the_3d_dial(self):
        self.assertEqual(self.route(sides()).turn_totals, {})
        out = self.route(sides(left={'pad_click': True, 'pad': (0.9, 0.0)}))
        self.assertEqual(out.turn_totals, {'dial': 1})
        self.route(sides())
        self.route(sides(left={'pad_click': True, 'pad': (0.9, 0.0)}))
        self.route(sides())
        self.assertEqual(self.route(sides()).turn_totals, {'dial': 2})                      # steps that come faster than the display resets still all count

    def test_a_stick_sends_its_analog_position_only_in_axes_mode(self):
        left = {'stick': (0.3, -0.4)}
        self.settings['input_profiles']['tuning'] = {**self.settings['input_profiles'].get('tuning', {}), 'stick_dead': 0.0}      # no dead zone: the raw position
        self.assertEqual(self.route(sides(left=left)).sticks['left'], (0.0, 0.0))
        out = self.route(sides(left=left, right={'a': True}))            # right A holds "left stick: analog axes"
        self.assertEqual((out.axes['left'], out.sticks['left']), (True, (0.3, -0.4)))
        self.assertEqual(out.sticks['right'], (0.0, 0.0))

    def test_place_wheel_follows_the_hand_of_its_input_and_the_steering_toggle_reports_whether_it_has_an_input(self):
        out = self.route(sides(right={'b': True}))
        self.assertEqual(out.place, {'left': False, 'right': True})
        out = self.route(sides(left={'b': True}))
        self.assertTrue(out.steer_toggle)
        self.assertTrue(out.steer_toggle_bound)
        plain = copy.deepcopy(self.settings)
        im.clear(plain['input_profiles']['profiles'][0], 0, 'left_b')
        self.assertFalse(self.route(sides(), settings=plain).steer_toggle_bound)

    def test_the_wheel_toggle_acts_once(self):
        out = self.route(sides(right={'pad_click': True, 'pad': (0.0, 0.0)}))
        self.assertEqual(out.events, {'wheel_toggle'})
        self.assertEqual(self.route(sides(right={'pad_click': True})).events, set())

    def test_the_hold_rules_decide_who_holds_the_wheel(self):
        settings = {'input_profiles': store()}
        settings['input_profiles']['hold'] = im.hold_toggle(None, 'left', 0, 'pad_touch')       # left: grip squeeze AND thumb on the pad
        settings['input_profiles']['tuning'] = im.clean_tuning({'touch_delay_ms': 0})
        raw = sides(left={'grip_force': 0.5})
        out = self.router.route({'inputs': raw, 'inputs_bound': BOUND, 'left': (True, True, 0.0)}, settings, RIG)
        self.assertEqual(out.hold, {'left': False, 'right': False})                                # squeezing alone is not enough here
        raw['left']['pad_touch'] = True
        self.now[0] += 1
        out = self.router.route({'inputs': raw, 'inputs_bound': BOUND, 'left': (True, True, 0.0)}, settings, RIG)
        self.assertEqual(out.hold, {'left': True, 'right': False})


    def test_a_changed_profile_starts_clean(self):
        profile = self.settings['input_profiles']['profiles'][0]
        im.set_mode(profile, 0, 'left_a', 'toggle')
        self.route(sides(left={'a': True}))
        self.route(sides())
        self.assertEqual(self.route(sides()).wheel, [2])                                  # latched on
        self.settings = {'input_profiles': copy.deepcopy(self.settings['input_profiles'])}      # an edit makes a new store object
        self.assertEqual(self.route(sides()).wheel, [])

    def test_going_back_to_the_older_binding_forgets_what_was_held(self):
        self.route(sides(left={'a': True}))
        self.assertIsNone(self.route(sides(), bound=SILENT))
        self.assertEqual(self.route(sides()).wheel, [])


class LevelsTests(unittest.TestCase):
    def test_live_levels_give_force_then_touch_for_each_hand(self):
        raw = sides(left={'pad_force': 0.724, 'grip_force': 0.3, 'pad_touch': True, 'stick_touch': True}, right={'pad_force': 1.4, 'grip_touch': True, 'a_touch': True})
        self.assertEqual(ir.live_levels(raw), [0.72, 0.3, 1.0, 0.0] + [1, 0, 0, 0, 1, 0] + [0, 1, 1, 0, 0, 0] + [0, 0] + [0.0] * 10)
        self.assertEqual(ir.live_levels(None), [0.0] * 4 + [0] * 12 + [0, 0] + [0.0] * 10)
        self.assertEqual(ir.live_levels(None, {'left': True, 'right': False})[16:18], [1, 0])
        raw = sides(left={'curl': [0.1, 0.2, 0.93, 0.4, 0.5]})
        self.assertEqual(ir.live_levels(raw)[18:28], [0.1, 0.2, 0.93, 0.4, 0.5] + [0.0] * 5)


if __name__ == '__main__':
    unittest.main()


class WheelHatTests(unittest.TestCase):
    def test_every_direction_has_its_hat_position_clockwise_from_up(self):
        cases = [((), 0), (('up',), 1), (('up', 'right'), 2), (('right',), 3), (('down', 'right'), 4),
                 (('down',), 5), (('down', 'left'), 6), (('left',), 7), (('up', 'left'), 8)]
        for held, expected in cases:
            self.assertEqual(ir.hat_value(held), expected, held)

    def test_opposite_directions_cancel_like_a_real_hat_switch(self):
        self.assertEqual(ir.hat_value(('up', 'down')), 0)
        self.assertEqual(ir.hat_value(('left', 'right')), 0)
        self.assertEqual(ir.hat_value(('up', 'down', 'right')), 3)       # what is left of the cancelled pair still counts
        self.assertEqual(ir.hat_value(None), 0)

    def test_a_routed_frame_reports_the_hat_for_the_wheel(self):
        class Out:
            wheel, xbox, parts, axes, events, place, held, turns = [], [], {}, {}, [], {}, [], {}
            steer_toggle = False
            hat = frozenset({'down', 'right'})
        self.assertEqual(ir.Routed(Out(), {}, True).hat_position(), 4)       # down + right = south-east
