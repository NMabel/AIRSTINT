import os
os.environ['AIRSTINT_NO_PICTURES'] = '1'                  # tests never draw the real controllers from the Steam install
import copy
import unittest

import assign_page as ap
import carbon_dashboard
import input_map as im
import panel_ui

RIG = {'controls': [
    {'id': 'x', 'kind': 'button', 'label': 'X', 'numbers': {'press': 2}, 'parts': [], 'pivot': [-0.2, 0.1, 0.0]},
    {'id': 'y', 'kind': 'button', 'label': 'Y', 'numbers': {'press': 4}, 'parts': [], 'pivot': [0.2, 0.1, 0.0]},
    {'id': 'dial', 'kind': 'encoder', 'label': 'Left dial', 'numbers': {'cw': 22, 'ccw': 23, 'push': 24}, 'parts': [], 'pivot': [-0.2, -0.1, 0.0]},
    {'id': 'pad', 'kind': 'dpad', 'label': 'D-pad', 'numbers': {}, 'parts': [], 'pivot': [0.0, 0.0, 0.0]},
    {'id': 'gear_up', 'kind': 'paddle', 'label': 'Gear up paddle', 'numbers': {}, 'parts': [], 'pivot': [0.3, 0.0, -0.1]},
    {'id': 'rev_led_01', 'kind': 'rev_led', 'label': 'Rev Led 01', 'parts': [], 'pivot': [0, 0, 0]}]}


def settings(rig=RIG):
    return {'input_profiles': im.new_store(rig), 'gamepad': False}


def apply(s, action):
    """What a surface does with a click: the page first, then the settings."""
    ui = s.setdefault('_ui', panel_ui.new_ui())
    if panel_ui.apply_ui(ui, action):
        return {}
    changes = panel_ui.reduce(s, action)
    s.update(changes)
    return changes


class PageStateTests(unittest.TestCase):
    def test_selecting_a_control_twice_lets_go_of_it_and_a_slot_can_be_chosen(self):
        ui = panel_ui.new_ui()
        panel_ui.apply_ui(ui, 'asg:w:dial:cw')
        self.assertEqual((ui['wsel'], ui['slot']), ('dial', 'cw'))
        panel_ui.apply_ui(ui, 'asg:slot:ccw')
        self.assertEqual(ui['slot'], 'ccw')
        panel_ui.apply_ui(ui, 'asg:w:dial:cw')
        self.assertEqual((ui['wsel'], ui['slot']), (None, None))

    def test_a_controller_part_opens_and_closes(self):
        ui = panel_ui.new_ui()
        panel_ui.apply_ui(ui, 'asg:g:right_pad')
        self.assertEqual(ui['ing'], 'right_pad')
        panel_ui.apply_ui(ui, 'asg:g:right_pad')
        self.assertIsNone(ui['ing'])
        panel_ui.apply_ui(ui, 'asg:g:left_a')                  # every part opens: each has a press and a touch at least
        self.assertEqual(ui['ing'], 'left_a')
        panel_ui.apply_ui(ui, 'asg:g:left_nothing')
        self.assertEqual(ui['ing'], 'left_a')
        panel_ui.apply_ui(ui, 'asg:g:right_stick')
        panel_ui.apply_ui(ui, 'asg:back')
        self.assertIsNone(ui['ing'])

    def test_layer_page_and_shift_pick(self):
        ui = panel_ui.new_ui()
        panel_ui.apply_ui(ui, 'asg:layer:1')
        panel_ui.apply_ui(ui, 'asg:layer:7')
        self.assertEqual(ui['layer'], 1)
        panel_ui.apply_ui(ui, 'asg:sub:list')
        panel_ui.apply_ui(ui, 'asg:sub:nonsense')
        self.assertEqual(ui['sub'], 'list')
        panel_ui.apply_ui(ui, 'asg:shiftpick')
        self.assertEqual(ui['picking'], 'shift')
        panel_ui.apply_ui(ui, 'asg:done')
        self.assertIsNone(ui['picking'])

    def test_unsafe_ids_are_ignored(self):
        ui = panel_ui.new_ui()
        panel_ui.apply_ui(ui, 'asg:w:../../etc:press')
        self.assertIsNone(ui['wsel'])


