"""Raw capture of the Drive page, the web server's live channel, and the wheel service helper."""
import http.client
import json
import socket
import threading
import time
import unittest
from unittest import mock

import telemetry
import web_ui
import wheel_service


def packet(token, angle, ts, thr=0.5, brk=0.0, buttons=(), steer=None):
    return telemetry.encode(token, live=[angle, thr, brk], game=[angle / 100 if steer is None else steer, thr, brk], ts=ts, pressed=list(buttons))


class HubSamples(unittest.TestCase):
    def setUp(self):
        self.rx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.rx.bind(('127.0.0.1', 0))
        self.rx.setblocking(False)
        self.tx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.hub = telemetry.TelemetryHub(self.rx, 'tok')

    def tearDown(self):
        self.rx.close()
        self.tx.close()

    def send(self, data):
        self.tx.sendto(data, self.rx.getsockname())

    def test_every_frame_is_kept_with_its_own_time_even_when_read_late(self):
        for i in range(10):
            self.send(packet('tok', i * 10.0, 1000.0 + i * 0.011, buttons=(3,) if i == 4 else ()))
        time.sleep(.05)
        self.hub.drain()                                    # one late read, as the window's tick does
        seq, samples = self.hub.samples_since(0)
        self.assertEqual((seq, len(samples)), (10, 10))
        self.assertEqual([round(s[1]) for s in samples], [i * 10 for i in range(10)])
        self.assertAlmostEqual(samples[3][0] - samples[2][0], 0.011, places=3)           # their own times, not the time they were read
        self.assertEqual(samples[4][4], 1 << 2)                                           # button 3 in the mask
        self.assertEqual(samples[0][5:], (0.0, 0.5, 0.0))                                 # what the game was sent
        self.assertEqual(self.hub.samples_since(7)[1], samples[7:])                       # only the ones after a number

    def test_a_frame_from_an_older_wheel_without_game_values_still_counts(self):
        self.send(telemetry.encode('tok', live=[12.0, 0.4, 0.1]))
        time.sleep(.05)
        self.hub.drain()
        sample = self.hub.samples_since(0)[1][0]
        self.assertEqual((sample[5], sample[6], sample[7]), (0.0, 0.4, 0.1))

    def test_other_tokens_and_junk_are_ignored(self):
        self.send(packet('nope', 5, 1.0))
        self.send(b'not json')
        time.sleep(.05)
        self.hub.drain()
        self.assertEqual(self.hub.samples_since(0), (0, []))

    def test_the_reading_thread_keeps_up_on_its_own(self):
        self.hub.start_thread()
        for i in range(30):
            self.send(packet('tok', float(i), 50.0 + i * 0.01))
        end = time.monotonic() + 2
        while self.hub.seq < 30 and time.monotonic() < end:
            time.sleep(.01)
        self.assertEqual(self.hub.seq, 30)
        self.assertEqual(self.hub.live_values()[0], 29.0)


class LiveChannel(unittest.TestCase):
    """The page's /api/live: all frames at ms=0, at most one per interval otherwise."""

    def setUp(self):
        self.rx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.rx.bind(('127.0.0.1', 0))
        self.rx.setblocking(False)
        self.tx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.hub = telemetry.TelemetryHub(self.rx, 'tok')
        self.hub.start_thread()
        self.ui = web_ui.WebUi()
        self.ui.hub = self.hub
        self.ui.start()

    def tearDown(self):
        self.ui.stop()
        self.rx.close()
        self.tx.close()

    def read(self, ms, frames=20, step=0.02):
        conn = http.client.HTTPConnection('127.0.0.1', self.ui.port, timeout=5)
        conn.request('GET', f'/t/{self.ui.token}/api/live?ms={ms}')
        response = conn.getresponse()
        self.assertEqual(response.status, 200)
        time.sleep(.2)
        base = time.time()
        for i in range(frames):
            self.tx.sendto(packet('tok', float(i), base + i * step), self.rx.getsockname())
        got, end = [], time.monotonic() + 4
        while len(got) < (frames if not ms else 2) and time.monotonic() < end:
            line = response.fp.readline().decode()
            if line.startswith('data: '):
                msg = json.loads(line[6:])
                got.extend(msg['s'])
        conn.close()
        return got, step

    def test_real_time_sends_every_frame_with_its_time(self):
        got, step = self.read(0)
        self.assertEqual([round(r[1]) for r in got[:20]], list(range(20)))
        self.assertAlmostEqual((got[5][0] - got[4][0]) / 1000, step, places=2)

    def test_a_longer_interval_thins_them_out(self):
        got, step = self.read(100, frames=30, step=0.02)
        gaps = [(b[0] - a[0]) for a, b in zip(got, got[1:])]
        self.assertTrue(gaps and all(g >= 99 for g in gaps), gaps)


