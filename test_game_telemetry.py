import socket
import struct
import time
import unittest

import game_telemetry as telemetry


def f1_2013_packet(rpm=12000.0, max_rpm=18000.0, idle_rpm=4000.0, gear=4, speed=60.0):
    f = [0.0] * 66
    k = 2.0 * 3.141592653589793 / 60.0
    f[7], f[33], f[37], f[63], f[64], f[65] = speed, gear, rpm * k, max_rpm * k, idle_rpm * k, 7
    return struct.pack('<66f', *f)


class DecodeTests(unittest.TestCase):
    def test_reads_rpm_limit_idle_and_gear(self):
        r = telemetry.decode_f1_2013(f1_2013_packet())
        self.assertAlmostEqual(r.rpm, 12000, delta=1)
        self.assertAlmostEqual(r.max_rpm, 18000, delta=1)
        self.assertAlmostEqual(r.idle_rpm, 4000, delta=1)
        self.assertEqual(r.gear, 4)

    def test_values_from_the_real_capture(self):
        # engine 1884.956 rad/s at the limiter, limit 1884.956, idle 418.879 (seen in the probe capture)
        f = [0.0] * 66
        f[37], f[63], f[64] = 1884.956, 1884.956, 418.879
        r = telemetry.decode_f1_2013(struct.pack('<66f', *f))
        self.assertAlmostEqual(r.fraction(), 1.0, places=3)
        self.assertAlmostEqual(r.max_rpm, 18000, delta=1)

    def test_reverse_is_minus_one(self):
        self.assertEqual(telemetry.decode_f1_2013(f1_2013_packet(gear=10)).gear, -1)
        self.assertEqual(telemetry.decode_f1_2013(f1_2013_packet(gear=0)).gear, 0)

    def test_other_sizes_and_garbage_are_ignored(self):
        self.assertIsNone(telemetry.decode_f1_2013(b'\x00' * 256))
        self.assertIsNone(telemetry.decode_f1_2013(b''))
        self.assertIsNone(telemetry.decode_f1_2013(b'\x00' * 264))          # limit 0: not a real car


class RevLevelTests(unittest.TestCase):
    def test_lights_stay_dark_low_in_the_range_and_fill_at_the_limiter(self):
        low = telemetry.Reading(5000, 18000, 4000)
        high = telemetry.Reading(18000, 18000, 4000)
        mid = telemetry.Reading(4000 + 0.85 * 14000, 18000, 4000)
        self.assertEqual(telemetry.rev_level(low), 0.0)
        self.assertEqual(telemetry.rev_level(high), 1.0)
        self.assertAlmostEqual(telemetry.rev_level(mid), 0.5, places=2)
        self.assertEqual(telemetry.rev_level(None), 0.0)

    def test_degenerate_range_does_not_crash(self):
        self.assertEqual(telemetry.rev_level(telemetry.Reading(5000, 4000, 4000)), 0.0)


class ListenerTests(unittest.TestCase):
    def test_receives_packets_then_goes_stale(self):
        probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        probe.bind(('127.0.0.1', 0))
        port = probe.getsockname()[1]
        probe.close()
        now = [100.0]
        listener = telemetry.Listener('f1_2013', port, clock=lambda: now[0])
        try:
            self.assertIsNone(listener.latest())
            time.sleep(0.2)
            out = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            out.sendto(f1_2013_packet(rpm=9000), ('127.0.0.1', port))
            out.sendto(b'junk', ('127.0.0.1', port))
            out.close()
            for _ in range(50):
                if listener.latest():
                    break
                time.sleep(0.05)
            self.assertAlmostEqual(listener.latest().rpm, 9000, delta=1)
            now[0] += telemetry.STALE_SECONDS + 0.1
            self.assertIsNone(listener.latest())
        finally:
            listener.close()


def outgauge_packet(rpm=5000.0, gear=3, show=0, car=b'XFG\x00', speed=30.0, size=92):
    body = struct.pack('<I4sHBBfffffffIIfff16s16s', 1000, car, 0, gear, 0, speed, rpm, 0.0, 90.0, 0.5, 1.0, 80.0, 0, show, 0.5, 0.0, 0.0,
                       b'Fuel'.ljust(16, b'\x00'), b'Settings'.ljust(16, b'\x00'))
    return body + (struct.pack('<i', 7) if size == 96 else b'')


class OutGaugeTests(unittest.TestCase):
    def test_reads_rpm_gear_speed_car_and_shift_light(self):
        r = telemetry.decode_outgauge(outgauge_packet(rpm=6100.5, gear=4, show=1, car=b'FOX\x00'))
        self.assertAlmostEqual(r.rpm, 6100.5, places=1)
        self.assertEqual((r.gear, r.car, r.shift, r.game), (3, 'FOX', True, 'Live for Speed'))
        self.assertAlmostEqual(r.speed, 30.0, places=2)
        self.assertEqual(r.max_rpm, 0.0)                                   # LFS sends no rev limit

    def test_gear_numbers_follow_lfs_reverse_neutral_first(self):
        self.assertEqual(telemetry.decode_outgauge(outgauge_packet(gear=0)).gear, -1)
        self.assertEqual(telemetry.decode_outgauge(outgauge_packet(gear=1)).gear, 0)
        self.assertEqual(telemetry.decode_outgauge(outgauge_packet(gear=2)).gear, 1)

    def test_other_dash_lights_do_not_count_as_the_shift_light(self):
        self.assertFalse(telemetry.decode_outgauge(outgauge_packet(show=0b10)).shift)

    def test_the_packet_with_an_id_is_accepted_and_other_sizes_are_not(self):
        self.assertIsNotNone(telemetry.decode_outgauge(outgauge_packet(size=96)))
        self.assertIsNone(telemetry.decode_outgauge(outgauge_packet()[:91]))
        self.assertIsNone(telemetry.decode_outgauge(b'\x00' * 264))        # an F1 2013 sized packet is not OutGauge
        self.assertIsNone(telemetry.decode_outgauge(outgauge_packet(rpm=float('nan'))))
        self.assertIsNone(telemetry.decode_outgauge(outgauge_packet(rpm=999999.0)))


