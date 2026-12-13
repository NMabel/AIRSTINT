import os
import sys
import unittest

import web_panel_host as host


class FrameDueTests(unittest.TestCase):
    def test_first_frame_is_always_due(self):
        self.assertTrue(host.frame_due(100.0, None, 60))

    def test_frame_sooner_than_one_over_fps_is_dropped(self):
        self.assertFalse(host.frame_due(100.0 + 0.5 / 60, 100.0, 60))

    def test_frame_at_or_after_one_over_fps_is_due(self):
        self.assertTrue(host.frame_due(1.0 / 60, 0.0, 60))
        self.assertTrue(host.frame_due(101.0, 100.0, 60))

    def test_lower_fps_spaces_frames_further_apart(self):
        self.assertFalse(host.frame_due(100.3, 100.0, 2))      # 0.5 s interval at 2 fps
        self.assertTrue(host.frame_due(100.3, 100.0, 4))       # 0.25 s interval at 4 fps


class MouseEventParamsTests(unittest.TestCase):
    def test_move_maps_to_mouse_moved_in_page_pixels(self):
        params = host.mouse_event_params({'cmd': 'mouse', 'type': 'move', 'x': 0.5, 'y': 0.25})
        self.assertEqual(params['type'], 'mouseMoved')
        self.assertAlmostEqual(params['x'], 960.0)
        self.assertAlmostEqual(params['y'], 270.0)
        self.assertEqual(params['button'], 'none')
        self.assertEqual(params['buttons'], 0)
        self.assertEqual(params['clickCount'], 0)

    def test_down_maps_to_mouse_pressed(self):
        params = host.mouse_event_params({'cmd': 'mouse', 'type': 'down', 'x': 0.0, 'y': 1.0})
        self.assertEqual(params['type'], 'mousePressed')
        self.assertEqual((params['button'], params['buttons'], params['clickCount']), ('left', 1, 1))
        self.assertEqual(params['x'], 0.0)
        self.assertEqual(params['y'], 1080.0)

    def test_up_maps_to_mouse_released(self):
        params = host.mouse_event_params({'cmd': 'mouse', 'type': 'up', 'x': 1.0, 'y': 0.0})
        self.assertEqual(params['type'], 'mouseReleased')
        self.assertEqual(params['x'], 1920.0)
        self.assertEqual(params['y'], 0.0)

    def test_drag_keeps_button_pressed_until_release(self):
        from unittest.mock import MagicMock
        h = host.Host('', MagicMock())
        h._call = MagicMock()
        for kind in ('move', 'down', 'move', 'up', 'move'):
            h._mouse({'type': kind, 'x': .5, 'y': .5})
        self.assertEqual([c.args[1]['buttons'] for c in h._call.call_args_list], [0, 1, 1, 0, 0])


if __name__ == '__main__':
    unittest.main()


class EarlyCommandTests(unittest.TestCase):
    """The bridge sends its first command within a second; the page needs a few seconds to start. That used to kill the host."""

    def make(self):
        from unittest.mock import MagicMock
        h = host.Host('http://127.0.0.1:1/', MagicMock())
        h.on_ui = MagicMock()
        h._call = MagicMock()
        return h

    def test_a_capture_command_before_the_page_is_ready_is_only_remembered(self):
        h = self.make()
        h.handle({'cmd': 'capture', 'on': False, 'fps': 60})
        h.on_ui.assert_not_called()
        self.assertFalse(h.capturing)

    def test_when_setup_finishes_a_remembered_capture_off_stops_the_screencast(self):
        h = self.make()
        h.handle({'cmd': 'capture', 'on': False, 'fps': 60})
        h._finish_setup()
        h._call.assert_called_with('Page.stopScreencast', {})
        self.assertTrue(h.setup_done)

    def test_when_setup_finishes_and_capture_is_wanted_nothing_is_stopped(self):
        h = self.make()
        h._finish_setup()
        h._call.assert_not_called()

    def test_after_setup_commands_act_at_once(self):
        h = self.make()
        h._finish_setup()
        h.handle({'cmd': 'capture', 'on': True, 'fps': 30})
        h.handle({'cmd': 'mouse', 'type': 'move', 'x': .5, 'y': .5})
        self.assertEqual(h.on_ui.call_count, 2)

    def test_a_mouse_command_before_setup_is_ignored(self):
        h = self.make()
        h.handle({'cmd': 'mouse', 'type': 'down', 'x': .5, 'y': .5})
        h.on_ui.assert_not_called()

    def test_a_failing_command_does_not_stop_the_reader(self):
        import io
        import sys
        from unittest.mock import MagicMock, patch
        h = self.make()
        h.window = MagicMock()
        calls = []
        def handle(cmd):
            calls.append(cmd['cmd'])
            if len(calls) == 1:
                raise RuntimeError('boom')
        h.handle = handle
        lines = (b'{"cmd":"capture","on":true,"fps":60}\n{"cmd":"capture","on":false,"fps":60}\n')
        fake_stdin = type('S', (), {'buffer': io.BytesIO(lines)})()
        with patch.object(sys, 'stdin', fake_stdin):
            h.read_commands()
        self.assertEqual(len(calls), 2)


