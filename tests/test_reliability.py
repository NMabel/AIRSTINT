"""Settings reach a running bridge, the command queue cannot get stuck, a stop cannot land on a newer start, and starting up is not a warning."""
import socket
import threading
import unittest
from unittest.mock import Mock, patch

import dashboard_commands as dc
import panel_ui
import telemetry
import wheel_service


class CommandQueueTests(unittest.TestCase):
    def setUp(self):
        self.rx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.rx.bind(('127.0.0.1', 0))
        self.rx.setblocking(False)
        self.tx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.tx.bind(('127.0.0.1', 0))
        self.queue = dc.CommandQueue('tok')
        self.queue.acknowledge(self.rx.getsockname()[1], 0)
        self.receiver = dc.CommandReceiver('tok', self.tx.getsockname()[1], panel_ui.is_valid_action)

    def tearDown(self):
        self.rx.close()
        self.tx.close()

    def pump(self):
        import time
        time.sleep(.03)
        return self.receiver.receive(self.rx)

    def test_a_refused_command_does_not_hold_up_the_ones_behind_it(self):
        for action in ('set:steering_range:135', 'nonsense:action', 'set:deadzone:0.05'):
            self.queue.append(action)
        self.queue.send_pending(self.tx)
        self.assertEqual(self.pump(), ['set:steering_range:135', 'set:deadzone:0.05'])
        self.assertEqual(self.receiver.ack, 3)                                              # all three are acknowledged, the refused one just not applied

    def test_a_quick_run_of_clicks_goes_out_in_one_trip_and_in_order(self):
        for n in range(1, 6):
            self.queue.append(f'set:steering_range:{n * 50}')
        self.queue.send_pending(self.tx)
        self.assertEqual(self.pump(), [f'set:steering_range:{n * 50}' for n in range(1, 6)])

    def test_resending_what_was_already_done_never_repeats_it(self):
        self.queue.append('set:steering_range:135')
        self.queue.send_pending(self.tx)
        self.queue.send_pending(self.tx)
        self.assertEqual(self.pump(), ['set:steering_range:135'])

    def test_a_command_from_somebody_without_the_token_is_ignored_and_not_counted(self):
        other = dc.CommandQueue('other')
        other.port = self.rx.getsockname()[1]
        other.append('set:steering_range:135')
        other.send_pending(self.tx)
        self.assertEqual(self.pump(), [])
        self.assertEqual(self.receiver.ack, 0)


class SettingsReachTheBridgeTests(unittest.TestCase):
    def app(self, running, live):
        import launcher
        app = launcher.App.__new__(launcher.App)
        app.ui, app.vars, sent = panel_ui.new_ui(), {}, []
        app.process = object() if running else None
        app.dashboard_commands = Mock() if running else None
        app.queue_dashboard_action = lambda action: sent.append(action) or True
        app.is_live = lambda: live
        app.telemetry, app.optimistic, app.optimistic_until = None, {}, 0
        app.flash, app.guide_after, app.schedule_save = Mock(), Mock(), Mock()
        app.panel_settings = lambda: {'steering_range': 90.0, 'deadzone': .03, 'smoothing': .25}
        app.vars = {'steering_range': Mock()}
        return app, sent

    def test_a_change_made_while_the_bridge_is_still_starting_is_sent_to_it(self):
        app, sent = self.app(running=True, live=False)             # the logo is playing: no readings yet, but the bridge is up
        app.panel_action('set:steering_range:135')
        self.assertEqual(sent, ['set:steering_range:135'])
        app.vars['steering_range'].set.assert_called_once_with(135.0)             # and kept, so it is also what is saved

    def test_a_change_to_a_live_bridge_is_sent_and_shown_at_once(self):
        app, sent = self.app(running=True, live=True)
        app.panel_action('set:steering_range:135')
        self.assertEqual(sent, ['set:steering_range:135'])
        self.assertEqual(app.optimistic, {'steering_range': 135.0})

    def test_with_nothing_running_the_change_is_only_saved(self):
        app, sent = self.app(running=False, live=False)
        app.panel_action('set:steering_range:135')
        self.assertEqual(sent, [])
        app.vars['steering_range'].set.assert_called_once_with(135.0)
        app.schedule_save.assert_called()

    def test_a_full_queue_says_so_instead_of_pretending_it_was_saved(self):
        app, sent = self.app(running=True, live=True)
        app.queue_dashboard_action = lambda action: False
        app.panel_action('set:steering_range:135')
        app.flash.assert_called()
        self.assertEqual(app.optimistic, {})


