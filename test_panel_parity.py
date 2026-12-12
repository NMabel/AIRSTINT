import os
os.environ['AIRSTINT_NO_PICTURES'] = '1'                  # tests never draw the real controllers from the Steam install
import unittest
from types import SimpleNamespace
from PIL import ImageChops
import carbon_dashboard as cd
import launcher
from test_overlay_pacing import make


def model(page, ctx):
    settings = {k: launcher.DEFAULTS[k] for k in launcher.DASHBOARD_KEYS}
    m = cd.default_model(run=True, bound={'steer_toggle': 'Right Hand Trackpad'})
    m.update(s=settings, ctx=ctx, tracking=(True, True), angle=12., throttle=.4, brake=.2, dashboard_open=False,       # (in the headset the menu is open by definition, so "menu open" is only a reason on the desktop)
             slots=[('Controller connected', True)] + [('Not connected', False)] * 3)
    m['ui']['page'] = page
    return m


def same_but_the_layout_key(page):
    """(desktop picture, headset picture, desktop hits, headset hits) with the desktop-only window layout key taken out of the desktop's."""
    desktop, desk_hits = cd.render_panel(model(page, 'desk'))
    headset, vr_hits = cd.render_panel(model(page, 'vr'))
    desktop, headset = desktop.convert('RGB'), headset.convert('RGB')
    for x1, y1, x2, y2, action, *_ in desk_hits:
        if action.startswith('layout:'):
            box = (x1 - 4, y1 - 4, x2 + 4, y2 + 4)
            desktop.paste(headset.crop(box), box)
    return desktop, headset, [h for h in desk_hits if not h[4].startswith('layout:')], vr_hits


class ParityTests(unittest.TestCase):
    def test_every_page_looks_the_same_in_the_headset_and_on_the_desktop(self):
        for page in ('drive', 'wheel', 'feel', 'buttons', 'setup'):
            desktop, headset, _, _ = same_but_the_layout_key(page)           # only the desktop offers the window layout
            self.assertIsNone(ImageChops.difference(desktop, headset).getbbox(), page)

    def test_the_same_keys_are_pressable_in_both(self):
        for page in ('drive', 'wheel', 'feel', 'buttons', 'setup'):
            _, _, desk_hits, vr_hits = same_but_the_layout_key(page)
            self.assertEqual(desk_hits, vr_hits, page)


class LaserMappingTests(unittest.TestCase):
    """SteamVR reports the laser from the bottom-left for a byte-uploaded panel and from the top-left for a GPU texture."""

    def hover(self, ov, vr, y):
        event = SimpleNamespace(eventType=vr.VREvent_MouseMove, data=SimpleNamespace(mouse=SimpleNamespace(x=100., y=y)))
        vr.VREvent_t.return_value = event
        ov.api.pollNextOverlayEvent.side_effect = [(True,), (False,)]
        ov.actions()
        return ov.hovered

    def test_gpu_panel_uses_top_left_coordinates(self):
        ov, vr, clock = make(gpu=True)
        try:
            h = cd.HEIGHT
            ov.worker.hits = [(0, 0, 200, 100, 'nav:top'), (0, h - 100, 200, h, 'nav:bottom')]
            self.assertEqual(self.hover(ov, vr, 50.), 'nav:top')           # 50 px from the top
            self.assertEqual(self.hover(ov, vr, h - 50.), 'nav:bottom')
        finally:
            ov.close()

    def test_byte_uploaded_panel_uses_bottom_left_coordinates(self):
        ov, vr, clock = make(gpu=False)
        try:
            h = cd.HEIGHT
            ov.worker.hits = [(0, 0, 200, 100, 'nav:top'), (0, h - 100, 200, h, 'nav:bottom')]
            self.assertEqual(self.hover(ov, vr, h - 50.), 'nav:top')       # 50 px from the top is h - 50 up from the bottom
            self.assertEqual(self.hover(ov, vr, 50.), 'nav:bottom')
        finally:
            ov.close()


if __name__ == '__main__':
    unittest.main()
