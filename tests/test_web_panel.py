import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'src')
if SRC not in sys.path:
    sys.path.insert(0, SRC)

import panel_protocol as protocol
from web_panel import WebPanel

FAKE_HOST = r'''
import io, sys
sys.path.insert(0, sys.argv[1])
from PIL import Image
import panel_protocol as protocol

echo_path = sys.argv[2]
out = sys.stdout.buffer

def jpeg(colour):
    buffer = io.BytesIO()
    Image.new('RGB', (1920, 1080), colour).save(buffer, 'JPEG', quality=90)
    return buffer.getvalue()

out.write(protocol.encode_event(event='ready'))
for colour in [(200, 0, 0), (0, 0, 200), (0, 200, 0)]:
    out.write(protocol.encode(protocol.KIND_FRAME, jpeg(colour)))
out.flush()

for line in sys.stdin.buffer:
    with open(echo_path, 'a', encoding='utf-8') as echo:
        echo.write(line.decode('utf-8'))
    if b'"quit"' in line:
        break
'''


def wait_for(predicate, seconds=10.0):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.02)
    return predicate()


class WebPanelTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix='webpanel_test_')
        self.host_path = os.path.join(self.dir, 'fake_host.py')
        self.echo_path = os.path.join(self.dir, 'echo.txt')
        with open(self.host_path, 'w', encoding='utf-8') as f:
            f.write(FAKE_HOST)
        self.panels = []

    def tearDown(self):
        for panel in self.panels:
            panel.close()
        shutil.rmtree(self.dir, ignore_errors=True)

    def make_panel(self, command=None):
        panel = WebPanel('http://example.invalid/', command=command)
        self.panels.append(panel)
        return panel

    def fake_command(self):
        return [sys.executable, self.host_path, SRC, self.echo_path]

    def echoed(self):
        if not os.path.exists(self.echo_path):
            return []
        with open(self.echo_path, encoding='utf-8') as f:
            return [line.strip() for line in f if line.strip()]

    def start_fake(self):
        panel = self.make_panel(self.fake_command())
        panel.start()
        self.assertTrue(wait_for(lambda: panel.ready and panel.latest_frame()[0] == 3))
        return panel

    def test_ready_flag_and_only_the_latest_frame_is_kept_and_decoded(self):
        panel = self.start_fake()
        self.assertTrue(panel.ready)
        self.assertIsNone(panel.last_error)
        counter, image = panel.latest_frame()
        self.assertEqual(counter, 3)
        self.assertEqual(image.size, (1920, 1080))
        self.assertEqual(image.mode, 'RGBA')
        r, g, b, _ = image.getpixel((960, 540))
        self.assertGreater(g, r)                 # the third frame is green; the older red and blue ones were dropped
        self.assertGreater(g, b)
        again_counter, again = panel.latest_frame()
        self.assertEqual(again_counter, 3)
        self.assertIs(again, image)              # cached per counter, decoded once

    def test_update_sends_one_capture_command_per_change_and_none_when_unchanged(self):
        panel = self.start_fake()
        panel.update(False, False, 60)           # first state: sent
        panel.update(False, False, 60)           # unchanged: nothing
        panel.update(True, False, 60)            # dashboard opened: sent
        panel.update(True, False, 60)            # unchanged: nothing
        panel.update(True, False, 30)            # headset rate changed: sent
        panel.mouse('move', 0.25, 0.5)           # sentinel: the host has read everything before it
        self.assertTrue(wait_for(lambda: any('"mouse"' in l for l in self.echoed())))
        lines = self.echoed()
        captures = [json.loads(l) for l in lines if '"capture"' in l]
        self.assertEqual(captures, [
            {'cmd': 'capture', 'on': False, 'fps': 60.0},
            {'cmd': 'capture', 'on': True, 'fps': 60.0},
            {'cmd': 'capture', 'on': True, 'fps': 30.0},
        ])

    def test_mouse_is_sent_as_a_command(self):
        panel = self.start_fake()
        panel.mouse('down', 0.1, 0.9)
        self.assertTrue(wait_for(lambda: any('"mouse"' in l for l in self.echoed())))
        self.assertEqual(json.loads(self.echoed()[-1]),
                         {'cmd': 'mouse', 'type': 'down', 'x': 0.1, 'y': 0.9})

    def test_close_ends_the_process(self):
        panel = self.start_fake()
        proc = panel._proc
        panel.close()
        self.assertIsNotNone(proc.poll())
        self.assertFalse(panel.alive)
        self.assertTrue(wait_for(lambda: any('"quit"' in l for l in self.echoed())))

    def test_a_host_that_dies_leaves_alive_false(self):
        panel = self.make_panel([sys.executable, '-c', 'import sys; sys.exit(0)'])
        panel.start()
        self.assertTrue(wait_for(lambda: not panel.alive))
        panel.mouse('move', 0.5, 0.5)            # ignored, no crash
        panel.update(True, True, 60)             # swallowed, no crash

    def test_a_damaged_stream_ends_the_reader_and_leaves_alive_false(self):
        panel = self.make_panel([sys.executable, '-c',
                                 'import sys; sys.stdout.buffer.write(b"XXXXXXXXXXXX"); sys.stdout.flush()'])
        panel.start()
        self.assertTrue(wait_for(lambda: not panel.alive))
        self.assertFalse(panel.ready)


if __name__ == '__main__':
    unittest.main()
