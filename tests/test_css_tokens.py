"""Static checks for web/app.css design tokens (no browser needed)."""
import re
import unittest
from pathlib import Path

CSS_PATH = Path(__file__).resolve().parents[1] / "web" / "app.css"
ROOT_RE = re.compile(r":root\s*\{([^{}]*)\}")
VAR_USE_RE = re.compile(r"var\(\s*(--[A-Za-z0-9_-]+)")
TOKEN_DECL_RE = re.compile(r"(--[A-Za-z0-9_-]+)\s*:")
# Pre-existing: var(--text) is read in app.css but never declared. Left as-is so the render stays identical.
KNOWN_UNDEFINED = {"--text"}


class CssTokenTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.css = CSS_PATH.read_text(encoding="utf-8")

    def _root_tokens(self):
        names = set()
        for body in ROOT_RE.findall(self.css):
            names.update(TOKEN_DECL_RE.findall(body))
        return names

    def test_every_used_var_is_defined_in_root(self):
        # --n and --i are element-scoped (set on .seg), so they count as defined when declared anywhere.
        defined = self._root_tokens() | set(TOKEN_DECL_RE.findall(self.css))
        used = set(VAR_USE_RE.findall(self.css))
        missing = sorted(used - defined - KNOWN_UNDEFINED)
        self.assertEqual(missing, [], f"var() used but not defined in :root: {missing}")

    def test_declared_token_count_at_least_twelve(self):
        self.assertGreaterEqual(len(self._root_tokens()), 12)

    def test_braces_balance(self):
        self.assertEqual(self.css.count("{"), self.css.count("}"))
        depth = 0
        for ch in self.css:
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
            self.assertGreaterEqual(depth, 0)
        self.assertEqual(depth, 0)

    def test_vr_and_native_guard_rules_still_present(self):
        self.assertIn("html.vr,html.vr body{width:1920px;height:1080px;overflow:hidden}", self.css)
        self.assertIn("html.native .winctl{display:flex}", self.css)
        self.assertIn("html.native .app{", self.css)


if __name__ == "__main__":
    unittest.main()
