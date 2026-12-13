import getpass
import os
import platform
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import diagnostics
import web_ui


class ScrubTests(unittest.TestCase):
    def scrub(self, text):
        return diagnostics.scrub(text, base=None, names=['Alice'], folders=[r'C:\Users\Alice'])

    def test_user_and_computer_names_and_user_folders_disappear(self):
        out = self.scrub(r'loaded C:\Users\Alice\Documents\wheel.glb for alice on ALICE-PC')
        self.assertNotIn('Alice', out)
        self.assertNotIn('alice', out.lower())

    def test_users_folder_of_another_name_is_hidden_too(self):
        self.assertNotIn('Bob', self.scrub(r'path D:\Users\Bob\x.txt and C:/Users/Bob/y.txt and /Users/Bob/z'))

    def test_install_folder_becomes_a_placeholder_even_with_spaces(self):
        out = diagnostics.scrub(r'file N:\My Games\AIRSTINT\airstint.log', base=r'N:\My Games\AIRSTINT', names=[], folders=[r'N:\My Games\AIRSTINT'])
        self.assertIn('<app>', out)
        self.assertNotIn('My Games', out)

    def test_other_drive_paths_keep_only_the_last_part(self):
        out = self.scrub(r'model D:\Secret Stuff\cars\wheel.glb ok')
        self.assertNotIn('cars', out)
        self.assertNotIn('Secret', out)
        self.assertIn('wheel.glb', out)

    def test_emails_ips_tokens_ids_and_serials_are_hidden_but_localhost_stays(self):
        out = self.scrub('mail me@example.com ip 192.168.1.20 and 127.0.0.1 http://127.0.0.1:5000/?token=abc123def '
                         'steam 76561198012345678 mac AA:BB:CC:DD:EE:FF guid 123e4567-e89b-12d3-a456-426614174000 serial ABCD1234')
        for secret in ('me@example.com', '192.168.1.20', 'abc123def', '76561198012345678', 'AA:BB:CC:DD:EE:FF', '123e4567', 'ABCD1234'):
            self.assertNotIn(secret, out)
        self.assertIn('127.0.0.1', out)

    def test_ordinary_text_is_left_alone(self):
        self.assertEqual(self.scrub('Controls live. Hands tracked: L + R. 90 Hz, 5 of 20'), 'Controls live. Hands tracked: L + R. 90 Hz, 5 of 20')


class RealMachineTests(unittest.TestCase):
    def test_this_machines_real_names_never_reach_the_report(self):
        """Plant the real user name, computer name and home folder in the logs and settings: none may survive."""
        user, computer, home = getpass.getuser(), platform.node(), str(Path.home())
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            for name in diagnostics.LOG_NAMES:
                (base / name).write_text(f'start by {user} on {computer}\nopened {home}\\x\\model.glb\nurl http://127.0.0.1:9/?token=SECRETTOKEN\n', encoding='utf-8')
            report = diagnostics.build_report('9.9.9', base, {'model_file': f'{home}\\wheels\\mine.glb', 'owner': user, 'wheel_visible': True})
        lowered = report.lower()
        for secret in (user, computer, home, tmp, 'SECRETTOKEN'):
            if len(secret) >= diagnostics.MIN_NAME:
                self.assertNotIn(secret.lower(), lowered, secret)
        self.assertIn('AIRSTINT 9.9.9 diagnostics', report)
        self.assertIn('wheel_visible: True', report)
        self.assertIn('== airstint-app.log', report)

    def test_a_missing_log_says_so_and_only_the_last_lines_are_kept(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / 'airstint.log').write_text('\n'.join(f'line {i}' for i in range(500)), encoding='utf-8')
            report = diagnostics.build_report('1.0', base, {})
        self.assertIn('(not found)', report)
        self.assertIn('line 499', report)
        self.assertNotIn('line 100\n', report)


class ActionTests(unittest.TestCase):
    def test_the_page_may_press_both_diagnostics_actions(self):
        self.assertTrue(web_ui.valid_action('diag_copy'))
        self.assertTrue(web_ui.valid_action('diag_issue'))

    def app(self):
        import launcher
        app = MagicMock()
        app.local_settings.return_value = {'wheel_visible': True}
        app.diagnostics_copy = lambda: launcher.App.diagnostics_copy(app)
        return launcher, app

    def test_copy_saves_the_file_and_puts_the_text_on_the_clipboard(self):
        launcher, app = self.app()
        with tempfile.TemporaryDirectory() as tmp, patch.object(launcher, 'DIAG_FILE', Path(tmp) / 'd.txt'):
            self.assertTrue(launcher.App.diagnostics_copy(app))
            self.assertIn('diagnostics', (Path(tmp) / 'd.txt').read_text(encoding='utf-8'))
        app.root.clipboard_append.assert_called_once()

    def test_issue_opens_the_fixed_github_address_with_a_prefilled_body_and_no_diagnostics_in_the_url(self):
        launcher, app = self.app()
        with patch.object(launcher.webbrowser, 'open') as opened:
            launcher.App.diagnostics_issue(app)
        url = opened.call_args[0][0]
        self.assertTrue(url.startswith('https://github.com/NMabel/AIRSTINT/issues/new?'))
        self.assertIn('labels=bug', url)
        self.assertLess(len(url), 2000)

    def test_issue_does_not_open_a_browser_when_the_copy_failed(self):
        launcher, app = self.app()
        app.diagnostics_copy = lambda: False
        with patch.object(launcher.webbrowser, 'open') as opened:
            launcher.App.diagnostics_issue(app)
        opened.assert_not_called()


if __name__ == '__main__':
    unittest.main()
