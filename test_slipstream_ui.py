import unittest

import carbon_dashboard as cd
import panel_ui
import slipstream_ui as su

DESKTOP_ONLY = set(panel_ui.DESKTOP_COMMANDS) | {'layout:carbon', 'layout:slipstream'}


def model(page, **overrides):
    m = cd.default_model(**overrides)
    m['s']['desktop_layout'] = 'slipstream'
    m['ui']['page'] = page
    return m


def known(action, settings):
    """Every key on the Slipstream window must send an action the app already understands."""
    return (panel_ui.is_ui_action(action) or action in DESKTOP_ONLY or action in panel_ui.COMMANDS
            or panel_ui.is_valid_action(action))


class SlipstreamRenderTests(unittest.TestCase):
    def test_every_page_draws_at_16_by_9(self):
        for page in panel_ui.PAGES:
            for run in (False, True):
                image, hits = su.render_panel(model(page, run=run, tracking=(True, True), angle=40., throttle=.5, brake=.2))
                self.assertEqual(image.size, (su.WIDTH, su.HEIGHT), page)
                self.assertTrue(hits, page)

    def test_every_key_sends_a_known_action(self):
        for page in panel_ui.PAGES:
            m = model(page, run=True, tracking=(True, True))
            for hit in su.hits_for(m):
                if hit[0] == 'embed':
                    continue
                self.assertTrue(known(hit[4], m['s']), f'{page}: {hit[4]}')

    def test_rail_reaches_all_five_pages(self):
        actions = {hit[4] for hit in su.hits_for(model('drive')) if hit[0] != 'embed'}
        for page in panel_ui.PAGES:
            self.assertIn(f'nav:{page}', actions)

    def test_title_bar_offers_the_profile_list_on_every_page(self):
        for page in panel_ui.PAGES:
            self.assertIn('profiles:0', {h[4] for h in su.hits_for(model(page)) if h[0] != 'embed'}, page)

    def test_dry_hits_match_drawn_hits(self):
        for page in ('drive', 'feel', 'setup'):
            m = model(page, run=True, tracking=(True, True))
            _, drawn = su.render_panel(m)
            self.assertEqual(drawn, su.hits_for(m), page)

    def test_settings_offers_carbon_dash_at_the_bottom(self):
        hits = [h for h in su.hits_for(model('setup')) if h[0] != 'embed']
        layout = [h for h in hits if h[4] == 'layout:carbon']
        self.assertEqual(len(layout), 1)
        self.assertGreater(layout[0][1], su.HEIGHT - 120)          # in the bottom card
        self.assertFalse([h for h in hits if h[4] == 'layout:slipstream'])   # the current choice is not a key

    def test_drive_offers_start_or_recenter(self):
        stopped = {h[4] for h in su.hits_for(model('drive', run=False)) if h[0] != 'embed'}
        running = {h[4] for h in su.hits_for(model('drive', run=True, tracking=(True, True))) if h[0] != 'embed'}
        self.assertIn('start', stopped)
        self.assertNotIn('recenter', stopped)
        self.assertIn('recenter', running)
        self.assertIn('pause', running)
        self.assertIn('stop', running)

    def test_drive_status_explains_why_output_is_held(self):
        cases = ((dict(run=False), 'Controls are stopped'),
                 (dict(run=True, tracking=(True, True), paused=True), 'Output paused'),
                 (dict(run=True, tracking=(True, True), dashboard_open=True), 'The VR menu is open'),
                 (dict(run=True, tracking=(True, False)), 'Right hand not tracked'),
                 (dict(run=True, tracking=(True, True)), 'Output live'))
        for overrides, title in cases:
            panel = su.SlipPanel(model('drive', **overrides), dry=True)
            self.assertEqual(panel._state()[2], title)


