import json
import os
from pathlib import Path
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from action_input import ActionInput
from input_sources import DIGITAL_ACTIONS, PEDAL_ACTIONS, AXIS_ACTIONS, MAPPABLE, PLACE_ACTIONS

BASE = Path(__file__).resolve().parent.parent

class FakeInput:
    def setActionManifestPath(self, path): self.path = path
    def getActionHandle(self, name): return name
    def getActionSetHandle(self, name): return 42
    def updateActionState(self, active): self.set = active
    def openBindingUI(self, *args): self.binding_args=args
    SOURCES = {'/user/hand/left': 111, '/user/hand/right': 222}
    def getInputSourceHandle(self, path): return self.SOURCES[path]
    def getDigitalActionData(self, handle, restriction):
        if handle.endswith('place_wheel'):       # bound on both hands; only the RIGHT hand's control is held down
            return SimpleNamespace(bActive=True, bState=restriction in (0, 222))
        return SimpleNamespace(bActive='button_05' not in handle, bState=handle.endswith(('left','button_01','shift_up')))
    def getAnalogActionData(self, handle, restriction):
        return SimpleNamespace(bActive='pedal_brake' not in handle and 'axis_right' not in handle,
                               x=.6 if handle.endswith('pedal_throttle') else .75, y=-.25)

class FakeApplications:
    def __init__(self): self.calls=[]
    def addApplicationManifest(self, path, temporary): self.calls.append(('add', path, temporary))
    def identifyApplication(self, process, key): self.calls.append(('identify', process, key))

class SlowServerInput(FakeInput):
    """SteamVR's input server answering after the client's one-second wait ran out, then promptly on the retry."""
    def __init__(self, failures): self.failures = failures; self.calls = 0
    def setActionManifestPath(self, path):
        self.calls += 1
        if self.calls <= self.failures:
            raise type('InputError_IPCError', (Exception,), {})('')
        self.path = path

class ManifestRetryTests(unittest.TestCase):
    def make(self, api, **kw):
        action = ActionInput.__new__(ActionInput)
        action.api = api
        return action

    def test_one_slow_answer_is_retried(self):
        api = SlowServerInput(1)
        self.make(api)._set_manifest('actions.json', wait=0)
        self.assertEqual((api.calls, api.path), (2, 'actions.json'))

    def test_gives_up_after_the_last_attempt(self):
        api = SlowServerInput(99)
        with self.assertRaises(Exception) as caught:
            self.make(api)._set_manifest('actions.json', attempts=3, wait=0)
        self.assertEqual((api.calls, type(caught.exception).__name__), (3, 'InputError_IPCError'))

    def test_other_errors_are_not_retried(self):
        class Broken(FakeInput):
            calls = 0
            def setActionManifestPath(self, path): self.calls += 1; raise ValueError('bad manifest')
        api = Broken()
        with self.assertRaises(ValueError): self.make(api)._set_manifest('x', wait=0)
        self.assertEqual(api.calls, 1)

class AssignInputs(FakeInput):
    """The six `in_*` actions: A is held on the LEFT hand only, the stick is pushed right on the RIGHT hand only, the pad is not bound."""
    def getDigitalActionData(self, handle, restriction):
        if '/in/in_' in handle:
            return SimpleNamespace(bActive=True, bState=handle.endswith('in_a') and restriction == 111)
        return super().getDigitalActionData(handle, restriction)
    def getAnalogActionData(self, handle, restriction):
        if handle.endswith('in_pad') or handle.endswith('_force'):
            return SimpleNamespace(bActive=False, x=.9, y=.9)
        if handle.endswith('in_stick'):
            return SimpleNamespace(bActive=restriction == 222, x=.8 if restriction == 222 else 0., y=-.1)
        return super().getAnalogActionData(handle, restriction)


