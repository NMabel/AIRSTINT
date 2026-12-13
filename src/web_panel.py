"""The bridge's side of the headset panel: spawns web_panel_host.py, reads its frames and events, and sends it commands.

The wire format and the capture rules live in panel_protocol.py; this module only owns the process and the threads.
"""
import io
import json
import os
import subprocess
import sys
import threading

import panel_protocol as protocol

HOST_SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'web_panel_host.py')
CREATE_NO_WINDOW = getattr(subprocess, 'CREATE_NO_WINDOW', 0x08000000)
QUIT_WAIT_SECONDS = 1.0


def default_command(url):
    if getattr(sys, 'frozen', False):
        return [sys.executable, '--webpanel', url]
    return [sys.executable, HOST_SCRIPT, url]


class WebPanel:
    def __init__(self, url, command=None):
        self._url = url
        self._command = list(command) if command else None
        self._lock = threading.Lock()
        self._write_lock = threading.Lock()
        self._gate = protocol.CaptureGate()
        self._proc = None
        self._thread = None
        self._alive = False
        self._ready = False
        self._last_error = None
        self._frame_bytes = None
        self._frame_count = 0
        self._decoded = (0, None)            # (counter, PIL image) of the newest frame, decoded once

    # -- state -------------------------------------------------------------

    @property
    def alive(self):
        with self._lock:
            return self._alive

    @property
    def ready(self):
        with self._lock:
            return self._ready

    @property
    def last_error(self):
        with self._lock:
            return self._last_error

    # -- process -----------------------------------------------------------

    def start(self):
        command = self._command or default_command(self._url)
        kwargs = {}
        if sys.platform == 'win32':
            kwargs['creationflags'] = CREATE_NO_WINDOW
        proc = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL, **kwargs)
        with self._lock:
            self._proc = proc
            self._alive = True
        self._thread = threading.Thread(target=self._read_loop, args=(proc,), daemon=True)
        self._thread.start()

    def _read_loop(self, proc):
        try:
            while True:
                message = protocol.read_message(proc.stdout)
                if message is None:
                    break
                kind, payload = message
                if kind == protocol.KIND_FRAME:
                    with self._lock:
                        self._frame_count += 1
                        self._frame_bytes = payload
                elif kind == protocol.KIND_EVENT:
                    self._on_event(payload)
        except (protocol.ProtocolError, OSError, ValueError):
            pass
        finally:
            with self._lock:
                if self._proc is proc:
                    self._alive = False

    def _on_event(self, payload):
        try:
            event = json.loads(payload.decode('utf-8'))
        except (ValueError, UnicodeDecodeError):
            return
        if not isinstance(event, dict):
            return
        with self._lock:
            if event.get('event') == 'ready':
                self._ready = True
            elif event.get('event') == 'error':
                self._last_error = str(event.get('text', ''))

    def _send(self, data):
        with self._lock:
            proc = self._proc
            alive = self._alive
        if not alive or proc is None:
            return False
        try:
            with self._write_lock:
                proc.stdin.write(data)
                proc.stdin.flush()
            return True
        except (BrokenPipeError, OSError, ValueError):
            with self._lock:
                self._alive = False
            return False

    # -- frames ------------------------------------------------------------

    def latest_frame(self):
        """(counter, PIL RGBA image) for the newest frame, or (counter, None) before the first one.
        The JPEG is decoded here, on the caller's thread, and only once per counter."""
        with self._lock:
            counter, data = self._frame_count, self._frame_bytes
            cached_counter, cached_image = self._decoded
        if data is None:
            return counter, None
        if cached_counter == counter:
            return counter, cached_image
        from PIL import Image
        image = Image.open(io.BytesIO(data)).convert('RGBA')
        with self._lock:
            if counter >= self._decoded[0]:
                self._decoded = (counter, image)
        return counter, image

    # -- commands ----------------------------------------------------------

    def update(self, dashboard_open, panel_visible, hmd_hz):
        line = self._gate.update(dashboard_open, panel_visible, hmd_hz)
        if line is not None:
            self._send(line)

    def mouse(self, kind, x, y):
        if not self.alive:
            return
        self._send(protocol.command('mouse', type=kind, x=x, y=y))

    def restart(self):
        """Forget the sent capture state; respawn the host if it died. Returns alive."""
        self._gate.reset()
        if not self.alive:
            self._reap()
            with self._lock:
                self._ready = False
            self.start()
        return self.alive

    def close(self):
        with self._lock:
            proc = self._proc
            self._proc = None
            self._alive = False
        if proc is None:
            return
        try:
            with self._write_lock:
                proc.stdin.write(protocol.command('quit'))
                proc.stdin.flush()
        except (BrokenPipeError, OSError, ValueError):
            pass
        try:
            proc.wait(timeout=QUIT_WAIT_SECONDS)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
        self._close_pipes(proc)

    def _reap(self):
        with self._lock:
            proc = self._proc
        if proc is None:
            return
        if proc.poll() is None:
            proc.kill()
            proc.wait()
        self._close_pipes(proc)

    @staticmethod
    def _close_pipes(proc):
        for pipe in (proc.stdin, proc.stdout):
            try:
                if pipe is not None:
                    pipe.close()
            except OSError:
                pass
