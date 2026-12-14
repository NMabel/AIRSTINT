"""Experimental SteamVR-to-XInput bridge. Run --help before using."""
import argparse
import json
import math
import socket
from telemetry import send as send_telemetry
from dashboard_commands import CommandReceiver
import panel_ui
import pacing
from wheel_model import WheelModel
import rig
from stereo_wheel import StereoWheelWorker
import game_telemetry
import mesh_render
from placement import Placement, cross
from xinput_reader import XInputReader, slot_summary
import time
import traceback
from pathlib import Path
from controls import Hand, Steering
import controls
from input_sources import (TOGGLE_ACTION, validate_button_map, wheel_button_numbers, gamepad_button_names)
import input_map
import input_router
import assign_page


BUTTON_OPTIONS = ('None', 'A', 'B', 'X', 'Y', 'LB', 'RB', 'Start', 'Back')

def next_button_mapping(value):
    return BUTTON_OPTIONS[(BUTTON_OPTIONS.index(value)+1) % len(BUTTON_OPTIONS)]

BUTTON_CONSTANTS = {'A':'A', 'B':'B', 'X':'X', 'Y':'Y', 'LB':'LEFT_SHOULDER', 'RB':'RIGHT_SHOULDER', 'Start':'START', 'Back':'BACK',
                    'DPAD_UP':'DPAD_UP', 'DPAD_DOWN':'DPAD_DOWN', 'DPAD_LEFT':'DPAD_LEFT', 'DPAD_RIGHT':'DPAD_RIGHT'}
def pressed_gamepad_buttons(button_state, button_map):
    """XUSB button constant names for every pressed action that has a gamepad button."""
    return {BUTTON_CONSTANTS[name] for name in gamepad_button_names(button_state, button_map)}

def pose_snapshot(vr, system):
    """Read compositor poses and fall back to controller-state poses during Dashboard focus changes."""
    poses = (vr.TrackedDevicePose_t * vr.k_unMaxTrackedDeviceCount)()
    system.getDeviceToAbsoluteTrackingPose(vr.TrackingUniverseStanding, 0, poses)
    role_indices = (system.getTrackedDeviceIndexForControllerRole(vr.TrackedControllerRole_LeftHand),
                    system.getTrackedDeviceIndexForControllerRole(vr.TrackedControllerRole_RightHand))
    need_fallback = any(index == vr.k_unTrackedDeviceIndexInvalid or not poses[index].bPoseIsValid for index in role_indices)
    if not need_fallback:
        return poses
    for index in range(vr.k_unMaxTrackedDeviceCount):
        if system.getTrackedDeviceClass(index) != vr.TrackedDeviceClass_Controller:
            continue
        try:
            ok, _state, pose = system.getControllerStateWithPose(vr.TrackingUniverseStanding, index)
            if ok and pose.bPoseIsValid and pose.bDeviceIsConnected:
                poses[index] = pose
        except Exception:
            pass
    return poses

class RecenterCountdown:
    """Wait for the dashboard to close, then allow hands to return to the wheel."""
    def __init__(self, seconds=5):
        self.seconds = seconds
        self.pending = False
        self.deadline = None

    def request(self):
        self.pending = True
        self.deadline = None

    def cancel(self):
        self.pending = False
        self.deadline = None

    def lamps(self, now):
        return max(0, math.ceil(self.deadline - now)) if self.deadline is not None else 0

    def tick(self, dashboard_open, now):
        if not self.pending: return False, ''
        if dashboard_open:
            self.deadline = None
            return False, 'Close dashboard to recenter'
        if self.deadline is None: self.deadline = now + self.seconds
        remaining = self.deadline - now
        if remaining > 0: return False, f'Recentering in {math.ceil(remaining)}s'
        self.pending = False
        self.deadline = None
        return True, 'Recentering'

def adjust_wheel_setting(action, width, x, y, z):
    step = .05
    if action == 'size_down': width = max(.2, width-step)
    elif action == 'size_up': width = min(1.5, width+step)
    elif action == 'left': x = max(-1., x-step)
    elif action == 'right': x = min(1., x+step)
    elif action == 'down': y = max(-1., y-step)
    elif action == 'up': y = min(1., y+step)
    elif action == 'farther': z = max(-1., z-step)
    elif action == 'closer': z = min(1., z+step)
    return tuple(round(value, 3) for value in (width, x, y, z))


def project(position, center, right, up):
    delta = [position[i] - center[i] for i in range(3)]
    return tuple(sum(delta[i]*axis[i] for i in range(3)) for axis in (right, up))


def adjust_calibration(center, right, up, offset_x=0, offset_y=0, offset_z=0, tilt=0, yaw=0):
    """The wheel as drawn: the spawn frame moved by the offsets (measured along the spawn axes), turned by `yaw` about
    the vertical axis through its own centre (positive swings its right edge towards the player), then pitched by
    `tilt` about its own horizontal axis (positive tips the top towards the player)."""
    normal = [right[1]*up[2]-right[2]*up[1], right[2]*up[0]-right[0]*up[2], right[0]*up[1]-right[1]*up[0]]
    center = [center[i] + right[i]*offset_x + up[i]*offset_y + normal[i]*offset_z for i in range(3)]
    psi = math.radians(yaw)
    turned_right = [right[i]*math.cos(psi) + normal[i]*math.sin(psi) for i in range(3)]
    turned_normal = [normal[i]*math.cos(psi) - right[i]*math.sin(psi) for i in range(3)]
    angle = math.radians(tilt)
    up = [up[i]*math.cos(angle) + turned_normal[i]*math.sin(angle) for i in range(3)]
    return center, turned_right, up


def sample_hand(vr, system, role, center, right, up):
    index = system.getTrackedDeviceIndexForControllerRole(role)
    if index == vr.k_unTrackedDeviceIndexInvalid:
        return Hand(0, 0, tracked=False)
    ok, state, pose = system.getControllerStateWithPose(vr.TrackingUniverseStanding, index)
    if not ok or not pose.bPoseIsValid or not pose.bDeviceIsConnected:
        return Hand(0, 0, tracked=False)
    m = pose.mDeviceToAbsoluteTracking.m
    x, y = project([m[i][3] for i in range(3)], center, right, up)
    grip = bool(state.ulButtonPressed & (1 << vr.k_EButton_Grip))
    return Hand(x, y, grip, state.rAxis[1].x)


