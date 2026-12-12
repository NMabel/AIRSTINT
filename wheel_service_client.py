"""Local Windows-service lease. The pipe handle owns the wheel's lifetime."""
import ctypes
from ctypes import wintypes
import json
import threading
import time

PIPE = r'\\.\pipe\ProtectedPrefix\Administrators\AIRSTINT.Wheel.v1'
kernel = ctypes.WinDLL('kernel32', use_last_error=True)
kernel.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
kernel.CreateFileW.restype = wintypes.HANDLE
kernel.CloseHandle.argtypes = [wintypes.HANDLE]
kernel.CloseHandle.restype = wintypes.BOOL
kernel.WriteFile.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
kernel.WriteFile.restype = wintypes.BOOL
kernel.ReadFile.argtypes = kernel.WriteFile.argtypes
kernel.ReadFile.restype = wintypes.BOOL
kernel.PeekNamedPipe.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p, ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
kernel.PeekNamedPipe.restype = wintypes.BOOL
INVALID_HANDLE = ctypes.c_void_p(-1).value


class WheelServiceLease:
    def __init__(self, handle):
        self.handle = handle
        self.port = self.token = None
        self.error = None
        self.closed = threading.Event()
        self.thread = None

    def _write(self, value):
        count = wintypes.DWORD()
        if not kernel.WriteFile(self.handle, value, len(value), ctypes.byref(count), None) or count.value != len(value):
            raise ctypes.WinError(ctypes.get_last_error())

    @classmethod
    def connect(cls, cancel, timeout=55):
        deadline = time.monotonic() + timeout
        handle = INVALID_HANDLE
        while not cancel.is_set():
            handle = kernel.CreateFileW(PIPE, 0x00120003, 0, None, 3, 0x00100000 | 0x00010000, None)
            if handle != INVALID_HANDLE:
                break
            error = ctypes.get_last_error()
            if error not in (2, 231) or time.monotonic() >= deadline:
                raise OSError('AIRSTINT Wheel Service is unavailable. Install/start the service, then retry controls. Windows error: '+str(error))
            cancel.wait(.1)
        if handle == INVALID_HANDLE:
            raise InterruptedError('Wheel preparation cancelled')
        lease = cls(handle)
        try:
            lease._write(b'\x01')
            response = bytearray()
            while b'\n' not in response:
                if cancel.is_set(): raise InterruptedError('Wheel preparation cancelled')
                if time.monotonic() >= deadline: raise TimeoutError('The wheel service did not finish preparing the wheel.')
                available = wintypes.DWORD()
                if not kernel.PeekNamedPipe(handle, None, 0, None, ctypes.byref(available), None):
                    raise ctypes.WinError(ctypes.get_last_error())
                if available.value:
                    buffer = ctypes.create_string_buffer(min(available.value,4096))
                    count = wintypes.DWORD()
                    if not kernel.ReadFile(handle, buffer, len(buffer), ctypes.byref(count), None):
                        raise ctypes.WinError(ctypes.get_last_error())
                    response.extend(buffer.raw[:count.value])
                    if len(response) > 8192: raise ValueError('Oversized wheel service reply')
                else: cancel.wait(.05)
            message = json.loads(response.split(b'\n',1)[0])
            if not isinstance(message,dict) or message.get('ok') is not True:
                raise OSError(message.get('error','Invalid wheel service reply') if isinstance(message,dict) else 'Invalid wheel service reply')
            port, token = message.get('port'), message.get('token')
            if message.get('protocol') != 1 or type(port) is not int or not 1 <= port <= 65535 or not isinstance(token,str) or len(token)!=64 or any(c not in '0123456789ABCDEF' for c in token):
                raise ValueError('Invalid wheel service credentials')
            lease.port, lease.token = port, token
            lease.thread = threading.Thread(target=lease._heartbeat, name='AIRSTINT wheel lease', daemon=True)
            lease.thread.start()
            return lease
        except BaseException:
            kernel.CloseHandle(handle)
            lease.handle = None
            raise

    def _heartbeat(self):
        try:
            while not self.closed.is_set():
                self._write(b'\x02')
                self.closed.wait(1)
        except OSError as error:
            self.error = str(error)
        finally:
            kernel.CloseHandle(self.handle)
            self.handle = None
            self.closed.set()

    def close(self):
        self.closed.set()
        if self.thread and self.thread is not threading.current_thread():
            self.thread.join(timeout=2)
