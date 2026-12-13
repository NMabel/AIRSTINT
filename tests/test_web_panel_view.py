import sys
import threading
import time
import types
import unittest
from unittest.mock import MagicMock, patch
from PIL import Image

import web_panel_view
from web_panel_view import WebPanelView, laser_fraction


class FakeImage:
    size = (1920, 1080)
    def transpose(self, method):
        return self

    def tobytes(self):
        return b'\x00' * 4


class FakePanel:
    def __init__(self):
        self.alive = True
        self.updates = []
        self.mouse_calls = []
        self.frame = (0, None)
        self.started = self.closed = False
        self.restarts = 0
        self.last_error = None
        self.lock = threading.Lock()

    def start(self):
        self.started = True

    def update(self, dashboard_open, panel_visible, hmd_hz):
        with self.lock:
            self.updates.append((dashboard_open, panel_visible, hmd_hz))

    def latest_frame(self):
        with self.lock:
            return self.frame

    def mouse(self, kind, x, y):
        with self.lock:
            self.mouse_calls.append((kind, x, y))

    def restart(self):
        self.restarts += 1
        self.alive = True
        return True

    def close(self):
        self.closed = True


class FakeTexture:
    glo = 7

    def __init__(self):
        self.writes = []
        self.released = False

    def write(self, data):
        self.writes.append(data)

    def release(self):
        self.released = True


class FakeContext:
    def __init__(self):
        self.textures = []
        self.finishes = 0
        self.released = False

    def texture(self, size, components):
        tex = FakeTexture()
        self.textures.append(tex)
        return tex

    def finish(self):
        self.finishes += 1

    def release(self):
        self.released = True


