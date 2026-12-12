"""Reads engine telemetry from a racing game and turns it into one simple reading, for the rev lights on the 3D wheel.

Every game gets a small decoder that returns a `Reading` (or None for a packet it does not understand); `Listener` runs one on a
background thread so a slow or silent game can never stall the headset loop.

PROVEN on a real machine (capture of 12,448 packets, F1 2013 on the Practice track):
  Live for Speed  OutGauge UDP (cfg.txt: OutGauge Mode 1 / IP 127.0.0.1 / Port 30000), 92 bytes (96 with an ID). Layout from LFS's own docs/InSim.txt;
           NOT yet proven by a capture. RPM float at 16, gear byte at 10 (0 reverse, 1 neutral, 2 first...), speed float at 12 (m/s),
           ShowLights u32 at 44 (bit 0 = shift light). LFS does not send a rev limit, so it is learned per car (see LearnedRange).
  F1 2013  UDP, 127.0.0.1:20777, 264 bytes = 66 little-endian float32, game option <motion ... extradata="3" /> in
           hardware_settings_config.xml. Float 37 = engine speed, 63 = rev limit, 64 = idle speed (all in radians per second:
           rpm = value * 60 / 2pi; 1884.956 = 18000 rpm, 418.879 = 4000 rpm). 7 = speed (m/s), 29 throttle, 30 steer, 31 brake,
           32 clutch, 33 gear (0 = neutral, 10 = reverse), 65 = number of gears.
"""
import json
import math
import os
import socket
import struct
import threading
import time

RAD_PER_SEC_TO_RPM = 60.0 / (2.0 * math.pi)
STALE_SECONDS = 1.0                    # no packet for this long and the game counts as not sending


class Reading:
    """`shift` is the game's own shift-light state when it has one (True/False), else None. `car` names the car when the game says."""
    __slots__ = ('rpm', 'max_rpm', 'idle_rpm', 'gear', 'speed', 'game', 'shift', 'car')

    def __init__(self, rpm, max_rpm, idle_rpm=0.0, gear=0, speed=0.0, game='', shift=None, car=''):
        self.rpm, self.max_rpm, self.idle_rpm, self.gear, self.speed, self.game = rpm, max_rpm, idle_rpm, gear, speed, game
        self.shift, self.car = shift, car

    def fraction(self):
        """Where the engine is between idle and the rev limit, 0..1."""
        span = self.max_rpm - self.idle_rpm
        if span <= 0:
            return 0.0
        return max(0.0, min(1.0, (self.rpm - self.idle_rpm) / span))

    def __repr__(self):
        return f'Reading({self.game} {self.rpm:.0f}/{self.max_rpm:.0f} rpm, gear {self.gear})'


def rev_level(reading, start=0.70):
    """The value for the wheel's rev lights (0..1): nothing until the engine is `start` of the way up its range, then rising to
    full at the limiter, so the lights only tell the driver something near the top of the revs."""
    if reading is None:
        return 0.0
    if reading.shift:                                  # the game itself says "shift now": every light
        return 1.0
    return max(0.0, min(1.0, (reading.fraction() - start) / (1.0 - start)))


# ---------------------------------------------------------------------------------------------- decoders
F1_2013_PORT = 20777
F1_2013_FLOATS = 66


def _gear(value):
    """Codemasters gears: 0 neutral, 1..8 forward, 10 reverse (seen in the capture while reversing). Returned as -1 for reverse."""
    gear = int(round(value))
    return -1 if gear == 10 else gear


def decode_f1_2013(data):
    """Codemasters F1 2012/2013 'extradata 3' packet. None unless it is exactly the full 264-byte packet."""
    if len(data) != F1_2013_FLOATS * 4:
        return None
    f = struct.unpack('<%df' % F1_2013_FLOATS, data)
    max_rpm = f[63] * RAD_PER_SEC_TO_RPM
    if not (max_rpm > 1000.0) or any(v != v for v in (f[37], f[64], f[33])):       # no sane limit: not this game's packet
        return None
    return Reading(f[37] * RAD_PER_SEC_TO_RPM, max_rpm, f[64] * RAD_PER_SEC_TO_RPM, _gear(f[33]), f[7], 'F1 2013')


LFS_PORT = 30000
LFS_SIZES = (92, 96)


def decode_outgauge(data):
    """Live for Speed OutGauge (BeamNG uses the same layout). The rev limit is not in the packet: max_rpm is 0 here and filled in by LearnedRange."""
    if len(data) not in LFS_SIZES:
        return None
    (_time, car, _flags, gear, _plid, speed, rpm, _turbo, _eng, _fuel, _oilp, _oilt,
     _dash, show, _throttle, _brake, _clutch, _d1, _d2) = struct.unpack('<I4sHBBfffffffIIfff16s16s', data[:92])
    if not (rpm == rpm) or rpm < 0 or rpm > 60000 or gear > 14:        # not a believable engine: not this game's packet
        return None
    return Reading(rpm, 0.0, 0.0, -1 if gear == 0 else gear - 1, speed, 'Live for Speed', bool(show & 1),
                   car.split(b'\x00')[0].decode('ascii', 'replace'))


