import os
import unittest

os.environ.setdefault('AIRSTINT_NO_PICTURES', '1')

import carbon_dashboard as cd
import panel_ui
import page_drive as wl
import window_layout


def model(page='drive', **changes):
    m = cd.default_model(run=True, tracking=(True, True), output='wheel', **changes)
    m['ui']['page'] = page
    return m


class SurfaceTests(unittest.TestCase):
    def test_assign_can_tune_the_open_grip_without_leaving_the_page(self):
        m = model('buttons')
        m['ui'].update(sub='assign', ing='right_grip')
        m['assign_levels'] = [0., 0., 0., .72] + [0.] * 24
        _, hits = cd.render_panel(m)
        actions = {hit[4] for hit in hits}
        self.assertIn('bind:tune:grip_hard:down', actions)
        self.assertIn('bind:tune:tap_ms:up', actions)
        self.assertIn('asg:back', actions)

    def test_first_run_steps_render_and_offer_real_controls(self):
        m = model('setup')
        for index, action in enumerate(('check', 'out:wheel', 'bindings', 'welcome:4', 'recenter')):
            self.assertTrue(panel_ui.apply_ui(m['ui'], f'welcome:{index}'))
            image, hits = cd.render_panel(m)
            self.assertEqual(image.size, (1920, 1080))
            self.assertIn(action, {hit[4] for hit in hits})
            self.assertIn('welcome_finish', {hit[4] for hit in hits})
        panel_ui.apply_ui(m['ui'], 'nav:drive')
        self.assertNotIn('welcome_step', m['ui'])

    def test_open_dashboard_shows_neutral_output_and_cancel_recenter(self):
        m = model('drive', ctx='vr', dashboard_open=True, angle=90, throttle=1)
        self.assertEqual(window_layout.neutral_state(m)['headline'], 'Wheel released')
        self.assertTrue(all(pedal['fill'] == 0 for pedal in cd.live_spec(m)['pedals']))
        m['recenter_pending'] = True
        self.assertIn('cancel_recenter', {hit[4] for hit in cd.hits_for(m)})

    def test_driving_profiles_restore_settings_and_hold_rules(self):
        m = model('drive')
        settings = m['s']
        settings.update(panel_ui.reduce(settings, 'profile:new'))
        original = settings['input_profiles']['profiles'][0]['name']
        alternate = settings['input_profiles']['active']
        self.assertNotEqual(original, alternate)
        settings.update(panel_ui.reduce(settings, 'set:wheel_width:0.36'))
        settings.update(panel_ui.reduce(settings, 'set:steer_curve:sharp'))
        settings.update(panel_ui.reduce(settings, 'out:pad'))
        settings.update(panel_ui.reduce(settings, 'bind:hold:left:0:pad_touch'))
        settings.update(panel_ui.reduce(settings, 'profile:use:0'))
        self.assertEqual(settings['input_profiles']['active'], original)
        self.assertNotIn('pad_touch', settings['input_profiles']['hold']['left'][0])
        settings.update(panel_ui.reduce(settings, 'profile:use:1'))
        self.assertEqual(settings['input_profiles']['active'], alternate)
        self.assertEqual(settings['wheel_width'], 0.36)
        self.assertEqual(settings['steer_curve'], 'sharp')
        self.assertTrue(settings['gamepad'])
        self.assertIn('pad_touch', settings['input_profiles']['hold']['left'][0])
        self.assertTrue(panel_ui.apply_ui(m['ui'], 'profiles:0'))
        _, hits = cd.render_panel(m)
        self.assertIn('profile:use:0', {hit[4] for hit in hits})

    def test_display_settings_share_shapes_and_scale_only_desktop_text(self):
        m = model('setup')
        self.assertTrue(panel_ui.apply_ui(m['ui'], 'setup:display'))
        m['s'].update(status_style='shape', desktop_text='extra')
        desk, hits = cd.render_panel({**m, 'ctx': 'desk'})
        vr, vr_hits = cd.render_panel({**m, 'ctx': 'vr'})
        self.assertEqual([h for h in hits if not h[4].startswith('layout:')], vr_hits)       # the window layout key is desktop only
        self.assertIn('set:status_style:shape', {hit[4] for hit in hits})
        self.assertIn('set:desktop_text:large', {hit[4] for hit in hits})
        self.assertNotEqual(desk.tobytes(), vr.tobytes())
        m['ui']['page'] = 'drive'
        self.assertEqual(cd.live_spec({**m, 'ctx': 'desk'})['text_scale'], 1.5)
        self.assertEqual(cd.live_spec({**m, 'ctx': 'vr'})['text_scale'], 1)

    def test_input_tuning_tabs_keep_their_controls_and_share_the_rail(self):
        for sub, tab in (('tune', 'general'), ('tune', 'fingers'), ('hold', 'general')):
            m = model('buttons')
            m['ui'].update(sub=sub, tune_tab=tab)
            image, hits = cd.render_panel(m)
            actions = {hit[4] for hit in hits}
            self.assertTrue([a for a in actions if a.startswith('bind:')], (sub, tab))       # the tuning controls are all there
            self.assertEqual(image.size, (1920, 1080))
            self.assertIn('asg:sub:assign', actions)
            self.assertIn('asg:tunetab:fingers', actions)
            self.assertTrue(any(hit[4] == 'nav:drive' and hit[2] <= window_layout.RAIL_W for hit in hits))

    def test_the_panel_is_one_16_by_9_surface(self):
        self.assertEqual((cd.WIDTH, cd.HEIGHT), (1920, 1080))
        for page in panel_ui.PAGES:
            image, hits = cd.render_panel(model(page))
            self.assertEqual(image.size, (1920, 1080), page)
            for x1, y1, x2, y2, *_ in hits:
                self.assertTrue(0 <= x1 < x2 <= 1920 and 0 <= y1 < y2 <= 1080, (page, (x1, y1, x2, y2)))

    def test_assign_and_current_list_have_the_shared_rail_and_keep_binding_actions(self):
        for sub, prefix in (('assign', 'bind:prof:'), ('list', 'pick:')):
            m = model('buttons')
            m['ui']['sub'] = sub
            hits = cd.hits_for(m)
            self.assertTrue(any(hit[4].startswith(prefix) for hit in hits), sub)
            self.assertTrue(any(hit[4] == 'nav:drive' and hit[2] <= window_layout.RAIL_W for hit in hits))