class WelcomeTests(unittest.TestCase):
    def welcome(self, step, **overrides):
        m = model('setup', **overrides)
        m['ui']['welcome_step'] = step
        return m

    def test_every_step_draws_with_known_keys(self):
        for step in range(5):
            for run in (False, True):
                m = self.welcome(step, run=run, tracking=(True, True))
                image, drawn = su.render_panel(m)
                self.assertEqual(drawn, su.hits_for(m), (step, run))
                for hit in drawn:
                    self.assertTrue(known(hit[4], m['s']), f'{step}: {hit[4]}')

    def test_steps_go_back_forward_and_finish(self):
        actions = lambda step: {h[4] for h in su.hits_for(self.welcome(step))}
        self.assertNotIn('welcome:-1', actions(0))
        self.assertTrue({'welcome:1', 'welcome_finish'} <= actions(0))
        self.assertTrue({'welcome:1', 'welcome:3'} <= actions(2))
        self.assertTrue({'welcome:3', 'welcome_finish'} <= actions(4))
        self.assertEqual(len({'out:wheel', 'out:pad', 'out:both', 'out:off'} & actions(1)), 3)     # the three outputs not chosen are keys

    def test_settings_can_reopen_first_time_setup(self):
        self.assertIn('welcome_open', {h[4] for h in su.hits_for(model('setup'))})


class PreviewTests(unittest.TestCase):
    def test_the_flask_key_is_on_every_page_and_toggles_the_preview(self):
        for page in panel_ui.PAGES:
            self.assertIn('demo:open', {h[4] for h in su.hits_for(model(page))}, page)
        m = model('drive')
        m['ui']['demo'] = dict(panel_ui.DEMO_DEFAULTS)
        actions = {h[4] for h in su.hits_for(m)}
        self.assertTrue({'demo:close', 'demo:run', 'demo:left', 'demo:right', 'demo:menu', 'demo:paused', 'demo:driving'} <= actions)
        self.assertNotIn('demo:open', actions)

    def test_preview_actions_change_only_the_preview(self):
        ui = panel_ui.new_ui()
        panel_ui.apply_ui(ui, 'demo:paused')                                          # nothing to toggle until it is open
        self.assertNotIn('demo', ui)
        panel_ui.apply_ui(ui, 'demo:open')
        panel_ui.apply_ui(ui, 'demo:paused')
        panel_ui.apply_ui(ui, 'demo:left')
        self.assertEqual((ui['demo']['paused'], ui['demo']['left']), (True, False))
        panel_ui.apply_ui(ui, 'demo:close')
        self.assertNotIn('demo', ui)

    def test_a_pretend_state_is_drawn_and_the_real_model_is_left_alone(self):
        real = model('drive', run=True, tracking=(True, True))
        before = {k: real[k] for k in ('run', 'paused', 'tracking')}
        live = su.SlipPanel(real, dry=True)._state()[2]
        pretend = model('drive', run=True, tracking=(True, True))
        pretend['ui']['demo'] = {**panel_ui.DEMO_DEFAULTS, 'paused': True}
        self.assertEqual(live, 'Output live')
        self.assertEqual(su.SlipPanel(pretend, dry=True)._state()[2], 'Output paused')
        stopped = model('drive', run=True, tracking=(True, True))
        stopped['ui']['demo'] = {**panel_ui.DEMO_DEFAULTS, 'run': False}
        self.assertEqual(su.SlipPanel(stopped, dry=True)._state()[2], 'Controls are stopped')
        self.assertEqual({k: pretend[k] for k in before}, before)                       # the model that goes to the bridge is untouched

    def test_simulated_driving_moves_the_wheel_and_pedals(self):
        m = model('drive')
        m['ui']['demo'] = {**panel_ui.DEMO_DEFAULTS, 'driving': True}
        a = su._previewed(m)
        import time as _t
        _t.sleep(.2)
        b = su._previewed(m)
        self.assertNotEqual((a['angle'], a['throttle'], a['brake']), (b['angle'], b['throttle'], b['brake']))


