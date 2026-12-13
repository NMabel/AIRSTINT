import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / 'web'


class FeelPageStaticTests(unittest.TestCase):
    def test_dead_zone_is_labelled_on_the_graph_and_only_shown_with_a_dead_zone(self):
        self.assertIn('id="dzLbl"', (WEB / 'index.html').read_text(encoding='utf-8'))
        js = (WEB / 'feel.js').read_text(encoding='utf-8')
        self.assertIn("$('#dzLbl').style.opacity = dz > 0.5 ? 1 : 0", js)

    def test_axis_captions_are_small_and_muted(self):
        css = (WEB / 'app.css').read_text(encoding='utf-8')
        line = next(l for l in css.splitlines() if l.startswith('.curve text{'))
        self.assertIn('fill:var(--mute)', line)
        self.assertNotIn('11px', line)

    def test_disabled_rows_give_a_reason_through_the_reusable_why_class(self):
        css = (WEB / 'app.css').read_text(encoding='utf-8')
        self.assertIn('.set.dis .why{display:block}', css)
        js = (WEB / 'feel.js').read_text(encoding='utf-8')
        self.assertIn('function setWhy', js)
        for text in ('Used in Resistance mode', 'Needs Game forces on', 'Not used with Game resistance'):
            self.assertIn(text, js)


if __name__ == '__main__':
    unittest.main()