class ServiceHelper(unittest.TestCase):
    def test_status_words(self):
        with mock.patch.object(wheel_service, '_run', return_value=(0, 'SERVICE_NAME: X\n  STATE              : 4  RUNNING')):
            self.assertEqual(wheel_service.status(), 'running')
        with mock.patch.object(wheel_service, '_run', return_value=(0, '  STATE              : 1  STOPPED')):
            self.assertEqual(wheel_service.status(), 'stopped')
        with mock.patch.object(wheel_service, '_run', return_value=(1060, 'does not exist')):
            self.assertEqual(wheel_service.status(), 'missing')

    def test_start_and_stop_say_plainly_when_windows_refuses(self):
        with mock.patch.object(wheel_service, 'status', return_value='stopped'), mock.patch.object(wheel_service, '_run', return_value=(5, 'denied')):
            ok, text = wheel_service.start()
            self.assertFalse(ok)
            self.assertIn('not allowed', text)
        with mock.patch.object(wheel_service, 'status', return_value='running'), mock.patch.object(wheel_service, '_run', return_value=(5, 'denied')):
            ok, text = wheel_service.stop()
            self.assertFalse(ok)
            self.assertIn('not allowed', text)

    def test_stop_asks_without_waiting_and_a_stopped_service_is_already_done(self):
        with mock.patch.object(wheel_service, 'status', return_value='running'), mock.patch.object(wheel_service, '_run', return_value=(0, '')) as run:
            self.assertTrue(wheel_service.stop()[0])
            run.assert_called_once()
        with mock.patch.object(wheel_service, 'status', return_value='stopped'), mock.patch.object(wheel_service, '_run') as run:
            self.assertTrue(wheel_service.stop()[0])
            run.assert_not_called()

    def test_the_grant_only_adds_start_stop_and_look_for_one_user(self):
        script = wheel_service.grant_script('S-1-5-21-1-2-3-1001')
        self.assertIn('(A;;LCRPWPLORC;;;', script)
        self.assertIn('S-1-5-21-1-2-3-1001', script)
        for bad in ('CC', 'DC', 'SD', 'WD', 'WO'):                                          # no right to change, delete or re-own the service
            self.assertNotIn(bad, wheel_service.ALLOWED)

    def test_the_page_may_send_the_service_actions_and_stop_all(self):
        for action in ('stop_all', 'svc:start', 'svc:stop', 'svc:restart', 'svc:allow', 'svc:auto', 'svc:follow'):
            self.assertTrue(web_ui.valid_action(action), action)
        self.assertFalse(web_ui.valid_action('svc:delete'))


class StickDeadZone(unittest.TestCase):
    def test_a_stick_resting_a_little_off_centre_sends_centre(self):
        import input_router as ir
        self.assertEqual(ir.stick_deadzone(0.035, -0.02, 0.05), (0.0, 0.0))
        self.assertEqual(ir.stick_deadzone(0.0, 0.0, 0.05), (0.0, 0.0))

    def test_full_travel_is_still_reached_and_it_starts_from_zero_at_the_edge(self):
        import input_router as ir
        x, y = ir.stick_deadzone(1.0, 0.0, 0.1)
        self.assertAlmostEqual(x, 1.0)
        x, y = ir.stick_deadzone(0.1001, 0.0, 0.1)
        self.assertLess(x, 0.01)
        x, y = ir.stick_deadzone(0.55, 0.0, 0.1)
        self.assertAlmostEqual(x, 0.5)
        x, y = ir.stick_deadzone(0.6, 0.8, 0.1)                                              # a diagonal keeps its direction
        self.assertAlmostEqual(y / x, 0.8 / 0.6)
        self.assertLessEqual((x * x + y * y) ** .5, 1.0 + 1e-9)

    def test_no_dead_zone_changes_nothing(self):
        import input_router as ir
        self.assertEqual(ir.stick_deadzone(0.3, -0.4, 0.0), (0.3, -0.4))

    def test_the_router_applies_the_tuning(self):
        import input_map as im
        import input_router as ir
        store = im.new_store(None)
        store['profiles'][0]['stick_start'] = {'left': 'axes', 'right': 'axes'}
        for dead, want in ((0.05, 0.0), (0.0, 0.035)):
            store['tuning'] = {**im.TUNING, 'stick_dead': dead}
            state = {'inputs': {'left': {'stick': (0.035, 0.0)}, 'right': {}}, 'inputs_bound': {'in_stick': True}}
            routed = ir.InputRouter().route(state, {'input_profiles': store}, None)
            self.assertAlmostEqual(routed.sticks['left'][0], want)

    def test_the_setting_steps_down_to_off_and_the_tester_action_is_allowed(self):
        import input_map as im
        self.assertEqual(im.TUNING_STEPS['stick_dead'][0], 0.0)
        self.assertEqual(im.TUNING['stick_dead'], 0.05)
        self.assertTrue(web_ui.valid_action('open_tester'))
        import launcher
        self.assertEqual(launcher.GAMEPAD_TESTER_URL, 'https://hardwaretester.com/gamepad')


class FlipAxes(unittest.TestCase):
    def test_every_axis_has_a_flip_and_only_the_stick_ys_start_flipped(self):
        import input_map as im
        import input_router as ir
        flips = ir.flips(None)
        self.assertEqual(sorted(flips), sorted(ir.AXES))
        self.assertEqual([a for a, on in flips.items() if on], ['ly', 'ry'])
        store = im.new_store(None)
        store['tuning'] = {**im.TUNING, 'flip_steer': 1, 'flip_ly': 0}
        flips = ir.flips(store)
        self.assertTrue(flips['steer'])
        self.assertFalse(flips['ly'])

    def test_a_flip_can_be_switched_from_the_settings_page(self):
        import assign_page
        import input_map as im
        store = im.new_store(None)
        changed = assign_page.reduce_bind({'input_profiles': store}, 'tune:flip_throttle:up')
        self.assertEqual(changed['input_profiles']['tuning']['flip_throttle'], 1)
        again = assign_page.reduce_bind({'input_profiles': changed['input_profiles']}, 'tune:flip_throttle:down')
        self.assertEqual(again['input_profiles']['tuning']['flip_throttle'], 0)


if __name__ == '__main__':
    unittest.main()
