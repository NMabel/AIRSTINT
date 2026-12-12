import importlib.util
import json
import os
import tempfile
import types
import unittest

_p = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools', 'controller_report.py')
_s = importlib.util.spec_from_file_location('controller_report', _p)
cr = importlib.util.module_from_spec(_s)
_s.loader.exec_module(cr)

PROFILE = '{fake}/input/fake_profile.json'


class FakeSystem:
    classes = {0: 1, 1: 2, 2: 2, 3: 4}
    roles = {1: 1, 2: 2}
    props = {'Prop_SerialNumber_String': 'LHR-ABCDEF123456', 'Prop_ModelNumber_String': 'Model X',
             'Prop_ManufacturerName_String': 'Acme', 'Prop_ControllerType_String': 'acme_ctrl',
             'Prop_InputProfilePath_String': PROFILE, 'Prop_RenderModelName_String': 'acme_model'}

    def getTrackedDeviceClass(self, i):
        return self.classes.get(i, 0)

    def getControllerRoleForTrackedDeviceIndex(self, i):
        return self.roles.get(i, 0)

    def getStringTrackedDeviceProperty(self, i, prop):
        return self.props[prop]

    def getRuntimeVersion(self):
        return '1.2.3'


def fake_openvr(runtime='', raise_init=False):
    ns = types.SimpleNamespace(
        k_unMaxTrackedDeviceCount=5, TrackedDeviceClass_Invalid=0, TrackedDeviceClass_HMD=1,
        TrackedDeviceClass_Controller=2, TrackedDeviceClass_GenericTracker=3,
        TrackedDeviceClass_TrackingReference=4, TrackedControllerRole_LeftHand=1,
        TrackedControllerRole_RightHand=2, VRApplication_Background=3)
    for n in FakeSystem.props:
        setattr(ns, n, n)

    def init(_):
        if raise_init:
            raise RuntimeError('no vr')
    ns.init = init
    ns.shutdown = lambda: None
    ns.VRSystem = FakeSystem
    ns.getRuntimePath = lambda: runtime
    ns.isHmdPresent = lambda: True
    ns.VRApplications = lambda: types.SimpleNamespace(isApplicationInstalled=lambda k: True)
    return ns


class ReportTests(unittest.TestCase):
    def test_devices_roles_classes(self):
        text = '\n'.join(cr.build_report(fake_openvr()))
        self.assertIn('Device 0: HMD', text)
        self.assertIn('Device 1: Controller (left hand)', text)
        self.assertIn('Device 2: Controller (right hand)', text)
        self.assertIn('Device 3: Base station', text)
        self.assertIn('Headset present: True', text)

    def test_serial_redaction(self):
        self.assertEqual(cr.redact_serial('LHR-ABCDEF123456'), '****3456')
        text = '\n'.join(cr.build_report(fake_openvr()))
        self.assertIn('****3456', text)
        self.assertNotIn('ABCDEF', text)

    def test_user_name_redaction(self):
        out = cr.redact(r'C:\Users\Alex\x and alex', ['Alex'])
        self.assertNotIn('lex', out)
        self.assertIn('<user>', out)

    def test_profile_parsing_with_comments(self):
        with tempfile.TemporaryDirectory() as d:
            res = os.path.join(d, 'drivers', 'fake', 'resources', 'input')
            os.makedirs(res)
            with open(os.path.join(res, 'fake_profile.json'), 'w') as f:
                f.write('{\n // comment\n "input_source": [\n {"path": "/user/hand/left/input/trigger", '
                        '"type": "trigger", "inputs": {"click": {}, "value": {}}}, /* x */\n'
                        ' {"path": "/user/hand/left/input/a", "type": "button", "inputs": {"touch": {}},},\n ]\n}')
            lines = '\n'.join(cr.describe_profile(d, PROFILE))
            self.assertIn('/user/hand/left/input/trigger  type=trigger  inputs=click,value', lines)
            self.assertIn('inputs=touch', lines)
            self.assertIn('drivers/fake/resources/input/fake_profile.json', lines)
            self.assertNotIn(d, lines)

    def test_profile_bad_json(self):
        with tempfile.TemporaryDirectory() as d:
            res = os.path.join(d, 'drivers', 'fake', 'resources', 'input')
            os.makedirs(res)
            with open(os.path.join(res, 'fake_profile.json'), 'w') as f:
                f.write('not json')
            self.assertIn('could not parse', '\n'.join(cr.describe_profile(d, PROFILE)))

    def test_steamvr_not_running(self):
        text = '\n'.join(cr.build_report(fake_openvr(raise_init=True)))
        self.assertIn('SteamVR not running', text)

    def test_main_exit_zero_and_file(self):
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, 'r.txt')
            self.assertEqual(cr.main(['--out', out, '--no-actions'], fake_openvr(raise_init=True)), 0)
            self.assertTrue(os.path.isfile(out))


if __name__ == '__main__':
    unittest.main()
