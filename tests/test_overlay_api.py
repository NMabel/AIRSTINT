import math
import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch

os.environ.setdefault('AIRSTINT_NO_PICTURES', '1')

try:
    import openvr
except ImportError:
    openvr = None
from model_helper import default_model
from overlay import Overlay


class FakeAPI:
    def __init__(self): self.calls = []
    def __getattr__(self, name):
        def call(*args):
            self.calls.append((name, args))
            if name == 'createOverlay': return 1
            if name == 'createDashboardOverlay': return 2, 3
        return call


class FakeWebPanelView:
    """Stands in for the browser-backed worker: records what Overlay asks of it, starts nothing."""
    def __init__(self, api, vr, handle, panel_url, panel=None):
        self.api, self.vr, self.handle, self.panel_url = api, vr, handle, panel_url
        self.failed = False
        self.error = None
        self.backend = 'web'
        self.frames = 0
        self.restarts = 0
        self.set_state_calls = []
        self.laser_calls = []
        self.started = self.stopped = self.joined = False

    def start(self): self.started = True
    def set_state(self, dashboard_open, panel_visible, hmd_hz): self.set_state_calls.append((dashboard_open, panel_visible, hmd_hz))
    def laser(self, kind, x, y): self.laser_calls.append((kind, x, y))
    def stop(self): self.stopped = True
    def join(self, timeout=None): self.joined = True


class EventAPI:
    def __init__(self, events): self.events = list(events)
    def pollNextOverlayEvent(self, handle, target):
        if not self.events: return False, None
        event_type, x, y = self.events.pop(0)
        target.eventType = event_type
        target.data = SimpleNamespace(mouse=SimpleNamespace(x=x, y=y))
        return True, None


class EventVR:
    VREvent_MouseMove = 1
    VREvent_MouseButtonDown = 2
    VREvent_MouseButtonUp = 3
    def VREvent_t(self): return SimpleNamespace()


class Always:
    """A gate that is always due, so a test does not depend on the clock."""
    def due(self): return True
    def set_interval(self, interval): pass


def view(**changes):
    return {'s': default_model()['s'], **changes}


def make(api, **options):
    with patch.object(openvr, 'VROverlay', return_value=api), patch('web_panel_view.WebPanelView', FakeWebPanelView):
        overlay = Overlay(openvr, [1, 2, 3], [1, 0, 0], [0, 1, 0], **options)
    overlay.wheel_gate = Always()
    return overlay


@unittest.skipIf(openvr is None, 'openvr package not installed')
class OverlayIntegrationTests(unittest.TestCase):
    def test_turn_rotates_transform_without_reuploading_wheel(self):
        api = FakeAPI()
        overlay = make(api)
        overlay.render(0, view(), 0., 0., False)
        overlay.render(90, view(), 0., 0., False)
        overlay.close()
        wheel_uploads = [args for name, args in api.calls if name == 'setOverlayRaw' and args[0] == 1]
        transforms = [args[2] for name, args in api.calls if name == 'setOverlayTransformAbsolute']
        self.assertEqual(len(wheel_uploads), 1)
        self.assertAlmostEqual(transforms[-1].m[0][0], 0, places=5)
        self.assertAlmostEqual(transforms[-1].m[1][0], 1, places=5)
        self.assertEqual([transforms[-1].m[i][3] for i in range(3)], [1, 2, 3])

    def test_every_wheel_angle_moves_the_transform(self):
        api = FakeAPI()
        overlay = make(api)
        for angle in (0, 10, 20, 30):
            overlay.render(angle, view(), 0., 0., True)
        overlay.close()
        transforms = [args[2] for name, args in api.calls if name == 'setOverlayTransformAbsolute']
        self.assertGreaterEqual(len(transforms), 4)
        self.assertAlmostEqual(transforms[-1].m[0][0], math.cos(math.radians(30)), places=5)
        self.assertAlmostEqual(transforms[-1].m[1][0], math.sin(math.radians(30)), places=5)

    def test_render_passes_dashboard_state_to_the_panel(self):
        api = FakeAPI()
        overlay = make(api, hmd_hz=72)
        overlay.render(0, view(), 0., 0., True)                     # SteamVR says the panel is not on screen
        api.isOverlayVisible = lambda handle: True
        overlay.visible_checked = -10.0                              # let the next render ask SteamVR again
        overlay.render(0, view(), 0., 0., False)
        self.assertEqual(overlay.worker.set_state_calls, [(True, False, 72), (False, True, 72)])
        overlay.close()

    def test_overlay_lifecycle_and_transform(self):
        api = FakeAPI()
        overlay = make(api)
        overlay.render(0, view(), 0., 0., True)
        overlay.close()
        names = [c[0] for c in api.calls]
        self.assertIn('setOverlayTransformAbsolute', names)
        self.assertEqual(names.count('setOverlayRaw'), 2)            # the dashboard's thumbnail and the wheel
        self.assertEqual(names.count('destroyOverlay'), 2)           # the wheel and the dashboard

    def test_close_stops_the_worker(self):
        api = FakeAPI()
        overlay = make(api)
        worker = overlay.worker
        overlay.close()
        self.assertTrue(worker.stopped)
        self.assertTrue(worker.joined)
        self.assertIsNone(overlay.worker)

    def _event_overlay(self, events):
        overlay = Overlay.__new__(Overlay)
        overlay.vr = EventVR()
        overlay.api = EventAPI(events)
        overlay.dashboard = 9
        overlay.laser_position = None
        overlay.worker = FakeWebPanelView(None, None, None, '')
        return overlay

    def test_actions_forward_mouse_events_to_the_panel_and_return_nothing(self):
        overlay = self._event_overlay([
            (EventVR.VREvent_MouseMove, 10, 20),
            (EventVR.VREvent_MouseButtonDown, 30, 40),
            (EventVR.VREvent_MouseButtonUp, 50, 60),
            (99, 1, 1),                                              # not a mouse event: not forwarded
        ])
        self.assertEqual(overlay.actions(), [])
        self.assertEqual(overlay.worker.laser_calls, [('move', 10, 20), ('down', 10, 20), ('up', 10, 20)])

    def test_button_before_first_move_uses_its_own_position(self):
        overlay = self._event_overlay([(EventVR.VREvent_MouseButtonDown, 30, 40)])
        overlay.actions()
        self.assertEqual(overlay.worker.laser_calls, [('down', 30, 40)])


if __name__ == '__main__':
    unittest.main()
