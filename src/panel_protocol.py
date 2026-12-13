"""The wire between the headset panel's browser process (web_panel_host.py) and the bridge (web_panel.py).

Host -> bridge, on the host's stdout, as frames:   b'AP' + kind (1 byte) + length (4 bytes, big endian) + payload
    KIND_FRAME: a JPEG of the page (1920 x 1080)      KIND_EVENT: UTF-8 JSON, e.g. {"event": "ready"} or {"event": "error", "text": "..."}
Bridge -> host, on the host's stdin, one JSON object per line:
    {"cmd": "capture", "on": true, "fps": 60}          start or stop sending frames (stopping costs nothing; the page stays loaded)
    {"cmd": "mouse", "type": "move" | "down" | "up", "x": 0..1, "y": 0..1}      the laser, as a fraction of the page (0, 0 is top left)
    {"cmd": "quit"}

The three rules for what the panel costs (see capture_wanted and capture_fps): frames only flow while the SteamVR dashboard is open,
only when the page repainted (the host uses the browser's own screencast, which is change-driven), and never faster than min(headset Hz, 60).
"""
import json
import struct

MAGIC = b'AP'
KIND_FRAME, KIND_EVENT = 1, 2
HEADER = struct.Struct('>2sBI')
MAX_PAYLOAD = 16 * 1024 * 1024
PAGE_SIZE = (1920, 1080)
FPS_CEILING = 60
MOUSE_TYPES = ('move', 'down', 'up')


class ProtocolError(ValueError):
    pass


def encode(kind, payload):
    if kind not in (KIND_FRAME, KIND_EVENT):
        raise ProtocolError(f'unknown kind {kind}')
    if len(payload) > MAX_PAYLOAD:
        raise ProtocolError('payload too large')
    return HEADER.pack(MAGIC, kind, len(payload)) + bytes(payload)


def encode_event(**fields):
    return encode(KIND_EVENT, json.dumps(fields, separators=(',', ':')).encode('utf-8'))


def read_message(stream):
    """(kind, payload) read from a binary stream, or None at the end of the stream. A damaged header raises ProtocolError."""
    head = _read_exactly(stream, HEADER.size)
    if head is None:
        return None
    magic, kind, length = HEADER.unpack(head)
    if magic != MAGIC or kind not in (KIND_FRAME, KIND_EVENT) or length > MAX_PAYLOAD:
        raise ProtocolError('bad frame header')
    payload = _read_exactly(stream, length) if length else b''
    if payload is None:
        return None
    return kind, payload


def _read_exactly(stream, count):
    chunks, left = [], count
    while left:
        chunk = stream.read(left)
        if not chunk:
            return None
        chunks.append(chunk)
        left -= len(chunk)
    return b''.join(chunks)


def command(cmd, **fields):
    """One command line (bytes, newline ended) for the host."""
    return (json.dumps({'cmd': cmd, **fields}, separators=(',', ':')) + '\n').encode('utf-8')


def parse_command(line):
    """The command dict from one line, or None when the line is not a usable command (the host ignores those)."""
    try:
        data = json.loads(line)
    except (ValueError, TypeError):
        return None
    if not isinstance(data, dict):
        return None
    cmd = data.get('cmd')
    if cmd == 'capture':
        fps = data.get('fps', FPS_CEILING)
        if isinstance(data.get('on'), bool) and isinstance(fps, (int, float)) and not isinstance(fps, bool) and fps > 0:
            return {'cmd': 'capture', 'on': data['on'], 'fps': min(float(fps), FPS_CEILING)}
    elif cmd == 'mouse':
        x, y = data.get('x'), data.get('y')
        if data.get('type') in MOUSE_TYPES and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in (x, y)):
            return {'cmd': 'mouse', 'type': data['type'], 'x': min(1.0, max(0.0, float(x))), 'y': min(1.0, max(0.0, float(y)))}
    elif cmd == 'quit':
        return {'cmd': 'quit'}
    return None


def capture_fps(hmd_hz):
    """Rule 3: never faster than the headset, never faster than 60 (what the browser can deliver). Unknown Hz counts as 60."""
    try:
        hz = float(hmd_hz)
    except (TypeError, ValueError):
        return float(FPS_CEILING)
    return min(hz, float(FPS_CEILING)) if hz > 0 else float(FPS_CEILING)


def capture_wanted(dashboard_open, panel_visible):
    """Rule 1: frames are wanted only while the SteamVR dashboard is open or our panel is showing."""
    return bool(dashboard_open or panel_visible)


class CaptureGate:
    """Turns the per-loop facts (dashboard open? headset Hz?) into the few commands the host needs: one when something changes, none otherwise."""

    def __init__(self):
        self._sent = None

    def update(self, dashboard_open, panel_visible, hmd_hz):
        """The command line to send now (bytes), or None when the host already has this state."""
        want = (capture_wanted(dashboard_open, panel_visible), capture_fps(hmd_hz))
        if want == self._sent:
            return None
        self._sent = want
        return command('capture', on=want[0], fps=want[1])

    def reset(self):
        """Forget what was sent (the host restarted): the next update sends the state again."""
        self._sent = None