class BindTests(unittest.TestCase):
    def test_assigning_changes_the_active_profile_and_moves_the_page_to_the_next_slot(self):
        s = settings()
        s['_ui'] = panel_ui.new_ui()
        panel_ui.apply_ui(s['_ui'], 'asg:w:dial:cw')
        changes = apply(s, 'bind:set:0:right_pad_down:dial:cw:ccw')
        profile = ap.active(changes['input_profiles'])
        self.assertEqual(profile['layers'][0]['right_pad_down']['control'], 'dial')
        self.assertEqual(s['_ui']['slot'], 'ccw')

    def test_the_stored_settings_are_never_changed_in_place(self):
        s = settings()
        before = copy.deepcopy(s['input_profiles'])
        panel_ui.reduce(s, 'bind:set:0:right_a:x:press')
        self.assertEqual(s['input_profiles'], before)

    def test_an_unknown_slot_or_input_changes_nothing_and_every_stick_direction_can_be_assigned(self):
        s = settings()
        self.assertEqual(panel_ui.reduce(s, 'bind:set:0:right_a:x:sideways'), {})
        self.assertEqual(panel_ui.reduce(s, 'bind:set:0:left_grip:x:press'), {})
        changes = panel_ui.reduce(s, 'bind:set:0:left_stick_up:x:press')
        self.assertEqual(ap.active(changes['input_profiles'])['layers'][0]['left_stick_up']['control'], 'x')

    def test_a_function_is_assigned_like_a_control_and_a_stick_can_be_told_where_to_start(self):
        s = settings()
        apply(s, 'bind:set:0:left_pad_up:stick_left_axes:fn:fn')
        profile = ap.active(s['input_profiles'])
        self.assertEqual(profile['layers'][0]['left_pad_up']['function'], 'stick_left_axes')
        apply(s, 'bind:mode:0:left_pad_up:toggle')
        apply(s, 'bind:start:left:next')
        profile = ap.active(s['input_profiles'])
        self.assertEqual((profile['layers'][0]['left_pad_up']['mode'], profile['stick_start']['left']), ('toggle', 'axes'))
        apply(s, 'bind:start:left:directions')
        self.assertEqual(ap.active(s['input_profiles'])['stick_start']['left'], 'directions')
        self.assertFalse(panel_ui.is_valid_action('bind:start:middle:next'))

    def test_clear_mode_xbox_and_shift(self):
        s = settings(im.generic_rig())
        profile = lambda: ap.active(s['input_profiles'])
        self.assertIn('left_a', profile()['layers'][0])
        apply(s, 'bind:mode:0:left_a:toggle')
        self.assertEqual(profile()['layers'][0]['left_a']['mode'], 'toggle')
        apply(s, 'bind:xbox:0:left_a:next')
        self.assertEqual(profile()['layers'][0]['left_a']['xbox'], 'Y')          # the starter gave it X; next is Y
        apply(s, 'bind:xbox:0:left_a:none')
        self.assertIsNone(profile()['layers'][0]['left_a']['xbox'])
        apply(s, 'bind:clear:0:left_a')
        self.assertNotIn('left_a', profile()['layers'][0])
        apply(s, 'bind:shift:left_stick_click')
        self.assertEqual(profile()['shift'], 'left_stick_click')
        self.assertEqual(panel_ui.reduce(s, 'bind:shift:left_grip'), {})
        apply(s, 'bind:shift:none')
        self.assertIsNone(profile()['shift'])

    def test_profiles_switch_copy_and_become_the_default(self):
        s = settings()
        apply(s, 'bind:prof:new')
        store = s['input_profiles']
        self.assertEqual((store['active'], len(store['profiles']), store['default']), ('Everyday 2', 2, 'Everyday'))
        apply(s, 'bind:prof:default')
        self.assertEqual(s['input_profiles']['default'], 'Everyday 2')
        apply(s, 'bind:prof:next')
        self.assertEqual(s['input_profiles']['active'], 'Everyday')
        self.assertEqual(panel_ui.reduce(s, 'bind:prof:next')['input_profiles']['active'], 'Everyday 2')

    def test_start_over_gives_the_active_profile_this_wheels_usual_layout(self):
        rs50 = {'controls': [{'id': 'left_button_2', 'kind': 'button', 'label': 'X', 'numbers': {'press': 2}, 'parts': []}]}
        panel_ui.set_assign_rig(rs50)
        try:
            s = settings(im.generic_rig())
            apply(s, 'bind:prof:starter')
            self.assertEqual(ap.active(s['input_profiles'])['layers'][0]['left_a']['control'], 'left_button_2')
        finally:
            panel_ui.set_assign_rig(None)

    def test_well_formed_actions_pass_the_vr_command_check_and_malformed_ones_do_not(self):
        for good in ('bind:set:0:left_a:x:press', 'bind:set:1:left_a:x:press:press', 'bind:clear:1:right_stick_up', 'bind:mode:0:left_a:hold',
                     'bind:xbox:0:left_a:next', 'bind:shift:none', 'bind:prof:starter'):
            self.assertTrue(panel_ui.is_valid_action(good), good)
        for bad in ('bind:set:2:left_a:x:press', 'bind:set:0:nonsense:x:press', 'bind:set:0:left_a:x y:press', 'bind:mode:0:left_a:sometimes',
                    'bind:prof:delete', 'bind:set:0:left_a', 'bind:'):
            self.assertFalse(panel_ui.is_valid_action(bad), bad)

    def test_the_profiles_are_a_panel_setting_and_survive_a_snapshot_as_a_copy(self):
        self.assertIn('input_profiles', panel_ui.SETTING_KEYS)
        source = settings()
        copy_ = panel_ui.snapshot(source)
        copy_['input_profiles']['profiles'][0]['name'] = 'changed'
        self.assertEqual(source['input_profiles']['profiles'][0]['name'], 'Everyday')


