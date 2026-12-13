"""The launcher's problem notices go to the web window (the page's notice line), never to a Windows message box."""
import os
os.environ['AIRSTINT_NO_PICTURES'] = '1'
import time
from unittest import TestCase
from unittest.mock import Mock, patch
from launcher import App, DEFAULTS, validate
import web_views


def no_message_boxes(*_args, **_kwargs):
    raise AssertionError('a Windows message box was opened')


class MessageBoxTests(TestCase):
    def patched_boxes(self):
        names = ('showerror', 'showwarning', 'showinfo', 'askyesno', 'askokcancel', 'askyesnocancel', 'askretrycancel')
        return [patch(f'tkinter.messagebox.{name}', side_effect=no_message_boxes) for name in names]

    def bare_app(self):
        app = App.__new__(App)
        app.flash_text, app.flash_until = '', 0.0
        app.starting = False
        app.process = None
        app.status = Mock()
        app.stop_button = Mock()
        app.closing = False
        return app

    def test_could_not_stop_is_a_notice_not_a_box(self):
        app = self.bare_app()
        app.process = Mock(poll=Mock(return_value=None))
        app.stop_file = Mock(touch=Mock(side_effect=OSError('disk is locked')))
        boxes = self.patched_boxes()
        for box in boxes: box.start()
        try:
            app.stop()
        finally:
            for box in boxes: box.stop()
        self.assertEqual(app.flash_text, 'Could not stop: disk is locked')
        self.assertGreater(app.flash_until, time.monotonic())

    def test_game_controllers_failure_is_a_notice_not_a_box(self):
        app = self.bare_app()
        boxes = self.patched_boxes()
        for box in boxes: box.start()
        try:
            with patch('launcher.subprocess.Popen', side_effect=OSError('no control.exe')):
                app.open_game_controllers()
        finally:
            for box in boxes: box.stop()
        self.assertIn('no control.exe', app.flash_text)

    def test_vr_readiness_is_always_a_notice(self):
        app = self.bare_app()
        boxes = self.patched_boxes()
        for box in boxes: box.start()
        try:
            with patch('launcher.readiness_report', return_value='all good'), patch('launcher.readiness_line', return_value='SteamVR ready'):
                app.check_setup()                  # the SteamVR check runs; a missing openvr is also a notice
        finally:
            for box in boxes: box.stop()
        self.assertTrue(app.flash_text)

    def test_a_notice_reaches_the_page_state(self):
        app = self.bare_app()
        app.process = Mock(poll=Mock(return_value=None))
        app.stop_file = Mock(touch=Mock(side_effect=OSError('locked')))
        app.stop()
        model = {'ui': {'page': 'drive'}, 's': validate(dict(DEFAULTS)), 'msg': app.flash_text if time.monotonic() < app.flash_until else '',
                 'status': None, 'run': False}
        state = web_views.build(model, {})
        self.assertEqual(state['msg'], 'Could not stop: locked')


class StyledQuestionTests(TestCase):
    def ask_with(self, button_index):
        import tkinter as tk
        import launcher
        root = tk.Tk()
        root.withdraw()
        try:
            def press():
                top = [w for w in root.winfo_children() if isinstance(w, tk.Toplevel)][0]
                buttons = [b for f in top.winfo_children() if isinstance(f, tk.Frame) for b in f.winfo_children()]
                buttons[button_index].invoke()
            root.after(300, press)
            return launcher.styled_question(root, 'AIRSTINT is already running', 'Another copy is open.', 'Details.', 'Close the other copy', 'Keep it')
        finally:
            root.destroy()

    def test_the_first_button_is_yes_and_the_second_is_no(self):
        self.assertTrue(self.ask_with(0))
        self.assertFalse(self.ask_with(1))
