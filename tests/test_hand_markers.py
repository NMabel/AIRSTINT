"""Hand markers: they fade with distance from the wheel's centre, face the headset, and never break the wheel when SteamVR objects."""
import math
import unittest

import hand_markers as hm

C = (0., 1., -.5)
WIDTH = .5


def at(x=0., y=0., z=0.):
    return (C[0] + x, C[1] + y, C[2] + z)


class Fade(unittest.TestCase):
    def test_a_hand_on_the_wheel_is_as_visible_as_it_gets_but_not_solid(self):
        self.assertEqual(hm.alpha_for(at(.1), C, WIDTH), hm.MAX_ALPHA)
        self.assertEqual(hm.alpha_for(at(.25), C, WIDTH), hm.MAX_ALPHA)                  # right at the rim
        self.assertLess(hm.MAX_ALPHA, 1.)

    def test_it_fades_the_further_the_hand_is_and_is_gone_past_the_fade_distance(self):
        values = [hm.alpha_for(at(.25 + d), C, WIDTH) for d in (.05, .15, .3, .45)]
        self.assertTrue(all(a > b for a, b in zip(values, values[1:])), values)
        self.assertEqual(hm.alpha_for(at(.25 + hm.FADE_DISTANCE), C, WIDTH), 0.)
        self.assertEqual(hm.alpha_for(at(3.), C, WIDTH), 0.)

    def test_distance_is_in_every_direction_from_the_centre(self):
        self.assertAlmostEqual(hm.alpha_for(at(0, .6), C, WIDTH), hm.alpha_for(at(0, 0, .6), C, WIDTH))

    def test_a_bigger_wheel_keeps_the_marker_strong_further_out(self):
        self.assertGreater(hm.alpha_for(at(.5), C, 1.2), hm.alpha_for(at(.5), C, .5))

    def test_an_untracked_hand_shows_nothing(self):
        self.assertEqual(hm.alpha_for(None, C, WIDTH), 0.)


class Facing(unittest.TestCase):
    def test_the_square_faces_the_head_and_stays_upright(self):
        position, head = at(), (C[0] + 1., C[1] + .3, C[2] + 1.)
        right, up, normal = hm.facing_axes(position, head)
        to_head = [head[i] - position[i] for i in range(3)]
        length = math.sqrt(sum(v * v for v in to_head))
        for a, b in zip(normal, [v / length for v in to_head]):
            self.assertAlmostEqual(a, b)
        self.assertEqual(right[1], 0.)                                                     # no roll
        dot = lambda p, q: sum(x * y for x, y in zip(p, q))
        self.assertAlmostEqual(dot(right, up), 0.)
        self.assertAlmostEqual(dot(right, normal), 0.)
        self.assertAlmostEqual(dot(up, normal), 0.)
        self.assertGreater(up[1], 0.)

    def test_without_a_head_or_straight_above_it_the_axes_are_still_sound(self):
        self.assertEqual(hm.facing_axes(at(), None)[2], (0., 0., 1.))
        right, up, normal = hm.facing_axes(at(), at(0, 2., 0))
        self.assertAlmostEqual(math.sqrt(sum(v * v for v in right)), 1.)
        self.assertAlmostEqual(math.sqrt(sum(v * v for v in up)), 1.)


class Picture(unittest.TestCase):
    def test_the_marker_is_a_light_blue_sphere_clear_at_the_edge(self):
        image = hm.texture()
        self.assertEqual(image.size, (hm.TEXTURE, hm.TEXTURE))
        self.assertEqual(image.getpixel((0, 0))[3], 0)                                     # the corner is empty
        r, g, b, a = image.getpixel((hm.TEXTURE // 2, hm.TEXTURE // 2))
        self.assertGreater(a, 200)
        self.assertGreater(b, r)                                                           # blue-ish
        self.assertGreater(b, 200)


class FakeApi:
    def __init__(self):
        self.calls = []
        self.fail = False

    def __getattr__(self, name):
        def call(*args):
            if self.fail and name == 'setOverlayTransformAbsolute':
                raise RuntimeError('SteamVR said no')
            self.calls.append((name, args))
            return 1000 + len(self.calls)
        return call


class FakeMatrix:
    def __init__(self):
        self.m = [[0.] * 4 for _ in range(3)]


class FakeVr:
    TrackingUniverseStanding = 1
    HmdMatrix34_t = FakeMatrix

    def __init__(self):
        self.api = FakeApi()

    def VROverlay(self):
        return self.api


class Overlays(unittest.TestCase):
    def setUp(self):
        self.vr = FakeVr()
        self.markers = hm.HandMarkers(self.vr)
        self.names = lambda: [c[0] for c in self.vr.api.calls]

    def test_two_small_overlays_are_made_above_the_wheel(self):
        self.assertEqual(self.names().count('createOverlay'), 2)
        sizes = [c[1][1] for c in self.vr.api.calls if c[0] == 'setOverlayWidthInMeters']
        self.assertEqual(sizes, [hm.SIZE, hm.SIZE])
        self.assertLess(hm.SIZE, .05)
        self.assertTrue(all(c[1][1] > 0 for c in self.vr.api.calls if c[0] == 'setOverlaySortOrder'))

    def test_a_hand_near_the_wheel_shows_its_marker_where_the_hand_is(self):
        self.vr.api.calls.clear()
        self.markers.update({'left': at(-.2), 'right': None}, C, WIDTH, at(0, .3, 1.))
        self.assertEqual(self.names().count('showOverlay'), 1)                              # only the tracked hand
        transform = next(c for c in self.vr.api.calls if c[0] == 'setOverlayTransformAbsolute')[1][2]
        self.assertAlmostEqual(transform.m[0][3], C[0] - .2)
        self.assertAlmostEqual(transform.m[1][3], C[1])

    def test_a_far_hand_is_hidden_and_a_marker_is_shown_only_once(self):
        self.markers.update({'left': at(-.2), 'right': at(.2)}, C, WIDTH, None)
        self.vr.api.calls.clear()
        self.markers.update({'left': at(-.2), 'right': at(.2)}, C, WIDTH, None)
        self.assertEqual(self.names().count('showOverlay'), 0)
        self.markers.update({'left': at(-.2), 'right': at(5.)}, C, WIDTH, None)
        self.assertEqual(self.names().count('hideOverlay'), 1)

    def test_they_hide_when_the_wheel_is_hidden(self):
        self.markers.update({'left': at(-.2), 'right': at(.2)}, C, WIDTH, None)
        self.vr.api.calls.clear()
        self.markers.update({'left': at(-.2), 'right': at(.2)}, C, WIDTH, None, show=False)
        self.assertEqual(self.names().count('hideOverlay'), 2)

    def test_close_destroys_both(self):
        self.vr.api.calls.clear()
        self.markers.close()
        self.assertEqual(self.names().count('destroyOverlay'), 2)


if __name__ == '__main__':
    unittest.main()