class PaletteTests(unittest.TestCase):
    def test_every_entry_is_made_of_actions_the_app_understands(self):
        import slipstream_palette as sp
        for label, group, actions in sp.ENTRIES:
            for action in actions:
                self.assertTrue(known(action, {}), f'{label}: {action}')

    def test_typing_narrows_the_list_by_all_the_words(self):
        import slipstream_palette as sp
        labels = lambda q: [label for _, label, _ in sp.matches(q)]
        self.assertIn('Wheel size · Road 37 cm', labels('road'))
        self.assertEqual(labels('road 37'), ['Wheel size · Road 37 cm'])
        self.assertEqual(labels('zzzz'), [])
        self.assertEqual(len(sp.matches('')), len(sp.ENTRIES))

    def test_keys_open_filter_move_run_and_close_it(self):
        import slipstream_palette as sp
        ui, sent = panel_ui.new_ui(), []
        self.assertFalse(sp.key(ui, sent.append, 'a', 'a'))                        # closed: typing is not the palette's
        self.assertTrue(sp.key(ui, sent.append, 'k', 'k', ctrl=True))
        self.assertEqual(ui['palette'], {'q': '', 'sel': 0})
        for ch in 'road':
            sp.key(ui, sent.append, ch, ch)
        self.assertEqual(ui['palette']['q'], 'road')
        sp.key(ui, sent.append, 'BackSpace', '')
        sp.key(ui, sent.append, 'd', 'd')
        sp.key(ui, sent.append, 'Return', 'x')
        self.assertEqual(sent, ['set:wheel_width:0.37'])
        self.assertNotIn('palette', ui)                                            # running an entry closes it
        sp.key(ui, sent.append, 'k', 'k', ctrl=True)
        sp.key(ui, sent.append, 'Escape', '')
        self.assertNotIn('palette', ui)

    def test_an_entry_with_two_steps_sends_both_in_order(self):
        import slipstream_palette as sp
        ui, sent = {'palette': {'q': 'fingers', 'sel': 0}}, []
        sp.key(ui, sent.append, 'Return', 'x')
        self.assertEqual(sent, ['nav:buttons', 'asg:tunetab:fingers'])

    def test_open_palette_draws_rows_and_swallows_the_page_keys(self):
        m = model('drive', run=True, tracking=(True, True))
        m['ui']['palette'] = {'q': 'road', 'sel': 0}
        hits = su.hits_for(m)
        actions = [h[4] for h in hits]
        self.assertIn('palette:close', actions)
        row = next(h for h in hits if h[4].startswith('palette:go:'))
        self.assertTrue(known(row[4], m['s']))
        x, y = (row[0] + row[2]) // 2, (row[1] + row[3]) // 2
        self.assertTrue(su.button_at(x, y, hits).startswith('palette:go:'))
        self.assertEqual(su.button_at(60, 400, hits), 'palette:close')              # the page under the scrim is out of reach

    def test_title_bar_has_the_search_key(self):
        for page in panel_ui.PAGES:
            self.assertIn('palette:open', {h[4] for h in su.hits_for(model(page))}, page)


class GameSeesTests(unittest.TestCase):
    def test_buttons_in_use_come_from_the_button_map(self):
        panel = su.SlipPanel(model('drive'), dry=True)
        used = panel._numbers_in_use()
        self.assertTrue(used)
        self.assertTrue(all(1 <= n <= 32 for n in used))

    def test_a_pressed_game_button_lights_up_and_a_held_output_does_not(self):
        from PIL import ImageChops
        base = dict(run=True, tracking=(True, True))
        none = su.render_panel(model('drive', **base))[0].convert('RGB')
        down = su.render_panel(model('drive', game_buttons=[1], **base))[0].convert('RGB')
        held = su.render_panel(model('drive', game_buttons=[1], paused=True, **base))[0].convert('RGB')
        box = (746, 770, 800, 810)                                   # the cell of button 1
        self.assertIsNotNone(ImageChops.difference(none.crop(box), down.crop(box)).getbbox())
        self.assertIsNone(ImageChops.difference(held.crop(box), su.render_panel(model('drive', paused=True, **base))[0].convert('RGB').crop(box)).getbbox())

    def test_the_card_shows_neutral_when_output_is_held(self):
        from PIL import ImageChops
        live = su.render_panel(model('drive', run=True, tracking=(True, True), angle=40., throttle=.5, brake=.2))[0].convert('RGB')
        held = su.render_panel(model('drive', run=True, tracking=(True, True), paused=True, angle=40., throttle=.5, brake=.2))[0].convert('RGB')
        box = (228, 706, 800, 876)                      # the game card's axes
        self.assertIsNotNone(ImageChops.difference(live.crop(box), held.crop(box)).getbbox())