@unittest.skipUnless(sys.platform == 'win32' and not os.environ.get('AIRSTINT_SKIP_REAL_PANEL'), 'needs Windows with WebView2')
class RealHostEarlyCommandTests(unittest.TestCase):
    def test_real_webview_receives_a_laser_click(self):
        import http.server
        import threading
        import time
        from web_panel import WebPanel

        clicked = threading.Event()
        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                if self.path.startswith('/clicked'):
                    clicked.set()
                    body = b'ok'
                else:
                    body = (b'<style>body{margin:0}button{position:absolute;left:100px;top:100px;'
                            b'width:200px;height:100px}</style><button onclick="fetch(\'/clicked\')">click</button>')
                self.send_response(200)
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            def log_message(self, *_):
                pass

        server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        panel = WebPanel(f'http://127.0.0.1:{server.server_port}/')
        try:
            panel.start()
            deadline = time.monotonic() + 30
            while time.monotonic() < deadline and not panel.ready and panel.alive:
                time.sleep(.1)
            self.assertTrue(panel.ready, panel.last_error)
            # Wait for the first rendered frame so the page has finished painting.
            while time.monotonic() < deadline and panel.latest_frame()[1] is None and panel.alive:
                time.sleep(.1)
            self.assertIsNotNone(panel.latest_frame()[1], panel.last_error)
            for kind in ('move', 'down', 'up'):
                panel.mouse(kind, 200 / 1920, 150 / 1080)
            self.assertTrue(clicked.wait(8), panel.last_error)
        finally:
            panel.close()
            server.shutdown()
            server.server_close()

    def test_the_real_host_survives_a_command_sent_the_moment_it_starts(self):
        import panel_protocol as protocol
        import subprocess
        import threading
        import time
        try:
            import webview  # noqa: F401
        except ImportError:
            self.skipTest('pywebview is not installed')
        script = os.path.join(os.path.dirname(os.path.abspath(host.__file__)), 'web_panel_host.py')
        proc = subprocess.Popen([sys.executable, script, 'http://127.0.0.1:1/'], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        events = []
        def read():
            try:
                while True:
                    message = protocol.read_message(proc.stdout)
                    if message is None:
                        return
                    if message[0] == protocol.KIND_EVENT:
                        events.append(message[1])
            except Exception:
                return
        threading.Thread(target=read, daemon=True).start()
        try:
            proc.stdin.write(protocol.command('capture', on=False, fps=60))      # what the bridge does at once
            proc.stdin.flush()
            deadline = time.time() + 40
            while time.time() < deadline and b'"ready"' not in b''.join(events) and proc.poll() is None:
                time.sleep(.2)
            self.assertIsNone(proc.poll(), 'the host quit: ' + repr(events))
            self.assertIn(b'"ready"', b''.join(events), repr(events))
            self.assertNotIn(b'"error"', b''.join(events))
        finally:
            try:
                proc.stdin.write(protocol.command('quit'))
                proc.stdin.flush()
                proc.stdin.close()
            except Exception:
                pass
            time.sleep(1.5)
            if proc.poll() is None:
                proc.kill()
