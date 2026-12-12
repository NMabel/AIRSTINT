import math
import os
import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch

os.environ.setdefault('AIRSTINT_NO_PICTURES', '1')

try:
    import openvr
except ImportError:
    openvr = None
import panel_ui
from carbon_dashboard import HEIGHT, default_model, hits_for
from overlay import Overlay


class FakeAPI:
    def __init__(self): self.calls = []
    def __getattr__(self, name):
        def call(*args):
            self.calls.append((name, args))
            if name == 'createOverlay': return 1
            if name == 'createDashboardOverlay': return 2, 3
        return call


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


class Never(Always):
    def due(self): return False


def view(**changes):
    return {'s': default_model()['s'], **changes}


def make(api, **options):
    with patch.object(openvr, 'VROverlay', return_value=api):
        overlay = Overlay(openvr, [1, 2, 3], [1, 0, 0], [0, 1, 0], gpu=False, **options)
    overlay.wheel_gate = Always()
    return overlay


def wait_for(condition, seconds=5.0):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if condition(): return True
        time.sleep(.01)
    return False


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

    def test_wheel_transform_updates_more_often_than_dashboard_texture(self):
        api = FakeAPI()
        overlay = make(api)
        overlay.panel_gate = overlay.closed_gate = Never()          # the panel is not due, the wheel always is
        for angle in (0, 10, 20, 30):
            overlay.render(angle, view(), 0., 0., True)
        overlay.close()
        transforms = [args[2] for name, args in api.calls if name == 'setOverlayTransformAbsolute']
        self.assertGreaterEqual(len(transforms), 4)
        self.assertAlmostEqual(transforms[-1].m[0][0], math.cos(math.radians(30)), places=5)
        self.assertAlmostEqual(transforms[-1].m[1][0], math.sin(math.radians(30)), places=5)

    def test_overlay_lifecycle_and_transform(self):
        api = FakeAPI()
        overlay = make(api)
        overlay.panel_gate = Always()
        overlay.render(0, view(), 0., 0., True)
        self.assertTrue(wait_for(lambda: overlay.worker.frames >= 1), 'the panel was never drawn and uploaded')
        overlay.close()
        names = [c[0] for c in api.calls]
        self.assertIn('setOverlayTransformAbsolute', names)
        self.assertEqual(names.count('setOverlayRaw'), 3)            # the dashboard's thumbnail, the wheel, the panel
        self.assertEqual(names.count('destroyOverlay'), 2)           # the wheel and the dashboard

    def _event_overlay(self, page, events, settings=None, view=None):
        overlay = Overlay.__new__(Overlay)
        overlay.vr = EventVR()
        overlay.api = EventAPI(events)
        overlay.dashboard = 9
        overlay.ui = panel_ui.new_ui()
        overlay.ui['page'] = page
        overlay.hovered = overlay.pressed = None
        m = default_model(run=True, tracking=(True, True))
        m['ui']['page'] = page
        if view:
            overlay.ui['setup_view'] = m['ui']['setup_view'] = view
        if settings: m['s'].update(settings)
        overlay.worker = SimpleNamespace(hits=hits_for(m), live_on_gpu=False)     # the CPU path reports the laser from the bottom-left
        return overlay

    def _laser(self, overlay, action):
        box = next(h for h in overlay.worker.hits if h[4] == action)
        return (box[0] + box[2]) // 2, HEIGHT - (box[1] + box[3]) // 2

    def test_dashboard_navigation_and_steppers_dispatch(self):
        overlay = self._event_overlay('drive', [])
        x, y = self._laser(overlay, 'nav:feel')
        overlay.api = EventAPI([(EventVR.VREvent_MouseButtonUp, x, y)])
        self.assertEqual(overlay.actions(), [])                      # a page change stays in the overlay
        self.assertEqual(overlay.ui['page'], 'feel')

        overlay = self._event_overlay('feel', [])
        x, y = self._laser(overlay, 'inc:steering_range:1')
        overlay.api = EventAPI([(EventVR.VREvent_MouseMove, x, y), (EventVR.VREvent_MouseButtonDown, x, y), (EventVR.VREvent_MouseButtonUp, x, y)])
        self.assertEqual(overlay.actions(), ['inc:steering_range:1'])   # a setting goes on to the bridge
        self.assertEqual(overlay.hovered, 'inc:steering_range:1')
        self.assertIsNone(overlay.pressed)

    def test_force_stepper_actions_are_ignored_when_forces_are_off(self):
        on = self._event_overlay('setup', [], {'held_response': 'Game resistance'}, 'advanced_feel')
        x, y = self._laser(on, 'inc:resistance_strength:1')
        on.api = EventAPI([(EventVR.VREvent_MouseButtonUp, x, y)])
        self.assertEqual(on.actions(), ['inc:resistance_strength:1'])
        off = self._event_overlay('setup', [], {'held_response': 'Game resistance', 'wheel_dynamics': False}, 'advanced_feel')
        off.api = EventAPI([(EventVR.VREvent_MouseButtonUp, x, y)])     # the same spot now has no stepper under it
        self.assertEqual(off.actions(), [])


if __name__ == '__main__':
    unittest.main()
