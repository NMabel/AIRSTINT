"""Opt-in integration check using a real virtual gamepad and simulated VR input.

Run from an elevated PowerShell only when no game is accepting controller input:
  $env:VC_TEST_VIRTUAL_PAD='1'; python -m unittest test_virtual_gamepad_integration -v
"""
import os
import sys
import time
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
import bridge
from xinput_reader import XInputReader

@unittest.skipUnless(os.environ.get('VC_TEST_VIRTUAL_PAD') == '1', 'requires explicit virtual-gamepad test')
class RealGamepadBridgeTest(unittest.TestCase):
    def test_simulated_vr_reaches_windows_and_resets(self):
        import openvr, vgamepad, overlay, action_input, hand_markers
        reader = XInputReader()
        pad = None
        try:
            before = reader.poll()
            free = [i for i, item in enumerate(before) if item is None]
            if not free: self.skipTest('no free XInput slots')
            pad = vgamepad.VX360Gamepad()
            real_factory = lambda: pad
            # Allow Windows to enumerate the newly attached controller.
            time.sleep(.5)
            connected = reader.poll(now=time.monotonic()+3)
            slots = [i for i in free if connected[i] is not None and 'error' not in connected[i]]
            self.assertEqual(len(slots), 1, f'Cannot identify virtual controller: {connected}')
            slot = slots[0]
            fake_pad_api = SimpleNamespace(VX360Gamepad=real_factory, XUSB_BUTTON=vgamepad.XUSB_BUTTON)
            class System:
                def getTrackedDeviceIndexForControllerRole(self, role):
                    return 1 if role == openvr.TrackedControllerRole_LeftHand else 2
                def getDeviceToAbsoluteTrackingPose(self, origin, prediction, poses):
                    import math
                    angle=math.radians(45 if len(samples) else 0)
                    poses[openvr.k_unTrackedDeviceIndex_Hmd].bPoseIsValid=True
                    poses[openvr.k_unTrackedDeviceIndex_Hmd].bDeviceIsConnected=True
                    for index, direction in ((1,-1),(2,1)):
                        poses[index].bPoseIsValid=True
                        poses[index].bDeviceIsConnected=True
                        poses[index].mDeviceToAbsoluteTracking.m[0][3]=direction*math.cos(angle)
                        poses[index].mDeviceToAbsoluteTracking.m[1][3]=direction*math.sin(angle)
            class Actions:
                def __init__(self, vr): pass
                def bound_labels(self): return {}
                def read(self): return {
                    'left':(True,True,.25),'right':(True,True,.75),
                    'buttons':{'button_03':True}, 'bound':{},
                    'sticks':{'left':(0.,0.),'right':(0.,0.)},
                    'stick_active':{'left':False,'right':False}, 'pads':{},
                }
            class Overlay:
                def __init__(self, *args, **kwargs): self.width = .52
                def actions(self): return []
                def dashboard_visible(self): return False
                def set_visible(self, *args): pass
                def set_wheel_picture(self, *args): pass
                def set_width(self, *args): pass
                def set_rates(self, *args): pass
                def render(self, *args, **kwargs): pass
                def close(self): pass
            class Splash:
                def __init__(self, *args): pass
                def update(self, *args): pass
                def close(self): pass
            samples=[]
            phase={'running':False}
            real_sleep=time.sleep
            def capture(_):
                real_sleep(.05)
                if phase['running']:
                    samples.append(reader.poll()[slot])
                    if len(samples) == 2: raise KeyboardInterrupt
            def spawn_pose(*_):
                phase['running']=True
                return ([0,0,0],[1,0,0],[0,1,0])
            arguments=['bridge.py','--gamepad','--input-mode','actions','--deadzone','0','--smoothing','0']
            with patch.object(sys,'argv',arguments), patch.dict(sys.modules, {'vgamepad':fake_pad_api}), \
                 patch.object(openvr,'init',return_value=System()), patch.object(openvr,'shutdown'), \
                 patch.object(bridge,'spawn_pose',side_effect=spawn_pose), \
                 patch.object(action_input,'ActionInput',Actions), patch.object(overlay,'Overlay',Overlay), \
                 patch.object(hand_markers,'HandMarkers',return_value=MagicMock()), \
                 patch.object(overlay,'Splash',Splash), patch.object(overlay,'SPLASH_SECONDS',0), \
                 patch.object(bridge.pacing.FramePacer,'wait',lambda self: capture(self.interval)):
                self.assertEqual(bridge.main(),0)
            self.assertEqual(len(samples),2)
            # The default XInput output reverses the bridge's steering sign.
            self.assertAlmostEqual(samples[1]['steering'],-.5,delta=.03)
            self.assertAlmostEqual(samples[1]['throttle'],.75,delta=.02)
            self.assertAlmostEqual(samples[1]['brake'],.25,delta=.02)
            self.assertIn('A',samples[1]['buttons'])
            neutral=reader.poll()[slot]
            self.assertEqual(neutral['steering'],0)
            self.assertEqual(neutral['throttle'],0)
            self.assertEqual(neutral['brake'],0)
            self.assertEqual(neutral['buttons'],[])
        finally:
            if pad is not None:
                pad.reset(); pad.update()
                del pad
            reader.close()

if __name__ == '__main__': unittest.main()
