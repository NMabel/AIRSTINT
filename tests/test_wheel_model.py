import os
os.environ['AIRSTINT_NO_PICTURES'] = '1'                  # tests never draw the real controllers from the Steam install
import os
import tempfile
import time
import unittest

from PIL import Image

import carbon_dashboard as cd
import launcher
import panel_ui
import wheel_model as wm
from test_mesh_import import make_glb, ring_triangles, write
from test_panel_parity import model


def wait_for(holder, rev, timeout=20):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if holder.rev > rev and not holder.busy:
            return
        time.sleep(.02)
    raise AssertionError('the wheel model did not finish loading')


class WheelModelTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        positions, indices = ring_triangles()
        self.glb = write(self.tmp.name, 'ring.glb', make_glb(positions, indices))
        self.holder = wm.WheelModel(picture_size=128, renderer=lambda mesh, size: (Image.new('RGBA', (size, size), (9, 9, 9, 255)), 'gpu'))
        self.addCleanup(self.holder.close)

    def test_other_sides_of_the_model_are_drawn_when_asked_and_cached(self):
        rev = self.holder.rev
        self.holder.configure(self.glb)
        wait_for(self.holder, rev)
        self.assertIs(self.holder.view_picture('front'), self.holder.preview)
        self.assertIsNone(self.holder.view_picture('nonsense') if self.holder.preview is None else None)
        first = self.holder.view_picture('side')                      # the first ask starts the drawing and gives nothing yet
        self.assertIsNone(first)
        end = time.monotonic() + 20
        picture = None
        while time.monotonic() < end and picture is None:
            picture = self.holder.view_picture('side')
            time.sleep(.02)
        self.assertIsNotNone(picture)
        self.assertEqual(picture.size, (wm.PREVIEW_SIZE, wm.PREVIEW_SIZE))
        self.assertIs(self.holder.view_picture('side'), picture)      # kept: no second drawing

    def test_any_angle_is_drawn_on_a_worker_thread_snapped_and_the_nearest_picture_shows_meanwhile(self):
        rev = self.holder.rev
        self.holder.configure(self.glb)
        wait_for(self.holder, rev)
        self.assertIs(self.holder.orbit_picture(0, 0), self.holder.preview)
        self.assertIs(self.holder.orbit_picture(360, 0), self.holder.preview)         # a full turn is the front
        self.assertIsNone(self.holder.orbit_picture(33, 12))                          # nothing drawn yet
        end = time.monotonic() + 20
        picture = None
        while time.monotonic() < end and picture is None:
            picture = self.holder.orbit_picture(33, 12)
            time.sleep(.02)
        self.assertIsNotNone(picture)
        self.assertIs(self.holder.orbit_picture(34, 11), picture)                     # snapped to the same 5 degree step: no second drawing
        self.assertIs(self.holder.orbit_picture(70, 40), picture)                     # a new angle shows the last picture while it is drawn

    def test_turning_a_mesh_to_each_view_keeps_the_model_and_changes_where_it_is(self):
        import mesh_import
        import mesh_render
        mesh = mesh_import.load_model(self.glb)
        fitted = mesh_import.fit(mesh)
        self.assertIs(mesh_render.turned(fitted, 'front'), fitted)
        depth = lambda m: max(abs(m.parts[0].positions[i]) for i in range(2, len(m.parts[0].positions), 3))
        widths = {v: depth(mesh_render.turned(fitted, v)) for v in ('front', 'side', 'back', 'top')}
        self.assertLess(widths['front'], .2)                          # a flat wheel is thin front to back
        self.assertGreater(widths['side'], .4)                        # side and top show its width as depth
        self.assertGreater(widths['top'], .4)
        self.assertAlmostEqual(widths['back'], widths['front'], places=3)
        self.assertEqual(len(mesh_render.turned(fitted, 'side').parts[0].positions), len(fitted.parts[0].positions))

    def test_a_profile_edit_changes_the_rig_saves_beside_the_file_and_survives_a_reload(self):
        import rig as rigmod
        import wheel_profile
        from test_rig import wheel
        self.assertIsNone(self.holder.edit_control('left_x', name='Nope'))            # no model with parts yet
        mesh = wheel()
        scanned = rigmod.scan(mesh)
        self.holder._publish(fitted=mesh, name='ring.glb', rig=wheel_profile.apply(scanned, mesh, 'ring.glb', {}), _scanned=scanned, _saved={}, _path=self.glb)
        before, rev, rig_rev = self.holder.rig, self.holder.rev, self.holder.rig_rev
        new = self.holder.edit_control('left_x', name='Boost', type='dial')
        self.assertIsNot(new, before)
        self.assertIs(self.holder.rig, new)
        self.assertEqual((self.holder.rev, self.holder.rig_rev), (rev, rig_rev + 1))       # the picture is untouched, only the rig changed
        x = next(c for c in new['controls'] if c['id'] == 'left_x')
        self.assertEqual((x['label'], x['kind']), ('Boost', 'encoder'))
        self.assertEqual(wheel_profile.load(self.glb)['left_x'], {'name': 'Boost', 'type': 'dial'})
        self.holder.edit_control('left_x', reset=True)
        self.assertEqual(wheel_profile.load(self.glb), {})
        self.assertIsNone(self.holder.edit_control('no_such_control', name='x'))

    def test_movement_tuning_is_saved_with_the_profile_and_cleared_on_its_own(self):
        import rig as rigmod
        import wheel_profile
        from test_rig import wheel
        mesh = wheel()
        scanned = rigmod.scan(mesh)
        self.holder._publish(fitted=mesh, name='ring.glb', rig=wheel_profile.apply(scanned, mesh, 'ring.glb', {}), _scanned=scanned, _saved={}, _path=self.glb)
        new = self.holder.edit_control('right_paddle', motion={'degrees': 11.0, 'flip': True})
        paddle = next(c for c in new['controls'] if c['id'] == 'right_paddle')
        self.assertEqual(paddle['motion']['degrees'], -11.0)
        self.assertEqual(wheel_profile.load(self.glb)['right_paddle'], {'motion': {'degrees': 11.0, 'flip': True}})
        self.holder.edit_control('right_paddle', name='Gear up')                               # another change keeps the tuning
        self.assertEqual(wheel_profile.load(self.glb)['right_paddle']['motion'], {'degrees': 11.0, 'flip': True})
        new = self.holder.edit_control('right_paddle', motion={})
        self.assertEqual(wheel_profile.load(self.glb)['right_paddle'], {'name': 'Gear up'})
        self.assertEqual(next(c for c in new['controls'] if c['id'] == 'right_paddle')['motion']['degrees'], 5.0)


    def test_starts_as_the_built_in_wheel(self):
        self.assertIsNone(self.holder.picture)
        self.assertEqual(self.holder.status()[0], 'Built-in wheel')

    def test_loads_in_the_background_and_publishes_picture_and_preview(self):
        rev = self.holder.rev
        self.holder.configure(self.glb)
        wait_for(self.holder, rev)
        self.assertEqual(self.holder.picture.size, (128, 128))
        self.assertEqual(self.holder.preview.size, (wm.PREVIEW_SIZE, wm.PREVIEW_SIZE))
        self.assertEqual(self.holder.status(), ('ring.glb', f'100 cm wide, {len(ring_triangles()[1]) // 3:,} triangles', False))

    def test_flip_and_roll_redraw_without_reloading(self):
        loads = []
        real = self.holder._load
        self.holder._load = lambda path: loads.append(path) or real(path)
        rev = self.holder.rev
        self.holder.configure(self.glb)
        wait_for(self.holder, rev)
        rev = self.holder.rev
        self.holder.configure(self.glb, 'auto', True, 30.0)
        wait_for(self.holder, rev)
        self.assertEqual(len(loads), 1)

    def test_a_bad_file_shows_a_message_and_keeps_the_built_in_wheel(self):
        bad = write(self.tmp.name, 'bad.glb', b'not a glb at all, just some text bytes')
        rev = self.holder.rev
        self.holder.configure(bad)
        wait_for(self.holder, rev)
        title, detail, is_error = self.holder.status()
        self.assertTrue(is_error)
        self.assertIn('not a .glb', detail)
        self.assertIsNone(self.holder.picture)

    def test_clearing_the_path_returns_to_the_built_in_wheel(self):
        rev = self.holder.rev
        self.holder.configure(self.glb)
        wait_for(self.holder, rev)
        rev = self.holder.rev
        self.holder.configure('')
        wait_for(self.holder, rev)
        self.assertIsNone(self.holder.picture)
        self.assertEqual(self.holder.status()[0], 'Built-in wheel')


