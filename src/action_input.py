"""SteamVR Input (action) reader. Controller-neutral: SteamVR's binding menu decides which physical
control drives each action (see actions.json). Default bindings are shipped only for Index; every
other controller starts with no bindings and the user binds them in SteamVR."""
import ctypes
from pathlib import Path
import sys
import os
import time

from input_sources import DIGITAL_ACTIONS, GRAB_ACTIONS, PEDAL_ACTIONS, AXIS_ACTIONS, TOGGLE_ACTION, PLACE_ACTION, PLACE_ACTIONS, MAPPABLE
from input_map import RAW, SIDES

APP_KEY = 'application.generated.virtualcockpit'
ACTION_PREFIX = '/actions/racing/in/'
BOUND_NAME_SIZE = 256
MAX_ORIGINS = 8


class ActionInput:
    def __init__(self, vr, app_key=APP_KEY, manifest_name='virtual-cockpit.vrmanifest', base=None, actions_name='actions.json'):
        self.vr, self.api = vr, vr.VRInput()
        self.app_key = app_key
        base = Path(base) if base else Path(sys.executable).resolve().parent if getattr(sys, 'frozen', False) else Path(__file__).resolve().parent.parent
        self.applications = None
        self.manifest = str(base / manifest_name)
        try:
            self.applications = vr.VRApplications()
            self.applications.addApplicationManifest(self.manifest, True)
            self.applications.identifyApplication(os.getpid(), self.app_key)
        except Exception as exc:
            print(f'SteamVR application identification unavailable: {exc!r}', flush=True)
        self._set_manifest(str(base / actions_name))
        names = DIGITAL_ACTIONS + PEDAL_ACTIONS + AXIS_ACTIONS + tuple(RAW)
        self.handles = {name: self.api.getActionHandle(ACTION_PREFIX + name) for name in names}
        self.skeletons = {side: self.api.getActionHandle(f'{ACTION_PREFIX}skeleton_{side}') for side in ('left', 'right')}
        self.sources = {side: self.api.getInputSourceHandle(f'/user/hand/{side}') for side in ('left', 'right')}
        self.active = (vr.VRActiveActionSet_t * 1)()
        self.active[0].ulActionSet = self.api.getActionSetHandle('/actions/racing')

    def _set_manifest(self, path, attempts=4, wait=.5):
        """SteamVR's input server sometimes needs a little over the one second the client waits for it (it was seen to answer in 1.06 s
        right after the client gave up). It does remember the request, so asking again is quick: retry instead of failing the whole start."""
        for attempt in range(1, attempts + 1):
            try:
                self.api.setActionManifestPath(path)
                return
            except Exception as exc:
                if attempt == attempts or 'IPCError' not in type(exc).__name__:
                    raise
                print(f'SteamVR input did not answer in time (try {attempt} of {attempts}); asking again', flush=True)
                time.sleep(wait)

    def open_bindings(self):
        self.api.openBindingUI(self.app_key, self.active[0].ulActionSet, self.vr.k_ulInvalidInputValueHandle, False)

    def _digital(self, name, source=None):
        data = self.api.getDigitalActionData(self.handles[name], self.vr.k_ulInvalidInputValueHandle if source is None else source)
        return bool(data.bActive), bool(data.bActive and data.bState)

    def read(self):
        self.api.updateActionState(self.active)
        output = {'bindings': {}, 'buttons': {}, 'bound': {}}
        for side in ('left', 'right'):
            grab_active, grab = self._digital('steer_grab_' + side)
            output[side] = (bool(grab_active), grab, 0.0)
            output['bindings'][side] = {'grip': grab_active}
        # Pedals are not tied to a hand: whichever control the user bound to each action drives it.
        output['pedals'] = {}
        for name in PEDAL_ACTIONS:
            pedal = self.api.getAnalogActionData(self.handles[name], self.vr.k_ulInvalidInputValueHandle)
            output['pedals'][name[len('pedal_'):]] = max(0., min(1., float(pedal.x))) if pedal.bActive else 0.0
            output['bound'][name] = bool(pedal.bActive)
        for name in MAPPABLE:
            active, pressed = self._digital(name)
            output['buttons'][name] = pressed
            output['bound'][name] = active
        toggle_active, toggle = self._digital(TOGGLE_ACTION)
        output['buttons'][TOGGLE_ACTION] = toggle
        output['bound'][TOGGLE_ACTION] = toggle_active
        output['toggle_active'] = toggle_active
        # One Place wheel action, asked about each hand's own input source, so it can be bound on either or both hands.
        output['place'] = {side: self._digital(PLACE_ACTION, self.sources[side])[1] for side in ('left', 'right')}
        output['bound'][PLACE_ACTION] = self._digital(PLACE_ACTION)[0]
        output['inputs'], output['inputs_bound'] = self._read_inputs()
        output['sticks'], output['stick_active'] = {}, {}
        for side in ('left', 'right'):
            action = self.api.getAnalogActionData(self.handles['axis_' + side], self.vr.k_ulInvalidInputValueHandle)
            output['stick_active'][side] = bool(action.bActive)
            output['sticks'][side] = (float(action.x), float(action.y)) if action.bActive else (0.0, 0.0)
        return output

    def _read_inputs(self):
        """The `in_*` actions read from each hand's own input source: ({'left': {'a': bool, 'stick': (x, y), ...}, 'right': {...}},
        {action: True when it is bound on either hand}). input_map.Decoder turns this into the inputs held."""
        raw, bound = {}, {name: False for name in RAW}
        bound['skeleton'] = False
        for side in SIDES:
            values = {}
            for name, kind in RAW.items():
                if kind == 'boolean':
                    active, values[name[3:]] = self._digital(name, self.sources[side])
                else:
                    data = self.api.getAnalogActionData(self.handles[name], self.sources[side])
                    active = bool(data.bActive)
                    if kind == 'vector1':
                        values[name[3:]] = float(data.x) if active else 0.0
                    else:
                        values[name[3:]] = (float(data.x), float(data.y)) if active else (0.0, 0.0)
                bound[name] = bound[name] or active
            values['curl'] = self._curls(side)
            bound['skeleton'] = bound.get('skeleton', False) or values['curl'] is not None
            raw[side] = values
        return raw, bound

    def _curls(self, side):
        """The curl of thumb, index, middle, ring and pinky (0 straight .. 1 fully curled) from the controller's finger sensors, or None when SteamVR gives none."""
        handle = self.skeletons.get(side)
        try:
            if not self.api.getSkeletalActionData(handle).bActive:
                return None
            data = self.api.getSkeletalSummaryData(handle, self.vr.VRSummaryType_FromDevice)
            return [float(data.flFingerCurl[i]) for i in range(5)]
        except Exception:
            return None

    def bound_labels(self):
        """{action: 'Right Hand Trackpad' | None} from SteamVR's own binding data.

        Uses the raw function table: the pyopenvr wrappers for these two calls do not match the C API.
        Any failure leaves the label out; the panel then just says the action is bound/unbound."""
        labels = {}
        table = getattr(self.api, 'function_table', None)
        if table is None:
            return labels
        both = int(self.vr.VRInputString_Hand) | int(self.vr.VRInputString_InputSource)
        for name in MAPPABLE + (TOGGLE_ACTION,) + PLACE_ACTIONS + PEDAL_ACTIONS:
            try:
                origins = (ctypes.c_uint64 * MAX_ORIGINS)()
                error = table.getActionOrigins(self.active[0].ulActionSet, self.handles[name], origins, MAX_ORIGINS)
                if error:
                    labels[name] = None
                    continue
                parts = []
                for origin in origins:
                    if not origin:
                        continue
                    buffer = ctypes.create_string_buffer(BOUND_NAME_SIZE)
                    if table.getOriginLocalizedName(origin, buffer, BOUND_NAME_SIZE, both) == 0:
                        text = bytes(buffer.value).decode('utf-8', 'replace').strip()
                        if text and text not in parts:
                            parts.append(text)
                labels[name] = ' + '.join(parts) or None
            except Exception:
                labels[name] = None
        return labels
