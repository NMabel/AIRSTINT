import unittest
import carbon_dashboard
import panel_ui
from input_sources import ROWS, MAPPABLE, default_button_map


def settings(**changes):
    s = {'gamepad': True, 'button_map': default_button_map()}
    s.update(changes)
    return s


class ButtonActionTests(unittest.TestCase):
    def test_wheel_number_steps_and_clamps(self):
        s = settings()
        self.assertEqual(panel_ui.reduce(s, 'btn:button_01:wheel:1')['button_map']['button_01']['wheel'], 2)
        self.assertEqual(panel_ui.reduce(s, 'btn:button_01:wheel:-32')['button_map']['button_01']['wheel'], 0)
        self.assertEqual(panel_ui.reduce(s, 'btn:button_01:set:99')['button_map']['button_01']['wheel'], 32)
        self.assertEqual(s['button_map'], default_button_map())  # the live settings are never mutated in place

    def test_gamepad_button_cycles_only_when_gamepad_output_is_on(self):
        self.assertEqual(panel_ui.reduce(settings(), 'btn:button_03:pad:next')['button_map']['button_03']['gamepad'], 'B')
        self.assertEqual(panel_ui.reduce(settings(gamepad=False), 'btn:button_03:pad:next'), {})

    def test_yaw_steps_and_clamps_like_the_other_wheel_numbers(self):
        s = settings(yaw=0.)
        self.assertEqual(panel_ui.reduce(s, 'inc:yaw:1'), {'yaw': 5.0})
        self.assertEqual(panel_ui.reduce(settings(yaw=178.), 'inc:yaw:1'), {'yaw': 180.0})
        self.assertEqual(panel_ui.reduce(settings(yaw=180.), 'inc:yaw:1'), {})
        self.assertTrue(panel_ui.is_valid_action('inc:yaw:-1'))
        self.assertIn('yaw', panel_ui.SETTING_KEYS)

    def test_unknown_actions_are_rejected(self):
        for action in ('btn:steer_toggle:wheel:1', 'btn:left_a:wheel:1', 'btn:button_01:wheel:x', 'btn:button_01:bogus:1',
                       'set:toggle_source:Right Pad Press', 'cyc:toggle_source:1', 'ext:Left Grip:wheel:1'):
            self.assertEqual(panel_ui.reduce(settings(), action), {}, action)
            self.assertFalse(panel_ui.is_valid_action(action), action)
        for action in ('btn:button_16:wheel:-1', 'btn:shift_up:set:7', 'btn:shift_down:pad:next', 'bindings'):
            self.assertTrue(panel_ui.is_valid_action(action), action)

    def test_page_and_pick_navigation(self):
        ui = panel_ui.new_ui()
        panel_ui.apply_ui(ui, 'nav:buttons')
        panel_ui.apply_ui(ui, 'grp:1')
        panel_ui.apply_ui(ui, 'pick:button_16')
        self.assertEqual((ui['page'], ui['grp'], ui['pick']), ('buttons', 1, 'button_16'))
        panel_ui.apply_ui(ui, 'pick:steer_toggle')       # the toggle is not mappable
        self.assertIsNone(ui['pick'])
        panel_ui.apply_ui(ui, 'grp:3')                   # only two pages exist
        self.assertEqual(ui['grp'], 1)
        panel_ui.apply_ui(ui, 'nav:drive')
        self.assertEqual(ui['grp'], 0)

    def test_every_mappable_action_is_reachable_on_the_panel(self):
        model = carbon_dashboard.default_model()
        model['ui'].update(page='buttons', sub='list')           # the list of SteamVR actions is the Current list page
        seen = set()
        for page in (0, 1):
            model['ui']['grp'] = page
            seen |= {h[4] for h in carbon_dashboard.hits_for(model) if h[4].startswith('pick:')}
        self.assertEqual({a[5:] for a in seen}, set(MAPPABLE))
        per_page = panel_ui.ROWS_PER_PAGE
        self.assertLessEqual(len(ROWS), 2 * per_page)

    def test_panel_renders_with_and_without_live_binding_names(self):
        for run in (False, True):
            model = carbon_dashboard.default_model(run=run, bound={'button_01': 'Left Hand A Button', 'button_02': None})
            model['ui'].update(page='buttons', sub='list', pick='button_01')
            image, hits = carbon_dashboard.render_panel(model)
            self.assertEqual(image.size, (carbon_dashboard.WIDTH, carbon_dashboard.HEIGHT))
            self.assertIn('btn:button_01:wheel:1', [h[4] for h in hits])


if __name__ == '__main__': unittest.main()


class OpenLogKeyTests(unittest.TestCase):
    def log_hits(self, status, ctx='desk'):
        panel = carbon_dashboard.Panel(carbon_dashboard.default_model(status=status, ctx=ctx), dry=True)
        panel.build()
        return [h for h in panel.hits if h[4] == 'log' and h[1] < 130]

    def test_an_error_that_points_at_the_log_gets_a_key_beside_it(self):
        hits = self.log_hits('Controls stopped with error 1; open the log')
        self.assertEqual(len(hits), 1)
        self.assertGreater(hits[0][0], 298)

    def test_no_key_when_the_status_does_not_mention_the_log(self):
        self.assertEqual(self.log_hits('Preparing the racing wheel automatically...'), [])
        self.assertEqual(self.log_hits(None), [])
