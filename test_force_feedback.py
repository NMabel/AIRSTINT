import struct
import socket
import select
import json
import unittest
from types import SimpleNamespace
from force_feedback import ForceFeedback, Haptics, receive_feedback

class FeedbackTests(unittest.TestCase):
    def test_captured_f1_zero_index_update_and_east_direction(self):
        # Exact report payloads captured from the user's F1 2013 session.
        self.f.report(0x15, bytes.fromhex('00E803'))
        self.f.report(0x11, bytes.fromhex('0101FFFF000000000000FFFF04FF1F0000FFFFFFFF'))
        self.f.report(0x1a, bytes.fromhex('010101'))
        self.assertAlmostEqual(self.f.force(), .1, places=5)
        self.f.report(0x15, bytes.fromhex('0018FC'))
        self.f.report(0x1a, bytes.fromhex('010101'))
        self.assertAlmostEqual(self.f.force(), -.1, places=5)

    def test_zero_index_updates_do_not_leak_between_effect_types_or_reset(self):
        self.constant(2500)
        self.f.report(0x14, bytes((0,))+struct.pack('<HhHI', 7500, 0, 9000, 1000))
        self.f.report(0x1a, bytes((1,1,1)))
        self.assertAlmostEqual(self.f.force(), .25)
        self.assertIn(0x14, self.f.pending)
        self.f.report(0x15, bytes.fromhex('00E803'))
        self.f.report(0x1c, bytes((4,)))
        self.assertFalse(self.f.pending)
        self.f.report(0x13, bytes.fromhex('000F000010271027000000000000'))
        self.assertIn(0x13, self.f.unsupported)

    def test_zero_index_update_waits_for_a_target_and_west_reverses_force(self):
        self.f.report(0x15, bytes.fromhex('00E803'))
        self.assertEqual(self.f.force(), 0.)
        effect = bytearray.fromhex('0101FFFF000000000000FFFF04FF1F0000FFFFFFFF')
        struct.pack_into('<H', effect, 13, round(32767*.75))
        self.f.report(0x11, effect)
        self.f.report(0x1a, bytes((1,1,1)))
        self.assertAlmostEqual(self.f.force(), -.1, places=5)

    def setUp(self):
        self.now = 0.
        self.f = ForceFeedback(lambda: self.now)
        self.f.heartbeat()

    def constant(self, magnitude=5000):
        effect = bytearray(21)
        effect[0:2] = bytes((1, 1))
        struct.pack_into('<H', effect, 2, 0x7fff)
        effect[10] = 255
        self.f.report(0x11, effect)
        self.f.report(0x15, bytes((1,))+struct.pack('<h', magnitude))
        self.f.report(0x1a, bytes((1, 1, 1)))

    def test_force_gain_stop_watchdog(self):
        self.constant()
        self.assertAlmostEqual(self.f.force(), .5)
        self.f.report(0x1d, bytes((128,)))
        self.assertAlmostEqual(self.f.force(), .5*128/255)
        self.now = .6
        self.assertEqual(self.f.force(), 0.)
        self.f.heartbeat()
        self.f.report(0x1a, bytes((1, 3, 1)))
        self.assertEqual(self.f.force(), 0.)

    def test_feature_create_is_not_effect_and_malformed_is_tolerated(self):
        self.f.report(0x11, b'\x01', 'HidFeature')
        self.assertFalse(self.f.effects)
        self.f.report(0x15, b'\x01')
        self.assertEqual(self.f.bad_reports, 1)

    def test_actual_haptic_arguments_and_gates(self):
        calls = []
        api = SimpleNamespace(getActionHandle=lambda name:name, triggerHapticVibrationAction=lambda *args:calls.append(args))
        vr = SimpleNamespace(VRInput=lambda:api, k_ulInvalidInputValueHandle=0)
        h = Haptics(vr, .25, lambda:self.now)
        self.constant(-10000)
        h.update(self.f.force())
        self.assertEqual([c[4] for c in calls], [.25, .125])
        self.assertTrue(all(c[2] == .04 for c in calls))
        self.now = .03
        h.update(1., enabled=False)
        self.assertEqual([c[4] for c in calls[-2:]], [0., 0.])
        self.assertEqual(h.errors, 0)

    def test_authenticated_real_udp_reports_reach_force_evaluator(self):
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as host, socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as client:
            host.bind(('127.0.0.1', 0)); client.bind(('127.0.0.1', 0)); client.setblocking(False)
            def send(**fields):
                host.sendto(json.dumps({'token':'secret', **fields}).encode(), client.getsockname())
                self.assertTrue(select.select([client], [], [], 1.)[0], 'UDP packet did not arrive')
                receive_feedback(client, host.getsockname()[1], 'secret', self.f)
            send(kind='ffb_heartbeat', token='wrong')
            receive_feedback(client, host.getsockname()[1], 'secret', self.f)
            self.assertEqual(self.f.last_seen, 0.)  # fixture heartbeat is still unchanged
            self.now = 1.
            send(kind='ffb_heartbeat')
            self.constant()
            send(kind='ffb', report=0x15, source='HidOutput', data=(bytes((1,))+struct.pack('<h', -7500)).hex())
            receive_feedback(client, host.getsockname()[1], 'secret', self.f)
            self.assertAlmostEqual(self.f.force(), -.75)

    def test_pause_reset_and_finite_effect_expiry(self):
        self.constant()
        self.f.report(0x1c, bytes((5,)))
        self.assertEqual(self.f.force(), 0.)
        self.f.report(0x1c, bytes((6,)))
        self.assertAlmostEqual(self.f.force(), .5)
        self.f.effects[1]['duration'] = 100
        self.now = .11
        self.assertEqual(self.f.force(), 0.)
        self.f.report(0x1c, bytes((4,)))
        self.assertFalse(self.f.effects)

    def test_periodic_ramp_and_haptic_api_failure(self):
        self.constant()
        e = self.f.effects[1]
        e['type'] = 4
        self.f.report(0x14, bytes((1,))+struct.pack('<HhHI', 5000, 0, 9000, 1000))
        self.assertAlmostEqual(self.f.force(), .5)
        e['type'] = 2; e['duration'] = 1000
        self.f.report(0x16, bytes((1,))+struct.pack('<hh', -10000, 10000))
        self.now = .25
        self.assertAlmostEqual(self.f.force(), -.5)
        def fail(*args): raise RuntimeError('runtime disconnected')
        api = SimpleNamespace(getActionHandle=lambda name:name, triggerHapticVibrationAction=fail)
        h = Haptics(SimpleNamespace(VRInput=lambda:api, k_ulInvalidInputValueHandle=0))
        h.update(.5)
        self.assertEqual(h.commands, 0)
        self.assertEqual(h.errors, 2)

if __name__ == '__main__': unittest.main()
