"""Static checks for the wording polish and keyboard focus in the web UI (no browser needed)."""
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "web"


def read(name):
    return (WEB / name).read_text(encoding="utf-8")


class WordingPolish(unittest.TestCase):
    def test_joy_cpl_axes_sentence_says_six_of_seven_axes_show(self):
        help_js = read("help.js")
        self.assertIn("seven axes", help_js)
        self.assertIn("Game Controllers window (joy.cpl) shows only six", help_js)
        self.assertIn("so one axis has no bar there", help_js)

    def test_jargon_labels_have_plain_words(self):
        self.assertIn("Thumbstick dead zone (ignores drift)", read("controls.js"))
        self.assertIn("Windows calls it the Slider", read("settings.js"))
        self.assertIn("Windows calls it the Z axis", read("settings.js"))
        self.assertIn("Flip axes (mirror a reversed output)", read("index.html"))
        self.assertIn("Pivots (where each part turns)", read("help.js"))
        self.assertIn("four-way pads Windows calls hats", read("help.js"))
        self.assertIn("SteamVR's newer system", read("index.html"))
        self.assertIn("a small driver that the Xbox pad output uses", read("help.js"))

    def test_joy_cpl_is_always_introduced_in_plain_words(self):
        for name in ("help.js", "index.html", "settings.js"):
            text = read(name)
            self.assertNotIn("joy.cpl shows Windows buttons", text)
            self.assertNotIn("or joy.cpl shows", text)


class FocusKeyboard(unittest.TestCase):
    def setUp(self):
        self.dialogs = read("dialogs.js")

    def test_tab_is_trapped_inside_open_menus_and_dialogs(self):
        js = self.dialogs
        self.assertIn("e.key !== 'Tab'", js)
        self.assertIn("'.scrim .dialog,.menu'", js)
        self.assertIn("e.shiftKey && document.activeElement === first", js)
        self.assertIn("!e.shiftKey && document.activeElement === last", js)

    def test_focus_returns_to_opener_when_closed(self):
        js = self.dialogs
        self.assertIn("const openers = new WeakMap()", js)
        self.assertIn("o.focus()", js)
        self.assertIn("remember(m)", js)

    def test_escape_closes_menus(self):
        self.assertIn("if (e.key === 'Escape') closeMenus();", self.dialogs)

    def test_arrow_keys_move_through_menu_items(self):
        js = self.dialogs
        self.assertIn("'ArrowDown', 'ArrowUp', 'Home', 'End'", js)
        self.assertIn("items[next].focus()", js)
        self.assertIn("if (e.key === 'ArrowDown') { act = Math.min", js)


if __name__ == "__main__":
    unittest.main()
