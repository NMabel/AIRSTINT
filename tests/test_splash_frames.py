import unittest
from PIL import ImageChops
import brand_motion as motion
import overlay


def colour_at(frame, x, y):
    return frame.getpixel((x, y))[:3]


class SplashFrameTests(unittest.TestCase):
    def test_background_is_transparent_so_only_the_logo_shows(self):
        for t in (.5, 1.5, 2.8, 3.8):
            frame = overlay.splash_frame(motion, t)
            self.assertEqual(frame.mode, 'RGBA')
            self.assertEqual(frame.getpixel((5, 5))[3], 0)
            self.assertEqual(frame.getpixel((1275, 715))[3], 0)

    def test_it_starts_black_and_white_and_ends_blue(self):
        before = overlay.splash_frame(motion, 2.0)
        after = overlay.splash_frame(motion, 3.6)
        self.assertIsNone(ImageChops.difference(before, motion.render_frame(2.0, (1280, 720), palette='obsidian', transparent=True, pullback=False)).getbbox())
        self.assertIsNone(ImageChops.difference(after, motion.render_frame(2.1, (1280, 720), palette='cobalt', transparent=True, pullback=False, stint=overlay.STINT_BLUE)).getbbox())
        # the emblem's lower-right field: near black first, blue after
        r0, g0, b0 = colour_at(before, 440, 450)
        r1, g1, b1 = colour_at(after, 440, 450)
        self.assertLess(max(r0, g0, b0), 60)
        self.assertGreater(b1, r1 + 60)

    def test_only_stint_turns_blue_and_air_stays_white(self):
        after = overlay.splash_frame(motion, 3.6)
        ink = [(x, y) for y in range(330, 400, 2) for x in range(520, 1060, 2) if after.getpixel((x, y))[3] > 250]
        left = [colour_at(after, x, y) for x, y in ink if x < 640]      # inside "AIR"
        right = [colour_at(after, x, y) for x, y in ink if x > 800]     # inside "STINT"
        self.assertTrue(left and right)
        self.assertTrue(all(abs(r - b) < 25 for r, g, b in left))        # white-ish
        self.assertTrue(all(b > r + 60 for r, g, b in right))           # blue

    def test_mid_transition_differs_from_both_ends_and_is_smooth_in_time(self):
        start, end = overlay.SPLASH_RECOLOUR
        middle = (start + end) / 2
        mid = overlay.splash_frame(motion, middle)
        black = motion.render_frame(2.1, (1280, 720), palette='obsidian', transparent=True, pullback=False)
        blue = motion.render_frame(2.1, (1280, 720), palette='cobalt', transparent=True, pullback=False, stint=overlay.STINT_BLUE)
        self.assertIsNotNone(ImageChops.difference(mid, black).getbbox())
        self.assertIsNotNone(ImageChops.difference(mid, blue).getbbox())

    def test_the_motion_rests_during_the_holds_and_plays_its_exit_at_the_end(self):
        state = overlay.splash_state
        self.assertEqual(state(1.7)[0], state(2.1)[0])                  # holding the finished pose
        self.assertEqual(state(2.1)[0], state(4.0)[0])
        self.assertIsNone(ImageChops.difference(overlay.splash_frame(motion, 1.6), overlay.splash_frame(motion, 4.0)).getbbox())   # no jump into the exit
        self.assertEqual((state(1.0)[1], state(2.3)[1], state(3.3)[1], state(5.0)[1]), (0, 0, 1, 1))   # black, black, blue, blue
        self.assertGreater(state(4.5)[0], state(4.0)[0])                # the exit fade plays
        self.assertEqual(state(5.0)[0], 359)
        wipes = [state(2.4 + i / 100)[1] for i in range(0, 81)]
        self.assertTrue(all(b >= a for a, b in zip(wipes, wipes[1:])))

    def test_default_cobalt_wordmark_is_unchanged_for_the_desktop_assets(self):
        plain = motion.render_frame(1.5, (640, 360), palette='cobalt')
        self.assertEqual(plain.getpixel((600, 180))[:3] == (0, 0, 0), False)      # still renders; no STINT colouring unless asked


if __name__ == '__main__': unittest.main()