class InputsTests(unittest.TestCase):
    def read(self, api):
        try: import openvr
        except ImportError: self.skipTest('openvr package not installed')
        with patch.object(openvr, 'VRInput', return_value=api), patch.object(openvr, 'VRApplications', return_value=FakeApplications()):
            return ActionInput(openvr).read()

    def test_each_hand_is_read_on_its_own_and_unbound_inputs_read_as_idle(self):
        data = self.read(AssignInputs())
        self.assertEqual(data['inputs']['left']['a'], True)
        self.assertEqual(data['inputs']['right']['a'], False)
        self.assertEqual(data['inputs']['right']['stick'], (.8, -.1))
        self.assertEqual(data['inputs']['left']['stick'], (0., 0.))
        self.assertEqual(data['inputs']['left']['pad'], (0., 0.))                  # not bound: idle, whatever the raw numbers say
        from input_map import RAW
        self.assertEqual(data['inputs_bound'], {**{name: True for name in RAW}, 'in_pad': False, 'in_pad_force': False, 'in_grip_force': False, 'skeleton': False})
        self.assertIsNone(data['inputs']['left']['curl'])                        # no skeleton from this fake: no curl
        self.assertEqual(data['inputs']['left']['pad_force'], 0.0)

    def test_the_decoder_turns_a_read_into_inputs_held(self):
        from input_map import Decoder
        held = Decoder().update(self.read(AssignInputs())['inputs'])
        self.assertEqual(held, {'left_a', 'right_stick_right'})

    def test_another_manifest_folder_can_be_used(self):
        try: import openvr
        except ImportError: self.skipTest('openvr package not installed')
        api = FakeInput()
        with patch.object(openvr, 'VRInput', return_value=api), patch.object(openvr, 'VRApplications', return_value=FakeApplications()):
            ActionInput(openvr, base='C:/probe', actions_name='probe-actions.json')
        self.assertTrue(api.path.replace('\\', '/').endswith('C:/probe/probe-actions.json'))