class FeelPageTests(unittest.TestCase):
    def test_feel_offers_the_other_curves_and_compare(self):
        actions = {h[4] for h in su.hits_for(model('feel'))}                  # the chosen curve (linear) is not a key
        self.assertTrue({'set:steer_curve:soft', 'set:steer_curve:sharp', 'feel:cmp'} <= actions)
        self.assertNotIn('set:steer_curve:linear', actions)

    def test_keep_and_revert_wait_until_the_feel_has_changed(self):
        unchanged = model('feel')
        unchanged['ui']['feel_base'] = {k: unchanged['s'][k] for k in panel_ui.FEEL_KEYS}
        self.assertFalse({'feel:keep', 'feel:revert'} & {h[4] for h in su.hits_for(unchanged)})
        changed = model('feel')
        changed['ui']['feel_base'] = {**{k: changed['s'][k] for k in panel_ui.FEEL_KEYS}, 'deadzone': .2}
        self.assertTrue({'feel:keep', 'feel:revert'} <= {h[4] for h in su.hits_for(changed)})

    def test_revert_sends_each_moved_value_back(self):
        import launcher
        app = launcher.App.__new__(launcher.App)
        app.ui = {'feel_base': {'steering_range': 90., 'deadzone': .03, 'smoothing': .25, 'steer_curve': 'soft'}}
        sent = []
        app.panel_action = sent.append
        app.revert_feel()
        self.assertEqual(sent, ['set:steering_range:90.0', 'set:deadzone:0.03', 'set:smoothing:0.25', 'set:steer_curve:soft'])

    def test_the_plot_follows_the_chosen_curve(self):
        from PIL import ImageChops
        pictures = []
        for curve in ('linear', 'soft'):
            m = model('feel', run=False)
            m['s']['steer_curve'] = curve
            pictures.append(su.render_panel(m)[0].convert('RGB'))
        box = ImageChops.difference(*pictures).getbbox()
        self.assertIsNotNone(box)
        self.assertLess(box[0], 600)                                        # the difference is in the plot on the left


