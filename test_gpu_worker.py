import time
import unittest
from unittest.mock import MagicMock, patch
import overlay
import carbon_dashboard
from test_overlay_pacing import make, view, wait_for

try:
    import moderngl
    moderngl.create_standalone_context().release()
    HAVE_GL = True
except Exception:
    HAVE_GL = False


def gpu_overlay():
    carbon_dashboard.prewarm_live()          # the app does this in the background at start
    ov, vr, clock = make(gpu=True)
    vr.Texture_t.side_effect = lambda: MagicMock()
    return ov, vr, clock


@unittest.skipUnless(HAVE_GL, 'no OpenGL context available')
class GpuWorkerTests(unittest.TestCase):
    def test_panel_goes_through_the_gpu_and_live_values_redraw_without_the_cpu(self):
        ov, vr, clock = gpu_overlay()
        try:
            # The panel is visible while the system dashboard is closed, so output remains live.
            ov.api.isOverlayVisible.return_value = True
            clock.t += 1
            ov.render(0, view(), dashboard_open=False)
            self.assertTrue(wait_for(lambda: ov.worker.frames >= 1))
            self.assertEqual(ov.worker.backend, 'gpu')
            self.assertTrue(ov.hits)
            static_draws = ov.worker.stats['drawn']
            before = ov.api.setOverlayTexture.call_count
            for i in range(60):                       # 60 frames of a moving wheel and pedals
                clock.t += 1 / 90
                ov.render(i * 1.5, view(), (i % 10) / 10, .2, dashboard_open=False)
                time.sleep(.004)
            self.assertTrue(wait_for(lambda: ov.api.setOverlayTexture.call_count - before >= 50))
            self.assertEqual(ov.worker.stats['drawn'], static_draws)    # no static redraw for live values
            self.assertFalse(ov.worker.failed)
        finally:
            ov.close()

    def test_clicking_redraws_the_static_layer_and_hits_follow(self):
        ov, vr, clock = gpu_overlay()
        try:
            clock.t += 1
            ov.render(0, view(), dashboard_open=True)
            self.assertTrue(wait_for(lambda: ov.worker.frames >= 1))
            first_hits = list(ov.hits)
            ov.ui['page'] = 'setup'
            clock.t += 1
            ov.render(0, view(), dashboard_open=True)
            self.assertTrue(wait_for(lambda: ov.hits != first_hits))
        finally:
            ov.close()

    def test_falls_back_to_the_cpu_path_when_the_gpu_cannot_start(self):
        with patch('moderngl.create_standalone_context', side_effect=RuntimeError('no GL')):
            ov, vr, clock = gpu_overlay()
            try:
                self.assertTrue(wait_for(lambda: ov.worker.failed))
                clock.t += 1
                ov.render(0, view(), dashboard_open=True)         # notices the failure and swaps workers
                self.assertEqual(ov.worker.backend, 'cpu')
                self.assertTrue(wait_for(lambda: ov.worker.frames >= 1))
                self.assertTrue(ov.api.setOverlayRaw.called)
            finally:
                ov.close()

    def test_a_bad_pedal_frame_is_logged_and_healed_by_rebuilding_the_sprites(self):
        import io
        from contextlib import redirect_stdout
        ov, vr, clock = gpu_overlay()
        calls = {'n': 0}
        try:
            wait_for(lambda: ov.worker.renderer_name)
            from gpu_panel import GpuPanelRenderer
            real = GpuPanelRenderer.verify_pedals

            def flaky(self, spec, tolerance=14):
                calls['n'] += 1
                return [(0, 3, (1, 2, 3), (9, 9, 9))] if calls['n'] == 1 else real(self, spec, tolerance)
            out = io.StringIO()
            with patch.object(GpuPanelRenderer, 'verify_pedals', flaky), redirect_stdout(out):
                clock.t += 1
                ov.render(0, view(), .5, .5, dashboard_open=True)
                self.assertTrue(wait_for(lambda: calls['n'] >= 2 and ov.worker.frames >= 1))
            self.assertIn('bad pedal frame', out.getvalue())
            self.assertFalse(ov.worker.failed)
            self.assertEqual(ov.worker.backend, 'gpu')
            self.assertEqual(ov.worker.stats.get('healed'), 1)
        finally:
            ov.close()

    def test_if_rebuilding_does_not_help_it_falls_back_to_the_cpu_panel(self):
        import io
        from contextlib import redirect_stdout
        ov, vr, clock = gpu_overlay()
        try:
            wait_for(lambda: ov.worker.renderer_name)
            from gpu_panel import GpuPanelRenderer
            out = io.StringIO()
            with patch.object(GpuPanelRenderer, 'verify_pedals', lambda self, spec, tolerance=14: [(0, 0, (1, 1, 1), (2, 2, 2))]), redirect_stdout(out):
                clock.t += 1
                ov.render(0, view(), .5, .5, dashboard_open=True)
                self.assertTrue(wait_for(lambda: ov.worker.failed))
            self.assertIn('still wrong', out.getvalue())
            clock.t += 1
            ov.render(0, view(), .6, .5, dashboard_open=True)         # notices the failure and swaps workers
            self.assertEqual(ov.worker.backend, 'cpu')
        finally:
            ov.close()

    def test_close_stops_every_thread(self):
        ov, vr, clock = gpu_overlay()
        worker = ov.worker
        wait_for(lambda: worker.renderer_name)
        ov.close()
        self.assertFalse(worker.is_alive())
        self.assertFalse(worker.drawer.is_alive())


if __name__ == '__main__': unittest.main()