class ActionTests(unittest.TestCase):
    def test_actions_and_inactive_binding(self):
        try: import openvr
        except ImportError: self.skipTest('openvr package not installed')
        api = FakeInput()
        applications = FakeApplications()
        with patch.object(openvr, 'VRInput', return_value=api), patch.object(openvr, 'VRApplications', return_value=applications):
            actions = ActionInput(openvr)
            data = actions.read()
        self.assertTrue(applications.calls[0][2])
        self.assertEqual(applications.calls[1], ('identify', os.getpid(), 'application.generated.virtualcockpit'))
        self.assertEqual(data['left'], (True, True, 0.0))            # grab bound and held; pedals no longer belong to a hand
        self.assertEqual(data['right'], (True, False, 0.0))
        self.assertEqual(data['bindings']['right'], {'grip': True})
        self.assertEqual(data['pedals'], {'throttle': .6, 'brake': 0.0})   # the unbound brake action reads as released
        self.assertTrue(data['bound']['pedal_throttle'])
        self.assertFalse(data['bound']['pedal_brake'])
        self.assertTrue(data['buttons']['button_01'])
        self.assertFalse(data['buttons']['button_02'])
        self.assertFalse(data['buttons']['button_05'])               # unbound reads as not pressed
        self.assertFalse(data['bound']['button_05'])
        self.assertTrue(data['bound']['button_01'])
        self.assertEqual(data['sticks']['left'], (.75, -.25))
        self.assertEqual(data['sticks']['right'], (0., 0.))
        self.assertTrue(data['toggle_active'])
        # ONE action, asked about each hand's own input source: only the right hand's control is down
        self.assertEqual(data['place'], {'left': False, 'right': True})
        self.assertTrue(data['bound']['place_wheel'])
        self.assertEqual(api.set[0].ulActionSet, 42)
        actions.open_bindings()
        self.assertEqual(api.binding_args[0], 'application.generated.virtualcockpit')
        self.assertEqual(api.binding_args[1], 42)

    def test_bound_labels_use_steamvr_names_and_survive_failure(self):
        try: import openvr
        except ImportError: self.skipTest('openvr package not installed')
        class Table:
            def getActionOrigins(self, action_set, handle, origins, count):
                if handle.endswith('button_02'): return 1            # an API error -> no label
                if handle.endswith('button_01'):
                    origins[0] = 7
                return 0
            def getOriginLocalizedName(self, origin, buffer, size, bits):
                buffer.value = b'Right Hand Trackpad'
                return 0
        api = FakeInput(); api.function_table = Table()
        with patch.object(openvr, 'VRInput', return_value=api), patch.object(openvr, 'VRApplications', return_value=FakeApplications()):
            labels = ActionInput(openvr).bound_labels()
        self.assertEqual(labels['button_01'], 'Right Hand Trackpad')
        self.assertIsNone(labels['button_02'])                       # API error
        self.assertIsNone(labels['button_03'])                       # no origins = unbound
        self.assertEqual(set(labels), set(MAPPABLE) | set(PLACE_ACTIONS) | set(PEDAL_ACTIONS) | {'steer_toggle'})

    def test_bound_labels_empty_when_function_table_missing(self):
        try: import openvr
        except ImportError: self.skipTest('openvr package not installed')
        api = FakeInput()
        with patch.object(openvr, 'VRInput', return_value=api), patch.object(openvr, 'VRApplications', return_value=FakeApplications()):
            self.assertEqual(ActionInput(openvr).bound_labels(), {})

    def test_application_manifest_references_action_file(self):
        manifest=json.loads((BASE/'steamvr'/'virtual-cockpit.vrmanifest').read_text(encoding='utf-8-sig'))
        self.assertEqual(manifest['applications'][0]['action_manifest_path'],'actions.json')
        self.assertTrue((BASE/'steamvr'/'actions.json').exists())

    def test_every_code_action_is_declared_and_localised(self):
        manifest=json.loads((BASE/'steamvr'/'actions.json').read_text(encoding='utf-8'))
        declared={a['name'] for a in manifest['actions'] if '/in/' in a['name']}
        from input_map import RAW
        wanted={'/actions/racing/in/'+n for n in DIGITAL_ACTIONS+PEDAL_ACTIONS+AXIS_ACTIONS+tuple(RAW)+('skeleton_left','skeleton_right')}
        self.assertEqual(declared, wanted)
        text=manifest['localization'][0]
        for action in manifest['actions']:
            self.assertIn(action['name'], text)
        types={a['name'].rsplit('/',1)[1]:a['type'] for a in manifest['actions']}
        self.assertEqual({types[n] for n in DIGITAL_ACTIONS}, {'boolean'})
        self.assertEqual({types[n] for n in PEDAL_ACTIONS}, {'vector1'})
        self.assertEqual({types[n] for n in AXIS_ACTIONS}, {'vector2'})

    def test_index_default_binds_only_declared_actions_and_nothing_unverified_ships(self):
        manifest=json.loads((BASE/'steamvr'/'actions.json').read_text(encoding='utf-8'))
        binding=json.loads((BASE/'steamvr'/'bindings_index.json').read_text(encoding='utf-8'))
        names={a['name'] for a in manifest['actions']}
        sources=binding['bindings']['/actions/racing']['sources']
        outputs={value['output'] for source in sources for value in source['inputs'].values()}
        self.assertTrue(outputs <= names)
        self.assertEqual([d['controller_type'] for d in manifest['default_bindings']], ['knuckles'])
        self.assertEqual(manifest['default_bindings'][0]['binding_url'], 'bindings_index_assign.json')     # the default is the assign-by-wheel binding
        paths=[s['path'] for s in sources]
        self.assertEqual(len(paths), len(set(paths)))                 # one mode per physical control (the older, kept for reference, file)
        bound={o.rsplit('/',1)[1] for o in outputs}
        for essential in ('steer_grab_left','steer_grab_right','pedal_throttle','pedal_brake','steer_toggle','place_wheel','shift_up','shift_down'):
            self.assertIn(essential, bound)

    def test_the_six_assign_actions_are_declared_and_the_assign_default_binds_each_of_them_on_both_hands(self):
        from input_map import RAW
        manifest=json.loads((BASE/'steamvr'/'actions.json').read_text(encoding='utf-8'))
        types={a['name'].rsplit('/',1)[1]:a['type'] for a in manifest['actions']}
        text=manifest['localization'][0]
        for name, kind in RAW.items():
            self.assertEqual(types[name], kind)
            self.assertIn('/actions/racing/in/'+name, text)
        binding=json.loads((BASE/'steamvr'/'bindings_index_assign.json').read_text(encoding='utf-8'))
        sources=binding['bindings']['/actions/racing']['sources']
        names={a['name'] for a in manifest['actions']}
        outputs=[(s['path'], s['mode'], k, v['output']) for s in sources for k, v in s['inputs'].items()]
        self.assertTrue({o[3] for o in outputs} <= names)
        self.assertEqual(len({(s['path'], s['mode']) for s in sources}), len(sources))        # at most one source per physical control and mode
        for name in RAW:
            hands={o[0].split('/')[3] for o in outputs if o[3].endswith('/'+name)}
            self.assertEqual(hands, {'left','right'}, name)
        by_path={(o[0], o[1], o[2]): o[3].rsplit('/',1)[1] for o in outputs}
        self.assertEqual(by_path[('/user/hand/left/input/thumbstick','joystick','position')], 'in_stick')
        self.assertEqual(by_path[('/user/hand/right/input/thumbstick','joystick','position')], 'in_stick')
        self.assertEqual(by_path[('/user/hand/right/input/trackpad','trackpad','position')], 'in_pad')
        self.assertEqual(by_path[('/user/hand/right/input/trackpad','button','click')], 'in_pad_click')
        for essential in ('steer_grab_left','steer_grab_right','pedal_throttle','pedal_brake'):
            self.assertIn(essential, set(by_path.values()))