class LearnedRangeTests(unittest.TestCase):
    def test_defaults_until_a_car_is_revved_then_its_own_peak(self):
        learned = telemetry.LearnedRange(None)
        r = learned.fill(telemetry.decode_outgauge(outgauge_packet(rpm=2000, car=b'FOX\x00')))
        self.assertEqual((r.max_rpm, r.idle_rpm), (6500.0, 1000.0))
        r = learned.fill(telemetry.decode_outgauge(outgauge_packet(rpm=9000, car=b'FOX\x00')))
        self.assertEqual(r.max_rpm, 9000)
        r = learned.fill(telemetry.decode_outgauge(outgauge_packet(rpm=3000, car=b'FOX\x00')))
        self.assertEqual(r.max_rpm, 9000)                                   # the peak is kept
        other = learned.fill(telemetry.decode_outgauge(outgauge_packet(rpm=3000, car=b'XFG\x00')))
        self.assertEqual(other.max_rpm, 6500.0)                             # another car has its own range

    def test_a_game_that_sends_its_own_limit_is_left_alone(self):
        learned = telemetry.LearnedRange(None)
        r = telemetry.Reading(5000, 18000, 4000, 2, 10, 'F1 2013')
        self.assertIs(learned.fill(r), r)
        self.assertEqual((r.max_rpm, r.idle_rpm), (18000, 4000))
        self.assertEqual(learned.cars, {})

    def test_peaks_are_remembered_between_sessions(self):
        import os, tempfile
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, 'sub', 'rev-limits.json')
            first = telemetry.LearnedRange(path)
            first.fill(telemetry.decode_outgauge(outgauge_packet(rpm=8200, car=b'FOX\x00')))
            first.save()
            second = telemetry.LearnedRange(path)
            r = second.fill(telemetry.decode_outgauge(outgauge_packet(rpm=3000, car=b'FOX\x00')))
            self.assertEqual(r.max_rpm, 8200)

    def test_a_broken_file_is_ignored(self):
        import os, tempfile
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, 'rev-limits.json')
            open(path, 'w').write('{not json')
            self.assertEqual(telemetry.LearnedRange(path).cars, {})

    def test_the_games_shift_light_lights_every_led_whatever_the_revs(self):
        learned = telemetry.LearnedRange(None)
        low = learned.fill(telemetry.decode_outgauge(outgauge_packet(rpm=3000, show=0)))
        shifting = learned.fill(telemetry.decode_outgauge(outgauge_packet(rpm=3000, show=1)))
        self.assertEqual(telemetry.rev_level(low), 0.0)
        self.assertEqual(telemetry.rev_level(shifting), 1.0)


class AutoListenerTests(unittest.TestCase):
    def test_either_game_can_drive_the_lights_and_the_newest_wins(self):
        def free_port():
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.bind(('127.0.0.1', 0)); port = s.getsockname()[1]; s.close(); return port
        f1_port, lfs_port = free_port(), free_port()
        auto = telemetry.AutoListener.__new__(telemetry.AutoListener)
        learned = telemetry.LearnedRange(None)
        auto.learned = learned
        auto.listeners = [telemetry.Listener('f1_2013', f1_port, learned=learned), telemetry.Listener('lfs', lfs_port, learned=learned)]
        try:
            time.sleep(.3)
            out = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            out.sendto(outgauge_packet(rpm=7000, car=b'FOX\x00'), ('127.0.0.1', lfs_port))
            for _ in range(50):
                if auto.latest(): break
                time.sleep(.05)
            self.assertEqual(auto.latest().game, 'Live for Speed')
            time.sleep(.2)
            out.sendto(f1_2013_packet(rpm=12000), ('127.0.0.1', f1_port))
            for _ in range(50):
                if auto.latest().game == 'F1 2013': break
                time.sleep(.05)
            self.assertEqual(auto.latest().game, 'F1 2013')                # the game that spoke last
            out.close()
            self.assertEqual(auto.error, '')
        finally:
            for l in auto.listeners: l.close()

    def test_one_busy_port_does_not_hide_the_other_game(self):
        class Stub:
            def __init__(self, error): self.error, self.game, self.port = error, 'lfs', 1
        auto = telemetry.AutoListener.__new__(telemetry.AutoListener)
        auto.listeners = [Stub('could not listen on port 20777'), Stub('')]
        self.assertEqual(auto.error, '')                                   # one game can still be heard
        auto.listeners = [Stub('could not listen on port 20777'), Stub('could not listen on port 30000')]
        self.assertIn('20777', auto.error)                                 # nothing can be heard: say so
        self.assertIn('30000', auto.error)


if __name__ == '__main__':
    unittest.main()