class RailTests(unittest.TestCase):
    def test_the_rail_has_the_five_pages_as_big_distinct_keys(self):
        hits = cd.hits_for(model('drive'))
        keys = {name: next(h for h in hits if h[4] == f'nav:{name}') for name, _ in cd.NAV}
        self.assertEqual(len(keys), 5)
        for name, box in keys.items():
            self.assertTrue(box[2] <= window_layout.RAIL_W, name)                                 # inside the rail
            self.assertGreaterEqual(min(box[2] - box[0], box[3] - box[1]), 76, name)
        self.assertEqual(len({box[:4] for box in keys.values()}), 5)
        self.assertEqual(keys['drive'][:4], (14, 112, 121, 240))                      # the mockup's own position

    def test_the_buttons_page_is_called_inputs_in_the_rail(self):
        self.assertEqual(window_layout.RAIL_LABELS['buttons'], 'INPUTS')

    def test_the_profile_key_sits_in_the_header_on_every_new_page(self):
        box = next(h for h in cd.hits_for(model('drive')) if (h[0], h[1]) == (1067, 22))
        self.assertEqual(box[2:5], (1195, 98, 'profiles:0'))


class GaugeTests(unittest.TestCase):
    def test_nothing_is_lit_at_centre_and_everything_at_full_lock(self):
        self.assertEqual(wl.gauge_lit(0), [])
        full = wl.gauge_lit(1)
        self.assertEqual(len(full), wl.DASHES)
        self.assertTrue(all(side == 1 and step == wl.STEPS for side, _, step in full))
        self.assertEqual(wl.gauge_lit(2.5), full)                                      # past the lock is still the lock
        self.assertTrue(all(side == -1 for side, _, _ in wl.gauge_lit(-.4)))

    def test_the_ring_lights_continuously_in_sixths_of_a_dash(self):
        counts = []
        for f in range(0, 1001):
            dashes = wl.gauge_lit(f / 1000)
            counts.append(0 if not dashes else (len(dashes) - 1) * wl.STEPS + dashes[-1][2])
        self.assertEqual(counts, sorted(counts))                                       # never goes back as the wheel turns further
        self.assertGreater(len(set(counts)), 60)                                       # fine steps, not 20 big jumps
        self.assertEqual(counts[0], 0)
        self.assertEqual(counts[-1], wl.DASHES * wl.STEPS)

    def test_the_last_dashes_of_the_lock_are_amber_and_the_others_white(self):
        def middle(side, dash):
            sprite = wl.gauge_dash(side, dash, wl.STEPS)[0]
            return max((p for p in sprite.crop((0, 0, sprite.width, sprite.height)).convert('RGBA').resize((sprite.width // 2, sprite.height // 2)).getdata()
                        if p[3] > 250), key=lambda p: p[0] + p[1] + p[2])
        amber, white = middle(1, wl.AMBER_FROM), middle(1, 3)
        self.assertGreater(amber[0] - amber[2], 100)                                   # warm
        self.assertLess(abs(white[0] - white[2]), 30)                                  # neutral white


class PedalFillTests(unittest.TestCase):
    def test_the_fill_follows_the_pedal_to_the_pixel(self):
        self.assertEqual(wl.pedal_fill_px(0), 0)
        self.assertEqual(wl.pedal_fill_px(1), wl.PEDAL_H)
        self.assertEqual(wl.pedal_fill_px(.5), round(.5 * wl.PEDAL_H))
        self.assertEqual(wl.pedal_fill_px(3), wl.PEDAL_H)                              # clamped

    def test_a_fill_is_a_rounded_bottom_a_stretched_body_and_a_rounded_top(self):
        self.assertEqual(wl.fill_pieces('#fff', 0), [])
        self.assertEqual(wl.fill_pieces('#fff', wl.PEDAL_RADIUS - 1), [])               # too little to show
        small = wl.fill_pieces('#fff', 12)
        self.assertEqual([p[0] for p in small], ['bottom', 'top'])
        full = wl.fill_pieces('#fff', wl.PEDAL_H)
        self.assertEqual([p[0] for p in full], ['bottom', 'body', 'top'])
        self.assertEqual(full[0][1] + wl.PEDAL_RADIUS, wl.PEDAL_BOTTOM)                # the bottom cap ends at the track's bottom
        self.assertEqual(full[2][1], wl.PEDAL_TOP)                                     # the top cap starts at the track's top
        self.assertEqual(full[1][2], wl.PEDAL_H - 2 * wl.PEDAL_RADIUS)


if __name__ == '__main__':
    unittest.main()
