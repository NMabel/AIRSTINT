"""Headless synthetic-force to real SteamVR haptic API check. No game or driver installation."""
import json
import struct
import time
from force_feedback import ForceFeedback, Haptics

def main():
    import openvr as vr
    from action_input import ActionInput
    started = False
    try:
        system = vr.init(vr.VRApplication_Overlay)
        started = True
        actions = ActionInput(vr)
        for _ in range(30):
            actions.read()
            time.sleep(.05)
        for role in (vr.TrackedControllerRole_LeftHand, vr.TrackedControllerRole_RightHand):
            device = system.getTrackedDeviceIndexForControllerRole(role)
            if device == vr.k_unTrackedDeviceIndexInvalid or not system.isTrackedDeviceConnected(device):
                raise RuntimeError('Both controllers must be connected for the live haptic check')
        h = Haptics(vr, gain=.15)
        for handle in h.handles:
            info, count = vr.VRInput().getActionBindingInfo(handle, (vr.InputBindingInfo_t * 16)())
            print(json.dumps({'haptic_action': handle, 'bindings': count, 'paths': [bytes(info[i].rchInputPathName).decode() for i in range(count)]}))
            if count == 0: raise RuntimeError('A haptic action has no controller binding')
        f = ForceFeedback()
        effect = bytearray(21)
        effect[0:2] = bytes((1,1)); effect[10] = 255
        struct.pack_into('<H', effect, 2, 0x7fff)
        f.report(0x11, effect)
        f.report(0x15, bytes((1,))+struct.pack('<h', 5000))
        f.report(0x1a, bytes((1,1,1)))
        for _ in range(5):
            actions.read(); f.heartbeat(); h.update(f.force()); time.sleep(.03)
        h.update(0., enabled=False)
        print(json.dumps({'synthetic_force': True, 'steamvr_calls_accepted': h.commands, 'nonzero_calls_accepted': h.nonzero_commands, 'errors': h.errors, 'last_error': h.last_error, 'game_ffb_verified': False}))
        return 0 if h.errors == 0 else 1
    except Exception as exc:
        print(json.dumps({'live_check': 'unavailable', 'reason': repr(exc), 'game_ffb_verified': False}))
        return 2
    finally:
        if started: vr.shutdown()

if __name__ == '__main__': raise SystemExit(main())
