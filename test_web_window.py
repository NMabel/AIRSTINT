import json
import tempfile
import unittest
from pathlib import Path

import web_window as ww


class WindowStateTests(unittest.TestCase):
    def setUp(self):
        self.path = str(Path(tempfile.mkdtemp()) / 'web-window.json')

    def test_the_first_run_has_no_state_and_opens_1280_by_720(self):
        self.assertEqual(ww.load_state(self.path), {})
        self.assertEqual(ww.DEFAULT_SIZE, (1280, 720))

    def test_size_place_and_maximized_state_come_back(self):
        ww.save_state(self.path, {'x': 40, 'y': 30, 'width': 1318, 'height': 793, 'maximized': True})
        self.assertEqual(ww.load_state(self.path), {'x': 40, 'y': 30, 'width': 1318, 'height': 793, 'maximized': True})

    def test_a_missing_place_is_left_for_windows_to_choose(self):
        ww.save_state(self.path, {'width': 1000, 'height': 600})
        self.assertEqual(ww.load_state(self.path), {'width': 1000, 'height': 600, 'maximized': False})

    def test_nonsense_in_the_file_is_ignored(self):
        for bad in ('not json', '[]', json.dumps({'width': 20, 'height': 20}), json.dumps({'width': 'wide', 'height': 600}), json.dumps({'width': 1200})):
            Path(self.path).write_text(bad, encoding='utf-8')
            self.assertEqual(ww.load_state(self.path), {}, bad)

    def test_saving_to_an_unwritable_place_does_not_raise(self):
        ww.save_state(str(Path(self.path).parent / 'no-such-folder' / 'x.json'), {'width': 1000, 'height': 600})

    def test_the_page_can_only_ask_for_the_window_buttons(self):
        offered = [name for name in dir(ww.Api()) if not name.startswith('_')]
        self.assertEqual(sorted(offered), ['close', 'is_maximized', 'minimize', 'toggle_maximize'])


if __name__ == '__main__':
    unittest.main()
