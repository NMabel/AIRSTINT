"""The headset panel's browser process: an Edge WebView2 window, placed off-screen, whose page is streamed to the bridge as JPEG frames.

Run as its own process by the bridge (web_panel.py): `python web_panel_host.py <url>`. The page is shown in a real window at 1920 x 1080, moved
to x=-3000 so nothing shows on the desktop (a hidden window does not draw, so it must be a real one). Its pictures leave on stdout as protocol
frames (panel_protocol.py); commands come in on stdin, one JSON object per line. Nothing else is ever printed to stdout.

The browser's own screencast (Page.startScreencast) is used for the pictures: it only sends a frame when the page repainted, and each frame is
acknowledged so the browser keeps sending. Every CoreWebView2 call runs on the UI thread (window.native.Invoke).
"""
import base64
import json
import sys
import threading
import time

import panel_protocol as protocol

WINDOW_X, WINDOW_Y = -3000, 0
SCREENCAST_QUALITY = 80


# ------------------------------------------------------------------------------------------------- pure helpers
def frame_due(now, last_sent, fps):
    """True when a frame may be sent now: nothing sent yet, or at least 1/fps seconds since the last one sent."""
    if last_sent is None:
        return True
    return (now - last_sent) >= 0.85 / fps          # a little early is fine: frames arrive on a 60 Hz beat, and a strict 1/fps drops every other one


def mouse_event_params(cmd, pressed=False):
    """The params for Input.dispatchMouseEvent from a 'mouse' command (x and y are fractions of the 1920 x 1080 page)."""
    kinds = {'move': 'mouseMoved', 'down': 'mousePressed', 'up': 'mouseReleased'}
    return {
        'type': kinds[cmd['type']],
        'x': cmd['x'] * protocol.PAGE_SIZE[0],
        'y': cmd['y'] * protocol.PAGE_SIZE[1],
        'button': 'left' if cmd['type'] != 'move' else 'none',
        'buttons': 1 if cmd['type'] == 'down' or (cmd['type'] == 'move' and pressed) else 0,
        'clickCount': 0 if cmd['type'] == 'move' else 1,
    }


def screencast_params():
    return {'format': 'jpeg', 'quality': SCREENCAST_QUALITY, 'maxWidth': protocol.PAGE_SIZE[0], 'maxHeight': protocol.PAGE_SIZE[1], 'everyNthFrame': 1}