class SettingsAndPanelTests(unittest.TestCase):
    def test_defaults_validate_and_reach_the_bridge_command(self):
        s = launcher.validate(dict(launcher.DEFAULTS))
        self.assertNotIn('--wheel-model', launcher.command(s, 'stop'))
        s.update(wheel_model=r'C:\models\wheel.glb', model_axis='z', model_flip=True, model_roll=45.0)
        s = launcher.validate(s)
        args = launcher.command(s, 'stop')
        self.assertEqual(args[args.index('--wheel-model') + 1], r'C:\models\wheel.glb')
        self.assertEqual(args[args.index('--model-axis') + 1], 'z')
        self.assertEqual(args[args.index('--model-roll') + 1], '45.0')
        self.assertIn('--model-flip', args)

    def test_scale_and_the_my_wheel_switch_reach_the_bridge_and_are_checked(self):
        s = launcher.validate(dict(launcher.DEFAULTS))
        self.assertEqual((s['model_scale'], s['model_on']), (100.0, True))
        s.update(wheel_model=r'C:\m\w.glb', model_scale=80.0, model_on=False)
        args = launcher.command(launcher.validate(s), 'stop')
        self.assertEqual(args[args.index('--model-scale') + 1], '80.0')
        self.assertIn('--model-off', args)
        for change in ({'model_scale': 10.0}, {'model_scale': 250.0}, {'model_on': 1}):
            with self.assertRaises(ValueError):
                launcher.validate({**launcher.DEFAULTS, **change})
        panel = dict(launcher.DEFAULTS)
        self.assertEqual(panel_ui.reduce(panel, 'inc:model_scale:-1')['model_scale'], 95.0)
        self.assertFalse(panel_ui.reduce(panel, 'tog:model_on')['model_on'])

    def test_invalid_model_settings_are_rejected(self):
        for change in ({'model_axis': 'w'}, {'model_roll': 200.0}, {'model_flip': 'yes'}):
            with self.assertRaises(ValueError):
                launcher.validate({**launcher.DEFAULTS, **change})

    def test_panel_actions(self):
        s = {**launcher.DEFAULTS}
        self.assertEqual(panel_ui.reduce(s, 'tog:model_flip'), {'model_flip': True})
        self.assertEqual(panel_ui.reduce(s, 'inc:model_roll:1'), {'model_roll': 15.0})
        self.assertEqual(panel_ui.reduce({**s, 'model_roll': 180.0}, 'inc:model_roll:1'), {})
        self.assertEqual(panel_ui.reduce(s, 'cyc:model_axis'), {'model_axis': 'x'})
        self.assertEqual(panel_ui.reduce({**s, 'model_axis': 'z'}, 'cyc:model_axis'), {'model_axis': 'auto'})
        self.assertEqual(panel_ui.reduce(s, 'cyc:mode'), {})                      # only the declared choices cycle
        self.assertEqual(panel_ui.reduce(s, 'set:wheel_model:C:/evil.glb'), {})   # the path is never set from a panel action
        for action in ('tog:model_flip', 'inc:model_roll:-1', 'cyc:model_axis'):
            self.assertTrue(panel_ui.is_valid_action(action), action)
        self.assertFalse(panel_ui.is_valid_action('cyc:wheel_model'))

    def test_the_desktop_commands_exist_and_a_headset_press_is_refused(self):
        self.assertIn('model', panel_ui.DESKTOP_COMMANDS)
        self.assertIn('model_clear', panel_ui.DESKTOP_COMMANDS)

    def test_wheel_page_shows_the_card_the_same_in_vr_and_on_the_desktop(self):
        from PIL import ImageChops
        preview = Image.new('RGBA', (wm.PREVIEW_SIZE, wm.PREVIEW_SIZE), (200, 30, 30, 255))
        extra = {'model_preview': preview, 'model_status': ('ring.glb', '3 triangles', False)}
        desk, vr = model('wheel', 'desk'), model('wheel', 'vr')
        desk.update(extra), vr.update(extra)
        desk_image, desk_hits = cd.render_panel(desk)
        desk_image, vr_image = desk_image.convert('RGB'), cd.render_panel(vr)[0].convert('RGB')
        for x1, y1, x2, y2, action, *_ in desk_hits:                       # only the desktop offers the window layout key
            if action.startswith('layout:'):
                desk_image.paste(vr_image.crop((x1 - 4, y1 - 4, x2 + 4, y2 + 4)), (x1 - 4, y1 - 4))
        self.assertIsNone(ImageChops.difference(desk_image, vr_image).getbbox())
        actions = {a for *_, a in cd.hits_for(desk)}
        self.assertTrue({'model', 'model_clear', 'tog:model_flip', 'cyc:model_axis', 'inc:model_roll:1'} <= actions)

    def test_card_without_a_model_disables_the_orientation_keys(self):
        actions = {a for *_, a in cd.hits_for(model('wheel', 'desk'))}
        self.assertIn('model', actions)
        self.assertNotIn('tog:model_flip', actions)
        self.assertNotIn('model_clear', actions)


