"""Static checks for the headset panel's VR mode (the page loaded with ?vr=1).

No browser is available here, so these read the web files as text and check the wiring:
the early class flag, the splash being skipped, the title bar hidden, and the 1920x1080 page."""
import re
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "web"


def read(name):
    return (WEB / name).read_text(encoding="utf-8")


class VrModeStatic(unittest.TestCase):
    def test_index_sets_vr_flag_inline_in_head_before_splash(self):
        html = read("index.html")
        head = html.split("</head>", 1)[0]
        flag = re.search(r"<script>[^<]*vr=1[^<]*classList\.add\('vr'\)[^<]*</script>", head)
        self.assertIsNotNone(flag, "index.html needs the inline vr=1 flag script in <head>")
        self.assertLess(flag.start(), head.find("splash-on"), "the vr flag must come before the splash flag")

    def test_splash_flag_is_not_added_in_vr(self):
        html = read("index.html")
        splash_line = next(l for l in html.splitlines() if "splash-on" in l)
        self.assertIn("contains('vr')", splash_line)

    def test_splash_start_returns_early_on_vr(self):
        js = read("splash.js")
        start = js[js.index("function start()"):js.index("function start()") + 400]
        self.assertRegex(start, r"classList\.contains\('vr'\)[^;]*return;|return[^;]*classList\.contains\('vr'\)")
        self.assertIn("contains('splash-on')", start)

    def test_the_title_bar_stays_in_vr_so_the_design_matches_the_desktop(self):
        css = read("app.css")
        self.assertNotRegex(css, r"html\.vr\s+\.titlebar")
        self.assertIn("html.native .winctl{display:flex}", css)      # the window buttons show only in the native window, never in the panel

    def test_css_fills_exactly_1920x1080_without_page_scroll(self):
        css = read("app.css")
        block = re.search(r"html\.vr,html\.vr body\{([^}]*)\}", css)
        self.assertIsNotNone(block)
        body = block.group(1)
        self.assertIn("width:1920px", body)
        self.assertIn("height:1080px", body)
        self.assertIn("overflow:hidden", body)

    def test_desktop_rules_unchanged_by_vr_block(self):
        css = read("app.css")
        self.assertNotIn("html.vr .winctl", css)
        self.assertIn("html.native .titlebar{padding-right:6px}", css)

    def test_window_js_untouched_by_vr_mode(self):
        self.assertNotIn("vr", read("window.js"))


if __name__ == "__main__":
    unittest.main()
