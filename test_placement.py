import math
import unittest
from placement import Placement, classify, cross


def frame(centre=(0., 1., -.5), right=(1., 0., 0.), offsets=(0., 0., 0.), tilt=0.):
    up = (0., 1., 0.)
    return {'centre': centre, 'right': right, 'up': up, 'base_up': up, 'base_normal': cross(right, up),
            'offsets': offsets, 'tilt': tilt}


def at(centre, x=0., y=0., z=0.):
    return (centre[0] + x, centre[1] + y, centre[2] + z)


C = (0., 1., -.5)
RELEASED = {'left': False, 'right': False}


class ClassifyTests(unittest.TestCase):
    def test_sides_move_and_top_or_bottom_tilt(self):
        f = frame()

        def kind(x, y):
            return classify(at(C, x, y), f['centre'], f['right'], f['up'])
        self.assertEqual(kind(.15, 0), 'move')        # 3 o'clock
        self.assertEqual(kind(-.15, .02), 'move')     # 9 o'clock
        self.assertEqual(kind(0, .15), 'tilt')        # 12 o'clock
        self.assertEqual(kind(0, -.15), 'tilt')       # 6 o'clock
        self.assertEqual(kind(.10, .11), 'tilt')      # just above the diagonal
        self.assertEqual(kind(.11, .10), 'move')
        self.assertEqual(kind(.02, .03), 'move')      # too close to the centre to lever a tilt

    def test_classification_follows_the_wheel_as_drawn_not_the_world(self):
        f = frame(right=(0., 0., -1.))                # wheel turned 90 degrees to face another way
        self.assertEqual(classify(at(C, 0, 0, -.15), f['centre'], f['right'], f['up']), 'move')   # along its right axis
        self.assertEqual(classify(at(C, 0, .15, 0), f['centre'], f['right'], f['up']), 'tilt')


class MoveTests(unittest.TestCase):
    def test_hand_at_the_side_moves_the_wheel_in_all_three_axes(self):
        p = Placement()
        f = frame()
        start = at(C, .15)
        self.assertEqual(p.update({'right': True}, {'right': start}, f), {})        # the press itself changes nothing
        self.assertEqual(p.modes(), {'right': 'move'})
        moved = (start[0] + .10, start[1] - .05, start[2] + .20)
        self.assertEqual(p.update({'right': True}, {'right': moved}, f),
                         {'offset_x': .1, 'offset_y': -.05, 'offset_z': .2})       # z is towards the player

    def test_movement_is_measured_along_the_wheels_own_axes(self):
        p = Placement()
        f = frame(right=(0., 0., -1.))                                              # right axis along -z; normal is +x
        start = at(C, 0, 0, -.15)
        p.update({'left': True}, {'left': start}, f)
        result = p.update({'left': True}, {'left': (start[0] + .2, start[1], start[2] - .1)}, f)
        self.assertEqual(result, {'offset_x': .1, 'offset_z': .2})

    def test_it_continues_from_the_current_offsets_and_clamps(self):
        p = Placement()
        f = frame(offsets=(.3, -.1, 0.))
        start = at(C, .15)
        p.update({'right': True}, {'right': start}, f)
        self.assertEqual(p.update({'right': True}, {'right': (start[0] + .05, start[1], start[2])}, f), {'offset_x': .35})
        far = p.update({'right': True}, {'right': (start[0] + 5, start[1], start[2])}, f)
        self.assertEqual(far['offset_x'], 1.0)

    def test_releasing_stops_and_a_new_press_starts_fresh_without_a_jump(self):
        p = Placement()
        f = frame()
        start = at(C, .15)
        p.update({'right': True}, {'right': start}, f)
        p.update({'right': True}, {'right': at(start, .1)}, f)
        self.assertEqual(p.update(RELEASED, {'right': at(start, .3)}, f), {})
        self.assertFalse(p.active)
        f2 = frame(offsets=(.1, 0., 0.))
        self.assertEqual(p.update({'right': True}, {'right': at(start, .3)}, f2), {})
        self.assertEqual(p.update({'right': True}, {'right': at(start, .35)}, f2), {'offset_x': .15})

    def test_a_stationary_hand_changes_nothing(self):
        p = Placement()
        f = frame()
        start = at(C, .15)
        p.update({'right': True}, {'right': start}, f)
        for _ in range(5):
            self.assertEqual(p.update({'right': True}, {'right': start}, f), {})

    def test_losing_tracking_holds_still_and_resumes_without_a_jump(self):
        p = Placement()
        f = frame()
        start = at(C, .15)
        p.update({'right': True}, {'right': start}, f)
        p.update({'right': True}, {'right': at(start, .1)}, f)
        self.assertEqual(p.update({'right': True}, {'right': None}, f), {})
        self.assertTrue(p.active)
        result = p.update({'right': True}, {'right': at(start, .1)}, frame(offsets=(.1, 0., 0.)))
        self.assertEqual(result, {})


