import os
os.environ['AIRSTINT_NO_PICTURES'] = '1'                  # tests never draw the real controllers from the Steam install
import sys
import io
from contextlib import redirect_stdout, redirect_stderr, contextmanager
import unittest
from types import SimpleNamespace
from unittest.mock import patch
import bridge
import hand_markers
from controls import Hand

class FakePad:
    def __init__(self): self.reports=[]; self.reset()
    def reset(self): self.state={'steering':0,'throttle':0,'brake':0,'buttons':set()}
    def left_joystick_float(self, x_value_float, y_value_float): self.state['steering']=x_value_float
    def right_trigger_float(self, value_float): self.state['throttle']=value_float
    def left_trigger_float(self, value_float): self.state['brake']=value_float
    def press_button(self, button): self.state['buttons'].add(button)
    def update(self): self.reports.append({**self.state, 'buttons':set(self.state['buttons'])})

class FakeMarkers:
    """The hand markers without SteamVR: remembers what it was told."""
    updates = []
    closed = 0
    def __init__(self, vr): pass
    def update(self, positions, centre, width, head, show=True): self.updates.append((positions, width, show))
    def close(self): FakeMarkers.closed += 1

class FakeOverlay:
    width = .52
    dashboard = False
    angles = []
    pictures = []
    widths = []
    def __init__(self,*args,**kwargs): self.closed=False
    def actions(self): return []
    def dashboard_visible(self): return self.dashboard
    def render(self,*args,**kwargs): self.angles.append(args[0])
    def set_visible(self,*args): pass
    def set_wheel_picture(self,image): self.pictures.append(image)
    def set_width(self,width): self.widths.append(width)
    def close(self): self.closed=True

@contextmanager
def calibration_fixture(vr, overlay, frames=1):
    """Exercise startup without contacting the desktop SteamVR overlay API."""
    notice = SimpleNamespace(closed=False)
    def close(): notice.closed = True
    notice.close = close
    notice.update = lambda *args: None
    pose = SimpleNamespace(bDeviceIsConnected=True, bPoseIsValid=True)
    tick = iter(range(10000))
    remaining = [frames]
    def sleep(seconds):
        if notice.closed:
            remaining[0] -= 1
            if remaining[0] <= 0: raise KeyboardInterrupt
    with patch.object(overlay, 'Splash', return_value=notice), patch.object(hand_markers, 'HandMarkers', FakeMarkers), \
         patch.object(bridge, 'pose_snapshot', return_value=[pose]*vr.k_unMaxTrackedDeviceCount), \
         patch.object(bridge.time, 'monotonic', side_effect=lambda:float(next(tick))*.01), \
         patch.object(bridge.time, 'sleep', side_effect=sleep), \
         patch.object(bridge.pacing.FramePacer, 'wait', lambda self: sleep(self.interval)):
        yield

