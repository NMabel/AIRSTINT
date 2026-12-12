"""Local, best-effort telemetry for the prototype monitor."""
import collections
import json
import select
import socket
import threading
import time

def encode(token, **values):
    return json.dumps({'token':token, **values}, separators=(',',':'), allow_nan=False).encode('utf-8')

def read_latest(sock, token):
    latest = None
    while True:
        try:
            data, address = sock.recvfrom(8192)
        except BlockingIOError:
            break
        except OSError:
            break
        try:
            item = json.loads(data.decode('utf-8'))
            if address[0] == '127.0.0.1' and isinstance(item, dict) and item.get('token') == token:
                latest = item
        except (UnicodeError, ValueError):
            continue
    return latest

class TelemetryHub:
    """Reads the monitor socket for two kinds of packet: the full state (a few times a second) and the small,
    fast `live` packet (steering angle, throttle, brake) that keeps the desktop panel moving at frame rate.

    Whoever drains the socket first sees both, so drain() keeps the newest of each and take_full() hands the
    full state to the launcher's slower poll without losing it."""

    def __init__(self, sock, token, clock=time.monotonic):
        self.sock, self.token, self.clock = sock, token, clock
        self.full = None
        self.live, self.live_at = None, -1e9
        self.levels, self.levels_at = None, -1e9
        self.pressed, self.pressed_at = (), -1e9
        self.cond = threading.Condition()                 # everything below is touched under this, so a reading thread can run beside the window's own
        self.samples = collections.deque(maxlen=4096)     # every live frame, in order: (time, angle, throttle, brake, button mask, game steering, game throttle, game brake)
        self.seq = 0                                      # how many samples there have been; samples_since() hands out the ones after a number
        self.edges = []                                   # inputs that came on, in order, until take_edges() hands them over (press to bind)
        self._thread = None

    def drain(self):
        if self._thread is not None:                      # the reading thread is already keeping everything up to date
            return
        self._drain()

    def _drain(self):
        while True:
            try:
                data, address = self.sock.recvfrom(8192)
            except (BlockingIOError, OSError):
                break
            try:
                item = json.loads(data.decode('utf-8'))
            except (UnicodeError, ValueError):
                continue
            if address[0] != '127.0.0.1' or not isinstance(item, dict) or item.get('token') != self.token:
                continue
            with self.cond:
                self._take(item)
                self.cond.notify_all()

    def _take(self, item):
        if 'live' in item:
            try:
                angle, throttle, brake = (float(v) for v in item['live'])
            except (TypeError, ValueError):
                return
            self.live, self.live_at = (angle, throttle, brake), self.clock()
            mask = 0
            pressed = item.get('pressed')
            if isinstance(pressed, list) and len(pressed) <= 32 and all(isinstance(n, int) and not isinstance(n, bool) and 1 <= n <= 32 for n in pressed):
                self.pressed, self.pressed_at = tuple(sorted(set(pressed))), self.clock()
                for n in self.pressed:
                    mask |= 1 << (n - 1)
            edges = item.get('edges')
            if isinstance(edges, list):
                self.edges.extend(e for e in edges[:40] if isinstance(e, str) and len(e) <= 40)
                del self.edges[:-200]
            levels = item.get('levels')
            if isinstance(levels, list) and len(levels) == 28 and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in levels):
                self.levels, self.levels_at = tuple(float(v) for v in levels), self.clock()
            game = item.get('game')
            try:
                steer, g_throttle, g_brake = (float(v) for v in game) if isinstance(game, list) and len(game) == 3 else (0.0, throttle, brake)
                stamp = float(item['ts']) if isinstance(item.get('ts'), (int, float)) and not isinstance(item.get('ts'), bool) else time.time()
            except (TypeError, ValueError):
                return
            self.samples.append((stamp, angle, throttle, brake, mask, steer, g_throttle, g_brake))
            self.seq += 1
        else:
            self.full = item

    def start_thread(self):
        """Reads the socket on a thread of its own, so every frame the wheel sends is kept with its own time instead of only the newest one per window tick."""
        if self._thread is not None:
            return
        self._thread = threading.Thread(target=self._read_forever, name='airstint-telemetry', daemon=True)
        self._thread.start()

    def _read_forever(self):
        while True:
            try:
                ready, _, _ = select.select([self.sock], [], [], .05)
            except (OSError, ValueError):
                return                                    # the socket was closed
            if ready:
                self._drain()

    def samples_since(self, seq):
        """(newest number, the samples after `seq`): all of them while the reader keeps up, the most recent ones otherwise."""
        with self.cond:
            fresh = self.seq - seq
            if fresh <= 0:
                return self.seq, []
            return self.seq, list(self.samples)[-min(fresh, len(self.samples)):]

    def take_full(self):
        self.drain()
        with self.cond:
            full, self.full = self.full, None
        return full

    def take_edges(self):
        """The inputs that came on since the last call, in the order they did."""
        self.drain()
        with self.cond:
            edges, self.edges = self.edges, []
        return edges

    def level_values(self, max_age=.5):
        """The newest touch and press levels (see input_router.live_levels), or None when they are stale or the controls are on the older binding."""
        self.drain()
        if self.levels is not None and self.clock() - self.levels_at <= max_age:
            return self.levels
        return None

    def pressed_buttons(self, max_age=.5):
        """The wheel button numbers (1-32) the game is being sent, from the newest live packet; empty when stale."""
        self.drain()
        return self.pressed if self.clock() - self.pressed_at <= max_age else ()

    def live_values(self, max_age=.5):
        """(angle, throttle, brake) from the newest live packet, or None when it is stale or missing."""
        self.drain()
        if self.live is not None and self.clock() - self.live_at <= max_age:
            return self.live
        return None


def send(sock, port, token, **values):
    try:
        sock.sendto(encode(token, **values), ('127.0.0.1', port))
    except (OSError, ValueError, TypeError):
        pass  # Monitoring must never interfere with the control loop.