class SkeletonInput(AssignInputs):
    """The left hand's skeleton is active with the middle finger curled; the right hand's skeleton is not bound."""
    def getSkeletalActionData(self, handle):
        return SimpleNamespace(bActive=handle.endswith('skeleton_left'))
    def getSkeletalSummaryData(self, handle, kind):
        return SimpleNamespace(flFingerCurl=[0.1, 0.0, 0.9, 0.2, 0.3])


class FingerReadTests(unittest.TestCase):
    read = InputsTests.read

    def test_finger_curls_are_read_per_hand_and_an_unbound_hand_reads_none(self):
        data = self.read(SkeletonInput())
        self.assertEqual(data['inputs']['left']['curl'], [0.1, 0.0, 0.9, 0.2, 0.3])
        self.assertIsNone(data['inputs']['right']['curl'])
        self.assertTrue(data['inputs_bound']['skeleton'])
        from input_map import Decoder
        held = Decoder().update(data['inputs'])
        self.assertIn('left_middle_curl', held)
        self.assertIn('left_middle_hard', held)

    def test_the_binding_gives_each_hand_its_skeleton(self):
        binding = json.load(open(BASE/'steamvr'/'bindings_index_assign.json', encoding='utf-8'))
        skeleton = binding['bindings']['/actions/racing']['skeleton']
        self.assertEqual({s['path'] for s in skeleton}, {'/user/hand/left/input/skeleton/left', '/user/hand/right/input/skeleton/right'})
        manifest = json.load(open(BASE/'steamvr'/'actions.json', encoding='utf-8'))
        kinds = {a['name']: a for a in manifest['actions']}
        for s in skeleton:
            self.assertEqual(kinds[s['output']]['type'], 'skeleton')
            self.assertTrue(kinds[s['output']]['skeleton'].startswith('/skeleton/hand/'))

class AssignBindingTests(unittest.TestCase):
    def test_every_assign_by_wheel_action_is_bound_on_both_hands_and_the_manifest_types_match(self):
        import json
        from input_map import RAW
        binding = json.load(open(BASE/'steamvr'/'bindings_index_assign.json', encoding='utf-8'))
        manifest = json.load(open(BASE/'steamvr'/'actions.json', encoding='utf-8'))
        sources = binding['bindings']['/actions/racing']['sources']
        types = {a['name'].rsplit('/', 1)[1]: a['type'] for a in manifest['actions']}
        for name, kind in RAW.items():
            self.assertEqual(types.get(name), kind, name)
            for side in ('left', 'right'):
                bound = [s for s in sources if s['path'].startswith(f'/user/hand/{side}/') and any(i['output'].endswith('/' + name) for i in s['inputs'].values())]
                self.assertEqual(len(bound), 1, (name, side))


if __name__ == '__main__': unittest.main()