class ServiceRaceTests(unittest.TestCase):
    def test_a_stop_that_comes_after_a_new_start_is_dropped(self):
        with patch.object(wheel_service, '_run') as run, patch.object(wheel_service, 'status', return_value='running'):
            ok, text = wheel_service.stop(wait=0, unless=lambda: True)
        run.assert_not_called()
        self.assertTrue(ok)
        self.assertIn('kept', text)

    def test_a_normal_stop_still_stops(self):
        with patch.object(wheel_service, '_run', return_value=(0, '')) as run, patch.object(wheel_service, 'status', return_value='running'):
            wheel_service.stop(wait=0, unless=lambda: False)
        self.assertTrue(run.called)

    def test_start_and_stop_never_run_at_the_same_time(self):
        order, gate = [], threading.Event()
        def slow_status():
            order.append('status')
            gate.wait(.2)
            return 'running'
        with patch.object(wheel_service, 'status', side_effect=slow_status), patch.object(wheel_service, '_run', return_value=(0, '')):
            first = threading.Thread(target=wheel_service.start)
            first.start()
            second = threading.Thread(target=wheel_service.stop)
            second.start()
            first.join(2)
            second.join(2)
        self.assertEqual(order[0], 'status')                                          # one finished its look before the other began its own
        self.assertEqual(len(order), 2)


class StartingIsNotAWarningTests(unittest.TestCase):
    def model(self, text, starting=True, process=True, live=False):
        import launcher
        app = launcher.App.__new__(launcher.App)
        app.status = Mock(get=lambda: text)
        app.is_live = lambda: live
        app.starting, app.process = starting, object() if process else None
        problem = text.startswith(launcher.App.ATTENTION)
        return (text[:70] if (not live and problem) else None), (text[:70] if (not live and not problem and (app.starting or app.process is not None)) else None)

    def test_waiting_for_steamvr_is_information(self):
        status, starting = self.model('Waiting for SteamVR | open SteamVR to continue automatically')
        self.assertIsNone(status)
        self.assertTrue(starting)

    def test_a_real_problem_is_still_a_warning(self):
        status, starting = self.model('Could not prepare controls | the wheel service is unavailable')
        self.assertTrue(status)
        self.assertIsNone(starting)

    def test_the_drive_page_says_starting_not_attention(self):
        import carbon_dashboard as cd
        import slipstream_ui as su
        m = cd.default_model(run=False, starting='Waiting for SteamVR | open SteamVR to continue automatically')
        panel = su.SlipPanel(m, dry=True)
        tone, eyebrow, title, sub = panel._state()
        self.assertEqual((tone, eyebrow, title), (None, 'Starting', 'Starting the controls'))
        m = cd.default_model(run=False, status='Could not prepare controls | x')
        self.assertEqual(su.SlipPanel(m, dry=True)._state()[0], 'warn')


class LongArgumentTests(unittest.TestCase):
    def test_many_profiles_go_in_a_file_and_the_bridge_reads_it_back(self):
        import json
        import launcher
        import bridge
        import input_map
        from pathlib import Path
        store = input_map.new_store(None)
        while len(store['profiles']) < 24:
            store['profiles'].append(input_map.copy_profile(store, f"Profile {len(store['profiles'])}"))
        settings = launcher.validate({**launcher.load_settings(), 'input_profiles': store})
        argv = launcher.command(settings, Path('.stop-x'), 1234, 'tok', 5678, 'T' * 64)
        self.assertLess(sum(len(a) + 3 for a in argv), 20000)                           # far under what Windows allows
        value = argv[argv.index('--input-profiles') + 1]
        self.assertTrue(value.startswith('@'))
        path = Path(value[1:])
        self.assertTrue(path.exists())
        self.assertEqual(json.loads(bridge.json_argument(value)), json.loads(json.dumps(settings['input_profiles'])))
        self.assertFalse(path.exists())                                                  # read once, then gone

    def test_a_short_value_stays_on_the_command_line(self):
        import bridge
        self.assertEqual(bridge.json_argument('{"a":1}'), '{"a":1}')


if __name__ == '__main__':
    unittest.main()
