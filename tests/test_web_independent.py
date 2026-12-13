"""The web window must not pull in the old UI (Slipstream, Carbon Dash, window layout, page_* modules), and the headless Assign state must not either."""
import os
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OLD = ('slipstream', 'carbon', 'window_layout', 'page_')


def old_modules(*modules):
    code = f'import {",".join(modules)},sys;print(sorted(m for m in sys.modules if m.startswith({OLD!r})))'
    env = dict(os.environ, PYTHONPATH=str(ROOT / 'src'), AIRSTINT_NO_PICTURES='1')
    out = subprocess.run([sys.executable, '-c', code], capture_output=True, text=True, env=env, cwd=str(ROOT))
    if out.returncode:
        raise AssertionError(out.stderr)
    return out.stdout.strip()


class WebIndependentTests(unittest.TestCase):
    def test_web_views_pulls_in_no_old_ui_module(self):
        self.assertEqual(old_modules('web_views'), '[]')

    def test_web_ui_pulls_in_no_old_ui_module(self):
        self.assertEqual(old_modules('web_ui', 'web_views'), '[]')

    def test_the_headless_assign_state_pulls_in_no_old_ui_module(self):
        self.assertEqual(old_modules('assign_state'), '[]')


if __name__ == '__main__':
    unittest.main()