class WheelPageTests(unittest.TestCase):
    def actions(self, **overrides):
        return {h[4] for h in su.hits_for(model('wheel', **overrides)) if h[0] != 'embed'}

    def test_the_wheel_picture_turns_with_the_hands_while_controls_run(self):
        from PIL import ImageChops
        straight = su.render_panel(model('wheel', run=True, tracking=(True, True), angle=0.))[0].convert('RGB')
        turned = su.render_panel(model('wheel', run=True, tracking=(True, True), angle=40.))[0].convert('RGB')
        box = (246, 196, 620, 572)
        self.assertIsNotNone(ImageChops.difference(straight.crop(box), turned.crop(box)).getbbox())
        stopped = su.render_panel(model('wheel', run=False, angle=40.))[0].convert('RGB')
        still = su.render_panel(model('wheel', run=False, angle=0.))[0].convert('RGB')
        self.assertIsNone(ImageChops.difference(stopped.crop(box), still.crop(box)).getbbox())

    def test_wheel_page_keeps_every_size_position_and_angle_key(self):
        actions = self.actions()
        for wanted in ('inc:wheel_width:1', 'set:wheel_width:0.37', 'off:y:1', 'off:x:-1', 'off:z:1', 'reset:position', 'ustep:5',
                       'inc:tilt:1', 'inc:yaw:-1', 'inc:wheel_opacity:1', 'model'):
            self.assertIn(wanted, actions)

    def test_built_in_wheel_shows_only_what_works(self):
        actions = self.actions()
        for hidden in ('inspect', 'model_clear', 'tog:model_flip', 'cyc:model_axis', 'inc:model_roll:1', 'inc:model_scale:1', 'tog:game_rev', 'rig_demo'):
            self.assertNotIn(hidden, actions)

    def test_a_loaded_model_can_be_seen_from_front_side_back_and_top(self):
        from PIL import Image
        preview = Image.new('RGBA', (64, 64), (200, 30, 30, 255))
        actions = self.actions(model_preview=preview, model_status=('ring.glb', '3 triangles', False), model_controls=0)
        self.assertTrue({'wview:side', 'wview:back', 'wview:top'} <= actions)        # the chosen one (front) is not a key
        self.assertFalse({a for a in self.actions() if a.startswith('wview:')})       # the built-in wheel has no sides to look at

    def test_a_loaded_model_lists_the_parts_found_on_it_in_pages(self):
        from PIL import Image
        preview = Image.new('RGBA', (64, 64), (200, 30, 30, 255))
        parts = [(f'button_{i}', f'Button {i}', 'button') for i in range(1, 15)]
        base = dict(model_preview=preview, model_status=('ring.glb', '14 buttons', False), model_controls=14, model_parts=parts)
        options = self.actions(**base)
        self.assertIn('wtab:parts', options)
        self.assertNotIn('tog:model_flip', self.actions_ui({'wtab': 'parts'}, **base))     # the parts tab replaces the options
        listed = self.actions_ui({'wtab': 'parts'}, **base)
        self.assertIn('wpage:1', listed)
        self.assertIn('wtab:options', listed)

    def actions_ui(self, ui, **overrides):
        m = model('wheel', **overrides)
        m['ui'].update(ui)
        return {h[4] for h in su.hits_for(m)}

    def test_each_listed_part_can_be_clicked_to_play_it(self):
        from PIL import Image
        preview = Image.new('RGBA', (64, 64), (200, 30, 30, 255))
        parts = [('right_paddle', 'Right Paddle', 'paddle'), ('button_1', 'Button 1', 'button')]
        base = dict(model_preview=preview, model_status=('ring.glb', '2 parts', False), model_controls=2, model_parts=parts)
        self.assertTrue({'rig:part:right_paddle', 'rig:part:button_1'} <= self.actions_ui({'wtab': 'parts'}, **base))
        ui = panel_ui.new_ui()
        panel_ui.apply_ui(ui, 'rig:part:right_paddle')
        self.assertEqual(ui['wpart'], 'right_paddle')
        panel_ui.apply_ui(ui, 'rig:part:right_paddle')                               # again: let go
        self.assertIsNone(ui['wpart'])
        panel_ui.apply_ui(ui, 'rig:part:../evil')                                    # only a part's own id
        self.assertIsNone(ui['wpart'])
        self.assertTrue(panel_ui.is_valid_action(panel_ui.RIG_HIGHLIGHT_PREFIX + 'right_paddle'))

    def test_the_launcher_tells_the_headset_to_play_the_clicked_part_and_to_stop(self):
        import launcher
        app = launcher.App.__new__(launcher.App)
        app.ui, sent, flashed = panel_ui.new_ui(), [], []
        app.is_live = lambda: True
        app.queue_dashboard_action = lambda action: sent.append(action) or True
        app.dashboard_commands = type('Q', (), {'send_pending': lambda self, telemetry: None})()
        app.telemetry = None
        app.flash = flashed.append
        app.panel_action('rig:part:right_paddle')
        self.assertEqual(sent, [panel_ui.RIG_HIGHLIGHT_PREFIX + 'right_paddle'])
        app.panel_action('rig:part:right_paddle')
        self.assertEqual(sent[-1], panel_ui.RIG_HIGHLIGHT_PREFIX)                    # chosen again: stop playing
        app.panel_action('rig:part:button_1')
        app.panel_action('nav:drive')                                                # leaving the page stops it too
        self.assertEqual(sent[-1], panel_ui.RIG_HIGHLIGHT_PREFIX)
        self.assertIsNone(app.ui['wpart'])
        app.is_live = lambda: False
        app.panel_action('rig:part:button_1')
        self.assertTrue(flashed)                                                     # controls stopped: it says why nothing moves

    def test_parts_and_page_are_panel_actions(self):
        ui = panel_ui.new_ui()
        panel_ui.apply_ui(ui, 'wtab:parts')
        panel_ui.apply_ui(ui, 'wpage:2')
        self.assertEqual((ui['wtab'], ui['wpage']), ('parts', 2))
        panel_ui.apply_ui(ui, 'wtab:options')
        self.assertEqual((ui['wtab'], ui['wpage']), ('options', 0))

    def test_dragging_turns_the_model_and_scrolling_zooms_it(self):
        ui = panel_ui.new_ui()
        panel_ui.apply_ui(ui, 'orbit:turn:50:-20')
        self.assertEqual(ui['orbit'], [30., -12.])                                  # .6 degrees a pixel
        self.assertEqual(ui['wview'], 'free')                                       # no preset is lit any more
        panel_ui.apply_ui(ui, 'orbit:turn:1000:1000')                               # a wild move is clamped, never rejected
        self.assertEqual(ui['orbit'][1], 90.)
        panel_ui.apply_ui(ui, 'orbit:turn:x:y')                                     # nonsense changes nothing
        panel_ui.apply_ui(ui, 'orbit:zoom:1')
        self.assertGreater(ui['zoom'], 1.)
        for _ in range(20):
            panel_ui.apply_ui(ui, 'orbit:zoom:-1')
        self.assertEqual(ui['zoom'], .5)
        panel_ui.apply_ui(ui, 'wview:back')
        self.assertEqual((ui['orbit'], ui['zoom']), ([180, 0], 1.))                 # the view keys are presets of the same orbit

    def test_a_loaded_model_has_a_drag_area_and_the_built_in_wheel_does_not(self):
        from PIL import Image
        preview = Image.new('RGBA', (64, 64), (200, 30, 30, 255))
        self.assertIn('orbit:drag', self.actions(model_preview=preview, model_status=('ring.glb', '3 triangles', False), model_controls=0))
        self.assertNotIn('orbit:drag', self.actions())

    def test_zoom_changes_the_wheel_picture(self):
        from PIL import Image, ImageChops
        preview = Image.new('RGBA', (64, 64), (200, 30, 30, 255))
        for x in range(0, 64, 8):
            for y in range(64):
                preview.putpixel((x, y), (255, 255, 255, 255))
        base = dict(model_preview=preview, model_status=('ring.glb', '3 triangles', False), model_controls=0)
        plain = su.render_panel(model('wheel', **base))[0].convert('RGB')
        m = model('wheel', **base)
        m['ui']['zoom'] = 2.
        zoomed = su.render_panel(m)[0].convert('RGB')
        self.assertIsNotNone(ImageChops.difference(plain, zoomed).getbbox())

    def test_the_side_to_show_is_a_panel_action(self):
        ui = panel_ui.new_ui()
        self.assertTrue(panel_ui.apply_ui(ui, 'wview:top'))
        self.assertEqual(ui['wview'], 'top')
        panel_ui.apply_ui(ui, 'wview:sideways')                                       # not a side: nothing changes
        self.assertEqual(ui['wview'], 'top')

    def test_the_chosen_side_picture_is_drawn(self):
        from PIL import Image, ImageChops
        preview = Image.new('RGBA', (64, 64), (200, 30, 30, 255))
        other = Image.new('RGBA', (64, 64), (30, 30, 200, 255))
        base = dict(model_preview=preview, model_status=('ring.glb', '3 triangles', False), model_controls=0)
        front = su.render_panel(model('wheel', **base))[0].convert('RGB')
        m = model('wheel', model_view=other, **base)
        panel_ui.apply_ui(m['ui'], 'wview:side')
        side = su.render_panel(m)[0].convert('RGB')
        self.assertIsNotNone(ImageChops.difference(front, side).getbbox())

    def test_a_loaded_model_shows_its_options(self):
        from PIL import Image
        preview = Image.new('RGBA', (64, 64), (200, 30, 30, 255))
        actions = self.actions(model_preview=preview, model_status=('ring.glb', '3 triangles', False), model_controls=4)
        for wanted in ('inspect', 'model_clear', 'tog:model_flip', 'cyc:model_axis', 'inc:model_roll:1', 'inc:model_scale:1', 'tog:game_rev', 'rig_demo', 'tog:model_on'):
            self.assertIn(wanted, actions)


