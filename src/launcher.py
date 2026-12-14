"""Desktop launcher for AIRSTINT."""
import json
import controls
import os
from pathlib import Path
import subprocess
import socket
from telemetry import read_latest, TelemetryHub
from dashboard_commands import CommandQueue
from xinput_reader import XInputReader, slot_summary
import sys
import time
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import uuid
import threading
import queue
from session_startup import prepare_session, stop_prepared_wheel
from input_sources import default_button_map, validate_button_map
import input_map
import webbrowser
import wheel_service
import assign_page
import rig
import panel_ui
import pacing
import ui_shared
from wheel_model import WheelModel

BASE = Path(sys.executable).resolve().parent if getattr(sys, 'frozen', False) else Path(__file__).resolve().parent.parent      # source run: the project folder, the parent of src
SETTINGS = BASE / 'settings.json'
LOG = BASE / 'airstint.log'            # the controls (bridge) log, started afresh each time the controls start
APP_LOG = BASE / 'airstint-app.log'    # the window's own messages and crashes, from the moment AIRSTINT opens
ISSUES_URL = 'https://github.com/NMabel/AIRSTINT/issues/new'   # a new bug report on GitHub; fixed here, never taken from the page
DIAG_FILE = BASE / 'airstint-diagnostics.txt'                  # the anonymous report, saved so the person can read exactly what it says
SUPPORT_URL = 'https://ko-fi.com/nmabel'   # the Ko-fi page behind the Support button; fixed here, never taken from the page
VERSION = '0.9.2'                 # the release number: shown in the log's first line, the release notes and the zip's name

def rotate_log(limit=3_000_000, path=None):
    """Keeps a log from growing for ever: past `limit` bytes the old one becomes <name>.1 (one older copy is kept)."""
    path = path or LOG
    try:
        if path.exists() and path.stat().st_size > limit:
            path.replace(path.with_name(path.name + '.1'))
    except OSError:
        pass

# Everything the panel can show or change, in the desktop window and in VR.
DASHBOARD_KEYS = panel_ui.SETTING_KEYS

GAMEPAD_TESTER_URL = 'https://hardwaretester.com/gamepad'      # reads the wheel through the browser's gamepad support, with every axis and hat

DEFAULTS = {'wheel_style': 'airstint', 'wheel_visible': True, 'input_mode': 'actions', 'mode': 'hold', 'gamepad': False, 'wheel_output': False, 'swap_pedals': False,
            'steering_range': 90.0, 'deadzone': .03, 'smoothing': .25, 'ffb_strength': .25, 'spawn_distance': .55, 'spawn_drop': .35,
            'wheel_width': .52, 'wheel_opacity': 1.0, 'offset_x': 0.0, 'offset_y': 0.0, 'offset_z': 0.0, 'tilt': 0.0, 'yaw': 0.0,
            'wheel_dynamics': True, 'resistance_strength': .35, 'wheel_damping': 8., 'reverse_force': False,
            'held_response': 'Direct hands', 'wheel_inertia': 100., 'steer_curve': 'linear', 'curve_points': '0.333,0.333,0.667,0.667',
            'button_map': default_button_map(), 'input_profiles': input_map.new_store(None),
            'wheel_rate': 'full', 'panel_rate': 'full', 'desktop_rate': 'full', 'status_style': 'colour', 'desktop_text': 'normal',
            'wheel_model': '', 'model_axis': 'auto', 'model_flip': False, 'model_roll': 0.0, 'wheel_3d': False, 'model_scale': 100.0, 'model_on': True, 'game_rev': False, 'wheel_shading': 'lit', 'rev_lights': True, 'rev_glow': 100.0, 'rev_bloom': 50.0, 'visual_linear': True, 'hand_markers': True, 'intro': True,
            'auto_start_controls': True, 'service_stops_with_app': False}      # desktop only: start the controls when AIRSTINT opens; (off) the wheel service removes the wheel by itself after the app ends, (on) it is also stopped when AIRSTINT closes

def tracking_summary(vr):
    system = None
    try:
        system = vr.init(vr.VRApplication_Utility)
        poses = (vr.TrackedDevicePose_t * vr.k_unMaxTrackedDeviceCount)()
        system.getDeviceToAbsoluteTrackingPose(vr.TrackingUniverseStanding, 0, poses)
        def describe(index):
            if index == vr.k_unTrackedDeviceIndexInvalid: return 'not found'
            pose = poses[index]
            if not pose.bDeviceIsConnected: return 'not connected'
            return 'tracking' if pose.bPoseIsValid else 'connected, not tracking'
        head = describe(vr.k_unTrackedDeviceIndex_Hmd)
        left = describe(system.getTrackedDeviceIndexForControllerRole(vr.TrackedControllerRole_LeftHand))
        right = describe(system.getTrackedDeviceIndexForControllerRole(vr.TrackedControllerRole_RightHand))
        return f'Headset tracking: {head}\nLeft controller: {left}\nRight controller: {right}'
    finally:
        if system is not None: vr.shutdown()

