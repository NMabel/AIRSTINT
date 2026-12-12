import os
import unittest

os.environ.setdefault('AIRSTINT_NO_PICTURES', '1')

import panel_ui
from carbon_dashboard import HEIGHT, WIDTH, _font, button_at, default_model, hits_for, render_panel
from overlay import wheel_image
from wheel_mesh import MESH


def model(page, **changes):
    m = default_model(run=True, tracking=(True, True), output='wheel', **changes)
    m['ui']['page'] = page
    return m


class OverlayTests(unittest.TestCase):
    def test_every_page_has_hit_targets_that_are_on_the_panel_and_reachable(self):
        for page in panel_ui.PAGES:
            hits = hits_for(model(page))
            self.assertTrue(hits, page)
            for x1, y1, x2, y2, action, *shape in hits:
                self.assertTrue(0 <= x1 < x2 <= WIDTH and 0 <= y1 < y2 <= HEIGHT, (page, action, 'outside the panel'))
                self.assertTrue(action, (page, 'a target with no action'))
                if not shape:                                  # a shaped target is only reachable inside its shape: its middle may be a hole
                    self.assertIsNotNone(button_at((x1 + x2) // 2, (y1 + y2) // 2, hits, flip=False), (page, action))

    def test_keys_you_press_with_a_laser_are_big_enough(self):
        for page in panel_ui.PAGES:
            for x1, y1, x2, y2, action, *_ in hits_for(model(page)):
                if action.startswith(('nav:', 'inc:')):
                    self.assertGreaterEqual(min(x2 - x1, y2 - y1), 56, (page, action))

    def test_nav_targets_are_on_every_page_and_distinct(self):
        for page in panel_ui.PAGES:
            hits = hits_for(model(page))
            found = {}
            for name in panel_ui.PAGES:
                box = next((h for h in hits if h[4] == f'nav:{name}'), None)
                self.assertIsNotNone(box, (page, name))
                found[name] = box[:4]
                self.assertEqual(button_at((box[0] + box[2]) // 2, (box[1] + box[3]) // 2, hits, flip=False), f'nav:{name}')
            self.assertEqual(len(set(found.values())), len(panel_ui.PAGES), page)

    def test_force_steppers_are_not_offered_when_forces_are_off(self):
        s = default_model()['s']
        s['held_response'] = 'Game resistance'                      # the resistance stepper is only live with game resistance
        advanced = lambda **kw: dict(model('setup', **kw), ui={**model('setup')['ui'], 'setup_view': 'advanced_feel'})       # the force settings: Setup > Advanced wheel feel
        on = {h[4] for h in hits_for(advanced(s=dict(s)))}
        s['wheel_dynamics'] = False
        off = {h[4] for h in hits_for(advanced(s=s))}
        self.assertIn('inc:resistance_strength:1', on)
        self.assertNotIn('inc:resistance_strength:1', off)

    def test_wheel_transparency_and_rotation(self):
        image = wheel_image(35)
        self.assertEqual(image.size, (512, 512))
        self.assertEqual(image.getpixel((0, 0))[3], 0)
        self.assertGreater(image.getpixel((256, 256))[3], 0)
        self.assertNotEqual(wheel_image(0).tobytes(), wheel_image(30).tobytes())

    def test_mesh_has_depth_and_rotates(self):
        depths = [point[2] for face, _ in MESH for point in face]
        self.assertGreater(max(depths), 0)
        self.assertLess(min(depths), 0)

    def test_carbon_dash_embeds_the_approved_barlow_families(self):
        self.assertEqual(_font(28, 'body').getname()[0], 'Barlow')
        self.assertTrue(_font(28, 'display').getname()[0].startswith('Barlow Condensed'))
        self.assertTrue(_font(28, 'title').getname()[1].lower().find('italic') >= 0)
        self.assertTrue(_font(28, 'small').getname()[0].startswith('Barlow Semi Condensed'))

    def test_all_carbon_dash_pages_render_at_compositor_size(self):
        images = []
        for page in panel_ui.PAGES:
            image, _hits = render_panel(model(page, angle=32., throttle=.42, brake=.08))
            self.assertEqual(image.size, (WIDTH, HEIGHT), page)
            self.assertEqual(image.mode, 'RGBA', page)
            images.append(image.tobytes())
        self.assertEqual(len(set(images)), len(panel_ui.PAGES))

    def test_dashboard_discloses_when_changes_are_session_only(self):
        persistent = render_panel(model('drive', saved=True))[0]
        session_only = render_panel(model('drive', saved=False))[0]
        self.assertNotEqual(persistent.tobytes(), session_only.tobytes())

    def test_a_message_shows_and_the_panel_is_stable_without_timer_flicker(self):
        quiet = render_panel(model('drive'))[0].tobytes()
        said = render_panel(model('drive', msg='Waiting for both controllers to track'))[0].tobytes()
        self.assertNotEqual(quiet, said)
        self.assertEqual(said, render_panel(model('drive', msg='Waiting for both controllers to track'))[0].tobytes())


if __name__ == '__main__':
    unittest.main()
