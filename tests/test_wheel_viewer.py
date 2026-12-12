import unittest

import rig_motion
import wheel_viewer as wv

SIZE = 600


class HealthTests(unittest.TestCase):
    def test_health_lists_missing_slots_and_leaves_pov_hats_out(self):
        dial = {'id': 'dial', 'kind': 'encoder', 'numbers': {'cw': 7, 'ccw': 8}}
        paddle = {'id': 'paddle', 'kind': 'paddle', 'numbers': {'press': 6}}
        hat = {'id': 'hat', 'kind': 'dpad'}
        self.assertEqual(wv.unnumbered_parts([dial, paddle, hat]), [(dial, ('push',))])


class CameraTests(unittest.TestCase):
    def test_front_view_puts_the_wheels_right_on_the_right_and_its_top_at_the_top(self):
        m = wv.camera(0, 0, 1)
        centre, right, top = (wv.project(m, p, SIZE) for p in ((0, 0, 0), (0.4, 0, 0), (0, 0.4, 0)))
        self.assertAlmostEqual(centre[0], SIZE / 2, delta=0.5)
        self.assertAlmostEqual(centre[1], SIZE / 2, delta=0.5)
        self.assertGreater(right[0], centre[0])
        self.assertLess(top[1], centre[1])

    def test_the_front_is_nearer_than_the_back_and_the_back_view_swaps_them(self):
        front, back = (0, 0, 0.1), (0, 0, -0.1)
        m = wv.camera(0, 0, 1)
        self.assertLess(wv.project(m, front, SIZE)[2], wv.project(m, back, SIZE)[2])
        m = wv.camera(180, 0, 1)
        self.assertGreater(wv.project(m, front, SIZE)[2], wv.project(m, back, SIZE)[2])
        self.assertLess(wv.project(m, (0.4, 0, 0), SIZE)[0], SIZE / 2)       # seen from behind, the wheel's right is on the left

    def test_the_whole_wheel_fits_the_picture_and_zoom_enlarges_it(self):
        edge = wv.project(wv.camera(0, 0, 1), (0.5, 0, 0), SIZE)[0]
        self.assertTrue(SIZE * 0.9 < edge < SIZE)
        self.assertGreater(wv.project(wv.camera(0, 0, 2), (0.2, 0, 0), SIZE)[0], wv.project(wv.camera(0, 0, 1), (0.2, 0, 0), SIZE)[0])

    def test_the_light_stays_put_while_the_model_turns(self):
        for yaw, pitch in ((0, 0), (135, 20), (-70, -40)):
            local = wv.light_in_model(yaw, pitch)
            r = wv.rotation(yaw, pitch)
            back = [sum(r[k * 4 + i] * local[k] for k in range(3)) for i in range(3)]      # R * local = the light as the viewer sees it
            for got, want in zip(back, wv.mesh_render.LIGHT):
                self.assertAlmostEqual(got, want, places=6)


class PickTests(unittest.TestCase):
    CONTROLS = [{'id': 'left', 'pivot': [-0.2, 0, 0.02], 'kind': 'button', 'label': 'Left Button 1', 'parts': [1]},
                {'id': 'right', 'pivot': [0.2, 0, 0.02], 'kind': 'encoder', 'label': 'Right Encoder', 'parts': [2, 3]},
                {'id': 'behind', 'pivot': [0.2, 0, -0.08], 'kind': 'paddle', 'label': 'Right Paddle', 'parts': [4]}]

    def spot(self, m, control_id):
        return wv.project(m, next(c for c in self.CONTROLS if c['id'] == control_id)['pivot'], SIZE)

    def test_the_control_under_the_pointer_is_named(self):
        m = wv.camera(0, 0, 1)
        x, y, _ = self.spot(m, 'left')
        self.assertEqual(wv.pick(self.CONTROLS, m, SIZE, x + 5, y - 4), 'left')
        self.assertIsNone(wv.pick(self.CONTROLS, m, SIZE, SIZE / 2, 10))

    def test_of_two_in_line_the_one_facing_the_viewer_wins_and_from_behind_the_other(self):
        m = wv.camera(0, 0, 1)
        x, y, _ = self.spot(m, 'right')
        self.assertEqual(wv.pick(self.CONTROLS, m, SIZE, x, y), 'right')
        m = wv.camera(180, 0, 1)
        x, y, _ = self.spot(m, 'behind')
        self.assertEqual(wv.pick(self.CONTROLS, m, SIZE, x, y), 'behind')

    def test_words_for_a_person(self):
        self.assertEqual(wv.describe(self.CONTROLS[1]), 'Right Encoder  —  dial · turns')
        self.assertEqual(wv.describe(None), '')