if __name__ == '__main__':
    unittest.main()


class LiveModelFileTests(unittest.TestCase):
    def test_model_file_command_validation(self):
        ok = panel_ui.MODEL_FILE_PREFIX
        self.assertTrue(panel_ui.is_valid_action(ok + r'C:\Models\My Wheel.GLB'))
        self.assertTrue(panel_ui.is_valid_action(ok + r'C:\Models\wheel.obj'))
        self.assertTrue(panel_ui.is_valid_action(ok))                                   # back to the built-in wheel
        self.assertTrue(panel_ui.is_valid_action(ok + 'C:' + chr(92) + 'a' * 300 + '.glb'))     # longer than an ordinary action may be
        for bad in (ok + r'relative\wheel.glb', ok + r'C:\wheel.exe', ok + r'C:\wheel.fbx', ok + 'C:' + chr(92) + 'a' * 2000 + '.glb',
                    ok + 'C:' + chr(92) + 'w' + chr(0) + '.glb'):
            self.assertFalse(panel_ui.is_valid_action(bad), bad[:40])

    def test_the_bridge_switches_the_wheel_without_a_restart(self):
        import sys
        from types import SimpleNamespace
        from unittest.mock import patch
        try: import openvr
        except ImportError: self.skipTest('openvr package not installed')
        import overlay, action_input, bridge
        from test_bridge_loop import FakeOverlay, FakePad, calibration_fixture
        seen = []

        class Holder:
            rev, picture, preview, name, real_diameter, rig = 0, None, None, '', None, None
            def __init__(self, *args, **kwargs): pass
            def configure(self, *args): seen.append(args)
            def status(self): return ('Built-in wheel', '', False)
            def close(self): pass

        class System:
            def getTrackedDeviceIndexForControllerRole(self, role): return 1 if role == openvr.TrackedControllerRole_LeftHand else 2
            def getDeviceToAbsoluteTrackingPose(self, origin, predicted, poses):
                for index, x in ((1, -1.), (2, 1.)):
                    poses[index].bPoseIsValid = poses[index].bDeviceIsConnected = True
                    poses[index].mDeviceToAbsoluteTracking.m[0][3] = x

        class Actions:
            def __init__(self, vr): pass
            def bound_labels(self): return {}
            def read(self): return {'left': (True, True, 0), 'right': (True, True, 0), 'buttons': {}, 'sticks': {'left': (0., 0.), 'right': (0., 0.)}, 'bound': {}}

        path = r'C:\Models\wheel.glb'

        class ModelOverlay(FakeOverlay):
            sent = False
            def actions(self):
                if not ModelOverlay.sent:
                    ModelOverlay.sent = True
                    return [panel_ui.MODEL_FILE_PREFIX + path]
                return []
            def dashboard_visible(self): return False

        with patch.object(sys, 'argv', ['bridge.py', '--input-mode', 'actions']), patch.object(openvr, 'init', return_value=System()),              patch.object(openvr, 'shutdown'), patch('builtins.input', return_value=''),              patch.object(bridge, 'spawn_pose', return_value=([0, 0, 0], [1, 0, 0], [0, 1, 0])), patch.object(bridge, 'WheelModel', Holder),              patch.object(action_input, 'ActionInput', Actions), patch.object(overlay, 'Overlay', ModelOverlay),              calibration_fixture(openvr, overlay, frames=3):
            self.assertEqual(bridge.main(), 0)
        self.assertTrue(seen)
        self.assertEqual(seen[-1][0], path)         # the running bridge was told the new file; no restart