class ViewTests(unittest.TestCase):
    def test_controls_list_only_what_can_be_given_an_input(self):
        controls = ap.controls_for(RIG)
        self.assertEqual([c['id'] for c in controls], ['x', 'y', 'dial', 'pad', 'gear_up'])
        self.assertEqual(next(c for c in controls if c['id'] == 'dial')['slots'], ['cw', 'ccw', 'push'])
        self.assertEqual(len(ap.controls_for(None)), 34)

    def test_short_labels_fit_a_hotspot(self):
        self.assertEqual([ap.short_label(t) for t in ('L2', 'D-pad', 'Left dial', 'Gear up paddle', 'Gear down paddle', 'View / Create', 'Logo (PS / G1)')],
                         ['L2', 'DP', 'LD', 'UP', 'DN', 'VC', 'LPG'])

    def test_the_hotspots_are_the_controls_placed_on_the_front_picture(self):
        spots = ap.hotspots(RIG)
        self.assertEqual(set(spots), {'x', 'y', 'dial', 'pad', 'gear_up'})
        self.assertLess(spots['x'][0], spots['y'][0])           # the model's left is on the left
        self.assertLess(spots['x'][1], spots['dial'][1])        # and higher up is higher up (smaller y)
        self.assertTrue(all(0 <= x <= 1 and 0 <= y <= 1 for x, y in spots.values()))


