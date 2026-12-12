"""Only one AIRSTINT at a time: find other running copies, ask, and close them politely before taking over.

Only processes running the very same AIRSTINT.exe as this one are ever considered (never this copy, its own parent launcher stub or
its own bridge), and they are asked to close first (WM_CLOSE, so the old copy shuts its controls down properly); only what is still
running after the grace period is ended. Does nothing when run from source: then "the same program" would mean every Python on the machine.

The wheel itself is kept by the wheel service, so a newer copy simply takes the wheel over; this tidies up the older window.
"""
import ctypes
import os
import sys
import time
from ctypes import wintypes

GRACE_SECONDS = 8.0
TH32CS_SNAPPROCESS = 0x2
PROCESS_QUERY_LIMITED = 0x1000
PROCESS_TERMINATE = 0x1
STILL_ACTIVE = 259
WM_CLOSE = 0x0010


def _norm(path):
    return os.path.normcase(os.path.abspath(path)) if path else ''


# ---------------------------------------------------------------------------------------------- pure logic (unit tested)
def family(processes, pid):
    """This copy's own processes: itself, its parents running the same program (the one-file launcher stub) and everything it started."""
    by_pid = {p['pid']: p for p in processes}
    mine = by_pid.get(pid)
    members = {pid}
    node = mine
    while node and node['ppid'] in by_pid and _norm(by_pid[node['ppid']]['path']) == _norm(mine['path']):
        node = by_pid[node['ppid']]
        members.add(node['pid'])
    grew = True
    while grew:                                                     # children and grandchildren (the bridge)
        grew = False
        for p in processes:
            if p['ppid'] in members and p['pid'] not in members:
                members.add(p['pid'])
                grew = True
    return members


def others(processes, pid):
    """Pids of every other process running this same program, or [] when this copy's program cannot be told."""
    mine = next((p for p in processes if p['pid'] == pid), None)
    if mine is None or not mine['path']:
        return []
    own = family(processes, pid)
    return sorted(p['pid'] for p in processes if p['pid'] not in own and _norm(p['path']) == _norm(mine['path']))


def close_others(pids, post_close, alive, terminate, wait=GRACE_SECONDS, sleep=time.sleep, clock=time.monotonic):
    """Ask them to close, give them `wait` seconds, then end whatever is left. Returns the pids that had to be ended by force."""
    post_close(list(pids))
    deadline = clock() + wait
    while clock() < deadline and any(alive(p) for p in pids):
        sleep(.2)
    forced = [p for p in pids if alive(p)]
    for p in forced:
        terminate(p)
    end = clock() + 3
    while clock() < end and any(alive(p) for p in pids):
        sleep(.1)
    return forced


# ---------------------------------------------------------------------------------------------- Windows plumbing
class _ProcessEntry(ctypes.Structure):
    _fields_ = [('dwSize', wintypes.DWORD), ('cntUsage', wintypes.DWORD), ('th32ProcessID', wintypes.DWORD),
                ('th32DefaultHeapID', ctypes.c_void_p), ('th32ModuleID', wintypes.DWORD), ('cntThreads', wintypes.DWORD),
                ('th32ParentProcessID', wintypes.DWORD), ('pcPriClassBase', wintypes.LONG), ('dwFlags', wintypes.DWORD),
                ('szExeFile', ctypes.c_wchar * 260)]


def _kernel():
    k = ctypes.WinDLL('kernel32', use_last_error=True)
    k.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    k.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    k.Process32FirstW.argtypes = k.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_ProcessEntry)]
    k.OpenProcess.restype = wintypes.HANDLE
    k.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    k.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
    k.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    k.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
    k.CloseHandle.argtypes = [wintypes.HANDLE]
    return k


def snapshot():
    """Every running process as {'pid', 'ppid', 'path'}."""
    k = _kernel()
    handle = k.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    found = []
    try:
        entry = _ProcessEntry()
        entry.dwSize = ctypes.sizeof(_ProcessEntry)
        more = k.Process32FirstW(handle, ctypes.byref(entry))
        while more:
            path = ''
            opened = k.OpenProcess(PROCESS_QUERY_LIMITED, False, entry.th32ProcessID)
            if opened:
                size = wintypes.DWORD(1024)
                buffer = ctypes.create_unicode_buffer(1024)
                if k.QueryFullProcessImageNameW(opened, 0, buffer, ctypes.byref(size)):
                    path = buffer.value
                k.CloseHandle(opened)
            found.append({'pid': entry.th32ProcessID, 'ppid': entry.th32ParentProcessID, 'path': path})
            more = k.Process32NextW(handle, ctypes.byref(entry))
    finally:
        k.CloseHandle(handle)
    return found


def alive(pid):
    k = _kernel()
    opened = k.OpenProcess(PROCESS_QUERY_LIMITED, False, pid)
    if not opened:
        return False
    try:
        code = wintypes.DWORD()
        return bool(k.GetExitCodeProcess(opened, ctypes.byref(code))) and code.value == STILL_ACTIVE
    finally:
        k.CloseHandle(opened)


def terminate(pid):
    k = _kernel()
    opened = k.OpenProcess(PROCESS_TERMINATE, False, pid)
    if opened:
        k.TerminateProcess(opened, 1)
        k.CloseHandle(opened)


def post_close(pids):
    """WM_CLOSE to every top-level window of these processes: the same as clicking the X, so the old copy stops its controls itself."""
    user = ctypes.WinDLL('user32', use_last_error=True)
    wanted = set(pids)
    callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def each(hwnd, _):
        owner = wintypes.DWORD()
        user.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value in wanted:
            user.PostMessageW(hwnd, WM_CLOSE, 0, 0)
        return True
    user.EnumWindows(callback_type(each), 0)


# ---------------------------------------------------------------------------------------------- what the launcher calls
def other_copies():
    """Pids of other running copies of this AIRSTINT.exe; always [] when running from source."""
    if not getattr(sys, 'frozen', False):
        return []
    return others(snapshot(), os.getpid())


def resolve(ask):
    """True to carry on starting. `ask(count)` returns True to close the other copies, False to keep them (then this copy should exit)."""
    pids = other_copies()
    if not pids:
        return True
    if not ask(len(pids)):
        return False
    close_others(pids, post_close, alive, terminate)
    return not any(alive(p) for p in pids)
