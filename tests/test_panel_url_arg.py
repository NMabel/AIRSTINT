import os
os.environ['AIRSTINT_NO_PICTURES'] = '1'                  # tests never draw the real controllers from the Steam install

import unittest
from pathlib import Path

import launcher


class PanelUrlArgument(unittest.TestCase):
    def test_command_adds_panel_url_when_given(self):
        args = launcher.command(dict(launcher.DEFAULTS), Path('stop'), panel_url='http://127.0.0.1:5555/t/abc/')
        i = args.index('--panel-url')
        self.assertEqual(args[i + 1], 'http://127.0.0.1:5555/t/abc/')

    def test_command_has_no_panel_url_by_default(self):
        self.assertNotIn('--panel-url', launcher.command(dict(launcher.DEFAULTS), Path('stop')))

    def test_command_has_no_panel_url_when_empty(self):
        self.assertNotIn('--panel-url', launcher.command(dict(launcher.DEFAULTS), Path('stop'), panel_url=''))
        self.assertNotIn('--panel-url', launcher.command(dict(launcher.DEFAULTS), Path('stop'), panel_url=None))

    def test_panel_url_does_not_disturb_telemetry_or_wheel_args(self):
        args = launcher.command(dict(launcher.DEFAULTS), Path('stop'), 1234, 'tok', 5678, 'wtok',
                                panel_url='http://127.0.0.1:1/t/x/')
        self.assertEqual(args[args.index('--telemetry-port') + 1], '1234')
        self.assertEqual(args[args.index('--telemetry-token') + 1], 'tok')
        self.assertEqual(args[args.index('--panel-url') + 1], 'http://127.0.0.1:1/t/x/')


if __name__ == '__main__':
    unittest.main()
