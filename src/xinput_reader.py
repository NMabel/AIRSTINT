"""Read actual Windows XInput states; controller slots do not identify a device."""
import ctypes
import time

class Gamepad(ctypes.Structure):
    _fields_ = [('buttons',ctypes.c_uint16),('left_trigger',ctypes.c_uint8),('right_trigger',ctypes.c_uint8),
                ('left_x',ctypes.c_int16),('left_y',ctypes.c_int16),('right_x',ctypes.c_int16),('right_y',ctypes.c_int16)]

class State(ctypes.Structure):
    _fields_ = [('packet',ctypes.c_uint32),('gamepad',Gamepad)]

BUTTONS = ((0x1000,'A'),(0x2000,'B'),(0x4000,'X'),(0x8000,'Y'),(0x0100,'LB'),(0x0200,'RB'),(0x0010,'Start'),(0x0020,'Back'))

def decode(state):
    pad=state.gamepad
    x=pad.left_x / (32767 if pad.left_x >= 0 else 32768)
    return {'steering':x, 'throttle':pad.right_trigger/255, 'brake':pad.left_trigger/255,
            'buttons':[label for mask,label in BUTTONS if pad.buttons & mask]}

def slot_summary(items):
    """[(text, connected)] for the four Windows controller slots, as the panel's Setup page shows them."""
    shown = []
    for item in items:
        if item is None:
            shown.append(('Not connected', False))
        elif 'error' in item:
            shown.append((f"Windows error {item['error']}", False))
        else:
            shown.append(('Controller connected', True))
    return shown


class XInputReader:
    def __init__(self, getter=None):
        self.com = None
        self.com_owned = False
        if getter is None:
            self.com = ctypes.WinDLL('ole32.dll')
            result = self.com.CoInitializeEx(None, 2)
            if result in (0, 1): self.com_owned = True
            elif result & 0xffffffff != 0x80010106:
                raise OSError(f'COM initialization failed: 0x{result & 0xffffffff:08X}')
            try: library=ctypes.WinDLL('xinput1_4.dll')
            except OSError:
                self.close()
                raise
            getter=library.XInputGetState
            getter.argtypes=[ctypes.c_uint32,ctypes.POINTER(State)]
            getter.restype=ctypes.c_uint32
            self.library=library
        self.getter=getter
        self.connected=[False]*4
        self.next_scan=[0.0]*4
        self.results=[None]*4

    def close(self):
        if self.com_owned:
            self.com.CoUninitialize()
            self.com_owned = False

    def poll(self, now=None):
        now=time.monotonic() if now is None else now
        for slot in range(4):
            if not self.connected[slot] and now < self.next_scan[slot]: continue
            state=State()
            code=self.getter(slot, ctypes.byref(state))
            if code == 0:
                self.connected[slot]=True
                self.results[slot]=decode(state)
            else:
                self.connected[slot]=False
                self.next_scan[slot]=now+2.0
                self.results[slot]=None if code == 1167 else {'error':int(code)}
        return self.results[:]