class PlayTests(unittest.TestCase):
    RIG = {'controls': [{'id': 'b', 'kind': 'button', 'parts': [0], 'static': [], 'pivot': [0, 0, 0], 'motion': dict(type='push', axis=(0, 0, -1), travel_mm=1.5)},
                        {'id': 'e', 'kind': 'encoder', 'parts': [1], 'static': [], 'pivot': [0, 0, 0], 'motion': dict(type='twist', axis=(0, 0, 1), degrees=15)}]}

    def test_one_control_plays_alone_and_rest_lets_everything_go(self):
        a = rig_motion.Animator(self.RIG)
        wv.play(a, 'one', 'b', 0.1)
        self.assertEqual(a.target, {})                 # it starts at rest...
        wv.play(a, 'one', 'b', 1.0)
        self.assertEqual(a.target, {'b': 1.0})         # ...and is pressed for the last part of each loop
        wv.play(a, 'one', 'e', 0.5)
        self.assertEqual(a.target, {})
        self.assertNotEqual(a.turn_target.get('e', 0), 0)
        wv.play(a, 'rest', None, 1.0)
        self.assertEqual((a.target, a.turn_target), ({}, {}))

    def test_the_chosen_control_glows_even_at_rest(self):
        a = rig_motion.Animator(self.RIG)
        moving = wv.moving_parts(a, None, 0.3, 'e')
        self.assertEqual(set(moving), {1})
        self.assertIsNone(moving[1][0])
        self.assertEqual(moving[1][1], wv.HIGHLIGHT)
        self.assertEqual(wv.moving_parts(a, None, 0.3, None), {})


class RendererTests(unittest.TestCase):
    def test_draws_a_picture_of_a_small_model_and_stops_cleanly(self):
        import time
        from array import array
        import mesh_import
        try:
            import moderngl
            moderngl.create_standalone_context().release()
        except Exception:
            self.skipTest('no OpenGL here')
        part = mesh_import.Part([-.4, -.4, 0, .4, -.4, 0, 0, .4, 0], [0, 0, 1] * 3, [0, 0] * 3, array('I', [0, 1, 2]), color=(1.0, 0.2, 0.2, 1.0))
        renderer = wv.Renderer()
        renderer.start()
        try:
            renderer.update(mesh=mesh_import.Mesh([part]), rig=None, rev=1, size=128, yaw=0.0, pitch=0.0)
            for _ in range(200):
                if renderer.frame() or renderer.error: break
                time.sleep(0.02)
            self.assertEqual(renderer.error, '')
            image, serial = renderer.frame()
            self.assertEqual(image.size, (128, 128))
            r, g, b = image.getpixel((64, 70))
            self.assertGreater(r, g + 40)                                    # the red triangle is in the middle
            self.assertEqual(image.getpixel((3, 3)), tuple(round(c * 255) for c in wv.BACKGROUND))    # plain background at the corner
        finally:
            renderer.stop()
            renderer.join(timeout=3)
        self.assertFalse(renderer.is_alive())


if __name__ == '__main__':
    unittest.main()


class RefreshRateTests(unittest.TestCase):
    def test_default_asks_for_the_monitor_rate_and_the_toggle_caps_to_30(self):
        import pacing
        self.assertEqual(pacing.effective_hz(144, 'full'), 144.0)
        self.assertEqual(pacing.effective_hz(144, '30'), 30.0)
        self.assertEqual(pacing.effective_hz(24, '30'), 24.0)