class TiltTests(unittest.TestCase):
    def test_pulling_the_top_towards_you_tips_the_top_towards_you(self):
        p = Placement()
        f = frame()
        start = at(C, 0, .15)
        p.update({'right': True}, {'right': start}, f)
        self.assertEqual(p.modes(), {'right': 'tilt'})
        result = p.update({'right': True}, {'right': at(start, 0, 0, .05)}, f)
        self.assertAlmostEqual(result['tilt'], round(math.degrees(math.atan2(.05, .15)), 1))
        self.assertGreater(result['tilt'], 0)
        self.assertNotIn('offset_x', result)

    def test_at_the_bottom_pulling_towards_you_tips_the_top_away(self):
        p = Placement()
        f = frame()
        start = at(C, 0, -.15)
        p.update({'left': True}, {'left': start}, f)
        result = p.update({'left': True}, {'left': at(start, 0, 0, .05)}, f)
        self.assertLess(result['tilt'], 0)
        self.assertAlmostEqual(result['tilt'], -round(math.degrees(math.atan2(.05, .15)), 1))

    def test_it_adds_to_the_existing_tilt_and_clamps(self):
        p = Placement()
        f = frame(tilt=10.)
        start = at(C, 0, .15)
        p.update({'right': True}, {'right': start}, f)
        result = p.update({'right': True}, {'right': at(start, 0, 0, .05)}, f)
        self.assertAlmostEqual(result['tilt'], 10 + round(math.degrees(math.atan2(.05, .15)), 1), places=1)
        far = p.update({'right': True}, {'right': at(start, 0, 0, 5.)}, f)
        self.assertEqual(far['tilt'], 80.0)


class TwoHandTests(unittest.TestCase):
    def test_one_hand_moves_while_the_other_tilts(self):
        p = Placement()
        f = frame()
        left_start, right_start = at(C, -.15), at(C, 0, .15)
        pressed = {'left': True, 'right': True}
        p.update(pressed, {'left': left_start, 'right': right_start}, f)
        self.assertEqual(p.modes(), {'left': 'move', 'right': 'tilt'})
        result = p.update(pressed, {'left': at(left_start, 0, .1, 0), 'right': at(right_start, 0, 0, .05)}, f)
        self.assertEqual(result['offset_y'], .1)
        self.assertGreater(result['tilt'], 0)
        self.assertNotIn('offset_x', result)

    def test_letting_go_of_one_hand_does_not_jump_the_other(self):
        p = Placement()
        f = frame()
        left_start, right_start = at(C, -.15), at(C, 0, .15)
        pressed = {'left': True, 'right': True}
        p.update(pressed, {'left': left_start, 'right': right_start}, f)
        tilted = at(right_start, 0, 0, .05)
        first = p.update(pressed, {'left': at(left_start, .1), 'right': tilted}, f)
        f2 = frame(offsets=(first['offset_x'], 0., 0.), tilt=first['tilt'])
        self.assertEqual(p.update({'left': False, 'right': True}, {'left': at(left_start, .1), 'right': tilted}, f2), {})
        self.assertEqual(p.modes(), {'right': 'tilt'})
        again = p.update({'left': False, 'right': True}, {'left': None, 'right': at(tilted, 0, 0, .03)}, f2)
        self.assertGreater(again['tilt'], first['tilt'])
        self.assertNotIn('offset_x', again)

    def test_two_moving_hands_share_the_motion_instead_of_doubling_it(self):
        p = Placement()
        f = frame()
        a, b = at(C, .15, .01), at(C, .17, -.01)                       # both on the same side of the wheel
        pressed = {'left': True, 'right': True}
        p.update(pressed, {'left': a, 'right': b}, f)
        self.assertEqual(p.modes(), {'left': 'move', 'right': 'move'})
        result = p.update(pressed, {'left': at(a, .1), 'right': at(b, .1)}, f)
        self.assertEqual(result, {'offset_x': .1})