def readiness_report(vr, task_runner=subprocess.run):
    runtime = bool(vr.isRuntimeInstalled())
    headset = bool(vr.isHmdPresent()) if runtime else False
    try:
        result = task_runner(['tasklist.exe', '/FI', 'IMAGENAME eq vrserver.exe', '/FO', 'CSV', '/NH'],
                             capture_output=True, text=True, timeout=5,
                             creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        running = ('vrserver.exe' in result.stdout.lower()) if result.returncode == 0 else None
    except (OSError, subprocess.SubprocessError):
        running = None
    server = 'running' if running else ('not detected' if running is False else 'unknown')
    details = ''
    if running:
        try: details = '\n' + tracking_summary(vr)
        except Exception as exc: details = f'\nTracking details unavailable: {type(exc).__name__}'
    return (f"SteamVR runtime: {'found' if runtime else 'not found'}\n"
            f"Headset hardware: {'detected' if headset else 'not detected'}\n"
            f"SteamVR server: {server}{details}\n\n"
            'Hardware detection does not guarantee tracking or game compatibility.')

def readiness_line(report):
    """The readiness report's findings (runtime, headset, server, tracking, controllers) as one message for the web window."""
    lines = [line for line in report.splitlines() if ': ' in line]
    return ' · '.join(lines) or report.splitlines()[0]


def load_settings(path=SETTINGS):
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
        if not isinstance(data, dict): raise ValueError('Expected an object')
        return {**DEFAULTS, **{k: data[k] for k in DEFAULTS if k in data}}
    except FileNotFoundError:
        return dict(DEFAULTS)
    except (ValueError, OSError) as e:
        raise ValueError(f'Cannot read settings: {e}') from e

def validate(values):
    s = dict(values)
    button_map = s.get('button_map', {})
    if isinstance(button_map, str): button_map = json.loads(button_map)
    s['button_map'] = validate_button_map(button_map)
    profiles = s.get('input_profiles', {})
    if isinstance(profiles, str): profiles = json.loads(profiles)
    s['input_profiles'] = input_map.clean_store(profiles)
    input_map.map_extras(s['input_profiles'])
    input_map.upgrade_layout(s['input_profiles'])
    if s['input_mode'] not in ('legacy', 'actions'): raise ValueError('Invalid input mode')
    if s['mode'] not in ('hold', 'toggle'): raise ValueError('Invalid grip mode')
    s['steering_range'] = float(s['steering_range'])
    s['deadzone'] = float(s['deadzone'])
    s['smoothing'] = float(s['smoothing'])
    s['ffb_strength'] = float(s.get('ffb_strength', .25))
    if not 0 <= s['ffb_strength'] <= 1: raise ValueError('Vibration strength must be between 0 and 1')
    s['resistance_strength'] = float(s.get('resistance_strength', .35))
    s['wheel_damping'] = float(s.get('wheel_damping', 8.))
    s['wheel_inertia'] = float(s.get('wheel_inertia', 100.))
    s['steer_curve'] = s.get('steer_curve', 'linear')
    if s['steer_curve'] not in panel_ui.CHOICES['steer_curve']: raise ValueError('Steering curve must be linear, soft, sharp or custom')
    s['curve_points'] = controls.format_points(s.get('curve_points'))
    s['held_response'] = s.get('held_response', 'Direct hands')
    if s['held_response'] not in ('Direct hands', 'Game resistance'): raise ValueError('Invalid held steering behavior')
    if not 0 <= s['wheel_inertia'] <= 100: raise ValueError('Virtual inertia must be between 0 and 100 percent')
    if not 0 <= s['resistance_strength'] <= 1: raise ValueError('Virtual resistance strength must be between 0 and 1')
    if not 1 <= s['wheel_damping'] <= 30: raise ValueError('Release damping must be between 1 and 30')
    if any(not isinstance(s.get(key, DEFAULTS[key]), bool) for key in ('wheel_dynamics','reverse_force')): raise ValueError('Invalid wheel response switch')
    for key, low, high in (('spawn_distance', .2, 1.0), ('spawn_drop', 0., .7)):
        s[key] = float(s.get(key, DEFAULTS[key]))
        if not low <= s[key] <= high: raise ValueError(f'Wheel spawn {key.split("_")[1]} must be {low}-{high} metres')
    for key in ('wheel_rate','panel_rate','desktop_rate'):
        s[key] = s.get(key, 'full')
        if s[key] not in ('full','30'): raise ValueError('Refresh rate must be full or 30')
    for key in ('status_style', 'desktop_text', 'wheel_style'):
        s[key] = s.get(key, DEFAULTS[key])
        if s[key] not in panel_ui.CHOICES[key]:
            raise ValueError(f'Invalid display setting {key}')
    for key in ('auto_start_controls', 'service_stops_with_app'):
        s[key] = s.get(key, DEFAULTS[key])
        if not isinstance(s[key], bool): raise ValueError('Invalid ' + key.replace('_', ' '))
    s['yaw'] = float(s.get('yaw', 0.))
    s['wheel_model'] = str(s.get('wheel_model') or '')
    s['wheel_shading'] = s.get('wheel_shading', 'lit')
    s.pop('desktop_layout', None)       # the old window-layout choice (carbon or slipstream): settings files written before the classic window was removed may still hold it
    if s['wheel_shading'] not in panel_ui.CHOICES['wheel_shading']: raise ValueError('Wheel shading must be lit or flat')
    s['model_axis'] = s.get('model_axis', 'auto')
    if s['model_axis'] not in panel_ui.CHOICES['model_axis']: raise ValueError('Wheel model axis must be auto, x, y or z')
    s['model_flip'] = s.get('model_flip', False)
    if not isinstance(s['model_flip'], bool): raise ValueError('Invalid wheel model flip switch')
    s['model_on'] = s.get('model_on', True)
    if not isinstance(s['model_on'], bool): raise ValueError('Invalid wheel model on/off switch')
    s['game_rev'] = s.get('game_rev', False)
    if not isinstance(s['game_rev'], bool): raise ValueError('Invalid game rev lights switch')
    s['visual_linear'] = s.get('visual_linear', True)
    if not isinstance(s['visual_linear'], bool): raise ValueError('Invalid wheel follows hands switch')
    s['hand_markers'] = s.get('hand_markers', True)
    if not isinstance(s['hand_markers'], bool): raise ValueError('Invalid hand markers switch')
    s['intro'] = s.get('intro', True)
    if not isinstance(s['intro'], bool): raise ValueError('Invalid startup animation switch')
    s['rev_lights'] = s.get('rev_lights', True)
    if not isinstance(s['rev_lights'], bool): raise ValueError('Invalid rev lights switch')
    for key, limit in (('rev_glow', 300), ('rev_bloom', 100)):
        s[key] = float(s.get(key, DEFAULTS[key]))
        if not 0 <= s[key] <= limit: raise ValueError(f'Rev light {key[4:]} must be 0 to {limit} percent')
    s['model_scale'] = float(s.get('model_scale', 100.))
    if not 25 <= s['model_scale'] <= 200: raise ValueError('Wheel model scale must be 25 to 200 percent')
    s['wheel_3d'] = s.get('wheel_3d', False)
    if not isinstance(s['wheel_3d'], bool): raise ValueError('Invalid 3D wheel switch')
    s['model_roll'] = float(s.get('model_roll', 0.))
    if not -180 <= s['model_roll'] <= 180: raise ValueError('Wheel model roll must be -180 to 180 degrees')
    for key in ('wheel_width', 'wheel_opacity', 'offset_x', 'offset_y', 'offset_z', 'tilt'):
        s[key] = float(s[key])
    if not 10 <= s['steering_range'] <= 720: raise ValueError('Steering range must be between 10 and 720 degrees')
    if not 0 <= s['deadzone'] < .9: raise ValueError('Dead zone must be between 0 and 0.89')
    if not 0 <= s['smoothing'] < 1: raise ValueError('Smoothing must be between 0 and 0.99')
    if not .2 <= s['wheel_width'] <= 1.5: raise ValueError('Wheel width must be 0.2-1.5 metres')
    if not .05 <= s['wheel_opacity'] <= 1: raise ValueError('Wheel opacity must be 0.05-1')
    if not all(-1 <= s[k] <= 1 for k in ('offset_x','offset_y','offset_z')): raise ValueError('Wheel offsets must be -1 to 1 metre')
    if not -80 <= s['tilt'] <= 80: raise ValueError('Wheel tilt must be -80 to 80 degrees')
    if not -180 <= s['yaw'] <= 180: raise ValueError('Wheel yaw must be -180 to 180 degrees')
    if not all(isinstance(s[key], bool) for key in ('gamepad','wheel_output','swap_pedals','wheel_visible')): raise ValueError('Invalid switch setting')
    return s

def save_settings(settings, path=SETTINGS):
    temp = path.with_suffix('.tmp')
    temp.write_text(json.dumps(settings, indent=2)+'\n', encoding='utf-8')
    temp.replace(path)

def persist_dashboard_changes(path, previous, incoming):
    if not isinstance(incoming, dict) or set(incoming) != set(DASHBOARD_KEYS):
        raise ValueError('Invalid dashboard settings')
    if not isinstance(incoming['swap_pedals'], bool) or not isinstance(incoming['wheel_visible'], bool):
        raise ValueError('Invalid dashboard switch value')
    changed = {key: incoming[key] for key in DASHBOARD_KEYS if incoming[key] != previous[key]}
    if changed:
        current = load_settings(path)
        merged = validate({**current, **changed})
        save_settings(merged, path)
        return {key: merged[key] if key in changed else previous[key] for key in DASHBOARD_KEYS}, changed
    return dict(previous), {}

INLINE_JSON_LIMIT = 4000      # a Windows command line holds about 32,000 characters in all: past this a value goes in a file the bridge reads and removes

def json_argument(name, value):
    """A JSON value for the bridge's command line: inline when short, else `@file` (many profiles would not fit in a command line)."""
    text = json.dumps(value, separators=(',', ':'))
    if len(text) <= INLINE_JSON_LIMIT:
        return text
    try:
        path = BASE / f'.arg-{name}-{uuid.uuid4().hex}.json'
        path.write_text(text, encoding='utf-8')
        return '@' + str(path)
    except OSError:
        return text


def command(settings, stop_file, telemetry_port=None, telemetry_token=None, wheel_port=None, wheel_token=None, panel_url=None):
    prefix = [sys.executable, '--bridge'] if getattr(sys, 'frozen', False) else [sys.executable, '-u', str(Path(__file__).resolve().parent / 'bridge.py')]
    args = ['--input-mode', settings['input_mode'], '--mode', settings['mode'], '--spawn-distance', str(settings['spawn_distance']), '--spawn-drop', str(settings['spawn_drop']), '--stop-file', str(stop_file),
            '--steering-range', str(settings['steering_range']), '--deadzone', str(settings['deadzone']),
            '--smoothing', str(settings['smoothing']), '--ffb-strength', str(settings.get('ffb_strength', .25))]
    args.extend(['--resistance-strength', str(settings.get('resistance_strength', .35)), '--wheel-damping', str(settings.get('wheel_damping', 8.))])
    args.extend(['--steer-curve', settings.get('steer_curve', 'linear'), '--curve-points', str(settings.get('curve_points', '0.333,0.333,0.667,0.667'))])
    args.extend(['--held-response', settings.get('held_response', 'Direct hands'), '--wheel-inertia', str(settings.get('wheel_inertia', 100.))])
    args.extend(['--wheel-rate', settings.get('wheel_rate', 'full'), '--panel-rate', settings.get('panel_rate', 'full'),
                 '--desktop-rate', settings.get('desktop_rate', 'full')])
    args.extend(['--status-style', settings.get('status_style', 'colour'), '--desktop-text', settings.get('desktop_text', 'normal')])
    args.extend(['--button-map', json_argument('button-map', settings.get('button_map', {}))])
    args.extend(['--input-profiles', json_argument('input-profiles', settings.get('input_profiles', {}))])
    args.extend(['--wheel-shading', settings.get('wheel_shading', 'lit')])
    args.extend(['--wheel-style', settings.get('wheel_style', 'airstint')])
    if settings.get('wheel_model'):
        args.extend(['--wheel-model', settings['wheel_model'], '--model-axis', settings.get('model_axis', 'auto'),
                     '--model-roll', str(settings.get('model_roll', 0.)), '--model-scale', str(settings.get('model_scale', 100.))])
        if not settings.get('model_on', True): args.append('--model-off')
        if settings.get('model_flip'): args.append('--model-flip')
    if settings.get('wheel_3d') and settings.get('wheel_model'): args.append('--wheel-3d')
    if settings.get('game_rev'): args.append('--game-rev')
    if not settings.get('rev_lights', True): args.append('--rev-off')
    if not settings.get('visual_linear', True): args.append('--visual-curved')
    if not settings.get('hand_markers', True): args.append('--hand-markers-off')
    args.extend(['--rev-glow', str(settings.get('rev_glow', 100.)), '--rev-bloom', str(settings.get('rev_bloom', 50.))])
    if settings.get('wheel_dynamics', True): args.append('--wheel-dynamics')
    if settings.get('reverse_force', False): args.append('--reverse-force')
    for key in ('wheel_width', 'wheel_opacity', 'offset_x', 'offset_y', 'offset_z', 'tilt', 'yaw'):
        args.extend(['--' + key.replace('_', '-'), str(settings[key])])
    if telemetry_port is not None:
        args.extend(['--telemetry-port', str(telemetry_port), '--telemetry-token', telemetry_token])
    if not settings['wheel_visible']: args.append('--wheel-hidden')
    if settings['gamepad']: args.append('--gamepad')
    if settings['wheel_output'] and wheel_port and wheel_token:
        args.extend(['--wheel-output-port', str(wheel_port), '--wheel-output-token', wheel_token])
    if settings['swap_pedals']: args.append('--swap-pedals')
    if panel_url: args.extend(['--panel-url', panel_url])
    return prefix + args

def wait_for_wheel_host(ready_file, timeout=30, clock=time.monotonic, sleeper=time.sleep):
    error_file = ready_file.with_name(ready_file.name + '.error')
    deadline = clock() + timeout
    while True:
        if error_file.exists():
            message = error_file.read_text(encoding='utf-8-sig')
            error_file.unlink(missing_ok=True)
            raise OSError(message)
        if ready_file.exists(): return
        if clock() >= deadline:
            raise OSError('The wheel helper did not respond. Check whether the Windows administrator prompt was approved. See wheel-host-error.log if present.')
        sleeper(.1)


class _Control:
    """Stands in for the old Start and Stop buttons so the controls code can still enable and disable them."""
    def __init__(self, state='normal'):
        self.state = state
    def config(self, **options):
        self.state = options.get('state', self.state)
    configure = config


class App:
    def __init__(self, root):
        self.root, self.process, self.stop_file, self.log_file = root, None, None, None
        self.closing = False
        self.wheel_lease = None
        self.session_failure = None
        self.starting = False
        self.startup_cancel = threading.Event()
        self.startup_events = queue.Queue()
        self._auto_start_pending = '--no-auto-start' not in sys.argv
        self.telemetry = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.telemetry.bind(('127.0.0.1', 0))
        self.telemetry.setblocking(False)
        self.hub = TelemetryHub(self.telemetry, None)
        self.model = WheelModel(picture_size=720)      # the web page shows the whole picture
        self.dashboard_commands = None
        self.dashboard_state = {}
        self.assign_view = assign_page.View()
        self._cap_keys, self._cap_at = [], 0.0              # inputs that came on while a wheel control waits, and when the first did (press to bind)
        self.capture_note, self.capture_until = '', 0.0
        self.monitor_token = None
        self.monitor_time = 0
        self._save_after = None
        self._loading_settings = True
        self.ui = panel_ui.new_ui()
        self.slot_info = [('Checking...', False)] * 4
        self.optimistic, self.optimistic_until = {}, 0.0
        self.flash_text, self.flash_until = '', 0.0
        self._last_local = None
        try:
            self.xinput = XInputReader()
            self.xinput_error = None
        except OSError as exc:
            self.xinput = None
            self.xinput_error = str(exc)
        try:
            first_run = not SETTINGS.exists() and self._auto_start_pending
            settings = load_settings()
        except ValueError as exc:
            first_run = False
            settings = dict(DEFAULTS)
            self.flash(f'Settings file problem: {exc}', seconds=8)          # the page shows it as a notice, not a Windows box
        if first_run:
            self._auto_start_pending = False
            panel_ui.apply_ui(self.ui, 'welcome:0')
        if not settings.get('auto_start_controls', True):
            self._auto_start_pending = False
        for leftover in BASE.glob('.arg-*.json'):                    # long values handed to a bridge that never read them
            try: leftover.unlink()
            except OSError: pass
        self.svc = {'state': 'unknown', 'note': ''}                  # the wheel service as the last look found it, and what was last said about it
        self._stop_service_after = False
        self._restart_after_stop, self._auto_restarts = False, []     # the controls start again by themselves when the wheel service connection drops (and how often that has happened)
        self.vars = {key: (tk.BooleanVar(value=value) if isinstance(value, bool) else
                           tk.StringVar(value=json.dumps(value) if isinstance(value, dict) else str(value)))
                     for key, value in settings.items()}
        self.status = tk.StringVar(value='INITIALIZING CONTROLS' if self._auto_start_pending else 'CONTROLS STOPPED | RETRY CONTROLS TO BEGIN')
        pacing.enable_fine_timer()
        self._build_engine()
        self._loading_settings = False
        self.root.bind('<Map>', self._on_first_show, add='+')
        threading.Thread(target=self._svc_watch, name='airstint-service-watch', daemon=True).start()
        self.root.after(250, self.poll)

    def _build_engine(self):
        """The hidden Tk root is only the engine behind the web window: it keeps the values the controls code reads and writes."""
        root = self.root
        root.title('AIRSTINT')
        root.protocol('WM_DELETE_WINDOW', self.close)
        self.monitor_hz = pacing.monitor_refresh_hz()
        self.start_button, self.stop_button = _Control(), _Control('disabled')
        self.monitor_status = tk.StringVar(master=root, value='Start controls to see live readings.')
        self.monitor_values = tk.StringVar(master=root, value='Steering: —    Throttle: —    Brake: —')
        self.monitor_buttons = tk.StringVar(master=root, value='Grip: —    Buttons: —')
        self.xinput_labels = [tk.StringVar(master=root, value=f'Slot {i + 1}: checking...') for i in range(4)]
        self._save_after = None
        self._loading_settings = False
        for var in self.vars.values():
            var.trace_add('write', self.schedule_save)

    # ---- the wheel service: looked at, started and stopped from here so nobody has to leave the headset for it
    def _svc_watch(self):
        while not self.closing:
            try: self.svc['state'] = wheel_service.status()
            except Exception: self.svc['state'] = 'unknown'
            time.sleep(3)

    def service_action(self, op):
        if op in ('auto', 'follow'):
            var = self.vars['auto_start_controls' if op == 'auto' else 'service_stops_with_app']
            var.set(not var.get())
            self.schedule_save()
            return
        if op == 'stop':
            self.stop_everything()
            return
        threading.Thread(target=self._service_job, args=(op,), name='airstint-service-' + op, daemon=True).start()

    def _service_job(self, op):
        self.svc['note'] = {'start': 'Starting the wheel service...', 'restart': 'Restarting the wheel service...', 'allow': 'Waiting for Windows permission...',
                            'stop': 'Stopping the wheel service...'}.get(op, '')
        self.flash(self.svc['note'])
        try:
            if op == 'start': ok, text = wheel_service.start()
            elif op == 'stop': ok, text = wheel_service.stop(wait=20, unless=lambda: self.starting or self.process is not None)
            elif op == 'restart': ok, text = wheel_service.restart()
            elif op == 'allow': ok, text = wheel_service.grant_access()
            else: return
        except Exception as exc:
            ok, text = False, f'{type(exc).__name__}: {exc}'
        self.svc['note'] = text
        self.svc['state'] = wheel_service.status()
        self.flash(text)

    def stop_everything(self, stop_service=True):
        """The controls stop and the wheel is let go (the wheel service takes the wheel away by itself a few seconds later). With `stop_service`
        (Settings > Wheel service > Stop) the service is stopped too."""
        self._stop_service_after = bool(stop_service)
        if self.starting or (self.process and self.process.poll() is None):
            self.stop()
        elif stop_service:
            self._release_service()
        else:
            self.flash('Controls stopped. The wheel goes away in a few seconds')

    def _release_service(self, wait_for_it=False):
        """Asks the wheel service to stop (when this was asked for). `wait_for_it` is for closing, where the request has to be made before the process ends."""
        self._stop_service_after = False
        if wait_for_it:
            try: wheel_service.stop(wait=0, unless=lambda: self.starting or self.process is not None)
            except Exception: pass
        else:
            threading.Thread(target=self._service_job, args=('stop',), name='airstint-service-stop', daemon=True).start()

    def _on_first_show(self, event):
        if event.widget is self.root and self._auto_start_pending:
            self._auto_start_pending = False
            self.root.after_idle(self.start)

    def schedule_save(self, *_):
        if self._loading_settings or self.closing:
            return
        if self._save_after is not None:
            try: self.root.after_cancel(self._save_after)
            except tk.TclError: pass
        self._save_after = self.root.after(450, self._save_settings)

    def _save_settings(self):
        self._save_after = None
        try:
            settings = validate({key: value.get() for key, value in self.vars.items()})
            save_settings(settings)
            if self.process is not None or self.starting:                # a save is not a fault: say it once on the page, never as the standing status
                self.flash('Saved · restart the controls to apply desktop changes')
        except (ValueError, OSError, json.JSONDecodeError):
            self.status.set('FINISH VALID SETTINGS BEFORE STARTING CONTROLS')

    # ----- the panel (same one the SteamVR dashboard shows) -----------------------------------

    ATTENTION = ('Could not', 'Setup needs', 'Wheel service', 'Controls stopped with error', 'FINISH', 'Panel drawing')     # real problems; starting and stopping are not

    def flash(self, text, seconds=2.6):
        self.flash_text, self.flash_until = text, time.monotonic() + seconds

    def is_live(self):
        """True while the bridge is running and sending readings; then it is the source of truth."""
        return bool(self.process is not None and self.dashboard_commands and self.dashboard_state.get('settings')
                    and self.monitor_time and time.monotonic() - self.monitor_time < 2.5)

    def local_settings(self):
        try:
            values = validate({key: var.get() for key, var in self.vars.items()})
            self._last_local = values
        except (ValueError, tk.TclError, TypeError, json.JSONDecodeError):
            values = self._last_local or validate(dict(DEFAULTS))
        return values

    def panel_settings(self):
        local = self.local_settings()
        if not self.is_live():
            return local
        live = dict(self.dashboard_state['settings'])
        if time.monotonic() < self.optimistic_until:
            live.update(self.optimistic)
        else:
            self.optimistic = {}
        return {**local, **live, 'wheel_model': local['wheel_model']}     # the path is chosen here; a running bridge still shows the old one

    def live_values(self, fallback):
        """The moving values for the panel: the fast live channel while controls run, else what the slower state says."""
        live = self.hub.live_values() if self.process else None
        if live is None:
            return dict(fallback)
        return {'angle': live[0], 'throttle': live[1], 'brake': live[2]}

    def panel_model(self, hovered=None, pressed=None):
        live = self.is_live()
        data = self.dashboard_state if live else {}
        text = str(self.status.get())
        problem = text.startswith(self.ATTENTION)
        status = text[:70] if (not live and problem) else None
        starting = text[:70] if (not live and not problem and (self.starting or self.process is not None)) else None     # on its way up or down: information, not a warning
        message = self.flash_text if time.monotonic() < self.flash_until else ''
        settings = self.panel_settings()
        panel_ui.remember_feel(self.ui, settings)
        return {'s': settings, 'ui': dict(self.ui), 'ctx': 'desk', 'run': live,
                'paused': bool(data.get('paused')), 'dashboard_open': bool(live and data.get('dashboard_open')), 'tracking': (bool(data.get('left')), bool(data.get('right'))),
                'recenter_pending': bool(data.get('recenter_pending')),
                'hmd_hz': data.get('hmd_hz'), 'desktop_hz': self.monitor_hz,
                'output': None, 'msg': message, 'status': status, 'starting': starting,
                'angle': round(float(data.get('wheel_angle', 0.)) * 2) / 2,
                'throttle': round(float(data.get('throttle', 0.)), 2), 'brake': round(float(data.get('brake', 0.)), 2),
                'hovered': hovered, 'pressed': pressed, 'saved': True, 'slots': list(self.slot_info),
                'capture_note': self.capture_note if time.monotonic() < self.capture_until else '',
                'bound': dict(data.get('bound') or {}), 'assign_live': bool(live and data.get('assign_live')),
                'assign_levels': list(self.hub.level_values() or []) if (live and self.ui['page'] == 'buttons' and self.ui.get('sub') != 'list') else [],
                'game_buttons': list(self.hub.pressed_buttons()) if live and (self.ui['page'] == 'drive' or getattr(self, 'web', None)) else [],
                'svc': {'state': self.svc['state'], 'note': self.svc['note'], 'auto': bool(self.vars['auto_start_controls'].get()),
                        'follow': bool(self.vars['service_stops_with_app'].get())}, **self.model_view()}

    def model_view(self):
        s = self.local_settings()
        if self.model.rig is not getattr(self, 'rig_seen', None):
            self.rig_seen = self.model.rig
            panel_ui.set_part_choices(rig.choices(self.model.rig))
            panel_ui.set_assign_rig(self.model.rig)
        self.model.configure(s['wheel_model'], s['model_axis'], s['model_flip'], s['model_roll'])
        diameter = self.model.real_diameter * s['model_scale'] / 100 if s['model_on'] and self.model.real_diameter else None
        order = {'paddle': 0, 'button': 1, 'dpad': 1, 'encoder': 2}
        parts = sorted(((c['id'], c['label'], c['kind']) for c in (self.model.rig or {}).get('controls', ())), key=lambda c: (order.get(c[2], 3), c[1]))
        return {'model_parts': parts, 'model_view': self.model.orbit_picture(*(self.ui.get('orbit') or (0, 0))) if self.ui.get('page') == 'wheel' and self.model.preview is not None and not getattr(self, 'web', None) else None, 'model_preview': self.model.preview, 'model_status': self.model.status(), 'model_rev': self.model.rev, 'model_diameter': diameter, 'model_rig': self.model.rig, 'model_fitted': self.model.fitted, 'model_mpu': self.model.real_diameter,
                'model_controls': len(self.model.rig['controls']) if self.model.rig else 0, 'assign': self.assign_view.get(self.model)}

    def choose_model(self):
        path = filedialog.askopenfilename(title='Choose your wheel model', filetypes=[('Wheel model', '*.glb *.obj'), ('glTF binary', '*.glb'), ('Wavefront OBJ', '*.obj')])
        if not path: return
        self.vars['wheel_model'].set(os.path.normpath(path))
        self.schedule_save()
        self.send_model_file(os.path.normpath(path))

    def send_model_file(self, path):
        """Tell a running bridge to switch wheels right now; with controls stopped the saved setting is used at the next start."""
        if self.process is not None and self.queue_dashboard_action(panel_ui.MODEL_FILE_PREFIX + path):
            self.dashboard_commands.send_pending(self.telemetry)
            self.flash('Loading the wheel model in the headset' if path else 'Back to the built-in wheel')
        else:
            self.flash('Wheel model chosen' if path else 'Built-in wheel')

    def open_inspector(self):
        """The 3D window for checking a model's moving parts without the headset."""
        existing = getattr(self, 'inspector', None)
        if existing is not None and existing.alive:
            existing.lift()
            return
        try:
            import wheel_viewer
            self.inspector = wheel_viewer.Inspector(
                self.root, self.model, lambda: self.local_settings()['model_scale'],
                lambda part: self.queue_dashboard_action(panel_ui.RIG_HIGHLIGHT_PREFIX + (part or '')),
            )
        except Exception as exc:
            self.inspector = None
            self.flash(f'3D view could not open ({type(exc).__name__})')
            print(f'Wheel viewer failed: {exc!r}', flush=True)

    def clear_model(self):
        self.vars['wheel_model'].set('')
        self.schedule_save()
        self.send_model_file('')

    def panel_action(self, action):
        """A click on the desktop panel. Page changes stay here; settings go to the running bridge, or to
        settings.json when nothing is running, so the panel always shows what will really happen."""
        if action == 'feel:revert':
            self.revert_feel()
            return
        if isinstance(action, str) and action.startswith('rig:part:'):
            panel_ui.apply_ui(self.ui, action)
            self.play_part(self.ui.get('wpart'))
            return
        if isinstance(action, str) and action.startswith('nav:') and self.ui.get('wpart'):
            self.ui['wpart'] = None                              # leaving the Wheel page: the part stops playing
            self.play_part(None)
        if isinstance(action, str) and action.startswith('asg:guide:'):
            self.guide_action(action[10:])
            return
        if isinstance(action, str) and action.startswith('palette:go:') and action[11:].isdigit():
            self.ui.pop('palette', None)
            index = int(action[11:])
            if 0 <= index < len(ui_shared.ENTRIES):
                for step in ui_shared.ENTRIES[index][2]:
                    self.panel_action(step)
            return
        if panel_ui.apply_ui(self.ui, action):
            self.guide_sync()
            return
        if action == 'stop_all':
            self.stop_everything(stop_service=False)
            return
        if isinstance(action, str) and action.startswith('svc:'):
            self.service_action(action[4:])
            return
        desktop = {'start': self.start, 'stop': self.stop, 'check': self.check_setup, 'log': self.open_log,
                   'joy': self.open_game_controllers, 'open_tester': self.open_tester, 'open_kofi': self.open_kofi, 'diag_copy': self.diagnostics_copy, 'diag_issue': self.diagnostics_issue, 'model': self.choose_model, 'model_clear': self.clear_model, 'inspect': self.open_inspector,
                   'profile_import': self.import_driving_profile, 'profile_export': self.export_driving_profile,
                   'welcome_open': lambda: panel_ui.apply_ui(self.ui, 'welcome:0'), 'welcome_finish': self.finish_welcome}
        if action in desktop:
            desktop[action]()
            return
        live = self.is_live()
        running = self.process is not None and self.dashboard_commands is not None       # a bridge that is up (even before its first reading) is the one to tell
        if action in panel_ui.COMMANDS:
            if running and self.queue_dashboard_action(action):
                self.dashboard_commands.send_pending(self.telemetry)
            elif action == 'bindings':
                self.flash('Start controls to open SteamVR bindings')
            return
        changes = panel_ui.reduce(self.panel_settings(), action)
        if not changes:
            return
        if running:
            if not self.queue_dashboard_action(action):
                self.flash('The controls are busy; try that again in a moment')
                return
            self.dashboard_commands.send_pending(self.telemetry)
            if any(key in panel_ui.NEXT_START_KEYS for key in changes):
                self.flash('Applies the next time controls start')
        if live:
            self.optimistic.update(changes)
            self.optimistic_until = time.monotonic() + 1.2
            self.guide_after(action)
            return
        for key, value in changes.items():
            var = self.vars[key]
            var.set(json.dumps(value) if isinstance(value, dict) else value)
        self.schedule_save()
        self.guide_after(action)

    # ---- press to bind: with a wheel control selected, the next input made on a controller is the one that sends it ----
    def assign_controls(self):
        """(wheel controls, every control and function by id) for the Assign page."""
        wheel = list(self.assign_view.get(self.model)['controls'])
        return wheel, {c['id']: c for c in wheel + assign_page.function_controls(True)}

    def capture_tick(self):
        """Called often: hands what the controllers just did to the page that is waiting for it. What comes on together within a moment is one press."""
        edges = self.hub.take_edges()                               # always taken, so a press made before a wheel control was picked does not bind it
        ui, now = self.ui, time.monotonic()
        armed = (ui.get('page') == 'buttons' and ui.get('sub', 'assign') == 'assign' and bool(ui.get('wsel') or ui.get('picking') == 'shift') and self.is_live())
        if not armed:
            self._cap_keys, self._cap_at = [], 0.0
            return
        if edges:
            if not self._cap_keys:
                self._cap_at = now
            self._cap_keys += [k for k in edges if k not in self._cap_keys]
        if self._cap_keys and now - self._cap_at >= assign_page.CAPTURE_WAIT:
            keys, self._cap_keys = self._cap_keys, []
            self.capture_bind(keys)

    def capture_bind(self, keys):
        settings = self.panel_settings()
        profile = assign_page.active(settings.get('input_profiles') or input_map.new_store(None))
        _wheel, by_id = self.assign_controls()
        action, key = assign_page.capture_action(profile, self.ui, by_id, keys)
        if not action:
            return
        layer = int(self.ui.get('layer') or 0)
        before = profile['layers'][layer].get(key) or {}
        target = by_id.get(self.ui.get('wsel'))
        slot = action.split(':')[5] if action.startswith('bind:set:') else ''
        word = '' if not target or len(target['slots']) == 1 else ' ' + {'press': 'press', 'cw': 'turn right', 'ccw': 'turn left', 'push': 'push', 'up': 'up', 'right': 'right', 'down': 'down', 'left': 'left'}.get(slot, slot)
        note = f'{input_map.label(key)} sends {target["label"]}{word}' if target else f'{input_map.label(key)} is the Shift input'
        was = by_id.get(before.get('control') or before.get('function'))
        if was and target and was['id'] != target['id']:
            note += f' (it sent {was["label"]})'
        self.capture_note, self.capture_until = note, time.monotonic() + 6
        self.panel_action(action)

    # ---- the guided run: one wheel control after another, each waiting for its input ----
    def guide_state(self):
        settings = self.panel_settings()
        profile = assign_page.active(settings.get('input_profiles') or input_map.new_store(None))
        wheel, by_id = self.assign_controls()
        return profile, int(self.ui.get('layer') or 0), wheel, by_id

    def guide_pick(self, control):
        self.ui.update(wsel=control, slot=None, ing=None, picking=None)

    def guide_action(self, op):
        ui = self.ui
        profile, layer, wheel, _by_id = self.guide_state()
        guide = ui.get('guide')
        if op == 'start':
            order = [c['id'] for c in wheel]
            first = assign_page.guide_next(profile, layer, wheel, order)
            if first is None:
                self.flash('Every wheel control already has its inputs')
                return
            ui['guide'] = {'ids': order, 'at': first, 'done': 0, 'trail': []}
            self.guide_pick(first)
        elif guide and op == 'stop':
            ui['guide'] = None
            self.guide_pick(None)
        elif guide and op == 'skip':
            self.guide_go(profile, layer, wheel, 1)
        elif guide and op == 'back':
            if guide['trail']:
                guide['at'] = guide['trail'].pop()
                self.guide_pick(guide['at'])

    def guide_go(self, profile, layer, wheel, step):
        guide = self.ui['guide']
        nxt = assign_page.guide_next(profile, layer, wheel, guide['ids'], guide['at'], step)
        if nxt is None:
            self.ui['guide'] = None
            self.guide_pick(None)
            self.flash('That was the last wheel control')
            return
        guide['trail'].append(guide['at'])
        guide['at'] = nxt
        self.guide_pick(nxt)

    def guide_after(self, action):
        """After an input was given to the wheel control the guide is on: when it has all of its inputs, move on to the next one."""
        guide = self.ui.get('guide')
        if not guide or not isinstance(action, str) or not action.startswith('bind:set:'):
            return
        profile, layer, wheel, by_id = self.guide_state()
        control = by_id.get(self.ui.get('wsel'))
        if control is None or assign_page.empty_slots(profile, layer, control):
            return
        guide['done'] = guide.get('done', 0) + 1
        self.guide_go(profile, layer, wheel, 1)

    def guide_sync(self):
        """A click that picked another wheel control (or let go of it) moves the guide there, or ends it."""
        guide = self.ui.get('guide')
        if not guide:
            return
        wsel = self.ui.get('wsel')
        if wsel is None and self.ui.get('picking') != 'shift':
            self.ui['guide'] = None
        elif wsel in guide['ids']:
            guide['at'] = wsel

    def play_part(self, part):
        """Tell the wheel in the headset to play one part (or none): the same highlight the 3D inspector uses."""
        if self.is_live() and self.queue_dashboard_action(panel_ui.RIG_HIGHLIGHT_PREFIX + (part or '')):
            self.dashboard_commands.send_pending(self.telemetry)
        elif part:
            self.flash('Start controls to see it move in the headset')

    def revert_feel(self):
        """Put the feel back to how it was when the Feel page was opened (or Keep changes was last pressed): one ordinary setting change per value that moved."""
        base = self.ui.get('feel_base') or {}
        for key in panel_ui.FEEL_KEYS:
            if base.get(key) is not None:
                self.panel_action(f'set:{key}:{base[key]}')

    def finish_welcome(self):
        panel_ui.apply_ui(self.ui, 'nav:drive')
        self.schedule_save()

    def import_driving_profile(self):
        path = filedialog.askopenfilename(title='Import a driving profile', filetypes=[('AIRSTINT profile', '*.json')])
        if not path:
            return
        if not panel_ui.profile_file_ok(path) or not panel_ui.reduce(self.panel_settings(), panel_ui.PROFILE_FILE_PREFIX + path):
            self.flash('Could not import profile. Check the file and available profile slots.')
            return
        self.panel_action(panel_ui.PROFILE_FILE_PREFIX + path)

    def export_driving_profile(self):
        settings = self.panel_settings()
        store = settings['input_profiles']
        profile = dict(input_map.find(store, store.get('active')) or store['profiles'][0])
        profile['setup'] = panel_ui.profile_snapshot(settings, store)
        path = filedialog.asksaveasfilename(title='Export the active driving profile', defaultextension='.json',
                                           filetypes=[('AIRSTINT profile', '*.json')])
        if path and input_map.save_store(profile, path):
            self.flash('Active profile exported')
        elif path:
            self.flash('Could not write the profile file')

    def queue_dashboard_action(self, action):
        if self.process is None or self.dashboard_commands is None:
            return False
        return self.dashboard_commands.append(action)

    def start(self):
        if self.process is not None or self.starting or self.closing: return
        if self._save_after is not None:
            self.root.after_cancel(self._save_after)
            self._save_after = None
        try:
            settings = validate({k:v.get() for k,v in self.vars.items()})
            save_settings(settings)
        except (ValueError, OSError) as exc:
            self.status.set('Setup needs attention | ' + str(exc))
            return
        self.session_failure = None
        self.starting = True
        self.startup_cancel.clear()
        self.start_button.config(state='disabled')
        self.stop_button.config(state='normal')
        self.status.set('Preparing controls automatically...')
        self.monitor_status.set('Preparing SteamVR and the selected output...')
        self.startup_thread = threading.Thread(target=prepare_session,
            args=(settings, BASE, self.startup_cancel, self.startup_events, wait_for_wheel_host),
            name='AIRSTINT startup', daemon=True)
        self.startup_thread.start()

    def _finish_start(self, settings, port, token, lease=None):
        if self.startup_cancel.is_set() or self.closing:
            if lease: lease.close()
            else: stop_prepared_wheel(port, token)
            return
        try:
            try:                                                    # what the person changed while this was preparing (it can wait a long time for SteamVR) counts too
                fresh = validate({key: var.get() for key, var in self.vars.items()})
                fresh['wheel_output'] = settings['wheel_output']    # the wheel that was prepared is the wheel this session uses
                settings = fresh
            except (ValueError, tk.TclError, TypeError, json.JSONDecodeError):
                pass
            self.dashboard_settings = {key: settings[key] for key in DASHBOARD_KEYS}
            self.stop_file = BASE / ('.stop-' + uuid.uuid4().hex)
            self.monitor_token = uuid.uuid4().hex
            self.hub.token, self.hub.full, self.hub.live = self.monitor_token, None, None
            self.hub.pressed, self.hub.pressed_at = (), -1e9
            self.dashboard_commands = CommandQueue(self.monitor_token)
            self.dashboard_state = {}
            self.monitor_time = 0
            self.monitor_status.set('Starting: the wheel appears after the logo...')
            self.log_file = LOG.open('w', encoding='utf-8')
            self.wheel_lease = lease
            self.wheel_port, self.wheel_token = port, token
            self.process = subprocess.Popen(command(settings, self.stop_file, self.telemetry.getsockname()[1],
                self.monitor_token, port, token, panel_url=getattr(getattr(self, 'web', None), 'url', None)), cwd=BASE, stdout=self.log_file, stderr=subprocess.STDOUT,
                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            self.status.set('Starting | the wheel appears where you are looking')
        except (ValueError, OSError, subprocess.SubprocessError) as exc:
            if lease: lease.close()
            else: stop_prepared_wheel(port, token)
            self.wheel_lease = None
            if self.log_file:
                self.log_file.close()
                self.log_file = None
            self.status.set('Could not prepare controls | ' + str(exc))

    def _poll_startup(self):
        while True:
            try: event = self.startup_events.get_nowait()
            except queue.Empty: break
            kind = event[0]
            if kind == 'status' and not self.startup_cancel.is_set():
                self.status.set(event[1])
            elif kind == 'ready':
                self._finish_start(*event[1:])
            elif kind == 'error' and not self.startup_cancel.is_set():
                self.status.set('Could not prepare controls | ' + event[1])
                self.monitor_status.set(event[1] + '\nCorrect setup, then select Retry controls.')
            elif kind == 'finished':
                self.starting = False
                if self.process is None:
                    self.start_button.config(state='normal')
                    self.stop_button.config(state='disabled')
                    if self.startup_cancel.is_set(): self.status.set('Controls stopped.')
                    if self._stop_service_after: self._release_service(wait_for_it=self.closing)

    def stop(self):
        self._auto_start_pending = False
        if self.starting:
            self.startup_cancel.set()
            self.stop_button.config(state='disabled')
            self.status.set('Cancelling startup safely...')
            if self.process is None: return
        if self.process and self.process.poll() is None:
            try: self.stop_file.touch(exist_ok=True)
            except OSError as e:
                self.flash(f'Could not stop: {e}', seconds=8); return
            self.stop_button.config(state='disabled')
            self.status.set('Stopping safely...')

    def poll(self):
        self._poll_startup()
        if self.process and self.wheel_lease and self.wheel_lease.error and not self.session_failure:
            self.session_failure = "Wheel service connection lost | " + self.wheel_lease.error
            now = time.monotonic()
            self._auto_restarts = [t for t in self._auto_restarts if now - t < 120]
            self._restart_after_stop = len(self._auto_restarts) < 3 and not self.closing        # not a loop: three times in two minutes and it waits for the person
            self.stop()
        if self.closing and not self.starting and self.process is None:
            if self._stop_service_after: self._release_service(wait_for_it=True)
            self.root.destroy()
            return
        if self.xinput:
            slots = []
            polled = self.xinput.poll()
            slots = slot_summary(polled)
            for i, item in enumerate(polled):
                if item is None:
                    label = 'not connected'
                elif 'error' in item:
                    label = f"Windows error {item['error']}"
                else:
                    label = f"steer {item['steering']:+.2f}  throttle {item['throttle']:.2f}  brake {item['brake']:.2f}  {', '.join(item['buttons']) or 'no buttons'}"
                self.xinput_labels[i].set(f'Slot {i+1}: {label}')
            self.slot_info = slots
        else:
            self.xinput_labels[0].set('Windows input unavailable: ' + self.xinput_error)
            self.slot_info = [('Windows input unavailable', False)] + [('Not connected', False)] * 3
        data = self.hub.take_full()
        if self.process and data:
            try:
                self.dashboard_state = data
                if self.dashboard_commands:
                    self.dashboard_commands.acknowledge(data.get('command_port'), data.get('command_ack'))
                incoming_settings = data.get('settings')
                if incoming_settings is not None:
                    self.dashboard_settings, changed = persist_dashboard_changes(SETTINGS, self.dashboard_settings, incoming_settings)
                    for key, value in changed.items():
                        self.vars[key].set(json.dumps(value) if isinstance(value, dict) else value)
                self.monitor_time = time.monotonic()
                self.monitor_status.set(f"Left: {data.get('left_detail', 'unavailable')}\nRight: {data.get('right_detail', 'unavailable')}\nState: {data['state']}")
                self.monitor_values.set(f"Steering: {float(data['steering']):+.2f}    Throttle: {float(data['throttle']):.2f}    Brake: {float(data['brake']):.2f}")
                self.monitor_values.set(self.monitor_values.get()+f"\nWheel: {float(data.get('wheel_angle', 0)):+.1f} deg | Hand target: {float(data.get('hand_target', 0)):+.1f} deg | Speed: {float(data.get('wheel_velocity', 0)):+.1f} deg/s")
                self.monitor_buttons.set(f"Grip: {'engaged' if data['engaged'] else 'released'}   |   Buttons: {', '.join(data['buttons']) or 'none'}")
                self.monitor_buttons.set(self.monitor_buttons.get()+f"\nFFB reports: {data.get('ffb_reports', 0)} | Vibration pulses: {data.get('haptic_nonzero', 0)} | Errors: {data.get('haptic_errors', 0)}\nUnsupported effects: {', '.join(data.get('ffb_unsupported', [])) or 'none'}")
                if not self.closing:
                    self.status.set('Controls running | monitor values available in Live monitor')
            except (KeyError, TypeError, ValueError) as exc:
                if str(exc) != getattr(self, '_save_problem', None):        # said once, not ten times a second
                    self._save_problem = str(exc)
                    print(f'Settings from the controls were not saved: {type(exc).__name__}: {exc}', flush=True)
                    self.flash('A change in the headset could not be saved; check the log')
            except OSError as exc:
                self.monitor_status.set(f'Could not save VR settings: {exc}')
        elif self.process and self.monitor_time and time.monotonic()-self.monitor_time > 2:
            self.monitor_status.set('No recent input readings; check the log.')
        if self.process and self.process.poll() is not None:
            if self.wheel_lease:
                self.wheel_lease.close()
                self.wheel_lease = None
            code = self.process.returncode
            self.process = None
            if self.log_file: self.log_file.close(); self.log_file = None
            if self.stop_file:
                try: self.stop_file.unlink(missing_ok=True)
                except OSError: pass
            self.start_button.config(state='normal')
            self.stop_button.config(state='disabled')
            self.status.set(self.session_failure or ('Stopped' if code == 0 else f'Controls stopped with error {code}; open the log'))
            if self._restart_after_stop and not self.closing:
                self._restart_after_stop = False
                self._auto_restarts.append(time.monotonic())
                self.status.set('Reconnecting the wheel | starting the controls again...')
                self.root.after(2000, self.start)
            self.monitor_status.set('Controls stopped.')
            self.monitor_values.set('Steering: -    Throttle: -    Brake: -')
            self.monitor_buttons.set('Grip: -    Buttons: -')
            if self._stop_service_after: self._release_service(wait_for_it=self.closing)
            if self.closing: self.root.destroy(); return
        if self.process and self.dashboard_commands:
            self.dashboard_commands.send_pending(self.telemetry)
        self.capture_tick()
        self.root.after(100, self.poll)

    def check_setup(self):
        try:
            import openvr
            report = readiness_report(openvr)
            self.flash(readiness_line(report), seconds=8)           # the web window is the face: its notice, never a Windows box
        except Exception as exc:
            self.flash(f'Could not check SteamVR: {exc}', seconds=8)

    def open_tester(self):
        """The gamepad tester page, in the default browser. The address is fixed here; the page only asks for it (after telling the person a page will open)."""
        try: webbrowser.open(GAMEPAD_TESTER_URL)
        except Exception as exc: self.flash(f'Could not open the browser: {exc}')

    def open_kofi(self):
        """AIRSTINT's Ko-fi page, in the default browser. The address is fixed here (SUPPORT_URL); the page only asks for it."""
        try: webbrowser.open(SUPPORT_URL)
        except Exception as exc: self.flash(f'Could not open the browser: {exc}')

    def diagnostics_copy(self):
        """Builds the anonymous diagnostics report, saves it beside the exe and copies it to the clipboard. Nothing is sent anywhere."""
        import diagnostics
        try:
            text = diagnostics.build_report(VERSION, BASE, self.local_settings())
            DIAG_FILE.write_text(text, encoding='utf-8')
            self.root.clipboard_clear()
            self.root.clipboard_append(text)
            self.root.update()                                   # the clipboard keeps the text after this window's loop pauses
            self.flash(f'Diagnostics copied and saved as {DIAG_FILE.name} beside AIRSTINT', seconds=6)
            return True
        except Exception as exc:
            self.flash(f'Could not make the diagnostics: {exc}', seconds=8)
            return False

    def diagnostics_issue(self):
        """Copies the diagnostics, then opens a new GitHub bug report whose body asks for them to be pasted. The person reads and presses Submit."""
        if not self.diagnostics_copy():
            return
        import urllib.parse
        body = ('**What happened**\n\n\n**What I did before it happened**\n\n\n'
                '**Diagnostics** (AIRSTINT copied them: paste with Ctrl+V between the lines)\n```\n\n```\n')
        url = ISSUES_URL + '?' + urllib.parse.urlencode({'labels': 'bug', 'title': '[Bug] ', 'body': body}, quote_via=urllib.parse.quote)
        try: webbrowser.open(url)
        except Exception as exc: self.flash(f'Could not open the browser: {exc}')

    def open_game_controllers(self):
        try: subprocess.Popen(['control.exe', 'joy.cpl'])
        except OSError as exc: self.flash(f'Could not open Windows game controllers: {exc}', seconds=8)

    def open_log(self):
        if not LOG.exists(): LOG.touch()
        os.startfile(LOG)

    def close(self):
        if getattr(self, 'inspector', None) is not None:
            self.inspector.close()
        if self._save_after is not None:
            try: self.root.after_cancel(self._save_after)
            except tk.TclError: pass
            self._save_after = None
        self._stop_service_after = bool(self.vars['service_stops_with_app'].get())
        if self.starting or (self.process and self.process.poll() is None):
            self.closing = True
            self.stop()
        else:
            if self._stop_service_after: self._release_service(wait_for_it=True)
            self.root.destroy()

def styled_question(root, title, heading, detail, yes_text, no_text):
    """A two-button question in the app's own dark look, for the one question that must be answered before the window exists. True for yes."""
    answer = []
    win = tk.Toplevel(root)
    win.title(title)
    win.configure(bg='#0A0B0D', padx=26, pady=22)
    win.resizable(False, False)
    win.attributes('-topmost', True)
    tk.Label(win, text=heading, bg='#0A0B0D', fg='#F1F3F6', font=('Segoe UI Semibold', 14), anchor='w', justify='left').pack(fill='x')
    tk.Label(win, text=detail, bg='#0A0B0D', fg='#AEB7C4', font=('Segoe UI', 10), wraplength=420, anchor='w', justify='left').pack(fill='x', pady=(8, 18))

    def choose(value):
        answer.append(value)
        win.destroy()
    row = tk.Frame(win, bg='#0A0B0D')
    row.pack(fill='x')
    yes = tk.Button(row, text=yes_text, command=lambda: choose(True), bg='#F1F3F6', fg='#050607', activebackground='#FFFFFF', relief='flat', padx=14, pady=8, font=('Segoe UI Semibold', 10))
    no = tk.Button(row, text=no_text, command=lambda: choose(False), bg='#1A1D22', fg='#F1F3F6', activebackground='#262A31', activeforeground='#F1F3F6', relief='flat', padx=14, pady=8, font=('Segoe UI', 10))
    yes.pack(side='left')
    no.pack(side='left', padx=(10, 0))
    win.protocol('WM_DELETE_WINDOW', lambda: choose(False))        # closing the question keeps the other copy
    win.bind('<Escape>', lambda e: choose(False))
    win.update_idletasks()
    win.geometry(f'+{(win.winfo_screenwidth() - win.winfo_width()) // 2}+{(win.winfo_screenheight() - win.winfo_height()) // 3}')
    win.focus_force()
    win.grab_set()
    root.wait_window(win)
    return bool(answer and answer[0])


def keep_one_copy(root):
    """False if this copy should quit because the user chose to keep an AIRSTINT that is already running."""
    if '--allow-multiple' in sys.argv:
        return True
    try:
        import single_instance
        def ask(count):
            return styled_question(
                root, 'AIRSTINT is already running',
                'Another copy of AIRSTINT is already open.',
                'It is asked to close first, so it stops its controls properly, and only ended if it does not. '
                'The racing wheel stays connected to your game either way.',
                'Close the other copy and continue here', 'Keep it and close this one')
        return single_instance.resolve(ask)
    except Exception as exc:
        print(f'Could not check for another AIRSTINT ({type(exc).__name__}): {exc}', flush=True)
        return True                      # never let the check itself block starting

def start_app_log():
    """The windowed exe has no console, so its own messages and crashes would go nowhere: they go to airstint-app.log beside the exe.
    (airstint.log is the controls' log; the controls start it afresh each time, so the two are kept apart.)"""
    if sys.stdout is not None:
        return
    rotate_log(path=APP_LOG)
    try:
        sys.stdout = APP_LOG.open('a', encoding='utf-8', buffering=1)
    except OSError:
        return
    sys.stderr = sys.stdout
    def log_crash(kind, value, trace):
        import traceback
        print(time.strftime('%Y-%m-%d %H:%M:%S'), 'AIRSTINT stopped with an error:', flush=True)
        traceback.print_exception(kind, value, trace, file=sys.stdout)
        sys.stdout.flush()
    sys.excepthook = log_crash

def main():
    start_app_log()
    rotate_log()
    print(f'{time.strftime("%Y-%m-%d %H:%M:%S")} AIRSTINT {VERSION}', flush=True)
    root = tk.Tk()
    root.withdraw()
    if not keep_one_copy(root):
        root.destroy()
        return
    app = App(root)
    import web_ui                           # the web window (web_ui.py) is the only window: the Tk root stays hidden as the engine
    web_ui.attach(app)
    if app._auto_start_pending:             # the hidden root never gets the 'shown' event that starts the controls
        app._auto_start_pending = False
        root.after(1200, app.start)
    try: root.mainloop()
    finally:
        web_ui.detach(app)
        if app.xinput: app.xinput.close()
        app.telemetry.close()

if __name__ == '__main__':
    if '--haptic-check' in sys.argv:
        if sys.stdout is None:
            sys.stdout = (BASE / 'haptic-check.log').open('w', encoding='utf-8', buffering=1)
            sys.stderr = sys.stdout
        from ffb_diagnostic import main as diagnostic_main
        raise SystemExit(diagnostic_main())
    if '--webview' in sys.argv:
        from web_window import main as web_window_main
        at = sys.argv.index('--webview')
        raise SystemExit(web_window_main(sys.argv[at + 1], sys.argv[at + 2] if len(sys.argv) > at + 2 else None))
    if '--webpanel' in sys.argv:
        from web_panel_host import main as web_panel_host_main
        at = sys.argv.index('--webpanel')
        raise SystemExit(web_panel_host_main(sys.argv[at + 1]))
    if '--bridge' in sys.argv:
        sys.argv.remove('--bridge')
        if sys.stdout is None:
            sys.stdout = LOG.open('a', encoding='utf-8', buffering=1)
            sys.stderr = sys.stdout
        from bridge import main as bridge_main
        raise SystemExit(bridge_main())
    main()

