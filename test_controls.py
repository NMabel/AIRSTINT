import math
import unittest
from controls import Hand, Steering

class ControlTests(unittest.TestCase):
    def test_mapped_toggle_ignores_grip_and_fires_once_until_release(self):
        s=Steering(mode='toggle')
        for grip, press, expected in ((True,False,False),(False,True,True),(True,True,True),
                                      (False,True,True),(True,False,True),(True,True,False)):
            s.update(Hand(-1,0,grip),Hand(1,0,grip),toggle_pressed=press)
            self.assertEqual(s.engaged,expected)

    def test_mapped_toggle_rearms_its_button_after_tracking_loss(self):
        s=Steering(mode='toggle')
        s.update(Hand(-1,0,True),Hand(1,0,True),toggle_pressed=True)
        s.update(Hand(-1,0,True,tracked=False),Hand(1,0,True),toggle_pressed=True)
        s.update(Hand(-1,0,True),Hand(1,0,True),toggle_pressed=True)
        self.assertFalse(s.engaged)
        s.update(Hand(-1,0,True),Hand(1,0,True),toggle_pressed=False)
        s.update(Hand(-1,0,True),Hand(1,0,True),toggle_pressed=True)
        self.assertTrue(s.engaged)
        hold=Steering(mode='hold')
        hold.update(Hand(-1,0,True),Hand(1,0),toggle_pressed=False)
        self.assertTrue(hold.engaged)
    def test_steering_and_release(self):
        s = Steering(deadzone=0, smoothing=0)
        s.update(Hand(-1,0,True), Hand(1,0,True))
        self.assertAlmostEqual(s.update(Hand(0,-1,True), Hand(0,1,True))[0],1)
        self.assertEqual(s.update(Hand(-1,0),Hand(1,0))[0],0)
    def test_pedals_and_tracking_loss(self):
        s = Steering()
        self.assertEqual(s.update(Hand(-1,0,trigger=.3),Hand(1,0,trigger=.8)),(0,.8,.3))
        self.assertEqual(s.update(Hand(-1,0,tracked=False),Hand(1,0,trigger=1)),(0,0,0))
    def test_toggle(self):
        s = Steering(mode='toggle')
        s.update(Hand(-1,0,True),Hand(1,0))
        self.assertTrue(s.engaged)
        s.update(Hand(-1,0,False),Hand(1,0))
        s.update(Hand(-1,0,True),Hand(1,0))
        self.assertFalse(s.engaged)
    def test_tracking_loss_requires_release_before_steering(self):
        for mode in ('hold','toggle'):
            s = Steering(mode=mode)
            s.update(Hand(-1,0,True),Hand(1,0))
            s.update(Hand(-1,0,True,tracked=False),Hand(1,0))
            s.update(Hand(-1,0,True),Hand(1,0))
            self.assertFalse(s.engaged)
            s.update(Hand(-1,0),Hand(1,0))
            s.update(Hand(-1,0,True),Hand(1,0))
            self.assertTrue(s.engaged)
    def test_one_hand_transition_does_not_drift(self):
        s = Steering(deadzone=.1, smoothing=0)
        s.update(Hand(-1,0,True),Hand(1,0,True))
        before = s.update(Hand(-1,-1,True),Hand(1,1,True))[0]
        for _ in range(5):
            after = s.update(Hand(-1,-1),Hand(1,1,True))[0]
            self.assertAlmostEqual(after,before)
    def test_more_than_half_turn(self):
        s = Steering(steering_range=360,deadzone=0,smoothing=0)
        for degree in range(0, 271, 30):
            angle=math.radians(degree)
            x,y=math.cos(angle),math.sin(angle)
            value=s.update(Hand(-x,-y,True),Hand(x,y,True))[0]
        self.assertAlmostEqual(value,.75)

    def test_single_hand_radial_hub_crossing_preserves_angle(self):
        from wheel_dynamics import WheelDynamics
        for side in ('left', 'right'):
            steering = Steering(steering_range=450, deadzone=0, smoothing=0)
            dynamics = WheelDynamics(450, held_response='Direct hands')
            for radius, direction, expected in (
                    (.2, 0, 0), (.2, 45, 45), (.2, 90, 90),
                    (.049, 90, 90), (0, 0, 90), (.055, -90, 90),
                    (.07, -90, 90), (.2, -60, 120)):
                angle = math.radians(direction)
                hand = Hand(radius * math.cos(angle), radius * math.sin(angle), grip=True)
                hands = (hand, Hand(0, 0)) if side == 'left' else (Hand(0, 0), hand)
                value, _, _ = steering.update(*hands)
                dynamics.update(steering.delta_degrees, steering.engaged, 0, 1/90,
                                enabled=steering.geometry_valid and not steering.require_release)
                self.assertAlmostEqual(value * steering.range, expected)
                self.assertAlmostEqual(dynamics.angle, expected)
                self.assertTrue(steering.engaged)

    def test_small_fast_arcs_and_reversals_follow_both_hands(self):
        for side in ('left', 'right'):
            for sign in (-1, 1):
                s = Steering(steering_range=450, deadzone=0, smoothing=0)
                for degrees in (*range(0, 361, 30), *range(330, -1, -30)):
                    a = math.radians(degrees * sign)
                    moving = Hand(.032 * math.cos(a), .032 * math.sin(a), grip=True)
                    hands = (moving, Hand(0, 0)) if side == 'left' else (Hand(0, 0), moving)
                    self.assertAlmostEqual(s.update(*hands)[0] * 450, degrees * sign)

    def test_center_pass_between_samples_and_motion_inside_core(self):
        s = Steering()
        def move(x, y):
            s.update(Hand(0, 0), Hand(x, y, grip=True))
            return s.delta_degrees
        move(-.04, 0)
        self.assertEqual(move(.04, 0), 0)
        move(.01, 0)
        inside = move(0, .01)
        self.assertGreater(inside, 0)
        self.assertLess(inside, 90)
        self.assertAlmostEqual(move(.01, 0), -inside)
    def test_full_lock_until_hands_unwind(self):
        s = Steering(steering_range=90, deadzone=0, smoothing=0)
        def turn(degrees):
            angle=math.radians(degrees)
            x,y=math.cos(angle),math.sin(angle)
            return s.update(Hand(-x,-y,True),Hand(x,y,True))[0]
        turn(0)
        self.assertAlmostEqual(turn(60), 2/3)
        self.assertAlmostEqual(turn(120), 1)
        self.assertAlmostEqual(turn(100), 1)
        self.assertAlmostEqual(turn(60), 2/3)
        self.assertAlmostEqual(turn(0), 0)

    def test_nonfinite_fails_closed(self):
        s = Steering()
        self.assertEqual(s.update(Hand(float('nan'),0),Hand(1,0,trigger=1)),(0,0,0))
    def test_invalid(self):
        with self.assertRaises(ValueError): Steering(steering_range=0)

if __name__ == '__main__': unittest.main()
