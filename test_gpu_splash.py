import unittest
from PIL import Image, ImageChops
import brand_motion as motion
import overlay

try:
    import moderngl
    moderngl.create_standalone_context().release()
    HAVE_GL = True
except Exception:
    HAVE_GL = False


def over(image):
    base = Image.new('RGBA', image.size, (60, 70, 85, 255))
    base.alpha_composite(image)
    return base.convert('RGB')


@unittest.skipUnless(HAVE_GL, 'no OpenGL context available')
class GpuSplashTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from gpu_splash import SplashRenderer
        cls.ctx = moderngl.create_standalone_context()
        cls.renderer = SplashRenderer(cls.ctx, motion, (1280, 720))

    @classmethod
    def tearDownClass(cls):
        cls.renderer.release()
        cls.ctx.release()

    def gpu(self, motion_time, wipe):
        self.renderer.render(motion_time, wipe)
        data = self.renderer.target.read()
        return Image.frombytes('RGBa', (1280, 720), data).transpose(Image.Transpose.FLIP_TOP_BOTTOM).convert('RGBA')

    def difference(self, motion_time, wipe):
        cpu = overlay.render_splash(motion, int(motion_time * 120), wipe)
        diff = ImageChops.difference(over(self.gpu(motion_time, wipe)), over(cpu)).convert('L')
        values = list(diff.getdata())
        return sum(values) / len(values)

    def test_gpu_draws_the_same_picture_as_the_reference_in_every_stage(self):
        for motion_time, wipe, limit in ((.3, 0, .2), (.7, 0, .2), (1.0, 0, .1), (1.6, 0, .1), (1.6, .3, .6),
                                         (1.6, .6, .3), (1.6, 1, .1), (2.4, 1, .1), (2.8, 1, .2)):
            self.assertLess(self.difference(motion_time, wipe), limit, (motion_time, wipe))

    def test_transparent_background_and_nothing_before_the_start(self):
        self.assertEqual(self.gpu(1.6, .5).getpixel((5, 5))[3], 0)
        self.assertEqual(max(self.gpu(0, 0).getchannel('A').getdata()), 0)

    def test_it_is_black_then_blue_and_only_stint_is_blue(self):
        before, after = self.gpu(1.6, 0), self.gpu(1.6, 1)
        r, g, b, a = before.getpixel((440, 450))
        self.assertLess(max(r, g, b), 60)
        r, g, b, a = after.getpixel((440, 450))
        self.assertGreater(b, r + 60)
        ink = [(x, y) for y in range(330, 400, 2) for x in range(520, 1060, 2) if after.getpixel((x, y))[3] > 250]
        air = [after.getpixel(p)[:3] for p in ink if p[0] < 640]
        stint = [after.getpixel(p)[:3] for p in ink if p[0] > 800]
        self.assertTrue(all(abs(r - b) < 25 for r, g, b in air))
        self.assertTrue(all(b > r + 60 for r, g, b in stint))


class ContinuityTests(unittest.TestCase):
    def test_every_animated_value_moves_smoothly_through_the_whole_show(self):
        def values(elapsed):
            motion_time, wipe = overlay.splash_motion(elapsed)
            state = motion.state_at(motion_time)
            return {**state, 'wipe': wipe, 'slide': overlay.splash_offset(elapsed) / overlay.SLIDE_DISTANCE,
                    'fade': overlay.splash_fade_in(elapsed)}
        previous = values(0)
        for i in range(1, 501):
            current = values(i / 100)
            for key in current:
                # one 10 ms step may change a value by at most a few percent: no jumps, so nothing can look choppy
                self.assertLess(abs(current[key] - previous[key]), .06, (i / 100, key))
            previous = current
        self.assertEqual(overlay.splash_motion(0)[1], 0)
        self.assertEqual(overlay.splash_motion(5)[1], 1)


if __name__ == '__main__': unittest.main()
