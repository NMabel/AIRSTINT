import unittest
from types import SimpleNamespace
import pacing
import panel_ui
import carbon_dashboard


class Clock:
    def __init__(self): self.t = 0.0
    def __call__(self): return self.t
    def sleep(self, s): self.t += max(s, 1e-6)


class RateTests(unittest.TestCase):
    def test_full_follows_display_and_30_caps_it(self):
        self.assertAlmostEqual(pacing.interval_for(144, 'full'), 1 / 144)
        self.assertAlmostEqual(pacing.interval_for(144, '30'), 1 / 30)
        self.assertAlmostEqual(pacing.interval_for(24, '30'), 1 / 24)   # never faster than the display
        self.assertEqual(pacing.effective_hz('bad', 'full'), pacing.DEFAULT_HZ)
        self.assertEqual(pacing.effective_hz(1000, 'full'), pacing.MAX_HZ)

    def test_hmd_rate_lookup_tolerates_failure(self):
        vr = SimpleNamespace(k_unTrackedDeviceIndex_Hmd=0, Prop_DisplayFrequency_Float=2)
        good = SimpleNamespace(getFloatTrackedDeviceProperty=lambda i, p: 120.0)
        tupled = SimpleNamespace(getFloatTrackedDeviceProperty=lambda i, p: (144.0, 0))
        def boom(i, p): raise RuntimeError('no headset')
        self.assertEqual(pacing.hmd_refresh_hz(vr, good), 120.0)
        self.assertEqual(pacing.hmd_refresh_hz(vr, tupled), 144.0)
        self.assertEqual(pacing.hmd_refresh_hz(vr, SimpleNamespace(getFloatTrackedDeviceProperty=boom)), pacing.DEFAULT_HZ)
        self.assertEqual(pacing.hmd_refresh_hz(vr, SimpleNamespace(getFloatTrackedDeviceProperty=lambda i, p: 0.0), 72.0), 72.0)

    def test_pacer_holds_cadence_and_survives_a_stall(self):
        c = Clock(); p = pacing.FramePacer(1 / 90, clock=c, sleep=c.sleep)
        stamps = []
        for _ in range(10):
            c.t += .003                       # a little work each frame
            p.wait(); stamps.append(c.t)
        gaps = [b - a for a, b in zip(stamps, stamps[1:])]
        self.assertTrue(all(abs(g - 1 / 90) < 1e-3 for g in gaps), gaps)
        c.t += .5                             # a long stall must not trigger a burst of catch-up frames
        p.wait(); t0 = c.t; p.wait()
        self.assertAlmostEqual(c.t - t0, 1 / 90, places=3)

    def test_throttle_averages_the_requested_rate_with_a_jittery_caller(self):
        c = Clock(); t = pacing.Throttle(1 / 30, clock=c)
        fired = 0
        for i in range(900):                  # 90 Hz caller with +/- jitter for 10 s
            c.t = i / 90 + (0.0007 if i % 2 else -0.0007)
            fired += t.due()
        self.assertAlmostEqual(fired / 10, 30, delta=1)


class SettingTests(unittest.TestCase):
    def test_rate_settings_are_choices_each_surface_separately(self):
        s = {'wheel_rate': 'full', 'panel_rate': 'full', 'desktop_rate': 'full'}
        self.assertEqual(panel_ui.reduce(s, 'set:wheel_rate:30'), {'wheel_rate': '30'})
        self.assertEqual(panel_ui.reduce(s, 'set:panel_rate:30'), {'panel_rate': '30'})
        self.assertEqual(panel_ui.reduce(s, 'set:desktop_rate:30'), {'desktop_rate': '30'})
        self.assertEqual(panel_ui.reduce(s, 'set:wheel_rate:60'), {})
        self.assertTrue(panel_ui.is_valid_action('set:panel_rate:full'))
        self.assertFalse(panel_ui.is_valid_action('set:panel_rate:15'))
        for key in ('wheel_rate', 'panel_rate', 'desktop_rate'):
            self.assertIn(key, panel_ui.SETTING_KEYS)

    def test_setup_page_offers_all_three_rates(self):
        model = carbon_dashboard.default_model()
        model['ui'].update(page='setup')
        actions = {h[4] for h in carbon_dashboard.hits_for(model)}
        for key in ('wheel_rate', 'panel_rate', 'desktop_rate'):
            self.assertIn(f'set:{key}:30', actions)
            self.assertIn(f'set:{key}:full', actions)


if __name__ == '__main__': unittest.main()
