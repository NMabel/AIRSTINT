import unittest
from unittest.mock import MagicMock, patch
import overlay
import pacing
import model_helper


class Clock:
    def __init__(self): self.t = 100.0
    def __call__(self): return self.t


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


def make(wheel_rate='full', panel_rate='full', hz=90):
    vr = MagicMock()
    vr.VROverlay.return_value.createOverlay.return_value = 1
    vr.VROverlay.return_value.createDashboardOverlay.return_value = (2, 3)
    vr.HmdMatrix34_t.side_effect = lambda: MagicMock(m=[[0] * 4 for _ in range(3)])
    with patch('web_panel_view.WebPanelView', FakeWebPanelView):
        ov = overlay.Overlay(vr, (0, 1, 0), (1, 0, 0), (0, 1, 0), hmd_hz=hz, wheel_rate=wheel_rate, panel_rate=panel_rate)
    ov.api.isOverlayVisible.return_value = False
    clock = Clock()
    ov.wheel_gate.clock = clock
    return ov, vr, clock


def view():
    return {'s': model_helper.default_model()['s'], 'paused': False, 'tracking': (True, True), 'output': None, 'msg': ''}


class OverlayPacingTests(unittest.TestCase):
    def count_transforms(self, ov, clock, rate_hz, seconds=2.0):
        calls = ov.api.setOverlayTransformAbsolute
        calls.reset_mock()
        frames = int(rate_hz * seconds)
        for i in range(frames):
            clock.t += 1 / rate_hz
            ov.render(10 + i * .1, view(), dashboard_open=True)
        return calls.call_count / seconds

    def test_wheel_updates_every_headset_frame_or_30hz_when_capped(self):
        ov, vr, clock = make('full', 'full', hz=120)
        try:
            self.assertAlmostEqual(self.count_transforms(ov, clock, 120), 120, delta=2)
            ov.set_rates(120, '30', 'full')
            ov.wheel_gate.clock = clock
            self.assertAlmostEqual(self.count_transforms(ov, clock, 120), 30, delta=2)
        finally:
            ov.close()

    def test_wheel_cap_is_the_only_rate_limit(self):
        ov, vr, clock = make('30', 'full', hz=90)
        try:
            transforms = self.count_transforms(ov, clock, 90)
            self.assertAlmostEqual(transforms, 30, delta=2)                  # the wheel is capped
            frames = int(90 * 2.0)
            self.assertEqual(len(ov.worker.set_state_calls), frames)         # the panel is still told every frame
        finally:
            ov.close()

    def test_close_stops_the_worker(self):
        ov, vr, clock = make()
        worker = ov.worker
        ov.close()
        self.assertTrue(worker.stopped)
        self.assertTrue(worker.joined)
        self.assertIsNone(ov.worker)


if __name__ == '__main__': unittest.main()
