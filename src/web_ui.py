"""The web window: the desktop window drawn by a browser engine (Edge WebView2) instead of Tk and Pillow.

The Python app stays the brain. This module turns the app's panel model into a small JSON state (snapshot), serves the page in web/ and
that state to it (server-sent events), and takes clicks back as the same action strings the panel already uses. The window itself is a
separate process (web_window.py, started with `--webview <url>`), because Tk owns the main thread of the launcher.

Safety: the server listens on 127.0.0.1 only, every path starts with a random token, and the Host header must be this machine, so a
web page in some other browser tab cannot press keys in AIRSTINT.
"""
import json
import queue
import re
import secrets
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import drive_state
import panel_ui
import ui_shared

TICK_MS = 40                                       # how often the launcher hands the page a fresh state
MAX_ACTION = 200
EXTRA_ACTIONS = {'start', 'stop', 'stop_all', 'open_tester', 'open_kofi', 'diag_copy', 'diag_issue', 'check', 'log', 'joy', 'model', 'model_clear', 'profile_import', 'profile_export', 'welcome_open',
                 'welcome_finish'}                 # desktop commands the page may press besides the panel's own actions
SERVICE_ACTIONS = {'svc:' + op for op in ('start', 'stop', 'restart', 'allow', 'auto', 'follow')}   # the wheel service card on Settings
TYPES = {'.html': 'text/html; charset=utf-8', '.css': 'text/css; charset=utf-8', '.js': 'text/javascript; charset=utf-8',
         '.woff2': 'font/woff2', '.png': 'image/png', '.svg': 'image/svg+xml', '.json': 'application/json'}
NAME = re.compile(r'^[A-Za-z0-9._-]+$')


def resource_dir():
    """Where the page and the fonts live: beside the code, or inside the one-file exe."""
    return Path(getattr(sys, '_MEIPASS', None) or Path(__file__).resolve().parent.parent)


PATH_ACTIONS = (panel_ui.MODEL_FILE_PREFIX, panel_ui.PROFILE_FILE_PREFIX)    # carry a file path: only the app's own file pickers may make those


def valid_action(action):
    return (isinstance(action, str) and 0 < len(action) <= MAX_ACTION and not action.startswith(PATH_ACTIONS)
            and (action in EXTRA_ACTIONS or action in SERVICE_ACTIONS or action in panel_ui.COMMANDS or panel_ui.is_ui_action(action) or panel_ui.is_valid_action(action)))


def snapshot(model, assets=None):
    """Everything the Drive page shows, from the same panel model the Tk windows draw (so both always agree)."""
    import controls
    model = drive_state.previewed(model)
    tone, eyebrow, title, sub = drive_state.hero_state(model)
    if title == 'Output live' and sub.startswith('Game output is off'):
        title, sub = 'Controls live', 'Game output is off (Settings > Game output). Everything here still works.'
    s = model['s']
    half = max(1., float(s['steering_range']))
    angle = ui_shared.shown_angle(model)
    held = bool(ui_shared.neutral_state(model)) or not model.get('run')
    hands = max(-1., min(1., angle / half))
    throttle, brake = (max(0., min(1., float(model.get(k) or 0))) for k in ('throttle', 'brake'))
    lights = dict(drive_state.status_items(model))
    out_name = next(name for name, _ in drive_state.status_items(model)[2:3])
    key, _low, _high, _step, count = panel_ui.meter_info('vib')
    store = s.get('input_profiles') or {}
    profile = 'Profile'
    try:
        import assign_page
        import input_map
        profile = str(assign_page.active(store or input_map.new_store(None))['name'])
    except Exception:
        pass
    state = {
        'run': bool(model.get('run')), 'paused': bool(model.get('paused')),
        'hero': {'tone': tone, 'eyebrow': eyebrow, 'title': title, 'sub': sub},
        'angle': round(angle, 2), 'half': half, 'lock': round(2 * half), 'deadzone': round(float(s['deadzone']) * 100),
        'curve': {'linear': 'Linear', 'soft': 'Soft centre', 'sharp': 'Sharp', 'custom': 'Custom'}.get(s.get('steer_curve', 'linear'), 'Linear'),
        'throttle': round(throttle, 3), 'brake': round(brake, 3), 'swap': bool(s.get('swap_pedals')),
        'game': {'held': held, 'steer': 0. if held else round(controls.response(hands, float(s['deadzone']), s.get('steer_curve', 'linear'), s.get('curve_points')), 3),
                 'throttle': 0. if held else round(throttle, 3), 'brake': 0. if held else round(brake, 3)},
        'buttons': {'used': sorted(drive_state.numbers_in_use(model)), 'pressed': sorted(int(n) for n in (model.get('game_buttons') or ()))},
        'tele': {'l': lights.get('L'), 'r': lights.get('R'), 'out': lights.get(out_name), 'out_name': out_name, 'forces': lights.get('Forces')},
        'quick': {'wheel_visible': bool(s.get('wheel_visible', True)), 'mode': s.get('mode', 'hold'),
                  'vib': {'lit': panel_ui.meter_lit('vib', s[key]), 'count': count}},
        'profile': profile,
    }
    if assets is not None:
        import web_views
        state.update(web_views.build(model, assets))
    return state