def wait_for(condition, timeout=2.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if condition():
            return True
        time.sleep(0.005)
    return condition()


class LaserFractionTests(unittest.TestCase):
    def test_pixels_become_fractions(self):
        self.assertEqual(laser_fraction(960, 270, 1920, 1080), (0.5, 0.25))

    def test_clamped_to_the_page(self):
        self.assertEqual(laser_fraction(-5, 2000, 1920, 1080), (0.0, 1.0))
        self.assertEqual(laser_fraction(4000, -1, 1920, 1080), (1.0, 0.0))


class WebPanelViewTests(unittest.TestCase):
    def setUp(self):
        self.ctx = FakeContext()
        fake_gl = types.ModuleType('moderngl')
        fake_gl.create_standalone_context = MagicMock(return_value=self.ctx)
        self.patch = patch.dict(sys.modules, {'moderngl': fake_gl})
        self.patch.start()
        self.api = MagicMock()
        self.vr = MagicMock()
        self.panel = FakePanel()
        self.view = WebPanelView(self.api, self.vr, 42, 'http://localhost/x', panel=self.panel)

    def tearDown(self):
        self.view.stop()
        if self.view.ident is not None:
            self.view.join(2)
        self.patch.stop()

    def test_class_attributes(self):
        self.assertTrue(self.view.live_on_gpu)
        self.assertEqual(self.view.backend, 'web')
        self.assertFalse(self.view.failed)
        self.assertIsNone(self.view.error)

    def test_update_gets_the_stored_state(self):
        self.view.set_state(True, False, 90)
        self.view.start()
        self.assertTrue(wait_for(lambda: self.panel.updates))
        self.assertEqual(self.panel.updates[-1], (True, False, 90))
        self.assertTrue(self.panel.started)

    def test_a_host_error_reaches_the_log_once(self):
        import contextlib
        import io
        out = io.StringIO()
        self.panel.last_error = 'stdin: something broke'
        with contextlib.redirect_stdout(out):
            self.view.start()
            time.sleep(0.15)                   # many ticks with the same error
        text = out.getvalue()
        self.assertEqual(text.count('host said: stdin: something broke'), 1)

    def test_frame_uploaded_once_per_new_counter(self):
        self.panel.frame = (1, FakeImage())
        self.view.start()
        self.assertTrue(wait_for(lambda: self.api.setOverlayTexture.call_count >= 1))
        time.sleep(0.05)                       # many ticks with the same counter
        self.assertEqual(self.api.setOverlayTexture.call_count, 1)
        self.assertEqual(len(self.ctx.textures[0].writes), 1)
        self.panel.frame = (2, FakeImage())
        self.assertTrue(wait_for(lambda: self.api.setOverlayTexture.call_count == 2))
        self.assertEqual(len(self.ctx.textures[0].writes), 2)
        self.assertGreaterEqual(self.ctx.finishes, 2)
        self.api.setOverlayTexture.assert_called_with(42, self.vr.Texture_t.return_value)

    def test_upload_places_page_bottom_row_first_for_opengl(self):
        image = Image.new('RGBA', (2, 2))
        image.putdata([(255, 0, 0, 255), (0, 255, 0, 255), (0, 0, 255, 255), (255, 255, 0, 255)])
        with patch.object(web_panel_view, 'PAGE_W', 2), patch.object(web_panel_view, 'PAGE_H', 2):
            self.panel.frame = (1, image)
            self.view.start()
            self.assertTrue(wait_for(lambda: self.api.setOverlayTexture.call_count == 1))
            self.assertEqual(self.ctx.textures[0].writes[0], image.crop((0, 1, 2, 2)).tobytes() + image.crop((0, 0, 2, 1)).tobytes())
            self.view.stop()
            self.view.join(2)

    def test_short_frame_is_scaled_and_laser_targets_captured_pixels(self):
        self.panel.frame = (1, Image.new('RGBA', (1920, 1050), 'red'))
        self.view.start()
        self.assertTrue(wait_for(lambda: self.api.setOverlayTexture.call_count == 1))
        self.assertEqual(len(self.ctx.textures[0].writes[0]), 1920 * 1080 * 4)
        self.assertFalse(self.view.failed)
        self.view.laser('move', 960, 540)
        self.assertEqual(self.panel.mouse_calls[-1], ('move', .5, 525 / 1080))
        self.panel.frame = (2, Image.new('RGBA', (1920, 1080), 'blue'))
        self.assertTrue(wait_for(lambda: self.api.setOverlayTexture.call_count == 2))
        self.view.laser('move', 960, 540)
        self.assertEqual(self.panel.mouse_calls[-1], ('move', .5, .5))

    def test_no_upload_before_first_frame(self):
        self.view.start()
        self.assertTrue(wait_for(lambda: self.panel.updates))
        self.assertEqual(self.api.setOverlayTexture.call_count, 0)

    def test_laser_forwards_kinds_and_fractions(self):
        self.view.laser('move', 960, 270)
        self.view.laser('down', 1920, 1080)
        self.view.laser('up', -10, 0)
        self.view.laser('bogus', 1, 1)
        self.assertEqual(self.panel.mouse_calls, [
            ('move', 0.5, 0.25),
            ('down', 1.0, 1.0),
            ('up', 0.0, 0.0),
        ])

    def test_stop_closes_the_panel_and_releases_gl(self):
        self.view.start()
        self.assertTrue(wait_for(lambda: self.panel.updates))
        self.view.stop()
        self.view.join(2)
        self.assertFalse(self.view.is_alive())
        self.assertTrue(self.panel.closed)
        self.assertTrue(self.ctx.textures[0].released)
        self.assertTrue(self.ctx.released)

    def test_dead_host_is_restarted_at_most_every_gap(self):
        self.panel.alive = False
        self.view.start()
        self.assertTrue(wait_for(lambda: self.panel.restarts >= 1))
        time.sleep(0.1)
        self.assertEqual(self.panel.restarts, 1)

    def test_failure_sets_failed_and_closes_the_panel(self):
        self.vr.Texture_t.side_effect = RuntimeError('no vr')
        self.view.start()
        self.view.join(2)
        self.assertTrue(self.view.failed)
        self.assertIsInstance(self.view.error, RuntimeError)
        self.assertTrue(self.panel.closed)


if __name__ == '__main__':
    unittest.main()
