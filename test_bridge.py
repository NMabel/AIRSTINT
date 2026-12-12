import unittest
from bridge import project, adjust_calibration, pressed_gamepad_buttons, RecenterCountdown, next_button_mapping, action_hand, adjust_wheel_setting, spawn_pose

class ProjectionTests(unittest.TestCase):
    def test_splash_fades_in_holds_and_dissolves_at_the_end(self):
        from overlay import splash_alpha, SPLASH_SECONDS
        self.assertEqual(splash_alpha(0), 0)
        self.assertGreater(splash_alpha(.1), .3)
        self.assertEqual(splash_alpha(.2), 1)
        self.assertEqual(splash_alpha(1.5), 1)
        self.assertEqual(SPLASH_SECONDS, 5.0)
        self.assertLess(splash_alpha(4.7), 1)
        self.assertGreater(splash_alpha(4.7), 0)
        self.assertEqual(splash_alpha(SPLASH_SECONDS), 0)
        values = [splash_alpha(i / 100) for i in range(0, 501)]
        self.assertTrue(all(0 <= v <= 1 for v in values))
        self.assertTrue(all(b <= a + 1e-9 for a, b in zip(values[430:], values[431:])))      # only ever fades out at the end
    def test_splash_slides_up_from_the_bottom_holds_in_the_centre_and_sinks_back(self):
        from overlay import splash_offset, splash_fade_in, SLIDE_DISTANCE
        self.assertAlmostEqual(splash_offset(0), -SLIDE_DISTANCE)
        self.assertEqual(splash_offset(1.0), 0)
        self.assertEqual(splash_offset(4.0), 0)
        self.assertAlmostEqual(splash_offset(5.0), -SLIDE_DISTANCE)
        rising = [splash_offset(i / 100) for i in range(0, 81)]
        sinking = [splash_offset(4.1 + i / 100) for i in range(0, 91)]
        self.assertTrue(all(b >= a for a, b in zip(rising, rising[1:])))
        self.assertTrue(all(b <= a for a, b in zip(sinking, sinking[1:])))
        self.assertEqual((splash_fade_in(0), splash_fade_in(.5), splash_fade_in(2.5)), (0, 1, 1))
    def test_wheel_spawns_in_front_of_the_eyes_along_the_gaze_and_stays_upright(self):
        import math
        from types import SimpleNamespace
        from unittest.mock import patch
        import bridge
        def head_at(yaw_degrees, position, pitch_degrees=0.):
            y, p = math.radians(yaw_degrees), math.radians(pitch_degrees)
            # OpenVR head matrix: columns are right, up, back; a yaw turns the head about the vertical axis.
            right = [math.cos(y), 0., -math.sin(y)]
            back = [math.sin(y) * math.cos(p), -math.sin(p), math.cos(y) * math.cos(p)]
            up = [0., math.cos(p), math.sin(p)]
            m = [[right[i], up[i], back[i], position[i]] for i in range(3)]
            return SimpleNamespace(bPoseIsValid=True, bDeviceIsConnected=True, mDeviceToAbsoluteTracking=SimpleNamespace(m=m))
        vr = SimpleNamespace(k_unTrackedDeviceIndex_Hmd=0)
        for yaw in (0, 90, -135):
            for pitch in (0, 30):
                head = head_at(yaw, (1., 1.6, -2.), pitch)
                with patch.object(bridge, 'pose_snapshot', return_value=[head]):
                    centre, right, up = spawn_pose(vr, None, .5, .3)
                forward = [right[2], 0., -right[0]]
                self.assertEqual(up, [0., 1., 0.])
                self.assertAlmostEqual(centre[1], 1.6 - .3)
                horizontal = [centre[0] - 1., centre[2] + 2.]
                self.assertAlmostEqual(math.hypot(*horizontal), .5, places=6)           # distance is horizontal
                gaze = [-math.sin(math.radians(yaw)), -math.cos(math.radians(yaw))]       # where the head faces at this yaw
                self.assertAlmostEqual(horizontal[0], gaze[0] * .5, places=6)
                self.assertAlmostEqual(horizontal[1], gaze[1] * .5, places=6)
    def test_spawn_needs_a_tracked_headset(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        import bridge
        lost = SimpleNamespace(bPoseIsValid=False, bDeviceIsConnected=True, mDeviceToAbsoluteTracking=None)
        with patch.object(bridge, 'pose_snapshot', return_value=[lost]):
            with self.assertRaises(RuntimeError): spawn_pose(SimpleNamespace(k_unTrackedDeviceIndex_Hmd=0), None)
    def test_yaw_turns_the_wheel_about_its_own_vertical_axis_and_keeps_it_orthonormal(self):
        import math
        for yaw in (0, 30, 90, -45, 180):
            centre, right, up = adjust_calibration([1, 2, 3], [1, 0, 0], [0, 1, 0], .1, .2, .3, 0, yaw)
            for actual, expected in zip(centre, (1.1, 2.2, 3.3)):
                self.assertAlmostEqual(actual, expected)                      # yaw never moves the centre
            self.assertAlmostEqual(right[0], math.cos(math.radians(yaw)))
            self.assertAlmostEqual(right[2], math.sin(math.radians(yaw)))      # positive swings the right edge towards +z (the player)
            self.assertAlmostEqual(math.hypot(*right), 1.0)
            self.assertEqual(up, [0.0, 1.0, 0.0])
    def test_tilt_after_yaw_pitches_about_the_turned_horizontal_axis(self):
        import math
        centre, right, up = adjust_calibration([0, 0, 0], [1, 0, 0], [0, 1, 0], 0, 0, 0, 30, 90)
        # the wheel faces sideways (its right axis is +z, its normal -x); tipping the top towards the player tips it along -x
        self.assertAlmostEqual(up[0], -math.sin(math.radians(30)))
        self.assertAlmostEqual(up[1], math.cos(math.radians(30)))
        self.assertAlmostEqual(up[2], 0.0, places=7)
        self.assertAlmostEqual(sum(a * b for a, b in zip(right, up)), 0.0, places=7)
    def test_head_position_needs_a_tracked_headset(self):
        from types import SimpleNamespace
        from bridge import head_position
        vr = SimpleNamespace(k_unTrackedDeviceIndex_Hmd=0)
        m = [[1, 0, 0, .5], [0, 1, 0, 1.6], [0, 0, 1, -.2]]
        head = SimpleNamespace(bPoseIsValid=True, bDeviceIsConnected=True, mDeviceToAbsoluteTracking=SimpleNamespace(m=m))
        self.assertEqual(head_position(vr, [head]), (.5, 1.6, -.2))
        self.assertIsNone(head_position(vr, [SimpleNamespace(bPoseIsValid=False, bDeviceIsConnected=True, mDeviceToAbsoluteTracking=None)]))
    def test_wheel_plane(self):
        self.assertEqual(project([3, 4, 8], [1, 2, 3], [1,0,0], [0,1,0]), (2,2))
    def test_calibration_offsets_and_tilt(self):
        center, right, up = adjust_calibration([1,2,3], [1,0,0], [0,1,0], .1, .2, .3, 90)
        for actual, expected in zip(center, (1.1,2.2,3.3)):
            self.assertAlmostEqual(actual, expected)
        for actual, expected in zip(up, (0,0,1)):
            self.assertAlmostEqual(actual, expected)
        self.assertEqual(right, [1,0,0])

    def test_button_mapping_and_neutral(self):
        from input_sources import default_button_map
        mapping = default_button_map()
        mapping['button_01']['gamepad'] = 'LB'
        pressed = {'button_01': True, 'button_03': True, 'button_04': False}
        self.assertEqual(pressed_gamepad_buttons(pressed, mapping), {'LEFT_SHOULDER', 'A'})
        self.assertEqual(pressed_gamepad_buttons({}, mapping), set())

    def test_recenter_waits_for_closed_dashboard(self):
        timer = RecenterCountdown(seconds=3)
        timer.request()
        self.assertEqual(timer.tick(True, 10), (False, 'Close dashboard to recenter'))
        self.assertEqual(timer.tick(False, 20), (False, 'Recentering in 3s'))
        self.assertEqual(timer.lamps(20), 3)
        self.assertEqual(timer.tick(False, 22), (False, 'Recentering in 1s'))
        self.assertEqual(timer.tick(True, 22.5), (False, 'Close dashboard to recenter'))
        self.assertEqual(timer.tick(False, 23), (False, 'Recentering in 3s'))
        self.assertEqual(timer.tick(False, 26), (True, 'Recentering'))
        self.assertFalse(timer.pending)

    def test_dashboard_mapping_cycles_and_wraps(self):
        self.assertEqual(next_button_mapping('A'), 'B')
        self.assertEqual(next_button_mapping('Back'), 'None')

    def test_action_hand_distinguishes_tracking_and_bindings(self):
        from types import SimpleNamespace
        vr = SimpleNamespace(k_unTrackedDeviceIndexInvalid=99)
        system = SimpleNamespace(getTrackedDeviceIndexForControllerRole=lambda role: 0)
        pose = SimpleNamespace(bDeviceIsConnected=True, bPoseIsValid=True)
        state = {'left': (False, False, 0), 'bindings': {'left': {'grip': True, 'trigger': False}}}
        hand, detail = action_hand(vr, system, [pose], 'left', 1, state, [0,0,0], [1,0,0], [0,1,0])
        self.assertFalse(hand.tracked)
        self.assertEqual(detail, 'inactive binding: trigger')
        pose.bPoseIsValid = False
        _, detail = action_hand(vr, system, [pose], 'left', 1, state, [0,0,0], [1,0,0], [0,1,0])
        self.assertEqual(detail, 'tracking unavailable')

    def test_wheel_adjustment_and_bounds(self):
        self.assertEqual(adjust_wheel_setting('up', .52, 0, 0, 0), (.52, 0, .05, 0))
        self.assertEqual(adjust_wheel_setting('closer', .52, 0, 0, .98), (.52, 0, 0, 1))
        self.assertEqual(adjust_wheel_setting('size_down', .2, 0, 0, 0), (.2, 0, 0, 0))

    def test_rotated_heading(self):
        self.assertEqual(project([3, 4, 8], [1, 2, 3], [0,0,1], [0,1,0]), (5,2))

if __name__ == '__main__': unittest.main()