class PageDrawingTests(unittest.TestCase):
    def model(self, rig=RIG, **ui):
        from PIL import Image
        view = {'controls': ap.controls_for(rig), 'spots': ap.hotspots(rig), 'picture': Image.new('RGBA', (256, 256), (0, 0, 0, 0)), 'rig': rig}
        m = carbon_dashboard.default_model(assign=view)
        m['s']['input_profiles'] = im.new_store(rig)
        m['ui'].update(page='buttons', **ui)
        return m

    def test_every_state_draws_and_every_pressable_thing_has_an_action_the_panel_understands(self):
        states = [{}, {'wsel': 'dial', 'slot': 'ccw'}, {'wsel': 'pad', 'slot': 'up', 'ing': 'right_pad'}, {'wsel': 'x', 'slot': 'press', 'layer': 1},
                  {'picking': 'shift'}, {'ing': 'left_stick'}, {'sub': 'list'}]
        for ui in states:
            image, hits = carbon_dashboard.render_panel(self.model(**ui))
            self.assertEqual(image.size, (carbon_dashboard.WIDTH, carbon_dashboard.HEIGHT))
            for hit in hits:
                action = hit[4]
                if action.startswith(('asg:', 'bind:')):
                    self.assertTrue(panel_ui.is_ui_action(action) or panel_ui.is_valid_action(action), (ui, action))

    def test_a_model_with_no_named_parts_gets_numbered_keys(self):
        model = self._plain()
        _, hits = carbon_dashboard.render_panel(model)
        self.assertNotIn('asg:wheelgrid', {hit[4] for hit in hits})              # no picture of a wheel that is not the one in use
        wheel_keys = {h[4] for h in hits if h[4].startswith('asg:w:wheel_button_')}
        self.assertEqual(len(wheel_keys), 32)

    def _plain(self):
        m = carbon_dashboard.default_model()
        m['ui'].update(page='buttons')
        return m

    def test_clicking_a_wheel_control_then_an_input_assigns_it(self):
        s = settings()
        s['_ui'] = ui = panel_ui.new_ui()
        ui.update(page='buttons')
        m = self.model()
        m['s'], m['ui'] = s, ui
        hits = {h[4] for h in carbon_dashboard.render_panel(m)[1]}
        self.assertIn('asg:w:x:press', hits)
        apply(s, 'asg:w:x:press')
        m['ui'] = ui
        hits = {h[4] for h in carbon_dashboard.render_panel(m)[1]}
        self.assertIn('asg:g:right_a', hits)
        apply(s, 'asg:g:right_a')
        m['ui'] = ui
        hits = {h[4] for h in carbon_dashboard.render_panel(m)[1]}
        assign = next(a for a in hits if a.startswith('bind:set:0:right_a:'))
        apply(s, assign)
        profile = ap.active(s['input_profiles'])
        self.assertEqual((profile['layers'][0]['right_a']['control'], profile['layers'][0]['right_a']['slot']), ('x', 'press'))
        m['ui'] = ui
        hits = {h[4] for h in carbon_dashboard.render_panel(m)[1]}
        self.assertIn('asg:w:x:press', hits)

    def test_the_tuning_page_steps_the_numbers_and_draws(self):
        s = settings()
        apply(s, 'bind:tune:touch_delay_ms:down')
        self.assertEqual(s['input_profiles']['tuning']['touch_delay_ms'], 30)
        apply(s, 'bind:tune:pad_hard:up')
        self.assertEqual(s['input_profiles']['tuning']['pad_hard'], 0.65)
        self.assertFalse(ap.valid_bind('tune:nothing:up'))
        self.assertFalse(ap.valid_bind('tune:pad_hard:sideways'))
        m = self.model(sub='tune')
        m['s'] = s
        image, hits = carbon_dashboard.render_panel(m)
        actions = {h[4] for h in hits}
        self.assertIn('bind:tune:touch_delay_ms:up', actions)
        self.assertIn('asg:sub:assign', actions)

    def test_every_part_of_a_controller_opens_a_drawer_with_its_inputs(self):
        self.assertEqual(ap.group_inputs('left', 'a'), ['left_a', 'left_a_touch'])
        self.assertEqual(ap.group_inputs('right', 'grip'), ['right_grip_touch', 'right_grip_hard', 'right_grip_tap'])
        self.assertEqual(len(ap.group_inputs('left', 'pad')), 11)
        self.assertEqual({k for g in ap.GROUPS for side in ('left', 'right') for k in ap.group_inputs(side, g)}, set(im.INPUTS))

    def test_the_hold_page_edits_the_rules_and_draws(self):
        s = settings()
        apply(s, 'bind:hold:left:0:pad_touch')
        self.assertEqual(s['input_profiles']['hold']['left'], [['squeeze', 'pad_touch']])
        apply(s, 'bind:holdadd:left')
        apply(s, 'bind:hold:left:1:grip_touch')
        self.assertEqual(s['input_profiles']['hold']['left'], [['squeeze', 'pad_touch'], ['grip_touch']])
        apply(s, 'bind:holddel:left:0')
        self.assertEqual(s['input_profiles']['hold']['left'], [['grip_touch']])
        apply(s, 'bind:holdreset:all')
        self.assertEqual(s['input_profiles']['hold'], im.clean_hold(None))
        for bad in ('hold:left:0:nonsense', 'hold:middle:0:squeeze', 'holddel:left:9', 'holdadd:up'):
            self.assertFalse(ap.valid_bind(bad), bad)
        m = self.model(sub='hold')
        m['s'] = s
        _, hits = carbon_dashboard.render_panel(m)
        self.assertIn('bind:hold:right:0:grip_touch', {h[4] for h in hits})
        self.assertIn('asg:sub:hold', {h[4] for h in carbon_dashboard.render_panel(self.model())[1]})


    def test_the_fingers_tab_and_the_two_finger_groups(self):
        ui = panel_ui.new_ui()
        self.assertEqual(ui['tune_tab'], 'general')
        panel_ui.apply_ui(ui, 'asg:tunetab:fingers')
        self.assertEqual(ui['tune_tab'], 'fingers')
        panel_ui.apply_ui(ui, 'asg:tunetab:nonsense')
        self.assertEqual(ui['tune_tab'], 'fingers')
        self.assertEqual(ap.group_inputs('left', 'curl'), [f'left_{f}_curl' for f in im.FINGERS])
        self.assertEqual(ap.group_inputs('right', 'tight'), [f'right_{f}_hard' for f in im.FINGERS])
        self.assertEqual({k for g in ap.GROUPS for side in ('left', 'right') for k in ap.group_inputs(side, g)}, set(im.INPUTS))
        s = settings()
        apply(s, 'bind:tune:middle_curl:up')
        self.assertEqual(s['input_profiles']['tuning']['middle_curl'], 0.55)
        m = self.model(sub='tune', tune_tab='fingers')
        m['s'] = s
        m['assign_levels'] = [0] * 18 + [0.1, 0.2, 0.93, 0.4, 0.55] + [0.0] * 5
        _, hits = carbon_dashboard.render_panel(m)
        actions = {h[4] for h in hits}
        self.assertIn('bind:tune:pinky_hard:down', actions)
        self.assertIn('asg:tunetab:general', actions)
        _, hits = carbon_dashboard.render_panel(self.model(sub='tune'))
        self.assertIn('asg:tunetab:fingers', {h[4] for h in hits})
        _, hits = carbon_dashboard.render_panel(self.model(wsel='x', slot='press', ing='left_curl'))
        self.assertTrue({f'bind:set:0:left_{f}_curl:x:press:press' for f in im.FINGERS} <= {h[4] for h in hits})


    def test_the_functions_are_keys_above_the_wheel_and_a_chosen_function_draws_its_drawer(self):
        _, hits = carbon_dashboard.render_panel(self.model())
        actions = {h[4] for h in hits}
        for f in ('stick_left_axes', 'stick_right_axes', 'wheel_toggle'):
            self.assertIn(f'asg:w:{f}:fn', actions)
        _, hits = carbon_dashboard.render_panel(self.model(wsel='stick_left_axes', slot='fn'))
        actions = {h[4] for h in hits}
        self.assertIn('bind:start:left:next', actions)
        self.assertIn('asg:done', actions)
        _, hits = carbon_dashboard.render_panel(self.model(wsel='stick_left_axes', slot='fn', ing='left_stick'))
        actions = {h[4] for h in hits}
        self.assertTrue(any(a.startswith('bind:set:0:left_stick_up:stick_left_axes:fn') for a in actions))      # the left stick is no longer fixed

    def test_touching_a_used_input_with_nothing_chosen_selects_the_control_it_sends(self):
        s = settings(im.generic_rig())
        m = self.model(im.generic_rig())
        m['s'] = s
        hits = {h[4] for h in carbon_dashboard.render_panel(m)[1]}
        self.assertIn('asg:w:wheel_button_1:press', hits)         # Left A sends wheel button 1 in the starter profile; a hit for it exists


if __name__ == '__main__':
    unittest.main()