class WebUi:
    def __init__(self, web_dir=None, fonts_dir=None, brand_dir=None):
        root = resource_dir()
        self.dirs = {'': Path(web_dir or root / 'web'), 'vendor': Path(web_dir or root / 'web') / 'vendor', 'fonts': Path(fonts_dir or root / 'assets' / 'fonts'),
                     'brand': Path(brand_dir or root / 'assets' / 'branding' / 'airstint')}
        self.token = secrets.token_urlsafe(16)
        self.cond = threading.Condition()
        self.latest, self.version, self.stopping = b'null', 0, False
        self.actions = queue.Queue()
        self.assets = {}                                  # name -> (key, png bytes): pictures the pages ask for (img/<name>)
        self.intro_on = lambda: True                      # False when the start-up animation is switched off in Settings
        self.model_path = lambda: ''                     # where the wheel model file is, for the 3D view (model.glb)
        self.hub = None                                   # the telemetry hub whose frames /api/live streams
        self.server = None
        self.port = 0

    # the launcher side ------------------------------------------------------------------------------------------
    def push(self, state):
        data = json.dumps(state, separators=(',', ':')).encode('utf-8')
        with self.cond:
            if data != self.latest:
                self.latest, self.version = data, self.version + 1
                self.cond.notify_all()

    def drain_actions(self, limit=20):
        found = []
        while len(found) < limit:
            try:
                found.append(self.actions.get_nowait())
            except queue.Empty:
                break
        return found

    @property
    def url(self):
        return f'http://127.0.0.1:{self.port}/t/{self.token}/'

    def start(self):
        ui = self

        class Handler(_Handler):
            owner = ui
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        self.server.daemon_threads = True
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, name='airstint-web', daemon=True).start()
        return self.url

    def stop(self):
        with self.cond:
            self.stopping = True
            self.cond.notify_all()
        if self.server is not None:
            self.server.shutdown()
            self.server.server_close()