class BridgeLoopTests(unittest.TestCase):
    def test_steering_toggle_action_drives_toggle_and_ignores_grip_changes(self):
        import openvr, overlay, action_input
        engaged=[]
        class RecordingSteering(bridge.Steering):
            def update(self,*args,**kwargs):
                result=super().update(*args,**kwargs)
                engaged.append(self.engaged)
                return result
        class System:
            def getTrackedDeviceIndexForControllerRole(self,role):
                return 1 if role == openvr.TrackedControllerRole_LeftHand else 2
            def getDeviceToAbsoluteTrackingPose(self,origin,predicted,poses):
                for i,x in ((1,-1.),(2,1.)):
                    poses[i].bPoseIsValid=poses[i].bDeviceIsConnected=True
                    poses[i].mDeviceToAbsoluteTracking.m[0][3]=x
        class Actions:
            def __init__(self,vr): self.index=0
            def bound_labels(self): return {}
            def read(self):
                toggle=(False,True,True,True,False,True)[self.index]
                grip=bool(self.index%2); self.index+=1
                return {'left':(True,grip,0.),'right':(True,grip,0.),'buttons':{'steer_toggle':toggle},
                        'sticks':{'left':(0.,0.),'right':(0.,0.)}, 'toggle_active':True, 'bound':{}}
        FakeOverlay.dashboard=False
        with patch.object(sys,'argv',['bridge.py','--mode','toggle']), \
             patch.object(openvr,'init',return_value=System()),patch.object(openvr,'shutdown'), \
             patch.object(bridge,'spawn_pose',return_value=([0,0,0],[1,0,0],[0,1,0])), \
             patch.object(bridge,'Steering',RecordingSteering),patch.object(action_input,'ActionInput',Actions), \
             patch.object(overlay,'Overlay',FakeOverlay),calibration_fixture(openvr,overlay,frames=6):
            FakeMarkers.updates, FakeMarkers.closed = [], 0
            self.assertEqual(bridge.main(),0)
        self.assertEqual(engaged,[False,True,True,True,True,False])
        self.assertTrue(FakeMarkers.updates)                       # the hand markers followed the hands every frame, sized to the wheel
        self.assertEqual(FakeMarkers.updates[0][1], .52)
        self.assertEqual(FakeMarkers.closed, 1)                    # and were taken down on the way out

    def test_dashboard_response_adjustments_are_in_persistable_telemetry(self):
        import openvr, overlay
        class ResponseOverlay(FakeOverlay):
            def actions(self): return ['tog:wheel_dynamics','set:held_response:Game resistance','inc:resistance_strength:1','inc:ffb_strength:-1',
                                       'inc:wheel_damping:1','tog:reverse_force','inc:wheel_inertia:-1']
        sent=[]
        FakeOverlay.dashboard=False
        with patch.object(sys,'argv',['bridge.py','--input-mode','legacy','--telemetry-port','12345','--telemetry-token','test']), \
             patch.object(openvr,'init',return_value=object()), patch.object(openvr,'shutdown'), \
             patch.object(bridge,'spawn_pose',return_value=([0,0,0],[1,0,0],[0,1,0])), \
             patch.object(bridge,'sample_hand',side_effect=[Hand(-1,0),Hand(1,0)]), \
             patch.object(bridge,'send_telemetry',side_effect=lambda *args,**kwargs:sent.append(kwargs)), \
             patch.object(overlay,'Overlay',ResponseOverlay), calibration_fixture(openvr,overlay):
            self.assertEqual(bridge.main(),0)
        live=[k['live'] for k in sent if 'live' in k]
        self.assertTrue(live and all(len(v)==3 for v in live))     # the fast desktop channel is being sent
        settings=[k for k in sent if 'settings' in k][-1]['settings']
        self.assertEqual(settings['resistance_strength'],.4)
        self.assertEqual(settings['ffb_strength'],.2)
        self.assertEqual(settings['wheel_damping'],9.)
        self.assertTrue(settings['wheel_dynamics'])
        self.assertTrue(settings['reverse_force'])
        self.assertEqual(settings['held_response'], 'Game resistance')
        self.assertEqual(settings['wheel_inertia'], 90.)
        from launcher import DASHBOARD_KEYS
        self.assertEqual(set(settings),set(DASHBOARD_KEYS))

    def test_a_steering_range_chosen_in_the_window_changes_the_running_steering_and_is_reported_back(self):
        import openvr, overlay
        from controls import Steering
        class RangeOverlay(FakeOverlay):
            done = False
            def actions(self):
                if RangeOverlay.done: return []
                RangeOverlay.done = True
                return ['set:steering_range:135', 'set:deadzone:0.05']
        ranges, sent = [], []
        class WatchedSteering(Steering):
            def update(self, *args, **kwargs):
                ranges.append((self.range, self.deadzone))
                return super().update(*args, **kwargs)
        RangeOverlay.done = False
        FakeOverlay.dashboard = False
        with patch.object(sys,'argv',['bridge.py','--input-mode','legacy','--telemetry-port','12345','--telemetry-token','test']),              patch.object(openvr,'init',return_value=object()), patch.object(openvr,'shutdown'),              patch.object(bridge,'spawn_pose',return_value=([0,0,0],[1,0,0],[0,1,0])),              patch.object(bridge,'sample_hand',side_effect=[Hand(-1,0),Hand(1,0)] * 50),              patch.object(bridge,'Steering',WatchedSteering),              patch.object(bridge,'send_telemetry',side_effect=lambda *args,**kwargs:sent.append(kwargs)),              patch.object(overlay,'Overlay',RangeOverlay), calibration_fixture(openvr,overlay,frames=4):
            self.assertEqual(bridge.main(),0)
        self.assertTrue(ranges and all(r == (135., .05) for r in ranges))   # from the first frame after the command, never the old 90
        self.assertEqual(ranges[-1], (135., .05))                            # and the chosen one is what steers now
        settings = [k for k in sent if 'settings' in k][-1]['settings']
        self.assertEqual((settings['steering_range'], settings['deadzone']), (135., .05))      # which the window then sees and saves

    def test_force_driven_angle_reaches_gamepad_and_render_and_survives_grip_release(self):
        import math, openvr, overlay
        pad = FakePad()
        fake_vgamepad = SimpleNamespace(VX360Gamepad=lambda:pad, XUSB_BUTTON=SimpleNamespace())
        FakeOverlay.dashboard = False
        FakeOverlay.angles = []
        hands = []
        for angle, grabbed in ((0,True),(45,True),(45,True),(45,False),(45,False),(45,False)):
            a = math.radians(angle)
            hands.extend([Hand(-math.cos(a),-math.sin(a),grabbed), Hand(math.cos(a),math.sin(a),grabbed)])
        with patch.object(sys,'argv',['bridge.py','--gamepad','--input-mode','legacy','--wheel-dynamics']), \
             patch.dict(sys.modules, {'vgamepad':fake_vgamepad}), \
             patch.object(openvr,'init',return_value=object()), patch.object(openvr,'shutdown'), \
             patch.object(bridge,'spawn_pose',return_value=([0,0,0],[1,0,0],[0,1,0])), \
             patch.object(bridge,'sample_hand',side_effect=hands), patch.object(overlay,'Overlay',FakeOverlay), \
             calibration_fixture(openvr, overlay, frames=6):
            self.assertEqual(bridge.main(), 0)
        self.assertLess(pad.reports[4]['steering'], 0.)  # first released frame: the game gets the mirror of the wheel you see (joy.cpl: left = higher)
        for angle, report in zip(FakeOverlay.angles, pad.reports[1:-1]):
            self.assertAlmostEqual(-angle/90, report['steering'], delta=.04)  # configured default deadzone; mirrored for the game
        self.assertEqual(pad.reports[-1]['steering'], 0.)  # shutdown still neutral

    def run_bridge(self, dashboard=False, failure=False):
        try: import openvr
        except ImportError: self.skipTest('openvr package not installed')
        import overlay
        pad=FakePad()
        fake_vgamepad=SimpleNamespace(VX360Gamepad=lambda:pad, XUSB_BUTTON=SimpleNamespace())
        FakeOverlay.dashboard=dashboard
        left=Hand(-1,0,True,.25)
        right=Hand(1,0,True,.8)
        calls=[left,right]
        def sample(*args):
            if failure: raise RuntimeError('simulated tracking failure')
            return calls.pop(0)
        args=['bridge.py','--gamepad','--input-mode','legacy']
        with patch.object(sys, 'argv', args), patch.dict(sys.modules, {'vgamepad':fake_vgamepad}), \
             patch.object(openvr,'init',return_value=object()), patch.object(openvr,'shutdown') as shutdown, \
             patch('builtins.input',return_value=''), patch.object(bridge,'spawn_pose',return_value=([0,0,0],[1,0,0],[0,1,0])), \
             patch.object(bridge,'sample_hand',side_effect=sample), patch.object(overlay,'Overlay',FakeOverlay), \
             calibration_fixture(openvr, overlay):
            result=bridge.main()
        shutdown.assert_called_once()
        return result,pad.reports
    def test_live_output_then_neutral_on_shutdown(self):
        code,reports=self.run_bridge()
        self.assertEqual(code,0)
        self.assertEqual(reports[1]['throttle'],.8)
        self.assertEqual(reports[1]['brake'],.25)
        self.assertEqual(reports[-1],{'steering':0,'throttle':0,'brake':0,'buttons':set()})
    def test_dashboard_neutralizes_inputs(self):
        code,reports=self.run_bridge(dashboard=True)
        self.assertEqual(code,0)
        self.assertEqual(reports[0]['throttle'],0)
        self.assertEqual(reports[0]['brake'],0)
    def test_action_binding_to_mapped_gamepad_button(self):
        try: import openvr
        except ImportError: self.skipTest('openvr package not installed')
        import overlay
        import action_input
        pad=FakePad()
        fake_vgamepad=SimpleNamespace(VX360Gamepad=lambda:pad, XUSB_BUTTON=SimpleNamespace(XUSB_GAMEPAD_A=4096))
        class System:
            def getTrackedDeviceIndexForControllerRole(self, role):
                return 1 if role == openvr.TrackedControllerRole_LeftHand else 2
            def getDeviceToAbsoluteTrackingPose(self, origin, predicted, poses):
                for index, x in ((1,-1.),(2,1.)):
                    poses[index].bPoseIsValid=True
                    poses[index].bDeviceIsConnected=True
                    poses[index].mDeviceToAbsoluteTracking.m[0][3]=x
        class Actions:
            def __init__(self,vr): pass
            def bound_labels(self): return {}
            def read(self): return {'left':(True,True,.2),'right':(True,True,.8),'buttons':{'button_03':True}, 'sticks':{'left':(0.,0.),'right':(0.,0.)}, 'bound':{}}
        FakeOverlay.dashboard=False
        args=['bridge.py','--gamepad','--input-mode','actions']
        with patch.object(sys,'argv',args), patch.dict(sys.modules,{'vgamepad':fake_vgamepad}), \
             patch.object(openvr,'init',return_value=System()), patch.object(openvr,'shutdown'), \
             patch('builtins.input',return_value=''), patch.object(bridge,'spawn_pose',return_value=([0,0,0],[1,0,0],[0,1,0])), \
             patch.object(action_input,'ActionInput',Actions), patch.object(overlay,'Overlay',FakeOverlay), \
             calibration_fixture(openvr, overlay):
            self.assertEqual(bridge.main(),0)
        self.assertEqual(pad.reports[1]['buttons'],{4096})
        self.assertEqual(pad.reports[-1]['buttons'],set())

    def test_dashboard_changes_mapping_in_running_bridge(self):
        try: import openvr
        except ImportError: self.skipTest('openvr package not installed')
        import overlay, action_input
        pad=FakePad()
        fake_vgamepad=SimpleNamespace(VX360Gamepad=lambda:pad, XUSB_BUTTON=SimpleNamespace(XUSB_GAMEPAD_B=8192))
        class System:
            def getTrackedDeviceIndexForControllerRole(self, role):
                return 1 if role == openvr.TrackedControllerRole_LeftHand else 2
            def getDeviceToAbsoluteTrackingPose(self, origin, predicted, poses):
                for index, x in ((1,-1.),(2,1.)):
                    poses[index].bPoseIsValid=True
                    poses[index].bDeviceIsConnected=True
                    poses[index].mDeviceToAbsoluteTracking.m[0][3]=x
        class Actions:
            def __init__(self,vr): pass
            def bound_labels(self): return {}
            def read(self): return {'left':(True,True,0),'right':(True,True,0),'buttons':{'button_03':True}, 'sticks':{'left':(0.,0.),'right':(0.,0.)}, 'bound':{}}
        class MapOverlay(FakeOverlay):
            def actions(self): return ['btn:button_03:pad:next']
            def dashboard_visible(self): return False
        args=['bridge.py','--gamepad','--input-mode','actions']
        with patch.object(sys,'argv',args), patch.dict(sys.modules,{'vgamepad':fake_vgamepad}), \
             patch.object(openvr,'init',return_value=System()), patch.object(openvr,'shutdown'), \
             patch('builtins.input',return_value=''), patch.object(bridge,'spawn_pose',return_value=([0,0,0],[1,0,0],[0,1,0])), \
             patch.object(action_input,'ActionInput',Actions), patch.object(overlay,'Overlay',MapOverlay), \
             calibration_fixture(openvr, overlay):
            self.assertEqual(bridge.main(),0)
        self.assertEqual(pad.reports[1]['buttons'],{8192})
        self.assertEqual(pad.reports[-1]['buttons'],set())

    def test_placing_moves_the_wheel_with_the_hand_and_holds_the_game_neutral(self):
        try: import openvr
        except ImportError: self.skipTest('openvr package not installed')
        import overlay, action_input
        pad=FakePad()
        fake_vgamepad=SimpleNamespace(VX360Gamepad=lambda:pad, XUSB_BUTTON=SimpleNamespace())
        step=[0]
        class System:
            def getTrackedDeviceIndexForControllerRole(self, role):
                return 1 if role == openvr.TrackedControllerRole_LeftHand else 2
            def getDeviceToAbsoluteTrackingPose(self, origin, predicted, poses):
                k=min(max(step[0]-1,0),3)                      # the right hand slides 5 cm outwards per frame while placing
                for index, x in ((1,-.15),(2,.15+.05*k)):
                    poses[index].bPoseIsValid=True
                    poses[index].bDeviceIsConnected=True
                    poses[index].mDeviceToAbsoluteTracking.m[0][3]=x
        class Actions:
            def __init__(self,vr): pass
            def bound_labels(self): return {}
            def read(self):
                step[0]+=1
                placing=2<=step[0]<=5                          # the Place wheel binding is held on loop passes 2-5
                return {'left':(True,False,.2),'right':(True,False,.8),'buttons':{}, 'sticks':{'left':(0.,0.),'right':(0.,0.)},
                        'bound':{}, 'place':{'left':False,'right':placing}}
        class PlaceOverlay(FakeOverlay):
            centres=[]
            def place(self, centre, right, up): self.centres.append(tuple(centre))
        PlaceOverlay.centres=[]
        FakeOverlay.dashboard=False
        args=['bridge.py','--gamepad','--input-mode','actions','--deadzone','0','--smoothing','0']
        with patch.object(sys,'argv',args), patch.dict(sys.modules,{'vgamepad':fake_vgamepad}),              patch.object(openvr,'init',return_value=System()), patch.object(openvr,'shutdown'),              patch('builtins.input',return_value=''), patch.object(bridge,'spawn_pose',return_value=([0,0,0],[1,0,0],[0,1,0])),              patch.object(action_input,'ActionInput',Actions), patch.object(overlay,'Overlay',PlaceOverlay),              calibration_fixture(openvr, overlay, frames=9):
            self.assertEqual(bridge.main(),0)
        # The hand at 3 o'clock was at 20 cm when the button went down and slid out to 30 cm, so the wheel followed that
        # 10 cm outwards (not the 20 cm the hand already was from the centre) and never moved anywhere else.
        self.assertTrue(PlaceOverlay.centres)
        xs=[c[0] for c in PlaceOverlay.centres]
        self.assertAlmostEqual(max(xs), .10, places=3)
        self.assertTrue(all(c[1]==0 and c[2]==0 for c in PlaceOverlay.centres))
        # Throttle reaches the game before and after placing, and is neutral during it.
        throttle=[r['throttle'] for r in pad.reports]
        self.assertIn(.8, throttle)
        first, last = throttle.index(.8), len(throttle)-1-throttle[::-1].index(.8)
        self.assertGreater(last, first)
        self.assertTrue(any(v==0 for v in throttle[first:last]))

    def test_both_hands_on_opposite_sides_carry_the_wheel_and_turn_it_to_face_the_head(self):
        try: import openvr
        except ImportError: self.skipTest('openvr package not installed')
        import math, overlay, action_input
        pad=FakePad()
        fake_vgamepad=SimpleNamespace(VX360Gamepad=lambda:pad, XUSB_BUTTON=SimpleNamespace())
        step=[0]
        class System:
            def getTrackedDeviceIndexForControllerRole(self, role):
                return 1 if role == openvr.TrackedControllerRole_LeftHand else 2
            def getDeviceToAbsoluteTrackingPose(self, origin, predicted, poses):
                for index, x in ((1,-.15),(2,.15)):             # the wheel's 9 and 3 o'clock
                    poses[index].bPoseIsValid=True
                    poses[index].bDeviceIsConnected=True
                    poses[index].mDeviceToAbsoluteTracking.m[0][3]=x
                head=poses[0]
                head.bPoseIsValid=True; head.bDeviceIsConnected=True
                m=head.mDeviceToAbsoluteTracking.m               # the head stands 1 m to the right of and 1 m in front of the wheel
                m[0][3]=1.0; m[1][3]=0.0; m[2][3]=1.0
        class Actions:
            def __init__(self,vr): pass
            def bound_labels(self): return {}
            def read(self):
                step[0]+=1
                held=2<=step[0]<=5
                return {'left':(True,False,0.),'right':(True,False,0.),'buttons':{}, 'sticks':{'left':(0.,0.),'right':(0.,0.)},
                        'bound':{}, 'place':{'left':held,'right':held}}
        class PlaceOverlay(FakeOverlay):
            rights=[]
            def place(self, centre, right, up): self.rights.append(tuple(right))
        PlaceOverlay.rights=[]
        FakeOverlay.dashboard=False
        args=['bridge.py','--gamepad','--input-mode','actions']
        with patch.object(sys,'argv',args), patch.dict(sys.modules,{'vgamepad':fake_vgamepad}),              patch.object(openvr,'init',return_value=System()), patch.object(openvr,'shutdown'),              patch('builtins.input',return_value=''), patch.object(bridge,'spawn_pose',return_value=([0,0,0],[1,0,0],[0,1,0])),              patch.object(action_input,'ActionInput',Actions), patch.object(overlay,'Overlay',PlaceOverlay),              calibration_fixture(openvr, overlay, frames=8):
            self.assertEqual(bridge.main(),0)
        self.assertTrue(PlaceOverlay.rights)
        x,y,z=PlaceOverlay.rights[-1]
        # the wheel turned 45 degrees towards the head: its right axis is (cos 45, 0, -sin 45) when it faces (+x, +z)
        self.assertAlmostEqual(x, math.cos(math.radians(45)), places=3)
        self.assertAlmostEqual(z, -math.sin(math.radians(45)), places=3)

    def run_pedal_bridge(self, extra=()):
        import openvr, overlay, action_input
        pad=FakePad()
        fake_vgamepad=SimpleNamespace(VX360Gamepad=lambda:pad, XUSB_BUTTON=SimpleNamespace())
        class System:
            def getTrackedDeviceIndexForControllerRole(self, role):
                return 1 if role == openvr.TrackedControllerRole_LeftHand else 2
            def getDeviceToAbsoluteTrackingPose(self, origin, predicted, poses):
                for index, x in ((1,-1.),(2,1.)):
                    poses[index].bPoseIsValid=True; poses[index].bDeviceIsConnected=True
                    poses[index].mDeviceToAbsoluteTracking.m[0][3]=x
        class Actions:
            def __init__(self,vr): pass
            def bound_labels(self): return {}
            def read(self):       # hands carry no trigger values any more: the pedal ACTIONS (bound to any control) do
                return {'left':(True,False,0.),'right':(True,False,0.),'buttons':{}, 'sticks':{'left':(0.,0.),'right':(0.,0.)},
                        'bound':{}, 'pedals':{'throttle':.7,'brake':.2}, 'place':{'left':False,'right':False}}
        FakeOverlay.dashboard=False
        args=['bridge.py','--gamepad','--input-mode','actions',*extra]
        with patch.object(sys,'argv',args), patch.dict(sys.modules,{'vgamepad':fake_vgamepad}),              patch.object(openvr,'init',return_value=System()), patch.object(openvr,'shutdown'),              patch('builtins.input',return_value=''), patch.object(bridge,'spawn_pose',return_value=([0,0,0],[1,0,0],[0,1,0])),              patch.object(action_input,'ActionInput',Actions), patch.object(overlay,'Overlay',FakeOverlay),              calibration_fixture(openvr, overlay, frames=3):
            self.assertEqual(bridge.main(),0)
        return pad.reports
    def test_pedals_follow_the_throttle_and_brake_actions_and_the_flip_swaps_them(self):
        try: import openvr
        except ImportError: self.skipTest('openvr package not installed')
        reports=self.run_pedal_bridge()
        self.assertEqual((reports[1]['throttle'], reports[1]['brake']), (.7, .2))
        flipped=self.run_pedal_bridge(('--swap-pedals',))
        self.assertEqual((flipped[1]['throttle'], flipped[1]['brake']), (.2, .7))

    def test_error_still_sends_neutral(self):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code,reports=self.run_bridge(failure=True)
        self.assertIn('RuntimeError', out.getvalue())
        self.assertIn('simulated tracking failure', err.getvalue())
        self.assertEqual(code,1)
        self.assertEqual(reports[-1],{'steering':0,'throttle':0,'brake':0,'buttons':set()})

if __name__ == '__main__': unittest.main()