# ------------------------------------------------------------------------------------------------- the host
class Host:
    def __init__(self, url, out):
        self.url = url
        self.out = out                          # the real stdout's binary stream: only protocol bytes go here
        self.out_lock = threading.Lock()
        self.window = None
        self.receiver = None
        self.capturing = True
        self.fps = float(protocol.FPS_CEILING)
        self.last_sent = None
        self.setup_done = False                 # the page is up and the screencast is set: before that, commands are only remembered
        self.mouse_pressed = False
        self.lock = threading.Lock()            # guards capturing, fps, last_sent, setup_done

    # -- stdout
    def _write(self, data):
        with self.out_lock:
            self.out.write(data)
            self.out.flush()

    def send_event(self, **fields):
        self._write(protocol.encode_event(**fields))

    # -- the UI thread
    def on_ui(self, fn):
        from System import Action
        self.window.native.Invoke(Action(fn))

    def _core(self):
        return self.window.native.webview.CoreWebView2

    def _call(self, method, params):
        self._core().CallDevToolsProtocolMethodAsync(method, json.dumps(params))

    def on_loaded(self, *_):
        try:
            self.on_ui(self._setup_screencast)
        except Exception as error:
            self.send_event(event='error', text=f'{type(error).__name__}: {error}')

    def _setup_screencast(self):
        from System import EventHandler
        from Microsoft.Web.WebView2.Core import CoreWebView2DevToolsProtocolEventReceivedEventArgs
        self.receiver = self._core().GetDevToolsProtocolEventReceiver('Page.screencastFrame')
        self.receiver.DevToolsProtocolEventReceived += EventHandler[CoreWebView2DevToolsProtocolEventReceivedEventArgs](self._on_frame)
        self._call('Emulation.setDeviceMetricsOverride', {'width': protocol.PAGE_SIZE[0], 'height': protocol.PAGE_SIZE[1], 'deviceScaleFactor': 1, 'mobile': False})   # exactly 1920 x 1080, whatever the window frame takes
        self._call('Page.startScreencast', screencast_params())
        self._finish_setup()
        self.send_event(event='ready')

    def _finish_setup(self):
        """From here on commands act at once. What the bridge asked for while the page was still starting (it asks within a second, the page takes
        a few) was only remembered: if it wanted capture off, switch the screencast off now."""
        with self.lock:
            self.setup_done = True
            wanted = self.capturing
        if not wanted:
            self._call('Page.stopScreencast', {})

    def _on_frame(self, _sender, args):
        try:
            data = json.loads(args.ParameterObjectAsJson)
            self._call('Page.screencastFrameAck', {'sessionId': data['sessionId']})       # every frame is acked, sent or dropped
            with self.lock:
                if not self.capturing:
                    return
                now = time.monotonic()
                if not frame_due(now, self.last_sent, self.fps):
                    return
                self.last_sent = now
            jpeg = base64.b64decode(data['data'])
            self._write(protocol.encode(protocol.KIND_FRAME, jpeg))
        except Exception as error:
            self.send_event(event='error', text=f'frame: {type(error).__name__}: {error}')

    def _set_capture(self, on):
        if on:
            self._call('Page.startScreencast', screencast_params())
        else:
            self._call('Page.stopScreencast', {})

    def _mouse(self, cmd):
        if cmd['type'] == 'down':
            self.mouse_pressed = True
        elif cmd['type'] == 'up':
            self.mouse_pressed = False
        self._call('Input.dispatchMouseEvent', mouse_event_params(cmd, self.mouse_pressed))

    # -- commands from stdin
    def handle(self, cmd):
        name = cmd['cmd']
        if name == 'capture':
            with self.lock:
                self.capturing = cmd['on']
                self.fps = cmd['fps']
                self.last_sent = None
                up = self.setup_done
            if up:
                self.on_ui(lambda: self._set_capture(cmd['on']))
        elif name == 'mouse':
            if self.setup_done:
                self.on_ui(lambda: self._mouse(cmd))
        elif name == 'quit':
            self.window.destroy()

    def read_commands(self):
        try:
            for line in sys.stdin.buffer:
                cmd = protocol.parse_command(line)
                if cmd is not None:
                    try:
                        self.handle(cmd)
                    except Exception as error:          # one bad command must never take the panel down
                        self.send_event(event='error', text=f'command {cmd.get("cmd")}: {type(error).__name__}: {error}')
                    if cmd['cmd'] == 'quit':
                        return
        except Exception as error:
            self.send_event(event='error', text=f'stdin: {type(error).__name__}: {error}')
        try:
            self.window.destroy()                  # quit, or the bridge closed stdin
        except Exception:
            pass


def main(url):
    out = sys.stdout.buffer
    sys.stdout = sys.stderr                        # any stray print goes to stderr, never into the frame stream
    host = Host(url, out)
    try:
        import webview
        marker = '&' if '?' in url else '?'
        host.window = webview.create_window('AIRSTINT panel', f'{url}{marker}vr=1', width=protocol.PAGE_SIZE[0], height=protocol.PAGE_SIZE[1],
                                            x=WINDOW_X, y=WINDOW_Y, background_color='#050607')
        host.window.events.loaded += host.on_loaded
        threading.Thread(target=host.read_commands, daemon=True).start()
        webview.start(gui='edgechromium', private_mode=True)
    except Exception as error:
        host.send_event(event='error', text=f'{type(error).__name__}: {error}')
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1]))
