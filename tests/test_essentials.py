"""Essentials: the first setup's answers become profile changes, only when applied, without taking inputs from other jobs unless told to."""
import copy
import unittest

import assign_page as ap
import essentials as es
import input_map as im
import panel_ui


def store(generic=True):
    s = im.new_store(None)
    s['profiles'][0].update(layers=[{}, {}], shift=None)
    return s


def answers(**c):
    return dict(es.DEFAULTS, **c)


def started(st=None):
    """A page that has opened Essentials and drawn it once (that first draw fills in the starting answers)."""
    ui = {}
    es.apply_ui(ui, 'start')
    es.view({'s': {'gamepad': False}}, ui, st or store(), None)
    return ui


class Apply(unittest.TestCase):
    def run_it(self, st=None, settings=None, **c):
        st = st or store()
        report, changes = es.apply(st, None, answers(**c), settings or {})
        return ap.active(st)['layers'][0], report, changes, st

    def test_swapping_the_triggers_changes_only_the_setting(self):
        _, _, changes, _ = self.run_it(pedals='swap', settings={'swap_pedals': False, 'gamepad': True})
        self.assertEqual(changes, {'swap_pedals': True})
        _, _, changes, _ = self.run_it(settings={'swap_pedals': False, 'gamepad': True})
        self.assertEqual(changes, {})

    def test_a_stick_shifts_as_buttons_and_the_dpad_takes_the_other_stick(self):
        layer, _, _, st = self.run_it(shift='sr_v', dpad='sl')
        self.assertEqual((layer['right_stick_up']['control'], layer['right_stick_down']['control']), ('gear_up', 'gear_down'))
        self.assertEqual(layer['left_stick_up']['function'], 'hat1_up')
        self.assertEqual(layer['left_stick_left']['function'], 'hat1_left')
        profile = ap.active(st)
        self.assertEqual(profile['stick_start'], {'left': 'directions', 'right': 'directions'})

    def test_confirm_and_back_send_a_wheel_button_and_an_xbox_button(self):
        layer, _, changes, _ = self.run_it(confirm='ra', back='rb', layout='west')
        self.assertEqual((layer['right_a']['xbox'], layer['right_b']['xbox']), ('A', 'B'))
        self.assertTrue(layer['right_a']['control'] and layer['right_b']['control'])
        self.assertNotEqual(layer['right_a']['control'], layer['right_b']['control'])
        self.assertTrue(changes['gamepad'])                                                  # the Xbox pad has to be on for the game to see it

    def test_the_japanese_layout_swaps_the_two_xbox_buttons(self):
        layer, _, _, _ = self.run_it(confirm='ra', back='rb', layout='jp')
        self.assertEqual((layer['right_a']['xbox'], layer['right_b']['xbox']), ('B', 'A'))

    def test_a_button_that_already_sends_a_wheel_button_keeps_it(self):
        st = store()
        im.assign(ap.active(st), 0, 'right_a', 'wheel_button_7', 'press')
        layer, _, _, _ = self.run_it(st, confirm='ra', back='rb')
        self.assertEqual(layer['right_a']['control'], 'wheel_button_7')
        self.assertEqual(layer['right_a']['xbox'], 'A')

    def test_an_input_doing_something_else_is_kept_unless_replace_is_on(self):
        st = store()
        im.assign(ap.active(st), 0, 'right_stick_up', 'wheel_button_3', 'press')
        layer, report, _, _ = self.run_it(st, shift='sr_v', dpad='sl')
        self.assertEqual(layer['right_stick_up']['control'], 'wheel_button_3')
        self.assertIn('kept', [r['state'] for r in report])
        st = store()
        im.assign(ap.active(st), 0, 'right_stick_up', 'wheel_button_3', 'press')
        layer, _, _, _ = self.run_it(st, shift='sr_v', dpad='sl', replace='1')
        self.assertEqual(layer['right_stick_up']['control'], 'gear_up')

    def test_the_wheels_old_gear_inputs_are_freed_when_gears_move(self):
        st = store()
        im.assign(ap.active(st), 0, 'right_stick_left', 'gear_up', 'press')                   # how the starter profile shifted
        layer, _, _, _ = self.run_it(st, shift='f_r', dpad='sl')
        self.assertNotIn('right_stick_left', layer)
        self.assertEqual(layer['right_a']['control'], 'gear_up')

    def test_trackpad_directions_become_the_hat_without_touching_a_stick(self):
        layer, _, _, st = self.run_it(shift='f_r', dpad='tr')
        self.assertEqual(layer['right_pad_touch_up']['function'], 'hat1_up')
        self.assertEqual(ap.active(st)['stick_start'], store()['profiles'][0]['stick_start'])


class Rules(unittest.TestCase):
    def test_two_jobs_cannot_share_a_stick_or_a_button(self):
        self.assertTrue(es.problems(answers(shift='sl_v', dpad='sl')))
        self.assertTrue(es.problems(answers(shift='f_r', confirm='ra', back='lb')))
        self.assertTrue(es.problems(answers(confirm='ra', back='ra')))
        self.assertFalse(es.problems(answers()))

    def test_choosing_a_shifting_stick_moves_the_dpad_to_the_other_one(self):
        ui = started()
        es.apply_ui(ui, 'set:dpad:sr')
        es.apply_ui(ui, 'set:shift:sr_v')
        self.assertEqual(ui['ess']['c']['dpad'], 'sl')

    def test_unknown_answers_are_refused(self):
        ui = started()
        before = dict(ui['ess']['c'])
        es.apply_ui(ui, 'set:shift:nonsense')
        es.apply_ui(ui, 'set:bogus:x')
        self.assertEqual(ui['ess']['c'], before)