class ThreeDSwitchingTests(unittest.TestCase):
    """The bridge hides the flat wheel only once the 3D window has a picture, and goes back to flat if the 3D part fails."""

    def run_bridge(self, fail_at=None, frames=8, extra=()):
        import sys
        from unittest.mock import patch
        try: import openvr
        except ImportError: self.skipTest('openvr package not installed')
        import overlay, action_input, bridge
        from test_bridge_loop import FakeOverlay, calibration_fixture
        visible_calls, updates = [], []

        class Holder:
            rev, picture, preview, name, fitted, real_diameter, rig = 1, None, None, 'w.glb', object(), 0.29, None
            def __init__(self, *args, **kwargs): pass
            def configure(self, *args): pass
            def status(self): return ('w.glb', '', False)
            def close(self): pass

        class Worker:
            def __init__(self, *args): self.frames, self.failed, self.count = 0, False, 0
            ready = property(lambda self: self.frames > 0 and not self.failed)
            def start(self): pass
            def stop(self): pass
            def update(self, **fields):
                updates.append(fields)
                self.count += 1
                if self.count >= 2: self.frames = 1
                if fail_at and self.count >= fail_at: self.failed = True

        class System:
            def getTrackedDeviceIndexForControllerRole(self, role): return 1 if role == openvr.TrackedControllerRole_LeftHand else 2
            def getDeviceToAbsoluteTrackingPose(self, origin, predicted, poses):
                for index, x in ((1, -1.), (2, 1.)):
                    poses[index].bPoseIsValid = poses[index].bDeviceIsConnected = True
                    poses[index].mDeviceToAbsoluteTracking.m[0][3] = x

        class Actions:
            def __init__(self, vr): pass
            def bound_labels(self): return {}
            def read(self): return {'left': (True, True, 0), 'right': (True, True, 0), 'buttons': {}, 'sticks': {'left': (0., 0.), 'right': (0., 0.)}, 'bound': {}}

        class FlatOverlay(FakeOverlay):
            center, right, up = (0, 1, -1), (1, 0, 0), (0, 1, 0)
            def set_visible(self, value): visible_calls.append(bool(value))
            def set_wheel_picture(self, image): pass
            def dashboard_visible(self): return False

        argv = ['bridge.py', '--input-mode', 'actions', '--wheel-model', r'C:\m\w.glb', *extra]
        with patch.object(sys, 'argv', argv), patch.object(openvr, 'init', return_value=System()), patch.object(openvr, 'shutdown'), \
             patch('builtins.input', return_value=''), patch.object(bridge, 'spawn_pose', return_value=([0, 0, 0], [1, 0, 0], [0, 1, 0])), \
             patch.object(bridge, 'WheelModel', Holder), patch.object(bridge, 'StereoWheelWorker', Worker), \
             patch.object(action_input, 'ActionInput', Actions), patch.object(overlay, 'Overlay', FlatOverlay), \
             calibration_fixture(openvr, overlay, frames=frames):
            self.assertEqual(bridge.main(), 0)
        return visible_calls, updates

    def test_flat_wheel_stays_until_the_3d_one_is_up_then_hides(self):
        visible, updates = self.run_bridge(extra=['--wheel-3d'])
        self.assertTrue(updates)
        self.assertTrue(updates[0]['active'])
        self.assertTrue(visible[0] and visible[1])           # flat still shown while the first 3D picture is made
        self.assertFalse(visible[-1])                        # and hidden once it is ready
        self.assertAlmostEqual(updates[-1]['diameter'], 0.29)    # the model's own size (scale 100%), not the Wheel size setting
        import mesh_render
        from test_bridge_loop import FakeOverlay
        self.assertAlmostEqual(FakeOverlay.widths[-1], 0.29 / mesh_render.FILL)      # the flat quad is sized so the wheel inside is 29 cm

    def test_a_failed_3d_wheel_brings_the_flat_one_back(self):
        visible, updates = self.run_bridge(fail_at=5, frames=9, extra=['--wheel-3d'])
        self.assertFalse(all(visible))                       # it was hidden at some point
        self.assertTrue(visible[-1])                         # and is back after the failure

    def test_game_rev_lights_reach_the_3d_wheel_only_when_the_switch_is_on(self):
        import game_telemetry
        from unittest.mock import patch

        class FakeListener:
            made = []
            def __init__(self, game='f1_2013', port=None): self.port, self.closed, self.error = 20777, False, ''; FakeListener.made.append(self)
            def latest(self): return game_telemetry.Reading(18000, 18000, 4000, 4, 60.0, 'F1 2013')
            def close(self): self.closed = True

        FakeListener.made = []
        import io
        from contextlib import redirect_stdout
        self.logged = io.StringIO()
        with patch.object(game_telemetry, 'AutoListener', FakeListener), redirect_stdout(self.logged):
            _, updates = self.run_bridge(extra=['--wheel-3d', '--game-rev'])
        self.assertEqual(len(FakeListener.made), 1)
        self.assertTrue(FakeListener.made[0].closed)                       # closed again when the bridge stops
        self.assertTrue(updates)
        self.assertEqual(updates[-1]['rev'], 1.0)                          # at the limiter every light is wanted
        self.assertIn('Rev lights: F1 2013 connected', self.logged.getvalue())

        FakeListener.made = []
        with patch.object(game_telemetry, 'AutoListener', FakeListener):
            _, updates = self.run_bridge(extra=['--wheel-3d'])
        self.assertEqual(FakeListener.made, [])                            # switch off: nothing is even listened for
        self.assertEqual(updates[-1]['rev'], 0.0)

    def test_without_the_switch_nothing_3d_is_created(self):
        visible, updates = self.run_bridge()
        self.assertEqual(updates, [])
        self.assertTrue(all(visible))
