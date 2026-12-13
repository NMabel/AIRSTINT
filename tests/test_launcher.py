import os
os.environ['AIRSTINT_NO_PICTURES'] = '1'                  # tests never draw the real controllers from the Steam install
import tempfile
from pathlib import Path
import unittest
from launcher import DEFAULTS, DASHBOARD_KEYS, validate, save_settings, load_settings, command, persist_dashboard_changes, readiness_report

class LauncherTests(unittest.TestCase):
    def test_button_map_round_trip_and_command(self):
        import json
        s=validate({**DEFAULTS, 'mode':'toggle',
                    'button_map':'{"button_07":{"wheel":32,"gamepad":"A"},"shift_up":{"wheel":0,"gamepad":"RB"}}'})
        self.assertEqual(s['button_map']['button_07'],{'wheel':32,'gamepad':'A'})
        self.assertEqual(s['button_map']['button_01'],DEFAULTS['button_map']['button_01'])  # missing entries filled in
        args=command(s,Path('stop'))
        self.assertEqual(json.loads(args[args.index('--button-map')+1]),s['button_map'])
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'settings.json'
            save_settings(s,path)
            self.assertEqual(load_settings(path),s)
            previous={key:s[key] for key in DASHBOARD_KEYS}
            changed={**s['button_map'],'button_07':{'wheel':3,'gamepad':'None'}}
            persist_dashboard_changes(path,previous,{**previous,'button_map':changed})
            self.assertEqual(load_settings(path)['button_map']['button_07'],{'wheel':3,'gamepad':'None'})
        for value in ({'bogus':{'wheel':1,'gamepad':'None'}},{'button_01':{'wheel':99,'gamepad':'None'}},
                      {'button_01':{'wheel':1,'gamepad':'Z'}},{'button_01':{'wheel':True,'gamepad':'None'}},'not json'):
            with self.assertRaises(ValueError): validate({**DEFAULTS,'button_map':value})
    def test_old_hardware_named_settings_are_ignored_not_fatal(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'settings.json'
            path.write_text('{"toggle_source":"Right Pad Press","extra_mappings":{},"map_left_a":"LB","steering_range":120}',encoding='utf-8')
            loaded=load_settings(path)
            self.assertEqual(loaded['steering_range'],120)
            self.assertEqual(loaded['button_map'],DEFAULTS['button_map'])
            self.assertNotIn('toggle_source',loaded)
    def test_response_settings_are_independent_saved_and_passed_to_bridge(self):
        s = validate({**DEFAULTS, 'resistance_strength':.7, 'ffb_strength':.15, 'reverse_force':True, 'held_response':'Game resistance', 'wheel_inertia':20})
        args = command(s, Path('stop'))
        self.assertIn('--wheel-dynamics', args)
        self.assertIn('--reverse-force', args)
        self.assertEqual(args[args.index('--resistance-strength')+1], '0.7')
        self.assertEqual(args[args.index('--ffb-strength')+1], '0.15')
        self.assertEqual(args[args.index('--held-response')+1], 'Game resistance')
        self.assertEqual(args[args.index('--wheel-inertia')+1], '20.0')
        for key, value in (('resistance_strength',float('nan')),('wheel_damping',0),('wheel_dynamics','yes'),('wheel_inertia',float('nan')),('wheel_inertia',101),('held_response','unknown')):
            with self.assertRaises(ValueError): validate({**DEFAULTS, key:value})
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/'settings.json'
            save_settings(s,p)
            self.assertEqual(load_settings(p)['resistance_strength'],.7)
            self.assertEqual(load_settings(p)['ffb_strength'],.15)
            self.assertEqual(load_settings(p)['held_response'],'Game resistance')
            self.assertEqual(load_settings(p)['wheel_inertia'],20.)

    def test_host_startup_reports_the_actual_error_without_waiting(self):
        from launcher import wait_for_wheel_host
        with tempfile.TemporaryDirectory() as folder:
            ready = Path(folder) / 'ready'
            error = Path(folder) / 'ready.error'
            error.write_text('Previous wheel is still in use; close F1 first.', encoding='utf-8')
            def unexpected_sleep(seconds): self.fail('Should report the error immediately')
            with self.assertRaisesRegex(OSError, 'Previous wheel is still in use'):
                wait_for_wheel_host(ready, sleeper=unexpected_sleep)
            self.assertFalse(error.exists())

    def test_host_ready_and_timeout(self):
        from launcher import wait_for_wheel_host
        with tempfile.TemporaryDirectory() as folder:
            ready = Path(folder) / 'ready'
            ready.write_text('READY', encoding='utf-8')
            wait_for_wheel_host(ready)
            ready.unlink()
            ticks = iter((0., 31.))
            with self.assertRaisesRegex(OSError, 'did not respond'):
                wait_for_wheel_host(ready, clock=lambda:next(ticks))

    def test_settings_round_trip(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'settings.json'
            values = validate({**DEFAULTS, 'mode':'toggle', 'steering_range':'180'})
            save_settings(values, path)
            self.assertEqual(load_settings(path), values)
    def test_dashboard_settings_persist_without_overwriting_other_values(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'settings.json'
            save_settings({**DEFAULTS, 'wheel_width': .8}, path)
            previous = {key: DEFAULTS[key] for key in DASHBOARD_KEYS}
            incoming = {**previous, 'steering_range': 120, 'swap_pedals': True, 'wheel_visible': False}
            updated, changed = persist_dashboard_changes(path, previous, incoming)
            self.assertEqual(updated, incoming)
            self.assertEqual(set(changed), {'steering_range', 'swap_pedals', 'wheel_visible'})
            self.assertEqual(load_settings(path)['wheel_width'], .8)
            self.assertEqual(load_settings(path)['steering_range'], 120)
            self.assertEqual(persist_dashboard_changes(path, updated, incoming)[1], {})
            with self.assertRaises(ValueError):
                persist_dashboard_changes(path, updated, {**incoming, 'steering_range': -1})
            self.assertEqual(load_settings(path)['steering_range'], 120)

    def test_readiness_report_distinguishes_headset_and_server(self):
        from types import SimpleNamespace
        vr = SimpleNamespace(isRuntimeInstalled=lambda: True, isHmdPresent=lambda: True)
        run = lambda *args, **kwargs: SimpleNamespace(returncode=0, stdout='"vrserver.exe","123"')
        report = readiness_report(vr, run)
        self.assertIn('SteamVR runtime: found', report)
        self.assertIn('Headset hardware: detected', report)
        self.assertIn('Tracking details unavailable', report)
        self.assertIn('SteamVR server: running', report)
        run = lambda *args, **kwargs: SimpleNamespace(returncode=0, stdout='No tasks')
        self.assertIn('SteamVR server: not detected', readiness_report(vr, run))

    def test_the_web_window_gets_the_steamvr_check_as_one_line(self):
        import launcher
        from types import SimpleNamespace
        from unittest import mock
        vr = SimpleNamespace(isRuntimeInstalled=lambda: True, isHmdPresent=lambda: False)
        run = lambda *args, **kwargs: SimpleNamespace(returncode=0, stdout='No tasks')
        line = launcher.readiness_line(readiness_report(vr, run))
        self.assertEqual(line, 'SteamVR runtime: found · Headset hardware: not detected · SteamVR server: not detected')
        app = SimpleNamespace(web=object(), flash=mock.Mock())
        with mock.patch.dict('sys.modules', {'openvr': vr}), mock.patch.object(launcher, 'readiness_report', lambda _vr: readiness_report(vr, run)), \
                mock.patch.object(launcher.messagebox, 'showinfo') as box:
            launcher.App.check_setup(app)
        box.assert_not_called()                                   # no hidden Tk box behind the web window
        app.flash.assert_called_once_with(line, seconds=8)

    def test_new_settings_use_verified_action_mode(self):
        self.assertEqual(DEFAULTS['input_mode'], 'actions')
        self.assertEqual((DEFAULTS['spawn_distance'], DEFAULTS['spawn_drop']), (.55, .35))
        args = command(validate({**DEFAULTS, 'spawn_distance':.7, 'spawn_drop':.4}), Path('stop'))
        self.assertEqual(args[args.index('--spawn-distance')+1], '0.7')
        self.assertEqual(args[args.index('--spawn-drop')+1], '0.4')
        self.assertNotIn('--calibration-trigger', args)
        for key, bad in (('spawn_distance', .05), ('spawn_distance', 2), ('spawn_drop', -.1), ('spawn_drop', 1)):
            with self.assertRaises(ValueError): validate({**DEFAULTS, key: bad})

    def test_yaw_setting_defaults_validates_and_reaches_the_bridge(self):
        self.assertEqual(DEFAULTS['yaw'], 0.0)
        args = command(validate({**DEFAULTS, 'yaw': 35.}), Path('stop'))
        self.assertEqual(args[args.index('--yaw')+1], '35.0')
        self.assertEqual(validate({k: v for k, v in DEFAULTS.items() if k != 'yaw'})['yaw'], 0.0)   # older settings files
        for bad in (-181, 181):
            with self.assertRaises(ValueError): validate({**DEFAULTS, 'yaw': bad})

    def test_an_old_window_layout_setting_is_dropped_not_rejected(self):
        for old in ('slipstream', 'carbon', 'neon'):
            self.assertNotIn('desktop_layout', validate({**DEFAULTS, 'desktop_layout': old}))
        self.assertNotIn('desktop_layout', DEFAULTS)
        self.assertNotIn('desktop_layout', DASHBOARD_KEYS)
        import tempfile, json
        from pathlib import Path as P
        from launcher import load_settings
        with tempfile.TemporaryDirectory() as folder:
            path = P(folder) / 'settings.json'
            path.write_text(json.dumps({**DEFAULTS, 'desktop_layout': 'slipstream', 'yaw': 5.0}), encoding='utf-8')
            loaded = load_settings(path)
            self.assertNotIn('desktop_layout', loaded)
            self.assertEqual(validate(loaded)['yaw'], 5.0)
        self.assertFalse([a for a in command(validate(dict(DEFAULTS)), Path('stop')) if 'layout' in str(a)])

    def test_invalid_range(self):
        with self.assertRaises(ValueError): validate({**DEFAULTS, 'steering_range':'0'})
    def test_wheel_settings_validation_and_arguments(self):
        with self.assertRaises(ValueError): validate({**DEFAULTS, 'wheel_width': 0})
        with self.assertRaises(ValueError): validate({**DEFAULTS, 'tilt': float('nan')})
        args = command(validate({**DEFAULTS, 'offset_x': .2}), Path('stop'))
        self.assertEqual(args[args.index('--offset-x')+1], '0.2')

    def test_monitor_arguments(self):
        args = command(DEFAULTS, Path('stop'), 1234, 'token')
        self.assertEqual(args[args.index('--telemetry-port')+1], '1234')
        self.assertEqual(args[args.index('--telemetry-token')+1], 'token')

    def test_explicit_gamepad(self):
        self.assertNotIn('--gamepad', command(DEFAULTS, Path('stop')))
        self.assertIn('--gamepad', command({**DEFAULTS,'gamepad':True}, Path('stop')))

    def test_hidmaestro_wheel_output_is_opt_in_and_independent(self):
        self.assertNotIn('--wheel-output-port', command(DEFAULTS, Path('stop'), 1000, 'monitor'))
        settings = validate({**DEFAULTS, 'wheel_output': True, 'gamepad': False})
        args = command(settings, Path('stop'), 1000, 'monitor', 23456, 'wheel-secret')
        self.assertEqual(args[args.index('--wheel-output-port')+1], '23456')
        self.assertEqual(args[args.index('--wheel-output-token')+1], 'wheel-secret')
        self.assertNotIn('--gamepad', args)
        args = command(validate({**DEFAULTS, 'wheel_output': True, 'gamepad': True}), Path('stop'),
                       1000, 'monitor', 23456, 'wheel-secret')
        self.assertIn('--gamepad', args)

if __name__ == '__main__': unittest.main()