class _Handler(BaseHTTPRequestHandler):
    owner = None
    server_version = 'AIRSTINT'
    protocol_version = 'HTTP/1.1'

    def log_message(self, *args):
        pass

    def handle(self):
        try:
            super().handle()
        except OSError:                              # the window closed, or a connection was dropped: nothing to report
            pass

    def _route(self):
        """The part of the path after the token, or None when the request is not for this window."""
        o = self.owner
        host = (self.headers.get('Host') or '').lower()
        if host not in (f'127.0.0.1:{o.port}', f'localhost:{o.port}'):
            return None
        prefix = f'/t/{o.token}/'
        path = self.path.split('?', 1)[0]
        self.query = self.path.partition('?')[2]
        if path == prefix[:-1]:
            return ''
        return path[len(prefix):] if path.startswith(prefix) else None

    def _send(self, code, body=b'', ctype='text/plain; charset=utf-8'):
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        route = self._route()
        if route is None:
            return self._send(404)
        if route == 'api/events':
            return self._events()
        if route == 'api/live':
            return self._live()
        if route == 'api/state':
            return self._send(200, self.owner.latest, TYPES['.json'])
        if route == 'api/palette':
            import web_views
            return self._send(200, json.dumps(web_views.palette_entries()).encode('utf-8'), TYPES['.json'])
        if route == 'model.glb':
            return self._model()
        if route.startswith('img/'):
            found = self.owner.assets.get(route[4:])
            return self._send(200, found[1], TYPES.get(Path(route).suffix, TYPES['.png'])) if found else self._send(404)
        folder, _, name = route.rpartition('/')
        if folder not in self.owner.dirs or not NAME.match(name or 'index.html'):
            return self._send(404)
        path = self.owner.dirs[folder] / (name or 'index.html')
        if not path.is_file() or path.suffix not in TYPES:
            return self._send(404)
        body = path.read_bytes()
        if path.name == 'index.html' and not self.owner.intro_on():            # the start-up animation is switched off: say so before the page draws anything (no flash on a first load)
            body = body.replace(b'<head>', b'<head><script>window.__introOff = true;</script>', 1)
        self._send(200, body, TYPES[path.suffix])

    def do_POST(self):
        if self._route() != 'api/action':
            return self._send(404)
        try:
            size = int(self.headers.get('Content-Length') or 0)
            action = json.loads(self.rfile.read(min(size, 2048)).decode('utf-8')).get('action')
        except (ValueError, UnicodeError, AttributeError):
            return self._send(400)
        if not valid_action(action):
            return self._send(400)
        self.owner.actions.put(action)
        self._send(204)

    def _live(self):
        """Every frame the wheel makes, as it is made: `?ms=0` sends all of them; `?ms=50` (or 100, 300, 500) sends one at most that often.
        Each sample is [time ms, angle, throttle, brake, button mask, game steering, game throttle, game brake]; `n` is now on the same clock."""
        o = self.owner
        hub = o.hub
        if hub is None:
            return self._send(404)
        try:
            ms = max(0, min(2000, int(dict(p.partition('=')[::2] for p in self.query.split('&') if p).get('ms', '0'))))
        except ValueError:
            ms = 0
        self.send_response(200)
        self.send_header('Content-Type', 'text/event-stream')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Connection', 'keep-alive')
        self.end_headers()
        seq, kept = hub.seq, -1e9
        try:
            while not o.stopping:
                with hub.cond:
                    hub.cond.wait_for(lambda: hub.seq != seq or o.stopping, timeout=5)
                seq, items = hub.samples_since(seq)
                if ms and items:
                    picked = []
                    for item in items:
                        if item[0] - kept >= ms / 1000.0:
                            picked.append(item)
                            kept = item[0]
                    items = picked
                if items:
                    body = json.dumps({'n': round(time.time() * 1000, 1), 's': [[round(i[0] * 1000, 1), *[round(v, 4) for v in i[1:5]], *[round(v, 4) for v in i[5:]]] for i in items]},
                                      separators=(',', ':'))
                    self.wfile.write(b'data: ' + body.encode('ascii') + b'\n\n')
                else:
                    self.wfile.write(b': keepalive\n\n')
                self.wfile.flush()
        except (OSError, ValueError):
            pass

    def _model(self):
        """The person's wheel model for the 3D view: the one file the settings name, and only a .glb that exists."""
        try:
            path = Path(self.owner.model_path())
            if path.suffix.lower() != '.glb' or not path.is_file() or path.stat().st_size > 96 * 1024 * 1024:
                return self._send(404)
            self._send(200, path.read_bytes(), 'model/gltf-binary')
        except (OSError, ValueError):
            self._send(404)

    def _events(self):
        o = self.owner
        self.send_response(200)
        self.send_header('Content-Type', 'text/event-stream')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Connection', 'keep-alive')
        self.end_headers()
        version = -1
        try:
            while not o.stopping:
                with o.cond:
                    o.cond.wait_for(lambda: o.version != version or o.stopping, timeout=10)
                    data, now = o.latest, o.version
                if now != version:
                    version = now
                    self.wfile.write(b'data: ' + data + b'\n\n')
                else:
                    self.wfile.write(b': keepalive\n\n')
                self.wfile.flush()
        except (OSError, ValueError):
            pass


def attach(app, window=True):
    """Start the web window for a running launcher: serve its state, take its clicks, and open the window process."""
    ui = WebUi()
    url = ui.start()
    app.web = ui
    ui.hub = app.hub
    app.hub.start_thread()                            # every frame, not only the newest one per tick
    ui.model_path = lambda: str(app.local_settings().get('wheel_model') or '')
    ui.intro_on = lambda: bool(app.local_settings().get('intro', True))

    def tick():
        if getattr(app, 'closing', False):
            return
        process = getattr(app, 'web_process', None)
        if process is not None and process.poll() is not None:      # the web window was closed: that is closing AIRSTINT
            app.close()
            return
        try:
            for action in ui.drain_actions():                # clicks first, so the state sent next already shows them
                app.panel_action(action)
            ui.push(snapshot(app.panel_model(), ui.assets))
        except Exception as exc:                          # the page must never take the controls down with it
            print(f'Web window: {type(exc).__name__}: {exc}', flush=True)
        app.root.after(TICK_MS, tick)

    tick()
    import launcher
    if not window:
        return ui
    state_file = str(launcher.BASE / 'web-window.json')                 # the window's size and place, kept between runs
    command = [sys.executable, '--webview', url, state_file] if getattr(sys, 'frozen', False) else [sys.executable, str(Path(__file__).resolve().parent / 'web_window.py'), url, state_file]
    app.web_process = subprocess.Popen(command, creationflags=0x08000000 if sys.platform == 'win32' else 0)
    return ui


def detach(app):
    ui = getattr(app, 'web', None)
    process = getattr(app, 'web_process', None)
    if ui is not None:
        ui.stop()
    if process is not None and process.poll() is None:
        process.terminate()