class ControlsTabTests(unittest.TestCase):
    TABS = (dict(sub='tune'), dict(sub='tune', tune_tab='fingers'), dict(sub='hold'), dict(sub='list'), dict(profiles_view=0))

    def controls(self, **ui):
        m = model('buttons', run=True, tracking=(True, True))
        m['ui'].update(ui)
        return m

    def test_everything_but_assign_is_drawn_here(self):
        for ui in self.TABS:
            hits = su.hits_for(self.controls(**ui))
            self.assertFalse([h for h in hits if h[0] == 'embed'], ui)

    def test_assign_picks_a_wheel_control_then_an_input_then_finishes(self):
        import assign_page
        first = assign_page.controls_for(None)[0]
        actions = {h[4] for h in su.hits_for(self.controls(sub='assign'))}
        self.assertTrue({f'asg:w:{first["id"]}:press', 'asg:hand:left', 'asg:layer:1', 'asg:tunetab:fingers', 'asg:sub:hold'} <= actions)
        chosen = {h[4] for h in su.hits_for(self.controls(sub='assign', wsel=first['id']))}
        self.assertIn('asg:done', chosen)
        self.assertTrue(any(a.startswith('asg:g:right_') for a in chosen))          # the controller's parts now take the control

    def test_a_part_of_the_controller_is_only_hit_inside_its_shape(self):
        import controller_outline
        hits = su.hits_for(self.controls(sub='assign'))
        shaped = [h for h in hits if len(h) > 5]
        self.assertTrue(shaped)
        for x1, y1, x2, y2, action, shape in shaped:
            outside = [(x, y) for x in range(x1, x2, 3) for y in range(y1, y2, 3) if not controller_outline.inside(shape, x, y)]
            if outside:
                self.assertNotEqual(su.button_at(*outside[0], hits), action)
                return
        self.fail('no part has a corner outside its shape')

    def test_every_tab_key_sends_a_known_action_and_dry_matches_drawn(self):
        for ui in self.TABS:
            m = self.controls(**ui)
            image, drawn = su.render_panel(m)
            self.assertEqual(drawn, su.hits_for(m), ui)
            for hit in drawn:
                self.assertTrue(known(hit[4], m['s']), f'{ui}: {hit[4]}')

    def test_tabs_reach_each_other(self):
        actions = {h[4] for h in su.hits_for(self.controls(sub='tune'))}
        self.assertTrue({'asg:sub:assign', 'asg:tunetab:fingers', 'asg:sub:hold'} <= actions)

    def test_each_tab_changes_what_it_can_change(self):
        touch = {h[4] for h in su.hits_for(self.controls(sub='tune'))}
        self.assertTrue({'bind:tune:touch_delay_ms:up', 'bind:tune:slide_step:down'} <= touch)
        fingers = {h[4] for h in su.hits_for(self.controls(sub='tune', tune_tab='fingers'))}
        self.assertTrue({'bind:tune:thumb_curl:up', 'bind:tune:pinky_hard:down'} <= fingers)
        hold = {h[4] for h in su.hits_for(self.controls(sub='hold'))}
        self.assertTrue({'bind:hold:left:0:squeeze', 'bind:holdadd:right', 'bind:holdreset:left', 'bind:tune:hold_squeeze:up'} <= hold)


