import json
import socket
import unittest
from telemetry import TelemetryHub, encode, send
import gl_view


class Clock:
    def __init__(self): self.t = 0.0
    def __call__(self): return self.t


class HubTests(unittest.TestCase):
    def setUp(self):
        self.rx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.rx.bind(('127.0.0.1', 0)); self.rx.setblocking(False)
        self.tx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.port = self.rx.getsockname()[1]
        self.clock = Clock()
        self.hub = TelemetryHub(self.rx, 'tok', clock=self.clock)

    def tearDown(self):
        self.rx.close(); self.tx.close()

    def pump(self):
        import time; time.sleep(.03)

    def test_touch_and_press_levels_ride_the_fast_packet_and_go_stale(self):
        send(self.tx, self.port, 'tok', live=[1, .2, .3], levels=[.5, 0, 0, .9] + [1] + [0] * 23)
        self.pump()
        self.assertEqual(self.hub.level_values(), (.5, 0.0, 0.0, .9, 1.0) + (0.0,) * 23)
        send(self.tx, self.port, 'tok', live=[1, .2, .3], levels=[1, 2, 3])           # the wrong length is ignored; the earlier numbers stay
        self.pump()
        self.assertEqual(self.hub.level_values()[0], .5)
        self.clock.t += 2
        self.assertIsNone(self.hub.level_values())

    def test_pressed_game_buttons_ride_the_fast_packet_and_go_stale(self):
        send(self.tx, self.port, 'tok', live=[1, .2, .3], pressed=[3, 1, 3])
        self.pump()
        self.assertEqual(self.hub.pressed_buttons(), (1, 3))
        send(self.tx, self.port, 'tok', live=[1, .2, .3], pressed=[0, 99])             # out of range: ignored, the earlier set stays
        self.pump()
        self.assertEqual(self.hub.pressed_buttons(), (1, 3))
        send(self.tx, self.port, 'tok', live=[1, .2, .3], pressed=[])
        self.pump()
        self.assertEqual(self.hub.pressed_buttons(), ())
        send(self.tx, self.port, 'tok', live=[1, .2, .3], pressed=[2])
        self.pump()
        self.assertEqual(self.hub.pressed_buttons(), (2,))
        self.clock.t += 2
        self.assertEqual(self.hub.pressed_buttons(), ())

    def test_live_and_full_packets_are_kept_apart_and_neither_is_lost(self):
        send(self.tx, self.port, 'tok', state='running', steering=.1)
        send(self.tx, self.port, 'tok', live=[12.5, .4, .9])
        send(self.tx, self.port, 'tok', live=[13.0, .5, .8])
        self.pump()
        self.assertEqual(self.hub.live_values(), (13.0, .5, .8))          # a live drain does not eat the full packet
        full = self.hub.take_full()
        self.assertEqual(full['state'], 'running')
        self.assertIsNone(self.hub.take_full())

    def test_wrong_token_and_junk_are_ignored(self):
        send(self.tx, self.port, 'other', live=[1, 1, 1])
        self.tx.sendto(b'not json', ('127.0.0.1', self.port))
        self.tx.sendto(encode('tok', live=['x', 1, 1]), ('127.0.0.1', self.port))
        self.tx.sendto(encode('tok', live=[1, 2]), ('127.0.0.1', self.port))
        self.pump()
        self.assertIsNone(self.hub.live_values())
        self.assertIsNone(self.hub.take_full())

    def test_stale_live_values_are_not_used(self):
        send(self.tx, self.port, 'tok', live=[5., .1, .2])
        self.pump()
        self.assertEqual(self.hub.live_values(), (5., .1, .2))
        self.clock.t += 2.0
        self.assertIsNone(self.hub.live_values())


class SplitTests(unittest.TestCase):
    def test_static_model_excludes_live_values(self):
        static, live = gl_view.split_live({'s': {}, 'angle': 3., 'throttle': .5, 'brake': .1, 'hovered': 'x'})
        self.assertEqual(live, {'angle': 3., 'throttle': .5, 'brake': .1})
        self.assertNotIn('angle', static)
        self.assertEqual(static['hovered'], 'x')


if __name__ == '__main__': unittest.main()
