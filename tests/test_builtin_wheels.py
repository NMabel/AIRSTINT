import unittest

import builtin_wheels
import launcher
import panel_ui
import web_views


class BuiltinWheelsTests(unittest.TestCase):
    def test_both_designs_render_and_legacy_remains_distinct(self):
        new = builtin_wheels.render('airstint', size=128)
        old = builtin_wheels.render('legacy', size=128)
        self.assertEqual(new.size, (128, 128))
        self.assertEqual(new.getpixel((0, 0))[3], 0)
        self.assertNotEqual(new.tobytes(), old.tobytes())

    def test_selection_is_validated_and_sent_to_bridge(self):
        settings = launcher.validate(dict(launcher.DEFAULTS))
        self.assertEqual(settings['wheel_style'], 'airstint')
        self.assertEqual(panel_ui.reduce(settings, 'set:wheel_style:legacy'), {'wheel_style': 'legacy'})
        settings['wheel_style'] = 'legacy'
        args = launcher.command(launcher.validate(settings), 'stop')
        self.assertEqual(args[args.index('--wheel-style') + 1], 'legacy')
        with self.assertRaises(ValueError):
            launcher.validate({**settings, 'wheel_style': 'unknown'})

    def test_preview_cache_changes_with_selection(self):
        settings = dict(launcher.DEFAULTS)
        model = {'s': settings, 'ui': {}}
        assets = {}
        self.assertEqual(web_views.wheel_view(model, assets)['style'], 'airstint')
        first = assets['builtin-wheel.png'][1]
        settings['wheel_style'] = 'legacy'
        self.assertEqual(web_views.wheel_view(model, assets)['style'], 'legacy')
        self.assertNotEqual(first, assets['builtin-wheel.png'][1])
