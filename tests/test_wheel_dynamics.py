import math
import unittest
from wheel_dynamics import WheelDynamics
from controls import Steering, Hand


class WheelDynamicsTests(unittest.TestCase):
    def test_direct_hands_are_immediate_despite_force_and_weight(self):
        m = WheelDynamics(held_response='Direct hands', inertia=1.)
        m.update(0., True, 0., .01)
        self.assertEqual(m.update(90., True, 1., .01), 90/270)
        self.assertEqual(m.angle, 90.)
        self.assertEqual(m.velocity, 0.)
        m.update(-135., True, -1., .01)
        self.assertEqual(m.angle, -45.)
        m.update(0., False, -1., .01)
        self.assertGreater(m.angle, -45.)  # Game force still works after release.

    def test_zero_inertia_is_instant_and_compliance_does_not_depend_on_weight(self):
        positions = []
        early = []
        for inertia in (0., .2, 1.):
            m = WheelDynamics(inertia=inertia)
            m.update(0., True, 0., .01)
            m.update(90., True, 1., .01)
            early.append(m.angle)
            self.drive(m, 3., force=1.)
            positions.append(m.angle)
        self.assertGreater(early[0], early[1])
        self.assertGreater(early[1], early[2])
        self.assertAlmostEqual(early[0], 90.-270*36*.35/225)
        for position in positions: self.assertAlmostEqual(position, positions[0], places=6)

    def test_regrab_and_mode_change_do_not_jump_under_constant_force(self):
        m = WheelDynamics(inertia=0.)
        m.angle = 50.
        m.update(0., True, 1., .01)
        self.assertAlmostEqual(m.angle, 50.)
        m.held_response = 'Direct hands'
        m.update(0., True, 1., .01)
        self.assertAlmostEqual(m.angle, 50.)
        m.held_response = 'Game resistance'
        m.update(0., True, 1., .01)
        self.assertAlmostEqual(m.angle, 50.)
        m.update(0., False, 1., .01)
        before = m.angle
        m.update(0., True, 1., .01)
        self.assertAlmostEqual(m.angle, before)

    def test_extreme_weight_frame_rates_limits_and_invalid_settings(self):
        for inertia in (0., 1e-320, .00001, .01, .5, 1.):
            for dt in (0., .001, .01, .1, .25):
                m = WheelDynamics(inertia=inertia)
                for delta in (0., 3600., -7200., 0.):
                    value = m.update(delta, True, 1., dt)
                    self.assertTrue(m.valid)
                    self.assertTrue(math.isfinite(m.velocity))
                    self.assertLessEqual(abs(value), 1.)
        for kwargs in ({'inertia':float('nan')}, {'inertia':1.1}, {'held_response':'invalid'}):
            with self.assertRaises(ValueError): WheelDynamics(**kwargs)

    def test_hand_target_is_continuous_through_full_revolutions(self):
        steering = Steering(steering_range=720, deadzone=0, smoothing=0)
        model = WheelDynamics(steering_range=720)
        for degree in range(0, 481, 15):
            angle = math.radians(degree)
            x,y = math.cos(angle), math.sin(angle)
            steering.update(Hand(-x,-y,True), Hand(x,y,True))
            model.update(steering.delta_degrees, steering.engaged, 0., .05)
        self.assertAlmostEqual(model.target, 480.)
        self.drive(model, 1.)
        self.assertAlmostEqual(model.angle, 480., delta=.1)

    def drive(self, model, seconds, force=0., grabbed=True, dt=.01):
        for _ in range(round(seconds/dt)): model.update(0., grabbed, force, dt)

    def test_hands_steer_and_regrab_does_not_snap_to_center(self):
        m = WheelDynamics()
        m.update(0., True, 0., .01)
        m.update(90., True, 0., .01)
        self.drive(m, 1.)
        self.assertAlmostEqual(m.angle, 90., delta=.05)
        before = m.angle
        m.update(0., False, 0., .01)
        self.assertAlmostEqual(m.angle, before, delta=.05)
        self.drive(m, 1., grabbed=False)
        before = m.angle
        m.update(0., True, 0., .01)
        self.assertAlmostEqual(m.target, before)
        self.assertAlmostEqual(m.angle, before, delta=.05)

    def test_force_resists_or_assists_and_extra_hand_rotation_can_overcome_it(self):
        def turn(force, target=90.):
            m = WheelDynamics(strength=.5)
            m.update(0., True, 0., .01)
            m.update(target, True, force, .01)
            self.drive(m, 2., force)
            return m
        neutral, resisted, assisted = turn(0.), turn(1.), turn(-1.)
        self.assertLess(resisted.angle, neutral.angle)
        self.assertGreater(assisted.angle, neutral.angle)
        self.assertGreater(turn(1., 120.).angle, resisted.angle)

    def test_release_moves_under_game_force_without_invented_centering_spring(self):
        m = WheelDynamics()
        m.angle = m.target = 100.
        self.drive(m, .2, force=1., grabbed=False)
        self.assertTrue(0 < m.angle < 100.)
        self.assertLess(m.velocity, 0.)
        m.angle = m.target = 100.; m.velocity = 0.
        self.drive(m, 2., grabbed=False)
        self.assertEqual(m.angle, 100.)

    def test_safety_reset_limits_reversal_and_zero_strength(self):
        m = WheelDynamics()
        self.drive(m, 10., -1., False)
        self.assertEqual(m.angle, m.range)
        self.assertEqual(m.velocity, 0.)
        self.assertEqual(m.update(0., False, 1., .01, enabled=False), 0.)
        self.assertEqual((m.angle,m.velocity), (0.,0.))
        m.angle = 100.
        self.assertEqual(m.update(0., False, 1., 1.), 0.)
        self.assertFalse(m.valid)
        self.assertEqual(m.update(math.nan, True, 0., .01), 0.)
        m = WheelDynamics(reverse=True)
        self.drive(m, .1, 1., False)
        self.assertGreater(m.angle, 0.)
        m = WheelDynamics(strength=0.)
        self.drive(m, 1., 1., False)
        self.assertEqual(m.angle, 0.)

    def test_frame_rate_consistency_and_closed_loop_centering(self):
        angles = []
        for dt in (.005, .01, .02):
            m = WheelDynamics()
            m.angle = 100.
            for _ in range(round(3/dt)):
                # A modeled game's restoring feedback, with a 50ms delay.
                if _ == 0: history = [100.] * max(1, round(.05/dt))
                force = history.pop(0)/m.range
                history.append(m.angle)
                m.update(0., False, force, dt)
            self.assertLess(abs(m.angle), 30.)
            angles.append(m.angle)
        self.assertLess(max(angles)-min(angles), 1.)

    def test_restoring_feedback_is_stable_across_range_strength_and_latency(self):
        for steering_range in (90., 270., 720.):
            for strength in (.35, 1.):
                for delay in (0., .05, .1):
                    m = WheelDynamics(steering_range, strength)
                    m.angle = steering_range*.6
                    history = [m.angle]*max(1, round(delay/.01))
                    for _ in range(800):
                        force = history.pop(0)/steering_range
                        history.append(m.angle)
                        value = m.update(0., False, force, .01)
                        self.assertLessEqual(abs(value), 1.)
                    self.assertLess(abs(m.angle), steering_range*.04)

if __name__ == '__main__': unittest.main()