def yawed_frame(yaw_degrees, centre=(0., 1., -.5), offsets=(0., 0., 0.), tilt=0.):
    """A wheel turned by `yaw` about the vertical axis from the spawn axes (right=+x, normal=+z)."""
    c, s = math.cos(math.radians(yaw_degrees)), math.sin(math.radians(yaw_degrees))
    right = (c, 0., s)                                    # r' = r cos + n sin
    f = frame(centre=centre, offsets=offsets, tilt=tilt)
    f.update(right=right, base_right=(1., 0., 0.), pitch_normal=(-s, 0., c), yaw=yaw_degrees)
    return f


class CarryTests(unittest.TestCase):
    """Both hands on opposite sides: the wheel is carried with the hands and keeps turning to face the headset."""
    PRESSED = {'left': True, 'right': True}

    def positions(self, dx=0., dy=0., dz=0.):
        return {'left': at(C, -.15 + dx, dy, dz), 'right': at(C, .15 + dx, dy, dz)}

    def test_the_pair_carries_the_wheel_and_turns_it_towards_the_head(self):
        p = Placement()
        head = at(C, .5, .4, .5)                                    # up and to the right, in front: 45 degrees to the right
        self.assertEqual(p.update(self.PRESSED, self.positions(), frame(), head_position=head), {'yaw': -45.0})
        self.assertEqual(p.modes(), {'left': 'carry', 'right': 'carry'})

    def test_a_head_straight_in_front_means_no_yaw(self):
        p = Placement()
        self.assertEqual(p.update(self.PRESSED, self.positions(), frame(), head_position=at(C, 0, .4, .6)), {})

    def test_translation_does_not_freeze_while_facing(self):
        p = Placement()
        head = at(C, .5, .4, .5)
        p.update(self.PRESSED, self.positions(), frame(), head_position=head)
        f = frame()
        f['yaw'] = -45.0
        result = p.update(self.PRESSED, self.positions(.1, .05, .2), f, head_position=head)
        self.assertEqual(result['offset_x'], .1)
        self.assertEqual(result['offset_y'], .05)
        self.assertEqual(result['offset_z'], .2)
        # the wheel is now at C + (.1, .05, .2); the head is at C + (.5, .4, .5): .4 right and .3 in front of it
        self.assertAlmostEqual(result['yaw'], round(-math.degrees(math.atan2(.4, .3)), 1))

    def test_walking_around_the_wheel_swings_it_to_keep_facing_the_head(self):
        p = Placement()
        positions = self.positions()
        p.update(self.PRESSED, positions, frame(), head_position=at(C, 0, .4, .6))
        seen = []
        f = frame()
        for angle in (30, 60, 90, 150, 200):          # the player walks round the wheel at 0.6 m
            head = at(C, .6 * math.sin(math.radians(angle)), .4, .6 * math.cos(math.radians(angle)))
            result = p.update(self.PRESSED, positions, f, head_position=head)
            f['yaw'] = result.get('yaw', f.get('yaw', 0.))
            seen.append(f['yaw'])
        self.assertEqual(seen[:3], [-30.0, -60.0, -90.0])
        self.assertAlmostEqual(abs(seen[3]), 150.0)
        self.assertAlmostEqual(abs(seen[4]), 160.0)    # past 180 the yaw wraps to the short way round

    def test_without_a_tracked_head_it_still_carries_but_does_not_turn(self):
        p = Placement()
        p.update(self.PRESSED, self.positions(), frame(), head_position=None)
        result = p.update(self.PRESSED, self.positions(.1), frame(), head_position=None)
        self.assertEqual(result, {'offset_x': .1})

    def test_the_hands_do_not_tilt_the_wheel_while_carrying(self):
        p = Placement()
        p.update(self.PRESSED, self.positions(), frame(), head_position=at(C, 0, .4, .6))
        result = p.update(self.PRESSED, self.positions(0, 0, .2), frame(), head_position=at(C, 0, .4, .6))
        self.assertNotIn('tilt', result)

    def test_when_a_hand_lets_go_the_other_hand_decides_again_and_keeps_facing_without_a_jump(self):
        p = Placement()
        head = at(C, .5, .4, .5)
        p.update(self.PRESSED, self.positions(), frame(), head_position=head)
        released = {'left': False, 'right': True}
        first = p.update(released, self.positions(), frame(), head_position=head)
        self.assertEqual(p.modes(), {'right': 'move'})
        self.assertEqual(first, {'yaw': -45.0})                                                  # one hand on the side faces the head too
        f = frame()
        f['yaw'] = -45.0
        self.assertEqual(p.update(released, self.positions(), f, head_position=head), {})        # already facing: nothing moves

    def test_one_hand_on_the_side_moves_the_wheel_and_turns_it_to_face_the_head(self):
        p = Placement()
        head = at(C, .5, .4, .5)
        p.update({'right': True}, {'right': at(C, .15)}, frame(), head_position=head)
        result = p.update({'right': True}, {'right': at(C, .25)}, frame(), head_position=head)
        self.assertEqual(result['offset_x'], .1)
        self.assertIn('yaw', result)

    def test_a_hand_on_top_tilts_without_turning_the_wheel(self):
        p = Placement()
        head = at(C, .5, .4, .5)
        p.update({'right': True}, {'right': at(C, 0, .15)}, frame(), head_position=head)
        result = p.update({'right': True}, {'right': at(C, 0, .15, .1)}, frame(), head_position=head)
        self.assertNotIn('yaw', result)

    def test_a_hand_on_top_does_not_make_a_carry_pair(self):
        p = Placement()
        p.update(self.PRESSED, {'left': at(C, -.15), 'right': at(C, 0, .15)}, frame(), head_position=at(C, 0, .4, .6))
        self.assertEqual(p.modes(), {'left': 'move', 'right': 'tilt'})

    def test_two_hands_on_the_same_side_move_the_wheel_without_turning_it(self):
        p = Placement()
        p.update(self.PRESSED, {'left': at(C, .15), 'right': at(C, .16, .02)}, frame(), head_position=at(C, .5, .4, .5))
        self.assertEqual(p.modes(), {'left': 'move', 'right': 'move'})

    def test_moving_a_yawed_wheel_uses_the_spawn_axes_the_offsets_are_stored_in(self):
        p = Placement()
        f = yawed_frame(90.)                               # the wheel now faces sideways; offsets are still in spawn axes
        start = (C[0], C[1], C[2] + .15)                   # the wheel's 3 o'clock is along its yawed right axis (+z)
        p.update({'right': True}, {'right': start}, f)
        self.assertEqual(p.modes(), {'right': 'move'})
        self.assertEqual(p.update({'right': True}, {'right': (start[0] + .1, start[1], start[2])}, f), {'offset_x': .1})

    def test_tilting_a_yawed_wheel_pivots_about_its_own_horizontal_axis(self):
        p = Placement()
        f = yawed_frame(90.)
        start = at(C, 0, .15)
        p.update({'right': True}, {'right': start}, f)
        self.assertEqual(p.modes(), {'right': 'tilt'})
        # the yawed wheel's normal points along -x (pitch_normal = (-1, 0, 0)); pulling the top that way tips it towards you
        result = p.update({'right': True}, {'right': (start[0] - .05, start[1], start[2])}, f)
        self.assertAlmostEqual(result['tilt'], round(math.degrees(math.atan2(.05, .15)), 1))


if __name__ == '__main__':
    unittest.main()