class Defaults(unittest.TestCase):
    def test_a_profile_that_already_shifts_with_a_stick_starts_there(self):
        st = store()
        profile = ap.active(st)
        im.assign(profile, 0, 'right_stick_left', 'gear_down', 'press')
        im.assign(profile, 0, 'right_stick_right', 'gear_up', 'press')
        self.assertEqual(es.default_choices(st, None)['shift'], 'sr_h')
        self.assertEqual(es.default_choices(st, None)['dpad'], 'sl')

    def test_busy_inputs_are_skipped_when_picking_the_first_free_way_to_shift(self):
        st = store()
        im.assign(ap.active(st), 0, 'right_stick_up', 'wheel_button_3', 'press')
        self.assertEqual(es.default_choices(st, None)['shift'], 'sl_v')

    def test_confirm_and_back_stay_off_the_buttons_that_shift(self):
        st = store()
        profile = ap.active(st)
        for key in ('right_stick_up', 'right_stick_down', 'left_stick_up', 'left_stick_down', 'right_stick_left', 'right_stick_right', 'left_stick_left', 'left_stick_right'):
            im.assign(profile, 0, key, 'wheel_button_1', 'press') if key == 'right_stick_up' else im.assign(profile, 0, key, f'wheel_button_{len(profile["layers"][0]) + 2}', 'press')
        c = es.default_choices(st, None)
        self.assertEqual(c['shift'], 'f_r')
        self.assertFalse(es.problems(c))
        self.assertEqual((c['confirm'], c['back']), ('la', 'lb'))

    def test_the_review_says_it_once_when_a_shifting_input_is_left_alone(self):
        st = store()
        im.assign(ap.active(st), 0, 'right_stick_up', 'wheel_button_3', 'press')
        im.assign(ap.active(st), 0, 'right_stick_down', 'wheel_button_4', 'press')
        report, _ = es.apply(st, None, answers(shift='sr_v', dpad='sl'), {})
        shifting = [r for r in report if r['what'] == 'Shifting']
        self.assertEqual(len(shifting), 1)
        self.assertEqual(shifting[0]['state'], 'kept')

    def test_an_option_that_would_be_left_alone_says_so_before_it_is_picked(self):
        st = store()
        im.assign(ap.active(st), 0, 'right_stick_up', 'wheel_button_3', 'press')
        shift = [o for o in es.options('shift', answers(), st, None) if o['value'] == 'sr_v'][0]
        self.assertIn('left alone', shift['note'])


class Flow(unittest.TestCase):
    def test_apply_is_a_bind_action_and_writes_the_flag_and_settings(self):
        action = es.apply_action(answers(pedals='swap'))
        self.assertTrue(ap.valid_bind(action[5:]))
        out = panel_ui.reduce({'input_profiles': store(), 'swap_pedals': False, 'gamepad': False}, action)
        self.assertTrue(out['swap_pedals'])
        self.assertTrue(out['gamepad'])
        self.assertEqual(out['input_profiles']['essentials'], 'done')

    def test_conflicting_or_made_up_apply_actions_do_nothing(self):
        self.assertFalse(ap.valid_bind('ess:apply:std:sl_v:ra:rb:west:sl:0'))
        self.assertFalse(ap.valid_bind('ess:apply:std:zzz:ra:rb:west:sl:0'))
        self.assertFalse(ap.valid_bind('ess:apply:std'))

    def test_skip_only_remembers_the_choice_and_changes_no_bindings(self):
        st = store()
        out = panel_ui.reduce({'input_profiles': st}, 'bind:ess:skip')
        self.assertEqual(out['input_profiles']['essentials'], 'skipped')
        self.assertEqual(out['input_profiles']['profiles'], st['profiles'])
        self.assertEqual(panel_ui.reduce({'input_profiles': out['input_profiles']}, 'bind:ess:skip'), {})

    def test_the_first_visit_shows_the_choice_and_later_ones_do_not(self):
        model = {'s': {'gamepad': False}}
        st = store()
        self.assertEqual(es.view(model, {}, st, None)['mode'], 'gate')
        st['essentials'] = 'done'
        self.assertIsNone(es.view(model, {}, st, None))
        ui = {}
        es.apply_ui(ui, 'start')
        view = es.view(model, ui, st, None)                                                    # the Essentials button runs it again any time
        self.assertEqual((view['mode'], view['step']), ('step', 'pedals'))

    def test_the_review_lists_what_will_happen_and_writes_nothing(self):
        model = {'s': {'gamepad': False}}
        st = store()
        before = copy.deepcopy(st)
        ui = started(st)
        es.apply_ui(ui, 'go:review')
        view = es.view(model, ui, st, None)
        self.assertTrue(view['report'])
        self.assertTrue(view['action'].startswith('bind:ess:apply:'))
        self.assertEqual(st, before)

    def test_applying_ends_the_wizard_on_the_assign_page(self):
        ui = ap.new_state()
        ui['ess'] = es.new_state()
        panel_ui.apply_ui(ui, es.apply_action(answers()))
        self.assertEqual((ui['ess'], ui['sub']), ('off', 'assign'))

    def test_the_flag_survives_saving_and_loading(self):
        st = store()
        st['essentials'] = 'done'
        self.assertEqual(im.clean_store(copy.deepcopy(st))['essentials'], 'done')


if __name__ == '__main__':
    unittest.main()
