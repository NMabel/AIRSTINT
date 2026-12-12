import unittest
from PIL import Image, ImageChops

try:
    import moderngl
    moderngl.create_standalone_context().release()
    HAVE_GL = True
except Exception:
    HAVE_GL = False

import carbon_dashboard as cd
import page_drive as wl
import window_layout
from test_live_layer import CASES, model, compose_live_on_cpu


@unittest.skipUnless(HAVE_GL, 'no OpenGL context available')
class GpuPanelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from gpu_panel import GpuPanelRenderer
        cls.ctx = moderngl.create_standalone_context()   # made here: other tests also create and release contexts
        cls.renderer = GpuPanelRenderer(cls.ctx)

    @classmethod
    def tearDownClass(cls):
        cls.renderer.release()
        cls.ctx.release()

    def render(self, m):
        static, _ = cd.render_panel(m, layer='static')
        self.renderer.set_static(static)
        self.renderer.render_to_texture(cd.live_spec(m))
        return self.renderer.read_target(), static

    def test_gpu_output_matches_the_cpu_reference(self):
        for case in CASES:
            m = model(**case)
            gpu, static = self.render(m)
            cpu = compose_live_on_cpu(static, cd.live_spec(m))
            diff = ImageChops.difference(gpu.convert('RGB'), cpu.convert('RGB')).convert('L')
            data = list(diff.getdata())
            big = sum(1 for v in data if v > 48)
            mean = sum(data) / len(data)
            # Everything except the rotated wheel's anti-aliased rim (bilinear on the GPU, bicubic on the CPU) is exact.
            self.assertLess(mean, .6, (case, mean))
            self.assertLess(big, 1800, (case, big))
            outside_wheel = diff.copy()
            left, top = wl.WHEEL_CENTRE[0] - wl.WHEEL_SIZE // 2, wl.WHEEL_CENTRE[1] - wl.WHEEL_SIZE // 2 + cd.live_spec(m)['dy']
            outside_wheel.paste(0, (left, top, left + wl.WHEEL_SIZE, top + wl.WHEEL_SIZE))
            self.assertLessEqual(max(outside_wheel.getdata()), 3, case)

    def test_feel_draws_the_response_dot_on_both_renderers(self):
        m = model(angle=24)
        m['ui']['page'] = 'feel'
        spec = cd.live_spec(m)
        gpu, static = self.render(m)
        cpu, _ = cd.render_panel(m)
        point = tuple(round(value) for value in spec['dot'])
        self.assertNotEqual(cpu.getpixel(point), static.getpixel(point))
        self.assertEqual(gpu.getpixel(point), cpu.getpixel(point))
        self.assertEqual(self.renderer.verify_pedals(spec), [])

    def test_pedal_self_check_passes_a_good_frame_and_catches_a_wrong_one(self):
        for case in CASES:
            m = model(**case)
            self.render(m)
            self.assertEqual(self.renderer.verify_pedals(cd.live_spec(m)), [], case)
        m = model(angle=0., throttle=.5, brake=.5)
        static, _ = cd.render_panel(m, layer='static')
        self.renderer.set_static(static)
        spec = cd.live_spec(m)
        self.renderer.release_sprites()
        real = self.renderer._sprite
        wrong_texture = self.renderer._sprite('wrong', 'x', lambda: wl.number_sprite('angle', '+88')[0], 4)   # a number sprite

        def broken(kind, key, make, limit, linear=False):          # every pedal fill samples a picture of a number
            return wrong_texture if kind == 'fill' else real(kind, key, make, limit, linear)
        self.renderer._sprite = broken
        try:
            self.renderer.render_to_texture(spec)
            wrong = self.renderer.verify_pedals(spec)
        finally:
            self.renderer._sprite = real
        self.assertGreater(len(wrong), 5)
        self.renderer.release_sprites()
        self.renderer.render_to_texture(spec)
        self.assertEqual(self.renderer.verify_pedals(spec), [])      # healed by rebuilding the sprites

    def test_static_only_pages_draw_just_the_static_picture(self):
        m = model(angle=5.)
        m['ui']['page'] = 'setup'
        gpu, static = self.render(m)
        self.assertIsNone(ImageChops.difference(gpu.convert('RGB'), static.convert('RGB')).getbbox())

    def test_submitted_texture_keeps_its_pixels_while_next_frame_is_drawn(self):
        renderer = self.renderer
        self.render(model(angle=0, throttle=0))
        front = renderer.target
        before = front.read()
        renderer.mark_submitted()
        next_handle = renderer.render_to_texture(cd.live_spec(model(angle=70, throttle=1)))
        self.assertNotEqual(next_handle, front.glo)
        self.assertEqual(before, front.read())
        self.assertNotEqual(before, renderer.target.read())
        renderer.mark_submitted()
        self.assertEqual(renderer.render_to_texture(None), front.glo)

    def test_sprite_caches_stay_bounded(self):
        for n in range(400):
            self.renderer.render_to_texture(cd.live_spec(model(angle=n * .9 - 180, throttle=(n % 100) / 100, brake=0.)))
        self.assertLessEqual(len(self.renderer.sprites['angle']), 256)
        self.assertLessEqual(len(self.renderer.sprites['dash']), 256)

    def test_window_render_keeps_aspect_ratio(self):
        fbo = self.ctx.framebuffer([self.ctx.texture((800, 800), 4)])
        x, y, scale = self.renderer.render_to_window(cd.live_spec(model(angle=1.)), 800, 800, framebuffer=fbo)
        self.assertAlmostEqual(scale, 800 / cd.WIDTH)
        self.assertEqual(x, 0)
        self.assertGreater(y, 0)

    def test_vr_worker_keeps_complete_frame_until_page_arrives(self):
        import threading
        from unittest.mock import patch
        import overlay
        from test_overlay_pacing import make, view, wait_for

        started, release = threading.Event(), threading.Event()
        original = overlay.render_panel
        def slow_page(model, layer):
            if model['ui']['page'] == 'feel':
                started.set()
                release.wait(3)
            return original(model, layer=layer)

        with patch.object(overlay, 'render_panel', slow_page), patch.object(cd, 'prewarm_live'):
            ov, _, clock = make(gpu=True)
            try:
                ov.render(0, view(), dashboard_open=False)
                self.assertTrue(wait_for(lambda: ov.worker.frames == 1))
                ov.ui['page'] = 'feel'
                clock.t += 1
                ov.render(30, view(), dashboard_open=True)
                self.assertTrue(started.wait(3))
                clock.t += 1
                ov.render(36, view(), dashboard_open=True)
                self.assertFalse(wait_for(lambda: ov.worker.frames > 1, .15))
                release.set()
                self.assertTrue(wait_for(lambda: ov.worker.frames == 2))
                self.assertFalse(ov.worker.failed)
            finally:
                release.set()
                ov.close()


if __name__ == '__main__': unittest.main()
