import re
import unittest
from pathlib import Path

W = Path(__file__).resolve().parent.parent / "web"
CSS = (W / "app.css").read_text(encoding="utf-8")
VR = (W / "vr.css").read_text(encoding="utf-8")
JS = (W / "wheel.js").read_text(encoding="utf-8")


class HeaderVrText(unittest.TestCase):
    def test_header_help_position_is_shared(self):
        self.assertRegex(CSS, r"\.ph\{[^}]*align-items:flex-start")
        self.assertRegex(CSS, r"\.ph \.acts\{[^}]*margin-top:20px")

    def test_wheel_header_choose_model_hidden_without_model(self):
        self.assertIn("$('#loadModel').hidden = !w.custom;", JS)
        self.assertIn("#loadModel[hidden]{display:none}", CSS)

    def test_vr_hides_kofi_and_enlarges_small_text(self):
        self.assertRegex(VR, r"html\.vr \.kofi-link\s*\{\s*display:\s*none")
        m = re.search(r"html\.vr \.tele span,[^{]*\{\s*font-size:\s*(\d+)px", VR)
        self.assertTrue(m and int(m.group(1)) >= 14)
        for sel in (".d-txt", ".nav .foot .row", ".nav .foot button"):
            self.assertIn("html.vr " + sel if sel.startswith(".nav") else "html.vr .icon-btn " + sel, VR)


if __name__ == "__main__":
    unittest.main()


class DriveFitTests(unittest.TestCase):
    def test_vr_drive_dial_is_smaller_so_the_page_fits_1080(self):
        css = (Path(__file__).resolve().parent.parent / 'web' / 'vr.css').read_text(encoding='utf-8')
        self.assertIn('html.vr .page[data-page=drive] .gauge', css)


class PowerSavingTests(unittest.TestCase):
    def test_one_power_row_sets_all_three_speed_keys_and_the_rows_live_in_advanced(self):
        root = Path(__file__).resolve().parent.parent / 'web'
        html = (root / 'index.html').read_text(encoding='utf-8')
        js = (root / 'settings.js').read_text(encoding='utf-8')
        adv = html[html.index('id="advBox"'):html.index('</details>', html.index('id="advBox"'))]
        for key in ('wheel_rate', 'panel_rate', 'desktop_rate'):
            self.assertIn(f'data-set="{key}"', adv)
            self.assertIn(f"'{key}'", js)
        self.assertEqual(html.count('id="powerSeg"'), 1)


class AdvancedBadgeTests(unittest.TestCase):
    def test_the_advanced_badge_compares_with_the_defaults_not_with_off(self):
        js = (Path(__file__).resolve().parent.parent / 'web' / 'settings.js').read_text(encoding='utf-8')
        self.assertIn('FLIP_DEFAULTS = { ly: true, ry: true }', js)
        self.assertIn('!!f[k] !== !!FLIP_DEFAULTS[k]', js)