class RailTests(unittest.TestCase):
    def test_rail_is_on_every_page(self):
        hits = su.hits_for(model('buttons'))
        self.assertEqual(su.button_at(100, su.TITLE_H + 16 + 20, hits), 'nav:drive')


class CarbonSetupLayoutTests(unittest.TestCase):
    def test_desktop_setup_page_offers_slipstream(self):
        m = cd.default_model()
        m['ui']['page'] = 'setup'
        actions = {h[4] for h in cd.hits_for(m)}
        self.assertIn('layout:slipstream', actions)
        self.assertIn('check', actions)

    def test_desktop_rail_offers_slipstream_on_every_page(self):
        for page in panel_ui.PAGES:
            m = cd.default_model()
            m['ui']['page'] = page
            self.assertIn('layout:slipstream', {h[4] for h in cd.hits_for(m)}, page)

    def test_headset_setup_page_has_no_layout_choice(self):
        m = cd.default_model(ctx='vr')
        m['ui']['page'] = 'setup'
        actions = {h[4] for h in cd.hits_for(m)}
        self.assertNotIn('layout:slipstream', actions)
        self.assertNotIn('layout:carbon', actions)
        for page in panel_ui.PAGES:
            m['ui']['page'] = page
            self.assertNotIn('layout:slipstream', {h[4] for h in cd.hits_for(m)}, page)

    def test_layout_of_falls_back_to_carbon(self):
        self.assertEqual(su.layout_of({}), 'carbon')
        self.assertEqual(su.layout_of({'desktop_layout': 'nonsense'}), 'carbon')
        self.assertEqual(su.layout_of({'desktop_layout': 'slipstream'}), 'slipstream')


if __name__ == '__main__':
    unittest.main()
