"""Startup lifecycle checks without launching SteamVR, drivers or a game."""
import queue
import threading
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch
from launcher import App, DEFAULTS
from session_startup import prepare_session


class AutomaticStartupTests(TestCase):
    def test_first_main_window_map_starts_once_and_ignores_children(self):
        app = App.__new__(App)
        app.root = Mock()
        app.start = Mock()
        app._auto_start_pending = True
        app._on_first_show(SimpleNamespace(widget=object()))
        app.root.after_idle.assert_not_called()
        app._on_first_show(SimpleNamespace(widget=app.root))
        app._on_first_show(SimpleNamespace(widget=app.root))
        app.root.after_idle.assert_called_once_with(app.start)

    def test_cancelled_preparation_does_not_launch_bridge(self):
        app = App.__new__(App)
        app.startup_cancel = threading.Event()
        app.startup_cancel.set()
        app.closing = False
        with patch('launcher.stop_prepared_wheel') as stop, patch('launcher.subprocess.Popen') as launch:
            app._finish_start(DEFAULTS, 1234, 'secret')
        stop.assert_called_once_with(1234, 'secret')
        launch.assert_not_called()

    def test_missing_runtime_produces_actionable_error_and_finishes(self):
        events = queue.Queue()
        with patch('openvr.isRuntimeInstalled', return_value=False):
            prepare_session(DEFAULTS, Path('.'), threading.Event(), events, Mock())
        records = list(events.queue)
        self.assertEqual(records[-1], ('finished',))
        self.assertIn('SteamVR is not installed', next(e[1] for e in records if e[0] == 'error'))
        self.assertFalse(any(e[0] == 'ready' for e in records))

    def test_waiting_for_steamvr_can_be_cancelled(self):
        events = queue.Queue()
        cancel = threading.Event()
        def unavailable():
            cancel.set()
            return False
        with patch('openvr.isRuntimeInstalled', return_value=True), patch('session_startup.steamvr_running', side_effect=unavailable):
            prepare_session(DEFAULTS, Path('.'), cancel, events, Mock())
        self.assertEqual(list(events.queue)[-1], ('finished',))
        self.assertFalse(any(e[0] == 'ready' for e in events.queue))

    def test_the_wheel_is_made_before_steamvr_is_up_and_let_go_if_startup_is_cancelled(self):
        events = queue.Queue()
        cancel = threading.Event()
        order = []
        lease = Mock(port=4321, token='tok')
        lease.close.side_effect = lambda: order.append('closed')
        def connect(_cancel):
            order.append('wheel')
            return lease
        def unavailable():
            order.append('steamvr check')
            cancel.set()
            return False
        with patch('openvr.isRuntimeInstalled', return_value=True), patch('session_startup.wheel_service.status', return_value='running'), \
             patch('session_startup.WheelServiceLease.connect', side_effect=connect), patch('session_startup.steamvr_running', side_effect=unavailable):
            prepare_session({**DEFAULTS, 'wheel_output': True}, Path('.'), cancel, events, Mock())
        self.assertEqual(order, ['wheel', 'steamvr check', 'closed'])                  # the wheel first, and not kept when the person stops waiting
        self.assertFalse(any(e[0] == 'ready' for e in events.queue))

    def test_monitor_only_preparation_hands_over_without_driver(self):
        events = queue.Queue()
        wait = Mock()
        with patch('openvr.isRuntimeInstalled', return_value=True), patch('session_startup.steamvr_running', return_value=True), patch('session_startup.subprocess.run') as launch:
            prepare_session({**DEFAULTS, 'wheel_output':False}, Path('.'), threading.Event(), events, wait)
        wait.assert_not_called()
        launch.assert_not_called()
        self.assertIn(('ready', {**DEFAULTS, 'wheel_output':False}, None, None, None), list(events.queue))

    def test_stop_during_startup_also_stops_a_bridge_already_handed_over(self):
        app = App.__new__(App)
        app.starting = True
        app.startup_cancel = threading.Event()
        app.stop_button = Mock()
        app.status = Mock()
        app.process = Mock()
        app.process.poll.return_value = None
        app.stop_file = Mock()
        app.stop()
        self.assertTrue(app.startup_cancel.is_set())
        app.stop_file.touch.assert_called_once_with(exist_ok=True)
