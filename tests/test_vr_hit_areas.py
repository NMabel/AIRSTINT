import re
import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
VR_CSS = BASE / "web" / "vr.css"
APP_CSS = BASE / "web" / "app.css"

# Selectors that need an invisible html.vr click area (height from app.css).
TARGETS = [
    ".nav a", ".btn", ".btn.sm", ".btn.qh", ".meter .mb", ".stp .mb", ".seg button",
    ".sw", ".chip", ".curve-tools button", ".profile-btn", ".icon-btn", ".search-btn",
    ".meter .ticks", ".hs", ".tags3d .hs.tg",
]


def strip_comments(css):
    return re.sub(r"/\*.*?\*/", "", css, flags=re.S)


def rules(css):
    """Yield (selector_list, body) for each top-level rule."""
    for m in re.finditer(r"([^{}]+)\{([^{}]*)\}", strip_comments(css)):
        yield m.group(1).strip(), m.group(2)


def selectors_with_after(css):
    found = set()
    for sel_list, _ in rules(css):
        for sel in sel_list.split(","):
            sel = sel.strip()
            if sel.endswith("::after") or sel.endswith("::before"):
                found.add(sel)
    return found


class VrHitAreaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.vr = VR_CSS.read_text(encoding="utf-8")
        cls.app = APP_CSS.read_text(encoding="utf-8")

    def test_every_target_has_html_vr_after_rule(self):
        sels = selectors_with_after(self.vr)
        for target in TARGETS:
            with self.subTest(target=target):
                expected_prefix = "html.vr " + target
                self.assertTrue(
                    any(s.startswith(expected_prefix) and ("::after" in s or "::before" in s) for s in sels),
                    f"no html.vr ::after/::before hit rule for {target}",
                )

    def test_hit_rules_use_transparent_absolute_after(self):
        for sel_list, body in rules(self.vr):
            if "::after" not in sel_list:
                continue
            with self.subTest(selector=sel_list):
                self.assertIn("content: ''", body.replace('""', "''"))
                self.assertRegex(body, r"position:\s*absolute|position: absolute")
                self.assertNotRegex(body, r"background\s*:\s*(?!none|transparent)")

    def test_every_selector_is_scoped_to_html_vr(self):
        for sel_list, _ in rules(self.vr):
            for sel in sel_list.split(","):
                sel = sel.strip()
                with self.subTest(selector=sel):
                    self.assertTrue(sel.startswith("html.vr"), f"unscoped selector: {sel}")

    def test_no_html_vr_hit_rule_in_app_css(self):
        self.assertNotIn("html.vr", self.app.replace("html.vr,html.vr body", ""))
        for sel_list, _ in rules(self.app):
            self.assertNotIn("html.vr .", sel_list)


if __name__ == "__main__":
    unittest.main()
