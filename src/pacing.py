"""Refresh-rate helpers: follow the headset (VR) or monitor (desktop) rate, optionally capped to 30 Hz.

Pure Python apart from two optional Windows/OpenVR lookups that fall back to safe defaults.
"""
import ctypes
import sys
import time

RATE_CHOICES = ('full', '30')
CAP_HZ = 30.0
MIN_HZ, MAX_HZ = 24.0, 240.0
DEFAULT_HZ = 90.0


def clamp_hz(value, default=DEFAULT_HZ):
    try:
        hz = float(value)
    except (TypeError, ValueError):
        return default
    if hz != hz or hz <= 0:
        return default
    return min(MAX_HZ, max(MIN_HZ, hz))


def effective_hz(display_hz, rate):
    """The rate a surface should update at: the display's own rate, or 30 Hz when capped."""
    hz = clamp_hz(display_hz)
    return min(hz, CAP_HZ) if rate == '30' else hz


def interval_for(display_hz, rate):
    return 1.0 / effective_hz(display_hz, rate)


def hmd_refresh_hz(vr, system, default=DEFAULT_HZ):
    """The headset's current refresh rate as SteamVR reports it (it follows the Video settings)."""
    try:
        value = system.getFloatTrackedDeviceProperty(vr.k_unTrackedDeviceIndex_Hmd, vr.Prop_DisplayFrequency_Float)
        if isinstance(value, tuple):
            value = value[0]
        return clamp_hz(value, default)
    except Exception:
        return default


def monitor_refresh_hz(default=60.0):
    """Refresh rate of the primary Windows display."""
    if sys.platform != 'win32':
        return default

    class DEVMODE(ctypes.Structure):
        _fields_ = [('dmDeviceName', ctypes.c_wchar * 32), ('dmSpecVersion', ctypes.c_ushort),
                    ('dmDriverVersion', ctypes.c_ushort), ('dmSize', ctypes.c_ushort),
                    ('dmDriverExtra', ctypes.c_ushort), ('dmFields', ctypes.c_ulong),
                    ('dmPosition', ctypes.c_long * 2), ('dmDisplayOrientation', ctypes.c_ulong),
                    ('dmDisplayFixedOutput', ctypes.c_ulong), ('dmColor', ctypes.c_short),
                    ('dmDuplex', ctypes.c_short), ('dmYResolution', ctypes.c_short),
                    ('dmTTOption', ctypes.c_short), ('dmCollate', ctypes.c_short),
                    ('dmFormName', ctypes.c_wchar * 32), ('dmLogPixels', ctypes.c_ushort),
                    ('dmBitsPerPel', ctypes.c_ulong), ('dmPelsWidth', ctypes.c_ulong),
                    ('dmPelsHeight', ctypes.c_ulong), ('dmDisplayFlags', ctypes.c_ulong),
                    ('dmDisplayFrequency', ctypes.c_ulong), ('dmICMMethod', ctypes.c_ulong),
                    ('dmICMIntent', ctypes.c_ulong), ('dmMediaType', ctypes.c_ulong),
                    ('dmDitherType', ctypes.c_ulong), ('dmReserved1', ctypes.c_ulong),
                    ('dmReserved2', ctypes.c_ulong), ('dmPanningWidth', ctypes.c_ulong),
                    ('dmPanningHeight', ctypes.c_ulong)]
    try:
        mode = DEVMODE()
        mode.dmSize = ctypes.sizeof(DEVMODE)
        if ctypes.windll.user32.EnumDisplaySettingsW(None, -1, ctypes.byref(mode)):  # ENUM_CURRENT_SETTINGS
            if mode.dmDisplayFrequency > 1:  # 0 and 1 mean "hardware default"
                return clamp_hz(mode.dmDisplayFrequency, default)
    except Exception:
        pass
    return default


def enable_fine_timer():
    """Ask Windows for 1 ms timer ticks so short sleeps are not rounded up to ~15 ms."""
    if sys.platform != 'win32':
        return False
    try:
        return ctypes.windll.winmm.timeBeginPeriod(1) == 0
    except Exception:
        return False


class FramePacer:
    """Sleeps to a steady cadence. Falls behind gracefully: it never tries to 'catch up' a stall."""

    def __init__(self, interval, clock=time.perf_counter, sleep=time.sleep, spin=.0015):
        self.interval, self.clock, self.sleep, self.spin = float(interval), clock, sleep, spin
        self.deadline = None

    def set_interval(self, interval):
        self.interval = float(interval)

    def wait(self):
        now = self.clock()
        if self.deadline is None or now - self.deadline > self.interval:
            self.deadline = now  # first call, or a long stall: restart the cadence instead of bursting
        self.deadline += self.interval
        remaining = self.deadline - now
        if remaining > self.spin:
            self.sleep(remaining - self.spin)
        while self.clock() < self.deadline:
            self.sleep(0)


class Throttle:
    """True at most once per interval; used to cap how often a surface updates.

    The schedule advances by whole intervals, so an uneven caller (a loop that wakes at 90 Hz +/- jitter)
    still averages the requested rate instead of rounding every wait up to the next wake-up.
    """

    def __init__(self, interval, clock=time.perf_counter):
        self.interval, self.clock, self.next = float(interval), clock, None

    def set_interval(self, interval):
        self.interval = float(interval)

    def due(self):
        now = self.clock()
        if self.next is None or now - self.next > self.interval:
            self.next = now + self.interval          # first call or a long stall: restart
            return True
        if now >= self.next:
            self.next += self.interval
            return True
        return False
