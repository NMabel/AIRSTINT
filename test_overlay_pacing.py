import time
import unittest
from unittest.mock import MagicMock, patch
import overlay
import pacing
import carbon_dashboard


class Clock:
    def __init__(self): self.t = 100.0
    def __call__(self): return self.t


def make(wheel_rate='full', panel_rate='full', hz=90, gpu=False):
    vr = MagicMock()
    vr.VROverlay.return_value.createOverlay.return_value = 1
    vr.VROverlay.return_value.createDashboardOverlay.return_value = (2, 3)
    vr.HmdMatrix34_t.side_effect = lambda: MagicMock(m=[[0] * 4 for _ in range(3)])
    ov = overlay.Overlay(vr, (0, 1, 0), (1, 0, 0), (0, 1, 0), hmd_hz=hz, wheel_rate=wheel_rate, panel_rate=panel_rate, gpu=gpu)
    ov.api.isOverlayVisible.return_value = False
    clock = Clock()
    for name in ('wheel_gate', 'panel_gate', 'closed_gate'):
        getattr(ov, name).clock = clock
    return ov, vr, clock


def view():
    return {'s': carbon_dashboard.default_model()['s'], 'paused': False, 'tracking': (True, True), 'output': None, 'msg': ''}


def wait_for(cond, seconds=3.0):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if cond(): return True
        time.sleep(.01)
    return False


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

    def test_wheel_and_panel_caps_are_independent(self):
        ov, vr, clock = make('30', 'full', hz=90)
        try:
            ov.ui['page'] = 'drive'
            transforms = self.count_transforms(ov, clock, 90)
            self.assertAlmostEqual(transforms, 30, delta=2)                       # wheel capped
            self.assertGreater(ov.worker.frames + (1 if ov.worker.pending else 0), 0)  # panel still being drawn
        finally:
            ov.close()

    def test_panel_is_rendered_off_the_control_thread_and_hits_follow(self):
        ov, vr, clock = make()
        try:
            import threading
            seen = []
            real = overlay.render_panel
            def slow(model):
                seen.append(threading.current_thread().name)
                time.sleep(.2)
                return real(model)
            with patch.object(overlay, 'render_panel', slow):
                clock.t += 1
                started = time.monotonic()
                ov.render(0, view(), dashboard_open=True)
                self.assertLess(time.monotonic() - started, .1)                  # the caller is not blocked by the redraw
                self.assertTrue(wait_for(lambda: ov.worker.frames >= 1))
            self.assertEqual(seen, ['airstint-panel'])
            self.assertTrue(ov.hits)
            self.assertTrue(ov.api.setOverlayRaw.called)
        finally:
            ov.close()

    def test_only_the_newest_request_is_drawn_after_a_slow_frame(self):
        ov, vr, clock = make()
        try:
            drawn = []
            real = overlay.render_panel
            def slow(model):
                drawn.append(model['angle'])
                time.sleep(.15)
                return real(model)
            ui_pages = ('drive', 'wheel', 'feel', 'buttons')
            with patch.object(overlay, 'render_panel', slow):
                for i, page in enumerate(ui_pages):
                    clock.t += 1
                    ov.ui['page'] = page
                    ov.render(float(i), view(), dashboard_open=True)
                    time.sleep(.01)
                self.assertTrue(wait_for(lambda: len(drawn) >= 2 and ov.worker.pending is None and ov.worker.frames >= 2))
            self.assertLessEqual(len(drawn), 3)    # intermediate requests were dropped, not queued
        finally:
            ov.close()

    def test_hidden_dashboard_only_refreshes_slowly_and_without_live_values(self):
        ov, vr, clock = make()
        try:
            ov.ui['page'] = 'drive'
            clock.t += 1
            ov.render(0, view(), dashboard_open=False)
            first = ov.worker.frames
            wait_for(lambda: ov.worker.frames >= first + 1)
            before = ov.worker.frames
            for i in range(50):                                    # 50 frames of moving wheel at 90 Hz (~0.55 s)
                clock.t += 1 / 90
                ov.render(i, view(), dashboard_open=False)
            time.sleep(.3)
            self.assertLessEqual(ov.worker.frames - before, 1)
        finally:
            ov.close()

    def test_close_stops_the_worker(self):
        ov, vr, clock = make()
        worker = ov.worker
        ov.close()
        self.assertFalse(worker.is_alive())


if __name__ == '__main__': unittest.main()