class LearnedRange:
    """Rev range for games that do not send one: the highest and lowest revs seen with each car, kept between sessions.
    Until a car has been revved out the defaults below stand in, and the game's own shift light (if it has one) still lights every LED."""
    DEFAULT_MAX = 6500.0
    DEFAULT_IDLE = 1000.0

    def __init__(self, path=None):
        self.path, self.cars, self.dirty, self._saved_at = path, {}, False, 0.0
        try:
            with open(path, encoding='utf-8') as handle:
                stored = json.load(handle)
            if isinstance(stored, dict):
                self.cars = {k: v for k, v in stored.items() if isinstance(v, dict)}
        except (OSError, ValueError, TypeError):
            pass

    def fill(self, reading, now=0.0):
        """Fills in max_rpm/idle_rpm of a reading that has none, learning from it. Returns the reading."""
        if reading.max_rpm > 0:
            return reading
        key = reading.car or reading.game
        entry = self.cars.setdefault(key, {})
        if reading.rpm > entry.get('max', 0) + 1:
            entry['max'] = reading.rpm
            self.dirty = True
        if reading.rpm >= 300 and (reading.rpm < entry.get('idle', 1e9) - 1):
            entry['idle'] = reading.rpm
            self.dirty = True
        reading.max_rpm = max(entry.get('max', 0), self.DEFAULT_MAX)
        reading.idle_rpm = min(entry.get('idle', self.DEFAULT_IDLE), self.DEFAULT_IDLE)
        if self.dirty and now - self._saved_at > 5:
            self.save(now)
        return reading

    def save(self, now=0.0):
        self._saved_at = now
        if not self.path or not self.dirty:
            return
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            with open(self.path, 'w', encoding='utf-8') as handle:
                json.dump(self.cars, handle, indent=1)
            self.dirty = False
        except OSError:
            pass                                     # a read-only profile just means nothing is remembered


def default_range_path():
    import paths
    return paths.data_dir('rev-limits.json')


DECODERS = {'f1_2013': (F1_2013_PORT, decode_f1_2013), 'lfs': (LFS_PORT, decode_outgauge)}
LABELS = {'f1_2013': 'F1 2013', 'lfs': 'Live for Speed'}


# ---------------------------------------------------------------------------------------------- listening
class Listener:
    """Receives a game's UDP packets on a background thread and keeps the newest decoded reading."""

    def __init__(self, game='f1_2013', port=None, clock=time.monotonic, learned=None):
        default_port, self._decode = DECODERS[game]
        self.game, self._learned = game, learned
        self.port = port or default_port
        self._clock = clock
        self._lock = threading.Lock()
        self._reading = None
        self._at = 0.0
        self.packets = 0
        self.error = ''
        self._stop = False
        self._thread = threading.Thread(target=self._run, name='airstint-telemetry', daemon=True)
        self._thread.start()

    def snapshot(self):
        """(Reading, time it arrived) for the newest fresh reading, else (None, 0)."""
        with self._lock:
            if self._reading is not None and self._clock() - self._at <= STALE_SECONDS:
                return self._reading, self._at
        return None, 0.0

    def latest(self):
        """The newest Reading, or None when nothing has arrived lately."""
        return self.snapshot()[0]

    def close(self):
        self._stop = True
        if self._learned is not None:
            self._learned.save(self._clock())

    def _run(self):
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind(('127.0.0.1', self.port))
            sock.settimeout(0.5)
        except OSError as error:
            self.error = f'could not listen on port {self.port} ({error.__class__.__name__})'
            return
        with sock:
            while not self._stop:
                try:
                    data, _ = sock.recvfrom(4096)
                except socket.timeout:
                    continue
                except OSError:
                    return
                reading = self._decode(data)
                if reading is not None:
                    if self._learned is not None:
                        reading = self._learned.fill(reading, self._clock())
                    with self._lock:
                        self._reading, self._at = reading, self._clock()
                        self.packets += 1


class AutoListener:
    """Listens for every supported game at once, so one switch works whichever game is running. The newest fresh reading wins."""

    def __init__(self, games=None, learned_path=None, clock=time.monotonic):
        learned = LearnedRange(learned_path if learned_path is not None else default_range_path())
        self.listeners = [Listener(game, clock=clock, learned=learned) for game in (games or tuple(DECODERS))]
        self.learned = learned

    @property
    def port(self):
        return ', '.join(f'{LABELS.get(l.game, l.game)} on {l.port}' for l in self.listeners)

    @property
    def error(self):
        """Only an error if no game at all can be listened for (one busy port must not hide the other game)."""
        errors = [l.error for l in self.listeners]
        return '; '.join(e for e in errors if e) if all(errors) else ''

    def latest(self):
        best, newest = None, -1.0
        for listener in self.listeners:
            reading, at = listener.snapshot()
            if reading is not None and at > newest:
                best, newest = reading, at
        return best

    def close(self):
        for listener in self.listeners:
            listener.close()
