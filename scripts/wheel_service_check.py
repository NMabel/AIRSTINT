"""Opt-in installed-service checks. Sends neutral input only; close games first.

The wheel is kept by the service between apps (a game that has it open must never see it vanish), so this check proves that:
  - the wheel (one host process) survives the app that asked for it,
  - the next app gets the SAME wheel under a NEW token and the old token stops working,
  - an app that starts while another still holds the wheel takes it over, and the older one is let go,
  - an app that dies abruptly does not take the wheel with it, and
  - a malformed request is refused without touching the wheel.
It leaves the wheel running afterwards, as the service does; it is removed when the service stops.
"""
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parent.parent / 'src'))
import ctypes
import json
from pathlib import Path
import socket
import subprocess
import sys
import threading
import time
from ctypes import wintypes
from wheel_service_client import WheelServiceLease, kernel, PIPE, INVALID_HANDLE


def host_pids():
    result = subprocess.run(['tasklist.exe', '/FI', 'IMAGENAME eq AirstintWheelHost.exe', '/FO', 'CSV', '/NH'],
                            capture_output=True, text=True, check=True, creationflags=0x08000000)
    return sorted(int(line.split('","')[1]) for line in result.stdout.splitlines() if line.lower().startswith('"airstintwheelhost.exe"'))


def answers(port, token, wait=1.5):
    """True if the host talks back to a sender holding `token` (it ignores everyone else in silence)."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.bind(('127.0.0.1', 0))
        sock.settimeout(wait)
        sock.sendto(json.dumps({'token': token, 'healthy': False, 'steering': 0, 'throttle': 0, 'brake': 0}).encode(), ('127.0.0.1', port))
        try:
            data, _ = sock.recvfrom(65535)
        except socket.timeout:
            return False
        reply = json.loads(data)
        return reply.get('token') == token and reply.get('kind') in ('ffb_heartbeat', 'ffb')


def wait_for(condition, seconds, message):
    deadline = time.monotonic() + seconds
    while not condition():
        if time.monotonic() > deadline:
            raise AssertionError(message)
        time.sleep(.2)


def check():
    result = {'administrator_token_enabled': bool(ctypes.windll.shell32.IsUserAnAdmin()), 'checks': []}
    first = WheelServiceLease.connect(threading.Event())
    pids = host_pids()
    assert len(pids) == 1, f'expected exactly one wheel host, found {pids}'
    assert answers(first.port, first.token), 'the first owner could not drive the wheel'
    time.sleep(6)
    assert not first.error and host_pids() == pids
    first.close()
    result['checks'].append('create/heartbeat')

    time.sleep(3)
    assert host_pids() == pids, 'the wheel host did not survive its app closing'
    result['checks'].append('the wheel survives its app')

    second = WheelServiceLease.connect(threading.Event())
    assert host_pids() == pids and second.port == first.port, 'the next app did not get the same wheel'
    assert second.token != first.token, 'the next app was given the old token'
    assert answers(second.port, second.token), 'the next owner could not drive the wheel'
    assert not answers(first.port, first.token), 'the previous owner can still drive the wheel'
    result['checks'].append('same wheel, new token, old token refused')

    third = WheelServiceLease.connect(threading.Event())             # while `second` still holds it: takeover
    try:
        assert host_pids() == pids and third.port == second.port
        assert answers(third.port, third.token), 'the newer app could not drive the wheel'
        assert not answers(second.port, second.token), 'the older app can still drive the wheel after being replaced'
        wait_for(lambda: second.error, 10, 'the older app was not told it lost the wheel')
        result['checks'].append('a newer app takes over; the older one is let go')

        child = subprocess.run([sys.executable, str(Path(__file__).resolve()), '--child'], capture_output=True, text=True, timeout=60, check=True)
        assert child.stdout.strip() == 'ready'
        assert host_pids() == pids, 'an app dying abruptly took the wheel with it'
        wait_for(lambda: third.error, 10, 'the replaced app was not told it lost the wheel')
        result['checks'].append('an app dying abruptly leaves the wheel in place')
    finally:
        third.close()
        second.close()

    deadline = time.monotonic() + 5
    while True:
        handle = kernel.CreateFileW(PIPE, 0x00120003, 0, None, 3, 0x00110000, None)
        if handle != INVALID_HANDLE: break
        if ctypes.get_last_error() not in (2, 231) or time.monotonic() > deadline:
            raise ctypes.WinError(ctypes.get_last_error())
        time.sleep(.1)
    try:
        request = WheelServiceLease(handle)
        request._write(b'\x7f')
        deadline = time.monotonic() + 3
        while True:
            available = wintypes.DWORD()
            if not kernel.PeekNamedPipe(handle, None, 0, None, ctypes.byref(available), None): break
            if time.monotonic() > deadline: raise AssertionError('Invalid request was not disconnected')
            time.sleep(.05)
    finally: kernel.CloseHandle(handle)
    assert host_pids() == pids
    result['checks'].append('invalid request rejected without touching the wheel')
    result['ok'] = True
    Path('wheel-service-check-result.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    if '--child' in sys.argv:
        import os
        lease = WheelServiceLease.connect(threading.Event())
        print('ready', flush=True)
        os._exit(0)
    check()
