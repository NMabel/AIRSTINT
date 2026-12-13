import io
import json
import unittest

import panel_protocol as pp
from panel_protocol import CaptureGate, ProtocolError


class RoundTripTests(unittest.TestCase):
    def test_frame_round_trip(self):
        data = pp.encode(pp.KIND_FRAME, b'\xff\xd8jpeg')
        self.assertEqual(pp.read_message(io.BytesIO(data)), (pp.KIND_FRAME, b'\xff\xd8jpeg'))

    def test_event_round_trip(self):
        data = pp.encode_event(event='error', text='boom')
        kind, payload = pp.read_message(io.BytesIO(data))
        self.assertEqual(kind, pp.KIND_EVENT)
        self.assertEqual(json.loads(payload.decode('utf-8')), {'event': 'error', 'text': 'boom'})

    def test_two_messages_back_to_back(self):
        stream = io.BytesIO(pp.encode(pp.KIND_EVENT, b'{}') + pp.encode(pp.KIND_FRAME, b'xy'))
        self.assertEqual(pp.read_message(stream), (pp.KIND_EVENT, b'{}'))
        self.assertEqual(pp.read_message(stream), (pp.KIND_FRAME, b'xy'))
        self.assertIsNone(pp.read_message(stream))

    def test_empty_payload(self):
        self.assertEqual(pp.read_message(io.BytesIO(pp.encode(pp.KIND_EVENT, b''))), (pp.KIND_EVENT, b''))


class ReadEdgeTests(unittest.TestCase):
    def test_end_of_stream_returns_none(self):
        self.assertIsNone(pp.read_message(io.BytesIO(b'')))

    def test_truncated_header_returns_none(self):
        self.assertIsNone(pp.read_message(io.BytesIO(pp.encode(pp.KIND_FRAME, b'abc')[:3])))

    def test_truncated_payload_returns_none(self):
        data = pp.encode(pp.KIND_FRAME, b'abcdef')
        self.assertIsNone(pp.read_message(io.BytesIO(data[:-2])))

    def test_bad_magic_raises(self):
        data = b'XX' + pp.encode(pp.KIND_FRAME, b'abc')[2:]
        with self.assertRaises(ProtocolError):
            pp.read_message(io.BytesIO(data))

    def test_bad_kind_raises(self):
        header = pp.HEADER.pack(pp.MAGIC, 9, 0)
        with self.assertRaises(ProtocolError):
            pp.read_message(io.BytesIO(header))

    def test_oversize_length_raises(self):
        header = pp.HEADER.pack(pp.MAGIC, pp.KIND_FRAME, pp.MAX_PAYLOAD + 1)
        with self.assertRaises(ProtocolError):
            pp.read_message(io.BytesIO(header))

    def test_encode_rejects_oversize_and_unknown_kind(self):
        with self.assertRaises(ProtocolError):
            pp.encode(pp.KIND_FRAME, bytes(pp.MAX_PAYLOAD + 1))
        with self.assertRaises(ProtocolError):
            pp.encode(7, b'')


class ParseCommandTests(unittest.TestCase):
    def test_valid_capture(self):
        self.assertEqual(pp.parse_command('{"cmd": "capture", "on": true, "fps": 30}'),
                         {'cmd': 'capture', 'on': True, 'fps': 30.0})

    def test_valid_mouse(self):
        self.assertEqual(pp.parse_command('{"cmd": "mouse", "type": "down", "x": 0.25, "y": 0.5}'),
                         {'cmd': 'mouse', 'type': 'down', 'x': 0.25, 'y': 0.5})

    def test_valid_quit(self):
        self.assertEqual(pp.parse_command('{"cmd": "quit"}'), {'cmd': 'quit'})

    def test_mouse_clamped_to_page(self):
        self.assertEqual(pp.parse_command('{"cmd": "mouse", "type": "move", "x": 2, "y": -1}'),
                         {'cmd': 'mouse', 'type': 'move', 'x': 1.0, 'y': 0.0})

    def test_capture_fps_clamped_to_60(self):
        self.assertEqual(pp.parse_command('{"cmd": "capture", "on": true, "fps": 120}')['fps'], 60.0)

    def test_rejects_junk(self):
        junk = [
            'not json',
            '',
            '[1, 2]',
            '"capture"',
            '{"cmd": "capture", "on": "yes", "fps": 30}',
            '{"cmd": "capture", "on": true, "fps": true}',
            '{"cmd": "capture", "on": true, "fps": 0}',
            '{"cmd": "nope"}',
            '{"type": "move"}',
            '{"cmd": "mouse", "type": "tap", "x": 0, "y": 0}',
            '{"cmd": "mouse", "type": "move", "x": true, "y": 0}',
            '{"cmd": "mouse", "type": "move", "x": "0.5", "y": 0.5}',
            '{"cmd": "mouse", "type": "move", "x": 0.5}',
        ]
        for line in junk:
            with self.subTest(line=line):
                self.assertIsNone(pp.parse_command(line))


class CaptureFpsTests(unittest.TestCase):
    def test_rule_three(self):
        self.assertEqual(pp.capture_fps(90), 60)
        self.assertEqual(pp.capture_fps(72), 60)
        self.assertEqual(pp.capture_fps(30), 30)
        self.assertEqual(pp.capture_fps(None), 60)
        self.assertEqual(pp.capture_fps(0), 60)
        self.assertEqual(pp.capture_fps(144), 60)


class CaptureGateTests(unittest.TestCase):
    def sent(self, line):
        return json.loads(line.decode('utf-8')) if line is not None else None

    def test_sends_only_on_change(self):
        gate = CaptureGate()
        first = gate.update(True, False, 90)
        self.assertEqual(self.sent(first), {'cmd': 'capture', 'on': True, 'fps': 60})
        self.assertIsNone(gate.update(True, False, 90))
        self.assertIsNone(gate.update(True, False, 144))

    def test_dashboard_flip_sends_new_command(self):
        gate = CaptureGate()
        gate.update(True, False, 90)
        self.assertEqual(self.sent(gate.update(False, False, 90)), {'cmd': 'capture', 'on': False, 'fps': 60})

    def test_fps_change_sends_new_command(self):
        gate = CaptureGate()
        gate.update(True, False, 90)
        self.assertEqual(self.sent(gate.update(True, False, 30)), {'cmd': 'capture', 'on': True, 'fps': 30})

    def test_panel_visible_turns_capture_on(self):
        gate = CaptureGate()
        gate.update(False, False, 60)
        self.assertEqual(self.sent(gate.update(False, True, 60))['on'], True)

    def test_reset_sends_again(self):
        gate = CaptureGate()
        gate.update(True, False, 90)
        gate.reset()
        self.assertEqual(self.sent(gate.update(True, False, 90)), {'cmd': 'capture', 'on': True, 'fps': 60})


if __name__ == '__main__':
    unittest.main()
