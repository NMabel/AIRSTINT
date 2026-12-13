import unittest

import drive_state as ds
from model_helper import default_model


def model(**overrides):
    m = default_model(**overrides)
    return m


def live(**overrides):
    return model(run=True, tracking=(True, True), **overrides)


class HeroStateTests(unittest.TestCase):
    def test_stopped_and_starting(self):
        self.assertEqual(ds.hero_state(model(run=False))[1:3], ('Stopped', 'Controls are stopped'))
        starting = ds.hero_state(model(run=False, starting='Opening SteamVR'))
        self.assertEqual((starting[1], starting[3]), ('Starting', 'Opening SteamVR'))

    def test_status_text_wins(self):
        tone, eyebrow, title, sub = ds.hero_state(live(status='Bridge lost'))
        self.assertEqual((tone, eyebrow, title, sub), ('warn', 'Attention', 'Controls need attention', 'Bridge lost'))

    def test_dashboard_and_paused(self):
        self.assertEqual(ds.hero_state(live(dashboard_open=True))[2], 'The VR menu is open')
        self.assertEqual(ds.hero_state(live(paused=True))[2], 'Output paused')

    def test_hands_lost(self):
        self.assertEqual(ds.hero_state(model(run=True, tracking=(False, True)))[2], 'Left hand not tracked')
        self.assertEqual(ds.hero_state(model(run=True, tracking=(True, False)))[2], 'Right hand not tracked')
        tone, _, title, sub = ds.hero_state(model(run=True, tracking=(False, False)))
        self.assertEqual((tone, title, sub), ('warn', 'No controllers found', 'Turn them on and check SteamVR is running.'))

    def test_live(self):
        m = live()
        m['s']['wheel_output'], m['s']['gamepad'] = True, False
        tone, _, title, sub = ds.hero_state(m)
        self.assertEqual((tone, title), ('go', 'Output live'))
        self.assertIn('racing wheel', sub)


class StatusItemsTests(unittest.TestCase):
    def test_stopped_has_no_lights_on_hands(self):
        items = dict(ds.status_items(model(run=False, tracking=(True, True))))
        self.assertIsNone(items['L'])
        self.assertIsNone(items['R'])

    def test_running_lights_and_outputs(self):
        m = live()
        m['s'].update(wheel_output=True, gamepad=False, wheel_dynamics=True)
        items = ds.status_items(m)
        self.assertEqual(items, (('L', 'go'), ('R', 'go'), ('Wheel', 'go'), ('Forces', 'go')))
        m['s'].update(wheel_output=False, gamepad=True, wheel_dynamics=False)
        self.assertEqual(ds.status_items(m)[2], ('Gamepad', 'go'))
        m['s'].update(gamepad=False)
        self.assertEqual(ds.status_items(m)[2], ('Monitor', None))
        m['tracking'] = (True, False)
        self.assertEqual(ds.status_items(m)[:2], (('L', 'go'), ('R', 'stop')))
        m['s'].update(wheel_output=True)
        m['paused'] = True
        self.assertEqual(ds.status_items(m)[2], ('Wheel', 'warn'))


class PreviewedTests(unittest.TestCase):
    def test_unchanged_without_demo(self):
        m = live()
        self.assertIs(ds.previewed(m), m)

    def test_demo_flags_applied(self):
        m = live(status='x')
        m['ui']['demo'] = {'run': False, 'left': False, 'right': True, 'menu': True, 'paused': True, 'driving': False}
        shown = ds.previewed(m)
        self.assertEqual((shown['run'], shown['tracking'], shown['dashboard_open'], shown['paused'], shown['status']), (False, (False, True), True, True, None))
        self.assertTrue(m['run'])
        m['ui']['demo']['driving'] = True
        self.assertIn('throttle', ds.previewed(m))


if __name__ == '__main__':
    unittest.main()