def action_hand(vr, system, poses, side, role, state, center, right, up):
    index = system.getTrackedDeviceIndexForControllerRole(role)
    if index == vr.k_unTrackedDeviceIndexInvalid:
        return Hand(0, 0, tracked=False), 'controller not found'
    pose = poses[index]
    if not pose.bDeviceIsConnected:
        return Hand(0, 0, tracked=False), 'controller disconnected'
    if not pose.bPoseIsValid:
        return Hand(0, 0, tracked=False), 'tracking unavailable'
    active, grip, trigger = state[side]
    bindings = state.get('bindings', {}).get(side, {})
    if not active:
        missing = [name for name in ('grip','trigger') if bindings.get(name) is False]
        reason = ('inactive binding: ' + ', '.join(missing)) if missing else 'input binding inactive'
        return Hand(0, 0, tracked=False), reason
    matrix = pose.mDeviceToAbsoluteTracking.m
    x, y = project([matrix[i][3] for i in range(3)], center, right, up)
    return Hand(x, y, grip, trigger), 'ready'


def json_argument(text):
    """A JSON argument: the text itself, or `@path` for a file the launcher wrote because the text was too long for a command line (the file is removed once read)."""
    if not text.startswith('@'):
        return text
    path = Path(text[1:])
    try:
        return path.read_text(encoding='utf-8')
    finally:
        try: path.unlink()
        except OSError: pass


def head_position(vr, poses):
    """World position of the headset, or None when it is not tracked."""
    head = poses[vr.k_unTrackedDeviceIndex_Hmd]
    if not head.bDeviceIsConnected or not head.bPoseIsValid:
        return None
    m = head.mDeviceToAbsoluteTracking.m
    position = (m[0][3], m[1][3], m[2][3])
    return position if all(math.isfinite(v) for v in position) else None


def controller_position(vr, system, poses, role):
    """World position of a controller, or None when it is missing or not tracked."""
    index = system.getTrackedDeviceIndexForControllerRole(role)
    if index == vr.k_unTrackedDeviceIndexInvalid:
        return None
    pose = poses[index]
    if not pose.bDeviceIsConnected or not pose.bPoseIsValid:
        return None
    m = pose.mDeviceToAbsoluteTracking.m
    return (m[0][3], m[1][3], m[2][3])


