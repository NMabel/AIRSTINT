import ctypes
import unittest
from xinput_reader import State, XInputReader, decode

class XInputTests(unittest.TestCase):
    def test_decode_separate_triggers_and_buttons(self):
        state=State()
        state.gamepad.left_x=-32768
        state.gamepad.left_trigger=64
        state.gamepad.right_trigger=255
        state.gamepad.buttons=0x1000 | 0x0100
        value=decode(state)
        self.assertEqual(value['steering'],-1)
        self.assertEqual(value['throttle'],1)
        self.assertAlmostEqual(value['brake'],64/255)
        self.assertEqual(value['buttons'],['A','LB'])
    def test_scan_connected_and_backoff_disconnected(self):
        calls=[]
        def getter(slot, pointer):
            calls.append(slot)
            if slot != 1: return 1167
            state=ctypes.cast(pointer,ctypes.POINTER(State)).contents
            state.gamepad.left_x=16384
            return 0
        reader=XInputReader(getter)
        result=reader.poll(0)
        self.assertIsNone(result[0])
        self.assertAlmostEqual(result[1]['steering'],16384/32767)
        self.assertEqual(calls,[0,1,2,3])
        reader.poll(1)
        self.assertEqual(calls,[0,1,2,3,1])
        reader.poll(2)
        self.assertEqual(calls[-4:],[0,1,2,3])
    def test_error_is_not_reported_as_disconnected(self):
        reader=XInputReader(lambda slot, pointer: 5)
        self.assertEqual(reader.poll(0)[0],{'error':5})

if __name__ == '__main__': unittest.main()
