"""Static checks for the headset-only helper buttons injected by web/vr.js."""
import re
import shutil
import subprocess
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "web"
JS = (WEB / "vr.js").read_text(encoding="utf-8")
CSS = (WEB / "vr.css").read_text(encoding="utf-8")


class VrHelpers(unittest.TestCase):
    def test_returns_early_without_vr_class(self):
        i = JS.index("classList.contains('vr')")
        self.assertIn("return;", JS[i:i + 60])
        self.assertLess(i, JS.index("document.createElement"))

    def test_each_group_is_in_js_and_styled(self):
        for ident, cls in [("vrWheelOrbit", "vr-orbit"), ("vrCurveNudge", "vr-nudge"), ("vrLookBack", "vr-look"), ("vrPalPager", "vr-pager")]:
            self.assertIn(ident, JS)
            self.assertIn(cls, JS)
            self.assertIn("html.vr ." + cls, CSS)

    def test_helper_css_is_scoped_and_buttons_are_tall(self):
        part = CSS.split("/* helper buttons */", 1)[1]
        for sel in re.findall(r"^([^{}\n]+)\{", part, re.M):
            self.assertTrue(sel.strip().startswith("html.vr"), sel)
        m = re.search(r"\.vr-h-btn\{[^}]*height:(\d+)px", part)
        self.assertTrue(m and int(m.group(1)) >= 56)

    def test_buttons_reuse_btn_class_and_search_hook(self):
        self.assertIn("'btn vr-h-btn'", JS)
        self.assertIn("#searchBtn", JS)
        self.assertIn("/api/palette", JS)

    def test_valid_js(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("node not available")
        r = subprocess.run([node, "--check", str(WEB / "vr.js")], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)


if __name__ == "__main__":
    unittest.main()