SPAWN_DISTANCE = .55   # metres in front of the eyes, along the horizontal gaze direction
SPAWN_DROP = .35       # metres below the eyes
def spawn_pose(vr, system, distance=SPAWN_DISTANCE, drop=SPAWN_DROP):
    """(centre, right, up) of a wheel placed in front of the headset, where the user is looking right now.

    Only the headset is needed. The wheel stays upright and faces the user along the horizontal part of the gaze, so
    looking up or down while it appears does not tilt it. Nothing about the hands is assumed."""
    head = pose_snapshot(vr, system)[vr.k_unTrackedDeviceIndex_Hmd]
    if not head.bPoseIsValid or not head.bDeviceIsConnected:
        raise RuntimeError('Headset tracking is unavailable')
    m = head.mDeviceToAbsoluteTracking.m
    x, z = m[0][0], m[2][0]          # the headset's own right axis, flattened onto the floor
    length = math.hypot(x, z)
    if length < .01 or not all(math.isfinite(v) for v in (x, z, m[0][3], m[1][3], m[2][3])):
        raise RuntimeError('Could not determine headset heading')
    right = [x / length, 0., z / length]
    forward = [right[2], 0., -right[0]]              # up x right: the way the headset faces
    eyes = [m[0][3], m[1][3], m[2][3]]
    centre = [eyes[0] + forward[0] * distance, eyes[1] - drop, eyes[2] + forward[2] * distance]
    return centre, right, [0., 1., 0.]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--gamepad', action='store_true', help='Create a virtual Xbox controller (requires ViGEmBus). Default is display only.')
    parser.add_argument('--wheel-output-port', type=int)
    parser.add_argument('--wheel-output-token')
    parser.add_argument('--ffb-strength', type=float, default=.25)
    parser.add_argument('--wheel-dynamics', action='store_true')
    parser.add_argument('--resistance-strength', type=float, default=.35)
    parser.add_argument('--wheel-damping', type=float, default=8.)
    parser.add_argument('--reverse-force', action='store_true')
    parser.add_argument('--held-response', choices=('Direct hands', 'Game resistance'), default='Direct hands')
    parser.add_argument('--steer-curve', choices=('linear', 'soft', 'sharp', 'custom'), default='linear')
    parser.add_argument('--curve-points', default='0.333,0.333,0.667,0.667')
    parser.add_argument('--status-style', choices=panel_ui.CHOICES['status_style'], default='colour')
    parser.add_argument('--desktop-text', choices=panel_ui.CHOICES['desktop_text'], default='normal')
    parser.add_argument('--wheel-style', choices=panel_ui.CHOICES['wheel_style'], default='airstint')
    parser.add_argument('--wheel-inertia', type=float, default=100.)
    parser.add_argument('--mode', choices=('hold', 'toggle'), default='hold')
    parser.add_argument('--button-map', default='{}', help='JSON: which wheel/gamepad button each SteamVR action sends')
    parser.add_argument('--input-profiles', default='{}', help='JSON: the assign-by-wheel profiles (input_map.py)')
    parser.add_argument('--spawn-distance', type=float, default=SPAWN_DISTANCE)
    parser.add_argument('--spawn-drop', type=float, default=SPAWN_DROP)
    parser.add_argument('--stop-file', help='Stop cleanly when this file exists')
    parser.add_argument('--telemetry-port', type=int)
    parser.add_argument('--telemetry-token')
    parser.add_argument('--steering-range', type=float, default=90)
    parser.add_argument('--deadzone', type=float, default=.03)
    parser.add_argument('--smoothing', type=float, default=.25)
    parser.add_argument('--swap-pedals', action='store_true')
    parser.add_argument('--input-mode', choices=('legacy','actions'), default='actions')
    parser.add_argument('--wheel-hidden', action='store_true')
    for name in ('wheel', 'panel', 'desktop'):
        parser.add_argument(f'--{name}-rate', choices=pacing.RATE_CHOICES, default='full')
    parser.add_argument('--wheel-width', type=float, default=.52)
    parser.add_argument('--wheel-opacity', type=float, default=1.0)
    parser.add_argument('--offset-x', type=float, default=0)
    parser.add_argument('--offset-y', type=float, default=0)
    parser.add_argument('--offset-z', type=float, default=0)
    parser.add_argument('--tilt', type=float, default=0)
    parser.add_argument('--yaw', type=float, default=0)
    parser.add_argument('--wheel-model', default='')
    parser.add_argument('--wheel-shading', choices=('lit', 'flat'), default='lit')
    parser.add_argument('--visual-curved', action='store_true')    # the wheel you see turns with the curved signal instead of with your hands
    parser.add_argument('--rev-off', action='store_true')       # the model's rev lights stay dark
    parser.add_argument('--rev-glow', type=float, default=100.0)
    parser.add_argument('--rev-bloom', type=float, default=50.0)
    parser.add_argument('--model-axis', choices=('auto', 'x', 'y', 'z'), default='auto')
    parser.add_argument('--model-flip', action='store_true')
    parser.add_argument('--wheel-3d', action='store_true', help='show the wheel model as a real 3D object (stereo window); experimental')
    parser.add_argument('--model-roll', type=float, default=0)
    parser.add_argument('--model-scale', type=float, default=100)
    parser.add_argument('--model-off', action='store_true')
    parser.add_argument('--hand-markers-off', action='store_true')   # the light-blue spheres on your hands in VR stay hidden
    parser.add_argument('--panel-url', default='')                   # the web page the headset panel can load (not used yet)
    parser.add_argument('--game-rev', action='store_true')      # rev lights follow the game's engine (F1 2013 UDP telemetry for now)
    args = parser.parse_args()
    try: button_map = validate_button_map(json.loads(json_argument(args.button_map)))
    except (ValueError, TypeError, OSError): parser.error('Invalid button mappings')
    try: input_profiles = input_map.clean_store(json.loads(json_argument(args.input_profiles)))
    except (ValueError, TypeError, OSError): input_profiles = input_map.new_store(None)
    if not math.isfinite(args.wheel_inertia) or not 0 <= args.wheel_inertia <= 100:
        parser.error('Virtual inertia must be 0-100 percent')
    if not math.isfinite(args.ffb_strength) or not 0 <= args.ffb_strength <= 1:
        parser.error('FFB strength must be between 0 and 1')
    if not math.isfinite(args.resistance_strength) or not 0 <= args.resistance_strength <= 1 or not math.isfinite(args.wheel_damping) or not 1 <= args.wheel_damping <= 30:
        parser.error('Resistance strength must be 0-1 and damping 1-30')
    try:
        import openvr as vr
        system = vr.init(vr.VRApplication_Overlay)
        pacing.enable_fine_timer()
    except (ImportError, Exception) as exc:
        print(f'SteamVR initialization failed ({type(exc).__name__}): {exc!r}. Start SteamVR and check its installation.')
        return 1
    pad = None
    telemetry_socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM) if args.telemetry_port and args.telemetry_token else None
    command_receiver = None
    if telemetry_socket:
        telemetry_socket.bind(('127.0.0.1', 0))
        telemetry_socket.setblocking(False)
        command_receiver = CommandReceiver(args.telemetry_token, args.telemetry_port, panel_ui.is_valid_action)
    wheel_socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM) if args.wheel_output_port and args.wheel_output_token else None
    overlay = markers = None
    wheel_model = None
    splash = None
    haptics = None
    from force_feedback import ForceFeedback, Haptics, receive_feedback
    feedback = ForceFeedback()
    if wheel_socket: wheel_socket.setblocking(False)
    try:
        from overlay import Splash, SPLASH_SECONDS
        splash = Splash(vr)
        actions = None
        if args.input_mode == 'actions':
            from action_input import ActionInput
            actions = ActionInput(vr)
            if wheel_socket:
                try: haptics = Haptics(vr, args.ffb_strength)
                except Exception as exc: print(f'Haptics unavailable: {exc!r}', flush=True)
        if args.gamepad:
            import vgamepad
            pad = vgamepad.VX360Gamepad()
        if pad:
            pad.reset()
            pad.update()
        print('Starting: showing the logo, then the wheel appears where you are looking.', flush=True)
        began = time.monotonic()
        tracked_since = None
        last_neutral = 0.0
        startup_pacer = pacing.FramePacer(1.0 / pacing.hmd_refresh_hz(vr, system))     # the show moves at the headset's rate
        while True:
            if args.stop_file and Path(args.stop_file).exists(): return 0
            now = time.monotonic()
            head = pose_snapshot(vr, system)[vr.k_unTrackedDeviceIndex_Hmd]
            if head.bDeviceIsConnected and head.bPoseIsValid:
                if tracked_since is None: tracked_since = now
            else:
                tracked_since = None
            ready = tracked_since is not None and now - tracked_since >= .2
            elapsed = now - began
            splash.update(elapsed)
            if wheel_socket and now - last_neutral >= .1:
                send_telemetry(wheel_socket, args.wheel_output_port, args.wheel_output_token,
                               healthy=False, steering=0.0, throttle=0.0, brake=0.0)
                last_neutral = now
            if ready and elapsed >= SPLASH_SECONDS:
                try:
                    base_calibration = spawn_pose(vr, system, args.spawn_distance, args.spawn_drop)
                    break
                except RuntimeError as exc:
                    print(f'Waiting to place the wheel: {exc}', flush=True)
                    tracked_since = None
            startup_pacer.wait()
        splash.close()
        splash = None
        print('Wheel placed in front of you.', flush=True)
        center, right, up = adjust_calibration(*base_calibration, args.offset_x, args.offset_y, args.offset_z, args.tilt, args.yaw)
        steering = Steering(mode=args.mode, steering_range=args.steering_range, deadzone=args.deadzone, smoothing=args.smoothing, curve=args.steer_curve, points=args.curve_points)
        if steering.mode == 'toggle': steering.reset(require_release=True)
        from wheel_dynamics import WheelDynamics
        dynamics = WheelDynamics(args.steering_range, args.resistance_strength, args.wheel_damping, args.reverse_force, args.held_response, args.wheel_inertia/100)
        last_reset = (id(steering), steering.reset_id)
        last_steering_event = None
        last_tick = time.monotonic()
        from overlay import Overlay
        hmd_hz, hz_checked = pacing.hmd_refresh_hz(vr, system), time.monotonic()
        desktop_hz = pacing.monitor_refresh_hz()
        last_stats = time.monotonic()
        overlay = Overlay(vr, center, right, up, args.wheel_width, args.wheel_opacity, hmd_hz, args.wheel_rate, args.panel_rate, panel_url=args.panel_url)
        try:
            from hand_markers import HandMarkers
            markers = HandMarkers(vr)                          # two tiny light-blue spheres on your hands, fading with distance from the wheel
        except Exception as exc:                               # a nicety: the wheel works without them
            markers = None
            print(f'Hand markers unavailable ({type(exc).__name__}: {exc})', flush=True)
        pacer = pacing.FramePacer(1.0 / hmd_hz)
        live_gate = None if args.desktop_rate == 'full' else pacing.Throttle(pacing.interval_for(hmd_hz, args.desktop_rate))
        print(f'Headset refresh {hmd_hz:.0f} Hz | wheel {args.wheel_rate} | panel {args.panel_rate}', flush=True)
        paused, visible, message = False, not args.wheel_hidden, 'Ready'
        if not visible: overlay.set_visible(False)
        swap_pedals = args.swap_pedals
        recenter = RecenterCountdown()
        try: xinput, slots, slots_at = XInputReader(), [], -10.0      # the Setup page lists the Windows controller slots, here as on the desktop
        except Exception: xinput, slots, slots_at = None, [], 0.0
        placement, was_placing = Placement(), False
        # Everything the panel shows or changes lives in this one dict. The desktop window reads it
        # back through telemetry, so both places always agree.
        panel = {'wheel_style': args.wheel_style, 'mode': steering.mode, 'steering_range': steering.range, 'deadzone': steering.deadzone,
                 'smoothing': steering.smoothing, 'swap_pedals': swap_pedals, 'wheel_visible': visible,
                 'wheel_width': args.wheel_width, 'wheel_opacity': args.wheel_opacity,
                 'offset_x': args.offset_x, 'offset_y': args.offset_y, 'offset_z': args.offset_z, 'tilt': args.tilt, 'yaw': args.yaw,
                 'wheel_dynamics': bool(args.wheel_dynamics), 'resistance_strength': args.resistance_strength,
                 'wheel_damping': args.wheel_damping, 'ffb_strength': args.ffb_strength,
                 'reverse_force': bool(args.reverse_force), 'held_response': args.held_response, 'steer_curve': args.steer_curve, 'curve_points': controls.format_points(args.curve_points),
                 'wheel_inertia': args.wheel_inertia, 'button_map': button_map, 'input_profiles': input_profiles,
                 'spawn_distance': args.spawn_distance, 'spawn_drop': args.spawn_drop, 'input_mode': args.input_mode,
                 'wheel_output': bool(wheel_socket), 'gamepad': bool(args.gamepad),
                 'wheel_rate': args.wheel_rate, 'panel_rate': args.panel_rate, 'desktop_rate': args.desktop_rate,
                 'status_style': args.status_style, 'desktop_text': args.desktop_text,
                 'wheel_model': args.wheel_model, 'model_axis': args.model_axis, 'model_flip': bool(args.model_flip),
                 'model_roll': float(args.model_roll), 'wheel_3d': bool(args.wheel_3d),
                 'model_scale': float(args.model_scale), 'model_on': not args.model_off, 'game_rev': bool(args.game_rev), 'wheel_shading': args.wheel_shading,
                 'visual_linear': not args.visual_curved, 'rev_lights': not args.rev_off, 'rev_glow': float(args.rev_glow), 'rev_bloom': float(args.rev_bloom),
                 'hand_markers': not args.hand_markers_off, 'intro': True}   # intro is a desktop-window setting; the bridge only carries it so the keys match
        game_listener, rev_state = None, None
        stereo, use_3d, last_width, rig_demo, rig_seen = None, False, None, False, None
        rig_highlight = None
        assign_view = assign_page.View()
        router = input_router.InputRouter()
        wheel_model, model_seen = WheelModel(rig_cache=rig.default_cache_dir()), -1      # the user's own wheel, drawn off the main thread
        last_message, message_time = message, time.monotonic()
        print('Running. Hold the grab binding to steer (or use the steering toggle binding). Ctrl+C exits.')
        print(f'SteamVR input mode: {args.input_mode}; hardware and in-game compatibility must be verified.')
        last_print = 0
        new_inputs, prev_inputs = set(), frozenset()      # inputs that came on since the last telemetry packet (press to bind)
        bound_labels, last_bound = {}, -10.0
        while True:
            if args.stop_file and Path(args.stop_file).exists(): break
            previous_source = steering.source
            reset_command = None
            remote_actions = command_receiver.receive(telemetry_socket) if command_receiver else []
            for action in overlay.actions() + remote_actions:
                if action == 'pause':
                    paused = not paused
                    steering.reset()
                    reset_command = action
                    message = 'Output paused' if paused else 'Output resumed'
                elif action == 'bindings':
                    if actions is None:
                        message = 'Bindings need actions input mode'
                    else:
                        try:
                            actions.open_bindings()
                            message = 'Opening SteamVR bindings'
                        except Exception as exc:
                            message = 'Could not open bindings; check log'
                            print(f'Opening SteamVR bindings failed: {exc!r}', flush=True)
                elif action == 'rig_demo':
                    rig_demo = not rig_demo
                    message = 'Playing the wheel parts' if rig_demo else 'Wheel parts demo stopped'
                elif action.startswith(panel_ui.RIG_HIGHLIGHT_PREFIX):
                    rig_highlight = action[len(panel_ui.RIG_HIGHLIGHT_PREFIX):] or None
                    continue
                elif action == 'recenter':
                    steering.reset(require_release=True)
                    reset_command = action
                    recenter.request()
                    message = 'Close dashboard to recenter'
                elif action == 'cancel_recenter':
                    recenter.cancel()
                    message = 'Recenter cancelled'
                elif action.startswith(panel_ui.MODEL_FILE_PREFIX):
                    args.wheel_model = panel['wheel_model'] = action[len(panel_ui.MODEL_FILE_PREFIX):]
                    message = 'Loading the wheel model' if args.wheel_model else 'Built-in wheel'
                elif action in panel_ui.DESKTOP_COMMANDS:
                    message = 'Use the desktop window for this'
                else:
                    changes = panel_ui.reduce(panel, action)
                    if not changes:
                        continue
                    panel.update(changes)
                    reposition = False
                    for key, value in changes.items():
                        if key == 'mode':
                            steering = Steering(mode=value, steering_range=steering.range, deadzone=steering.deadzone, smoothing=steering.smoothing, curve=steering.curve, points=steering.points)
                            steering.reset(require_release=True)
                            reset_command = action
                        elif key == 'steering_range':
                            steering.range = value
                            steering.reset(require_release=True)
                            reset_command = action
                        elif key == 'deadzone':
                            steering.deadzone = value
                            steering.reset(require_release=True)
                            reset_command = action
                        elif key == 'smoothing':
                            steering.smoothing = value
                        elif key == 'steer_curve':
                            steering.curve = value
                        elif key == 'curve_points':
                            steering.points = controls.clean_points(value)
                        elif key == 'swap_pedals':
                            swap_pedals = value
                        elif key == 'wheel_visible':
                            visible = value
                            overlay.set_visible(visible)
                        elif key == 'wheel_width':
                            args.wheel_width = value
                            last_width = None           # the loop below applies it (Wheel size only counts for the built-in wheel)
                        elif key == 'wheel_opacity':
                            args.wheel_opacity = value
                            overlay.set_opacity(value)
                        elif key in ('offset_x', 'offset_y', 'offset_z', 'tilt', 'yaw'):
                            setattr(args, key, value)
                            reposition = True
                        elif key in ('wheel_dynamics', 'reverse_force'):
                            setattr(args, key, value)
                            steering.reset(require_release=True)
                            reset_command = action
                        elif key in ('resistance_strength', 'wheel_damping', 'ffb_strength', 'held_response', 'wheel_inertia'):
                            setattr(args, key, value)
                        elif key == 'button_map':
                            button_map = value
                        elif key in ('spawn_distance', 'spawn_drop'):
                            setattr(args, key, value)
                            message = 'Press Recenter to place the wheel again'
                        elif key in ('wheel_rate', 'panel_rate', 'desktop_rate'):
                            setattr(args, key, value)
                            overlay.set_rates(hmd_hz, args.wheel_rate, args.panel_rate)
                            live_gate = None if args.desktop_rate == 'full' else pacing.Throttle(pacing.interval_for(hmd_hz, args.desktop_rate))
                        elif key in panel_ui.NEXT_START_KEYS:
                            message = 'Applies the next time controls start'
                    if reposition:
                        center, right, up = adjust_calibration(*base_calibration, args.offset_x, args.offset_y, args.offset_z, args.tilt, args.yaw)
                        overlay.place(center, right, up)
                        steering.reset(require_release=True)
                        reset_command = 'wheel repositioned'
            dashboard_open = overlay.dashboard_visible()
            overlay.set_visible(visible and not dashboard_open and not use_3d)
            recenter_now = time.monotonic()
            recenter_ready, recenter_message = recenter.tick(dashboard_open, recenter_now)
            if hasattr(overlay, 'show_recenter_countdown'):
                overlay.show_recenter_countdown(recenter.lamps(recenter_now))
            if recenter_message: message = recenter_message
            if recenter_ready:
                try:
                    base_calibration = spawn_pose(vr, system, args.spawn_distance, args.spawn_drop)
                    args.yaw = panel['yaw'] = 0.0               # the new spawn already faces where you look
                    center, right, up = adjust_calibration(*base_calibration, args.offset_x, args.offset_y, args.offset_z, args.tilt, args.yaw)
                    overlay.place(center, right, up)
                    message = 'Recentered'
                except RuntimeError as exc:
                    message = str(exc)
                steering.reset(require_release=True)
                reset_command = 'recenter completed'
            recenter_blocked = recenter.pending or recenter_ready
            state = {'buttons':{}, 'sticks':{'left':(0.0,0.0),'right':(0.0,0.0)}}
            button_state = {}
            routed = None
            if actions is None:
                left = sample_hand(vr, system, vr.TrackedControllerRole_LeftHand, center, right, up)
                rh = sample_hand(vr, system, vr.TrackedControllerRole_RightHand, center, right, up)
                left_detail = 'ready (legacy)' if left.tracked else 'tracking or legacy input unavailable'
                right_detail = 'ready (legacy)' if rh.tracked else 'tracking or legacy input unavailable'
            else:
                state = actions.read()
                button_state = state['buttons']
                routed = router.route(state, panel, wheel_model.rig)         # None until SteamVR has the assign-by-wheel inputs bound: then the action list below is used as before
                if routed:                                                   # the hold rules decide who is holding the wheel (the default rule is SteamVR's own grip grab)
                    for hand in ('left', 'right'):
                        state[hand] = (state[hand][0], routed.hold[hand], state[hand][2])
                if routed and 'wheel_toggle' in routed.events:
                    visible = not visible
                    panel['wheel_visible'] = visible
                    message = 'Wheel shown' if visible else 'Wheel hidden'
                if time.monotonic() - last_bound >= 2.0:
                    last_bound = time.monotonic()
                    bound_labels = {name: (text or ('bound' if state['bound'].get(name) else None))
                                    for name, text in actions.bound_labels().items()}
                poses = (vr.TrackedDevicePose_t * vr.k_unMaxTrackedDeviceCount)()
                system.getDeviceToAbsoluteTrackingPose(vr.TrackingUniverseStanding, 0, poses)
                left, left_detail = action_hand(vr, system, poses, 'left', vr.TrackedControllerRole_LeftHand, state, center, right, up)
                rh, right_detail = action_hand(vr, system, poses, 'right', vr.TrackedControllerRole_RightHand, state, center, right, up)
            placing = False
            if actions is not None:
                if not dashboard_open and not recenter_blocked:
                    wheel_frame = {'centre': center, 'right': right, 'up': up, 'base_right': base_calibration[1],
                                   'base_up': base_calibration[2], 'base_normal': cross(base_calibration[1], base_calibration[2]),
                                   'pitch_normal': cross(right, base_calibration[2]),
                                   'offsets': (args.offset_x, args.offset_y, args.offset_z), 'tilt': args.tilt, 'yaw': args.yaw}
                    positions = {'left': controller_position(vr, system, poses, vr.TrackedControllerRole_LeftHand),
                                 'right': controller_position(vr, system, poses, vr.TrackedControllerRole_RightHand)}
                    changes = placement.update(routed.place if routed else state.get('place', {}), positions, wheel_frame, head_position(vr, poses))
                else:
                    changes = placement.update({}, {}, {'centre': center, 'right': right, 'up': up, 'base_right': base_calibration[1],
                                                        'base_up': base_calibration[2], 'base_normal': cross(base_calibration[1], base_calibration[2]),
                                                        'offsets': (args.offset_x, args.offset_y, args.offset_z), 'tilt': args.tilt, 'yaw': args.yaw})
                if changes:
                    for key, value in changes.items():
                        setattr(args, key, value)
                    panel.update(changes)
                    center, right, up = adjust_calibration(*base_calibration, args.offset_x, args.offset_y, args.offset_z, args.tilt, args.yaw)
                    overlay.place(center, right, up)
                placing = placement.active
                if placing:
                    modes = set(placement.modes().values())
                    message = 'Placing the wheel: ' + ' and '.join(sorted({'move': 'moving', 'tilt': 'tilting', 'carry': 'carrying it to face you'}[m] for m in modes))
                if was_placing and not placing:
                    steering.reset(require_release=True)       # hands must let go of the grip before steering resumes
                    reset_command = 'placement ended'
                    message = 'Wheel placed'
                was_placing = placing
                if markers:
                    try:
                        markers.update({'left': controller_position(vr, system, poses, vr.TrackedControllerRole_LeftHand),
                                        'right': controller_position(vr, system, poses, vr.TrackedControllerRole_RightHand)},
                                       center, overlay.width, head_position(vr, poses), visible and not dashboard_open and panel['hand_markers'])
                    except Exception as exc:
                        print(f'Hand markers stopped ({type(exc).__name__}: {exc})', flush=True)
                        markers.close()
                        markers = None
            toggle_pressed = routed.steer_toggle if routed else bool(button_state.get(TOGGLE_ACTION))
            toggle_ready = steering.mode != 'toggle' or (routed.steer_toggle_bound if routed else bool(state.get('toggle_active')))
            sticks = routed.sticks if routed else state['sticks']
            if wheel_socket:
                receive_feedback(wheel_socket, args.wheel_output_port, args.wheel_output_token, feedback)
            game_force = feedback.force()
            # `wheel` is signed the way the 3D wheel and the panel turn (what you see). Measured in joy.cpl, that is the mirror of what a game expects (right = higher),
            # so the game gets -wheel (virtual wheel, Xbox stick) and the game's force comes back mirrored too.
            wheel, throttle, brake = steering.update(left, rh, enabled=not paused and not dashboard_open and not recenter_blocked and not placing and toggle_ready, toggle_pressed=toggle_pressed)
            healthy = (not paused and not dashboard_open and not recenter_blocked and not placing and toggle_ready and left.tracked and rh.tracked and
                       steering.geometry_valid and all(math.isfinite(v) for v in (left.x,left.y,left.trigger,rh.x,rh.y,rh.trigger,wheel,throttle,brake)))
            if actions is not None and state.get('pedals') is not None:
                # Pedals come from the actions the user bound in SteamVR (any control), not from either hand's trigger.
                throttle, brake = state['pedals']['throttle'], state['pedals']['brake']
            previous_geometry_invalid = not steering.geometry_valid
            generation = (id(steering), steering.reset_id)
            reset_this_tick = generation != last_reset
            if reset_this_tick:
                dynamics.reset()
                last_reset = generation
            dynamics.range = steering.range
            dynamics.strength, dynamics.damping, dynamics.reverse = args.resistance_strength, args.wheel_damping, args.reverse_force
            dynamics.held_response, dynamics.inertia = args.held_response, args.wheel_inertia/100
            tick = time.monotonic()
            dt, last_tick = tick-last_tick, tick
            if args.wheel_dynamics:
                wheel = dynamics.update(steering.delta_degrees, steering.engaged, -game_force, dt,
                                        enabled=healthy and not steering.require_release, deadzone=steering.deadzone)
                if not dynamics.valid:
                    healthy = False
                    steering.reset(require_release=True)
                wheel = controls.shape(wheel, steering.curve, steering.points)     # the game gets the response curve with the forces on too
                visual_angle = dynamics.angle if panel['visual_linear'] else wheel * steering.range
            elif panel['visual_linear']:                                          # the wheel you see follows your hands; the game still gets the curve
                visual_angle = max(-1., min(1., steering.raw)) * steering.range
            else:
                visual_angle = wheel * steering.range
            # Report transitions once, including the first sample after tracking loss.
            reason = reset_command
            if paused or dashboard_open or recenter_blocked or placing or not toggle_ready:
                reason = ('paused' if paused else 'dashboard open' if dashboard_open else 'recenter' if recenter_blocked
                          else 'placing wheel' if placing else 'toggle binding inactive')
            elif not left.tracked or not rh.tracked:
                reason = 'tracking or input unavailable'
            elif not all(math.isfinite(v) for hand in (left, rh) for v in (hand.x, hand.y, hand.trigger)):
                reason = 'nonfinite hand input'
            elif previous_geometry_invalid:
                reason = 'two-hand geometry invalid'
            elif args.wheel_dynamics and (dt < 0 or dt > .25):
                reason = 'frame interval out of range'
            elif steering.require_release:
                reason = reason or 'waiting for release'
            elif reset_this_tick and not reason:
                reason = 'steering reset'
            elif steering.near_hub:
                reason = 'hub: reduced angular sensitivity'
            elif previous_source and not steering.engaged and not reason:
                reason = 'wheel released'
            if reason and reason != last_steering_event:
                print(f'\nSteering | {reason} | hand={steering.source or previous_source or "none"}'
                      f' | radius L/R={math.hypot(left.x, left.y):.3f}/{math.hypot(rh.x, rh.y):.3f} m'
                      f' | L={left_detail} R={right_detail} | frame={dt * 1000:.1f} ms', flush=True)
            last_steering_event = reason
            if swap_pedals:
                throttle, brake = brake, throttle
            clock = time.monotonic()
            if xinput is not None and clock - slots_at >= 1.0:
                slots_at = clock
                try: slots = slot_summary(xinput.poll())
                except Exception: slots = []
            if message != last_message:
                last_message, message_time = message, clock
            wheel_model.configure(args.wheel_model, panel['model_axis'], panel['model_flip'], panel['model_roll'])
            using = bool(panel['model_on'])         # the file stays loaded while switched off, so it can be switched back at once
            if (wheel_model.rev, using) != model_seen:
                model_seen = (wheel_model.rev, using)
                overlay.set_wheel_picture(wheel_model.picture if using else None)
                if wheel_model.name: print(f'Wheel model: {wheel_model.status()[0]} | {wheel_model.status()[1]}' + (f' | controls: {rig.summary(wheel_model.rig)}' if wheel_model.rig else ''), flush=True)
            # A model of your own is shown at the size the file was made at, times your scale; the built-in wheel uses Wheel size.
            model_diameter = wheel_model.real_diameter * float(panel['model_scale']) / 100 if using and wheel_model.real_diameter else None
            shown_width = model_diameter / mesh_render.FILL if model_diameter else float(panel['wheel_width'])
            if shown_width != last_width:
                overlay.set_width(shown_width)
                last_width = shown_width
            want_3d = bool(panel['wheel_3d']) and using and wheel_model.fitted is not None and stereo is not False and not (stereo and stereo.failed)
            if want_3d and stereo is None:
                try:
                    stereo = StereoWheelWorker(vr, system, hmd_hz)
                    stereo.start()
                    print('3D wheel: stereo window started', flush=True)
                except Exception as exc:
                    stereo = False                  # could not start: stay with the flat wheel
                    print(f'3D wheel unavailable ({type(exc).__name__}): {exc}', flush=True)
                    message = '3D wheel unavailable; check log'
            if wheel_model.rig is not rig_seen:
                rig_seen = wheel_model.rig
                if rig_highlight and not any(c['id'] == rig_highlight for c in (rig_seen or {}).get('controls', ())):
                    rig_highlight = None
                panel_ui.set_part_choices(rig.choices(wheel_model.rig))
                panel_ui.set_assign_rig(wheel_model.rig)
            if panel['game_rev'] and game_listener is None:
                game_listener = game_telemetry.AutoListener()
                print(f'Game telemetry: listening for {game_listener.port}', flush=True)
            elif not panel['game_rev'] and game_listener is not None:
                game_listener.close()
                game_listener = None
            reading = game_listener.latest() if game_listener else None
            rev = game_telemetry.rev_level(reading)
            # Say what the rev lights are waiting for, so a silent failure is not a mystery.
            if game_listener is None:
                rev_state = None
            elif game_listener.error:
                if rev_state != 'error':
                    rev_state, message = 'error', 'Rev lights: ' + game_listener.error
                    print(message, flush=True)
            elif reading is not None:
                if rev_state != 'live':
                    rev_state, message = 'live', f'Rev lights: {reading.game} connected'
                    print(f'{message} ({reading.rpm:.0f} of {reading.max_rpm:.0f} rpm)', flush=True)
            elif rev_state == 'live':
                rev_state, message = 'lost', 'Rev lights: no data from the game'
                print(message, flush=True)
            elif rev_state is None:
                rev_state, message = 'waiting', 'Rev lights: waiting for a game (F1 2013 or Live for Speed)'
                print(message, flush=True)
            part_inputs = {}
            if routed:
                part_inputs = dict(routed.parts) if wheel_model.rig else {}
            elif wheel_model.rig:
                for action, pressed in button_state.items():
                    if pressed and action in panel['button_map']:
                        target = rig.part_for(action, panel['button_map'][action], wheel_model.rig)
                        if target:
                            part_inputs[target] = 1.0
            if stereo:
                if stereo.failed and panel['wheel_3d'] and message != '3D wheel stopped; showing the flat wheel':
                    message = '3D wheel stopped; showing the flat wheel'
                stereo.update(active=want_3d and visible and not dashboard_open, mesh=wheel_model.fitted, mesh_rev=wheel_model.rev,
                              centre=overlay.center, right=overlay.right, up=overlay.up, angle=visual_angle, rig=wheel_model.rig, demo=rig_demo, inputs=part_inputs, turns=routed.turn_totals if routed else None, rev=rev,
                              diameter=model_diameter or float(panel['wheel_width']) * mesh_render.FILL, opacity=float(panel['wheel_opacity']), shading=panel.get('wheel_shading', 'lit'), rev_lights=panel['rev_lights'], rev_glow=panel['rev_glow'],
                              hz=hmd_hz, rate=args.wheel_rate, highlight=rig_highlight)
            use_3d = bool(stereo) and want_3d and stereo.ready      # the flat wheel stays until the first 3D picture is up
            assign_levels = input_router.live_levels(state.get('inputs'), routed.hold) if routed else ()
            overlay.render(visual_angle,
                           {'s': panel, 'assign': assign_view.get(wheel_model), 'rig_demo': rig_demo, 'model_controls': len(wheel_model.rig['controls']) if wheel_model.rig else 0, 'model_diameter': model_diameter, 'model_preview': wheel_model.preview, 'model_status': wheel_model.status(), 'model_rev': wheel_model.rev, 'paused': paused, 'tracking': (left.tracked, rh.tracked),
                            'output': 'HID WHEEL' if wheel_socket else ('XINPUT GAMEPAD' if pad else 'MONITOR ONLY'),
                            'msg': message if clock-message_time < 2.6 else '', 'saved': telemetry_socket is not None,
                            'bound': bound_labels, 'slots': slots, 'assign_live': routed is not None, 'assign_levels': assign_levels,
                            'recenter_pending': recenter.pending, 'hmd_hz': hmd_hz, 'desktop_hz': desktop_hz},
                           throttle, brake, dashboard_open=dashboard_open)
            flip = input_router.flips(panel.get('input_profiles'))
            # what the game is sent: steering is the mirror of what you see (see above), then each axis is mirrored if Settings > Axes says so
            out_steer = (wheel if flip['steer'] else -wheel) if healthy else 0.0
            out_throttle = ((1. - throttle) if flip['throttle'] else throttle) if healthy else 0.0
            out_brake = ((1. - brake) if flip['brake'] else brake) if healthy else 0.0
            out_sticks = {side: ((-sticks[side][0] if flip[side[0] + 'x'] else sticks[side][0]) if healthy and actions is not None else 0.0,
                                 (-sticks[side][1] if flip[side[0] + 'y'] else sticks[side][1]) if healthy and actions is not None else 0.0) for side in ('left', 'right')}
            if wheel_socket:
                wheel_buttons = routed.wheel if routed else wheel_button_numbers(button_state, button_map)
                send_telemetry(wheel_socket, args.wheel_output_port, args.wheel_output_token,
                               healthy=healthy, steering=out_steer,
                               throttle=out_throttle, brake=out_brake,
                               buttons=wheel_buttons if healthy else [],
                               hat=routed.hat_position() if routed and healthy else 0,
                               hat2=routed.hat2_position() if routed and healthy else 0,
                               left_stick_x=out_sticks['left'][0], left_stick_y=out_sticks['left'][1],
                               right_stick_x=out_sticks['right'][0], right_stick_y=out_sticks['right'][1])
            if pad:
                pad.reset()
                if routed:
                    buttons = {BUTTON_CONSTANTS[n] for n in routed.gamepad_buttons()} if healthy else set()
                else:
                    buttons = pressed_gamepad_buttons(button_state, button_map) if healthy else set()
                for button in buttons:
                    pad.press_button(button=getattr(vgamepad.XUSB_BUTTON, 'XUSB_GAMEPAD_'+button))
                pad.left_joystick_float(x_value_float=out_steer, y_value_float=0)
                pad.right_trigger_float(value_float=throttle if healthy else 0.)
                pad.left_trigger_float(value_float=brake if healthy else 0.)
                pad.update()
            if wheel_socket:
                if haptics:
                    haptics.gain = args.ffb_strength
                    haptics.update(game_force, enabled=healthy and steering.engaged)
            if routed:                                                  # inputs that came on since the last packet, so a short tap is never missed (press to bind)
                new_inputs |= routed.inputs - prev_inputs
                prev_inputs = routed.inputs
            else:
                new_inputs, prev_inputs = set(), frozenset()
            if telemetry_socket and (live_gate is None or live_gate.due()):
                # Small, fast packet so the desktop panel moves at frame rate (the full state below goes out 5 times a second).
                game_buttons = [int(n) for n in (routed.wheel if routed else wheel_button_numbers(button_state, button_map)) if 1 <= int(n) <= 32] if healthy else []
                send_telemetry(telemetry_socket, args.telemetry_port, args.telemetry_token,
                               live=[round(visual_angle, 2), round(throttle, 3), round(brake, 3)],
                               game=[round(out_steer, 4), round(out_throttle, 4), round(out_brake, 4)],   # what the game is sent
                               ts=round(time.time(), 4),                  # when this frame was made, so the page can draw every one in its place
                               pressed=game_buttons,                       # the wheel buttons the game is being sent right now (the Drive page lights them)
                               **({'levels': assign_levels} if routed else {}),
                               **({'edges': sorted(new_inputs)[:40]} if new_inputs else {}))
                new_inputs = set()
            now = time.monotonic()
            if now-last_print >= .2:
                if telemetry_socket:
                    send_telemetry(telemetry_socket, args.telemetry_port, args.telemetry_token,
                                   command_port=telemetry_socket.getsockname()[1], command_ack=command_receiver.ack,
                                   paused=paused, dashboard_open=dashboard_open, recenter_pending=recenter.pending, hmd_hz=hmd_hz,
                                   left=left.tracked, right=rh.tracked, left_detail=left_detail, right_detail=right_detail, engaged=steering.engaged,
                                   steering=wheel, throttle=throttle, brake=brake,
                                   wheel_angle=visual_angle, hand_target=dynamics.target if args.wheel_dynamics else visual_angle,
                                   wheel_velocity=dynamics.velocity if args.wheel_dynamics else 0., wheel_dynamics=args.wheel_dynamics,
                                   held_response=args.held_response, wheel_inertia=args.wheel_inertia,
                                   ffb_force=feedback.force(), ffb_reports=feedback.reports,
                                   ffb_resolved_updates=feedback.resolved_updates,
                                   haptic_commands=haptics.commands if haptics else 0, haptic_errors=haptics.errors if haptics else 0,
                                   haptic_nonzero=haptics.nonzero_commands if haptics else 0,
                                   ffb_unsupported=[str(v) for v in feedback.unsupported], ffb_bad_reports=feedback.bad_reports,
                                   state=message if recenter_blocked else ('placing the wheel' if placing else 'dashboard open' if dashboard_open else ('paused' if paused else ('steering toggle not bound in SteamVR' if not toggle_ready else ('gamepad' if pad else 'wheel' if wheel_socket else 'monitor only')))),
                                   buttons=routed.held if routed else [k for k,v in button_state.items() if v], assign_live=routed is not None,
                                   bound=bound_labels, settings=panel)
                sx, sy = sticks['left']
                tx, ty = sticks['right']
                print(f'\rL:{left_detail} R:{right_detail} | grip:{steering.engaged} steering:{wheel:+.2f} throttle:{throttle:.2f} brake:{brake:.2f} sticks:L({sx:+.2f},{sy:+.2f}) R({tx:+.2f},{ty:+.2f}) buttons:{','.join(routed.held if routed else (k for k,v in button_state.items() if v)) or '-'}  ', end='', flush=True)
                last_print = now
            if now - last_stats >= 5.0:
                last_stats = now
                line = overlay.take_stats() if hasattr(overlay, 'take_stats') else ''
                if line: print(chr(10) + line + f' | dashboard_open={dashboard_open}', flush=True)
            if now - hz_checked >= 5.0:  # the user can change the headset's refresh rate in SteamVR while we run
                hz_checked = now
                current = pacing.hmd_refresh_hz(vr, system, hmd_hz)
                if abs(current - hmd_hz) > .5:
                    hmd_hz = current
                    pacer.set_interval(1.0 / hmd_hz)
                    overlay.set_rates(hmd_hz, args.wheel_rate, args.panel_rate)
                    live_gate = None if args.desktop_rate == 'full' else pacing.Throttle(pacing.interval_for(hmd_hz, args.desktop_rate))
            pacer.wait()
    except KeyboardInterrupt:
        print('\nStopped.')
    except Exception as exc:
        print(f'\nBridge stopped ({type(exc).__name__}): {exc!r}', flush=True)
        traceback.print_exc()
        return 1
    finally:
        if haptics:
            haptics.last = -math.inf
            haptics.update(0., enabled=False)
        if wheel_socket is not None:
            send_telemetry(wheel_socket, args.wheel_output_port, args.wheel_output_token, stop=True)
            wheel_socket.close()
        if telemetry_socket is not None:
            telemetry_socket.close()
        if overlay is not None:
            if stereo: stereo.stop()
            if game_listener is not None: game_listener.close()
            if wheel_model is not None: wheel_model.close()
            if markers: markers.close()
            overlay.close()
        if splash is not None:
            splash.close()
        if pad is not None:
            try:
                pad.reset()
                pad.update()
            except Exception as exc:
                print(f'Could not send neutral gamepad state: {exc}')
        vr.shutdown()
    return 0

if __name__ == '__main__':
    raise SystemExit(main())

