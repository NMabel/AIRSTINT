"""Guard the publication boundary: Git must stage every file in the filtered snapshot."""
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / 'scripts' / 'build' / 'verify-public-staging.ps1'
POWERSHELL = shutil.which('powershell') or shutil.which('pwsh')
GIT = shutil.which('git')
ASSET = Path('assets/branding/airstint/startup-obsidian-120.zip')


@unittest.skipUnless(POWERSHELL and GIT and os.name == 'nt', 'requires Windows, PowerShell and Git')
class PublicStagingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.snapshot = Path(self.tmp.name) / 'snapshot'
        self.checkout = Path(self.tmp.name) / 'checkout'
        self.snapshot.mkdir()
        self.checkout.mkdir()
        subprocess.run([GIT, 'init', '-q', str(self.checkout)], check=True)
        (self.checkout / '.gitignore').write_text('*.zip\n', encoding='utf-8')

    def verify(self):
        return subprocess.run([POWERSHELL, '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', str(SCRIPT),
                               '-Snapshot', str(self.snapshot), '-Checkout', str(self.checkout)],
                              capture_output=True, text=True)

    def test_missing_animation_is_rejected(self):
        result = self.verify()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('Required animation missing', result.stderr)

    def test_ignored_file_is_rejected_then_passes_once_staged(self):
        for root in (self.snapshot, self.checkout):
            target = root / ASSET
            target.parent.mkdir(parents=True)
            target.write_bytes(b'animation')
        subprocess.run([GIT, 'add', '-A'], cwd=self.checkout, check=True)
        result = self.verify()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('did not stage', result.stderr)
        subprocess.run([GIT, 'add', '-f', ASSET.as_posix()], cwd=self.checkout, check=True)
        result = self.verify()
        self.assertEqual(result.returncode, 0, result.stdout + '\n' + result.stderr)

    def test_snapshot_short_path_is_supported(self):
        import ctypes
        for root in (self.snapshot, self.checkout):
            target = root / ASSET
            target.parent.mkdir(parents=True)
            target.write_bytes(b'animation')
        subprocess.run([GIT, 'add', '-f', ASSET.as_posix()], cwd=self.checkout, check=True)
        buf = ctypes.create_unicode_buffer(32768)
        size = ctypes.windll.kernel32.GetShortPathNameW(str(self.snapshot), buf, len(buf))
        if not size:
            self.skipTest('Windows short paths are not available')
        result = subprocess.run([POWERSHELL, '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', str(SCRIPT),
                                 '-Snapshot', buf.value, '-Checkout', str(self.checkout)],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + '\n' + result.stderr)


if __name__ == '__main__':
    unittest.main()
