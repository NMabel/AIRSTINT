"""The rev (RPM) light law, the settings that shape the lights, and what the headset does with them."""
import unittest

import launcher
import panel_ui
import rig
import rig_motion


class Part:
    def __init__(self, name, color=(1.0, 0.2, 0.1, 1.0)):
        self.node, self.name, self.pivot, self.color = name, name, (0.0, 0.0, 0.0), color
        self.positions = [0.0] * 9


class Mesh:
    def __init__(self, *names):
        self.parts = [Part(n) for n in names]


class TheLaw(unittest.TestCase):
    def test_names_that_count(self):
        for name in ('rev led 03', 'rpm light 3', 'shift led 1', 'rpm led05', 'rpm 7', 'rev lamp 12'):
            self.assertTrue(rig.is_rev_light(name), name)

    def test_names_that_do_not(self):
        for name in ('rev 1', 'led 3', 'status led', 'left paddle', 'rev light', 'rpm', 'shift 2', 'left x'):
            self.assertFalse(rig.is_rev_light(name), name)

    def test_scan_finds_a_row_in_any_of_the_spellings(self):
        mesh = Mesh('RPM_LED_01', 'Rev LED 02', 'Shift Light 3', 'Left X | cap')
        found = [c for c in rig.scan(mesh)['controls'] if c['kind'] == 'rev_led']
        self.assertEqual([c['index'] for c in sorted(found, key=lambda c: c['index'])], [1, 2, 3])
        self.assertEqual(sorted(c['fraction'] for c in found), [1 / 3, 2 / 3, 1.0])

    def test_candidates_are_the_lights_that_are_not_named_by_the_law(self):
        mesh = Mesh('Rev LED 01', 'Dash light', 'LED strip', 'Left X | cap')
        scanned = rig.scan(mesh)
        self.assertEqual(rig.light_candidates(mesh, scanned), ['Dash light', 'LED strip'])


class TheSettings(unittest.TestCase):
    def test_defaults_and_ranges(self):
        for key in ('rev_lights', 'rev_glow', 'rev_bloom'):
            self.assertIn(key, launcher.DEFAULTS)
            self.assertIn(key, panel_ui.SETTING_KEYS)
        self.assertIn('rev_lights', panel_ui.BOOL_KEYS)
        self.assertEqual(panel_ui.RANGES['rev_glow'][1], 300.0)

    def test_validation(self):
        good = dict(launcher.DEFAULTS)
        launcher.validate(dict(good))
        for key, bad in (('rev_lights', 'yes'), ('rev_glow', 301), ('rev_bloom', -1)):
            with self.assertRaises(ValueError):
                launcher.validate({**good, key: bad})

    def test_the_bridge_is_told(self):
        args = launcher.command({**launcher.DEFAULTS, 'rev_lights': False, 'rev_glow': 150.0, 'rev_bloom': 20.0}, 'stop.flag')
        self.assertIn('--rev-off', args)
        self.assertEqual(args[args.index('--rev-glow') + 1], '150.0')
        self.assertEqual(args[args.index('--rev-bloom') + 1], '20.0')
        self.assertNotIn('--rev-off', launcher.command(dict(launcher.DEFAULTS), 'stop.flag'))


class TheHeadset(unittest.TestCase):
    def rig_and_mesh(self):
        mesh = Mesh('Rev LED 01', 'Rev LED 02')
        return rig.scan(mesh), mesh

    def lit(self, **kw):
        scanned, mesh = self.rig_and_mesh()
        animator = rig_motion.Animator(scanned)
        animator.rev = 1.0
        for key, value in kw.items():
            setattr(animator, key, value)
        return animator.parts(mesh, 0.3)

    def test_lights_glow_by_default(self):
        self.assertEqual(len(self.lit()), 2)

    def test_off_means_dark(self):
        self.assertEqual(self.lit(led_on=False), {})

    def test_glow_scales_the_emission(self):
        strong = max(max(e) for _, e in self.lit(led_gain=2.0).values())
        plain = max(max(e) for _, e in self.lit(led_gain=1.0).values())
        self.assertGreater(strong, plain)
        self.assertEqual(self.lit(led_gain=0.0), {})


if __name__ == '__main__':
    unittest.main()
