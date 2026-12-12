"""Deterministic intro lifecycle tests; no display, drivers or sleeps required."""
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from startup_intro import StartupIntro, set_brand_icon, show_startup_intro


class FakeRoot:
    def __init__(self):
        self.now = 0.0
        self.pending = {}
        self.next_id = 0
        self.reveals = 0
        self.destroyed = False

    def after(self, milliseconds, callback):
        self.next_id += 1
        key = f'after-{self.next_id}'
        self.pending[key] = (self.now + milliseconds / 1000, callback)
        return key

    def after_cancel(self, key):
        self.pending.pop(key, None)

    def deiconify(self):
        self.reveals += 1

    def destroy(self):
        self.destroyed = True
        self.pending.clear()

    def advance(self, seconds):
        end = self.now + seconds
        while self.pending:
            key = min(self.pending, key=lambda item: self.pending[item][0])
            due, callback = self.pending[key]
            if due > end:
                break
            self.pending.pop(key)
            self.now = due
            callback()
        self.now = end


class FakeWidget:
    def __init__(self, master, **kwargs):
        self.master = master
        self.options = kwargs
        self.bindings = {}
        self.destroyed = False
        self.visible = False

    def withdraw(self):
        self.visible = False

    def title(self, value):
        pass

    def overrideredirect(self, value):
        pass

    def resizable(self, *values):
        pass

    def winfo_screenwidth(self):
        return 1920

    def winfo_screenheight(self):
        return 1080

    def geometry(self, value):
        self.geometry_value = value

    def pack(self, **kwargs):
        pass

    def place(self, **kwargs):
        pass

    def bind(self, key, handler):
        self.bindings[key] = handler

    def protocol(self, key, handler):
        self.bindings[key] = handler

    def deiconify(self):
        self.visible = True

    def destroy(self):
        self.destroyed = True


class FakePhoto:
    def __init__(self, frame, master):
        self.frames = [frame]

    def paste(self, frame):
        self.frames.append(frame)


class IntroTests(unittest.TestCase):
    def setUp(self):
        self.root = FakeRoot()
        self.frames = []
        self.tk = SimpleNamespace(Toplevel=FakeWidget, Label=FakeWidget,
                                  Button=FakeWidget)

    def render(self, elapsed, **kwargs):
        self.frames.append(elapsed)
        return elapsed

    def make_intro(self, renderer=None, on_close=None):
        return StartupIntro(self.root, on_close or self.root.destroy,
                            renderer or self.render, clock=lambda: self.root.now,
                            tk_module=self.tk, photo_factory=FakePhoto)

    def test_deadline_reveals_panel_once_and_removes_callback(self):
        intro = self.make_intro()
        intro.start()
        self.root.advance(2.999)
        self.assertEqual(self.root.reveals, 0)
        self.root.advance(.002)
        self.assertEqual(self.root.reveals, 1)
        self.assertTrue(intro.window.destroyed)
        self.assertFalse(self.root.pending)
        self.assertTrue(all(0 <= elapsed < 3 for elapsed in self.frames))

    def test_late_event_loop_does_not_extend_intro_or_render_another_frame(self):
        intro = self.make_intro()
        intro.start()
        _, callback = self.root.pending.pop(intro._after_id)
        self.root.now = 4.0
        callback()
        self.assertEqual(self.frames, [1.6, 0.0])
        self.assertEqual(self.root.reveals, 1)
        self.assertFalse(self.root.pending)

    def test_skip_and_stale_tick_cannot_finish_twice(self):
        intro = self.make_intro()
        intro.start()
        _, stale_callback = self.root.pending[intro._after_id]
        intro.skip()
        intro.skip()
        stale_callback()
        self.root.advance(5)
        self.assertEqual(self.root.reveals, 1)
        self.assertFalse(self.root.pending)

    def test_start_and_schedule_are_idempotent_and_photo_is_reused(self):
        intro = self.make_intro()
        intro.start()
        photo = intro.photo
        window = intro.window
        intro.start()
        intro._schedule_next()
        self.assertEqual(len(self.root.pending), 1)
        self.root.advance(.15)
        self.assertIs(intro.window, window)
        self.assertIs(intro.photo, photo)
        self.assertGreater(len(photo.frames), 2)
        self.assertEqual(len(self.root.pending), 1)

    def test_x_closes_app_without_revealing_hidden_root(self):
        intro = self.make_intro()
        intro.start()
        intro.window.bindings['WM_DELETE_WINDOW']()
        intro.close_application()
        self.assertTrue(self.root.destroyed)
        self.assertEqual(self.root.reveals, 0)
        self.assertTrue(intro.window.destroyed)
        self.assertFalse(self.root.pending)

    def test_failed_close_handler_cannot_leave_hidden_root(self):
        def fail():
            raise RuntimeError('close failed')
        intro = self.make_intro(on_close=fail)
        intro.start()
        intro.close_application()
        self.assertTrue(self.root.destroyed)
        self.assertEqual(self.root.reveals, 0)

    def test_renderer_error_mid_animation_reveals_panel(self):
        def render(elapsed, **kwargs):
            if elapsed not in (0, 1.6):
                raise OSError('asset became unavailable')
            return 0
        intro = self.make_intro(renderer=render)
        intro.start()
        self.root.advance(.1)
        self.assertEqual(self.root.reveals, 1)
        self.assertTrue(intro.window.destroyed)
        self.assertFalse(self.root.pending)

    def test_missing_assets_on_first_render_bypass_intro(self):
        def missing(*args, **kwargs):
            raise FileNotFoundError('branding not deployed')
        module = SimpleNamespace(DURATION=3.0, render_frame=missing)
        with patch.dict(sys.modules, brand_motion=module):
            result = show_startup_intro(self.root, self.root.destroy)
        self.assertIsNone(result)
        self.assertEqual(self.root.reveals, 1)
        self.assertFalse(self.root.pending)

    def test_missing_renderer_import_bypasses_intro(self):
        with patch.dict(sys.modules, brand_motion=None):
            result = show_startup_intro(self.root, self.root.destroy)
        self.assertIsNone(result)
        self.assertEqual(self.root.reveals, 1)

    def test_skip_flag_never_loads_renderer(self):
        with patch.dict(sys.modules, brand_motion=None):
            result = show_startup_intro(self.root, self.root.destroy, skip=True)
        self.assertIsNone(result)
        self.assertEqual(self.root.reveals, 1)
        self.assertFalse(self.root.pending)

    def test_frozen_icon_uses_bundle_path(self):
        self.root.iconbitmap = Mock()
        with patch.object(sys, '_MEIPASS', 'bundle-root', create=True):
            with patch('startup_intro.Path.is_file', return_value=True):
                set_brand_icon(self.root)
        path = self.root.iconbitmap.call_args.kwargs['default']
        self.assertEqual(path.replace('\\', '/'),
                         'bundle-root/assets/branding/airstint/app.ico')

    def test_icon_failure_does_not_interrupt_startup(self):
        self.root.iconbitmap = Mock(side_effect=RuntimeError('icon unavailable'))
        with patch('startup_intro.Path.is_file', return_value=True):
            set_brand_icon(self.root)
        self.root.iconbitmap.assert_called_once()

    def test_keyboard_and_click_bindings_skip(self):
        for event_name in ('<Escape>', '<space>', '<Button-1>'):
            with self.subTest(event=event_name):
                intro = self.make_intro()
                intro.start()
                event = SimpleNamespace(widget=intro.label)
                intro.window.bindings[event_name](event)
                self.assertTrue(intro.window.destroyed)
                self.assertFalse(self.root.pending)


if __name__ == '__main__':
    unittest.main()
