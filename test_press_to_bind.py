"""Press to bind: with a wheel control picked, the next input made on a controller is the one that sends it; and the guided run."""
import socket
import time
import unittest

import assign_page as ap
import input_map as im
import input_router as ir
import telemetry


def controls():
    return [{'id': 'b1', 'kind': 'button', 'label': 'Button 1', 'slots': ['press']},
            {'id': 'dp', 'kind': 'dpad', 'label': 'D-pad', 'slots': ['up', 'right', 'down', 'left']},
            {'id': 'b2', 'kind': 'button', 'label': 'Button 2', 'slots': ['press']}]


class Capture(unittest.TestCase):
    def setUp(self):
        self.profile = im.new_profile()
        self.by_id = {c['id']: c for c in controls()}

    def act(self, keys, **ui):
        return ap.capture_action(self.profile, {'wsel': 'b1', 'layer': 0, **ui}, self.by_id, keys)

    def test_the_firmest_input_wins_so_a_click_beats_the_touch_that_began_it(self):
        action, key = self.act(['right_pad_touch', 'right_pad_press'])
        self.assertEqual(key, 'right_pad_press')
        self.assertEqual(action, 'bind:set:0:right_pad_press:b1:press:press')
        self.assertEqual(self.act(['right_pad_touch', 'right_pad_touch_up'])[1], 'right_pad_touch_up')
        self.assertEqual(self.act(['right_pad_press', 'right_pad_hard'])[1], 'right_pad_hard')

    def test_nothing_is_bound_without_a_waiting_wheel_control_and_unknown_names_are_ignored(self):
        self.assertEqual(self.act(['right_a'], wsel=None), (None, None))
        self.assertEqual(self.act(['nonsense']), (None, None))

    def test_the_shift_pick_takes_the_input(self):
        self.assertEqual(self.act(['left_grip_touch'], wsel=None, picking='shift'), ('bind:shift:left_grip_touch', 'left_grip_touch'))

    def test_a_dpad_binds_one_direction_and_moves_to_the_next_empty_one(self):
        action, _ = self.act(['right_pad_touch_up'], wsel='dp', slot='up')
        self.assertEqual(action, 'bind:set:0:right_pad_touch_up:dp:up:right')
        im.assign(self.profile, 0, 'right_pad_touch_up', 'dp', 'up')
        action, _ = self.act(['right_pad_touch_right'], wsel='dp', slot=None)
        self.assertEqual(action, 'bind:set:0:right_pad_touch_right:dp:right:down')       # the slot picked itself: the first empty one

    def test_the_shift_input_is_not_bound_to_a_control(self):
        self.profile['shift'] = 'left_grip_touch'
        self.assertEqual(self.act(['left_grip_touch']), (None, None))


class Guide(unittest.TestCase):
    def test_it_goes_to_the_next_control_with_a_free_slot_and_back(self):
        profile, cs = im.new_profile(), controls()
        order = [c['id'] for c in cs]
        self.assertEqual(ap.guide_next(profile, 0, cs, order), 'b1')
        self.assertEqual(ap.guide_next(profile, 0, cs, order, 'b1'), 'dp')
        im.assign(profile, 0, 'left_a', 'b2', 'press')
        self.assertIsNone(ap.guide_next(profile, 0, cs, order, 'dp'))                     # b2 already has its input: the run ends
        self.assertEqual(ap.guide_next(profile, 0, cs, order, 'dp', -1), 'b1')

    def test_a_dpad_with_some_directions_bound_still_needs_the_rest(self):
        profile, cs = im.new_profile(), controls()
        im.assign(profile, 0, 'left_a', 'dp', 'up')
        self.assertEqual(ap.empty_slots(profile, 0, cs[1]), ['right', 'down', 'left'])


class Edges(unittest.TestCase):
    def setUp(self):
        self.rx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.rx.bind(('127.0.0.1', 0))
        self.rx.setblocking(False)
        self.tx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.hub = telemetry.TelemetryHub(self.rx, 'tok')

    def tearDown(self):
        self.rx.close()
        self.tx.close()

    def test_new_inputs_reach_the_window_once_and_junk_is_dropped(self):
        packet = telemetry.encode('tok', live=[0, 0, 0], edges=['right_a', 'left_pad_touch_up', 5, 'x' * 99])
        self.tx.sendto(packet, self.rx.getsockname())
        time.sleep(.05)
        self.assertEqual(self.hub.take_edges(), ['right_a', 'left_pad_touch_up'])
        self.assertEqual(self.hub.take_edges(), [])

    def test_the_router_reports_every_input_being_made_even_unbound_ones(self):
        store = im.new_store(None)
        store['tuning'] = {**im.TUNING, 'touch_delay_ms': 0}
        state = {'inputs': {'right': {'pad_touch': True, 'pad': (0.0, 0.8)}, 'left': {}}, 'inputs_bound': {'in_pad': True}}
        routed = ir.InputRouter().route(state, {'input_profiles': store}, None)
        self.assertIn('right_pad_touch_up', routed.inputs)


class Stub:
    """Just enough of the launcher for its press-to-bind and guide methods: a real profile store, ui and the real actions."""
    def __init__(self):
        import launcher
        for name in ('capture_tick', 'capture_bind', 'assign_controls', 'guide_state', 'guide_pick', 'guide_action', 'guide_go', 'guide_after', 'guide_sync', 'panel_action'):
            setattr(self, name, getattr(launcher.App, name).__get__(self))
        self.store = im.new_store(None)
        self.store['profiles'][0].update(layers=[{}, {}], shift=None)             # an empty profile: nothing bound yet
        self.ui = {'page': 'buttons', 'sub': 'assign', 'wsel': None, 'slot': None, 'layer': 0, 'ing': None, 'picking': None, 'guide': None}
        self.edges = []
        self.live = True
        self.flashed = []
        self._cap_keys, self._cap_at = [], 0.0
        self.capture_note, self.capture_until = '', 0.0
        self.hub = self
        self.assign_view = self
        self.model = None
        self._controls = controls()

    def take_edges(self):
        edges, self.edges = self.edges, []
        return edges

    def get(self, _model):
        return {'controls': self._controls}

    def is_live(self):
        return self.live

    def flash(self, text, seconds=2.6):
        self.flashed.append(text)

    def panel_settings(self):
        return {'input_profiles': self.store}

    def panel_action(self, action):                                # what the launcher does while live: the page moves on, the profile changes
        import panel_ui
        panel_ui.apply_ui(self.ui, action)
        self.store.update(ap.reduce_bind({'input_profiles': self.store}, action[5:]).get('input_profiles', self.store)) if action.startswith('bind:') else None
        self.guide_after(action)


class LauncherPressToBind(unittest.TestCase):
    def setUp(self):
        self.app = Stub()
        self.app.panel_action = Stub.panel_action.__get__(self.app)

    def settle(self):
        time.sleep(ap.CAPTURE_WAIT + .02)
        self.app.capture_tick()

    def test_a_press_binds_the_waiting_control_after_a_moment_and_the_firmest_input_wins(self):
        self.app.ui['wsel'] = 'b1'
        self.app.edges = ['right_pad_touch']
        self.app.capture_tick()
        self.app.edges = ['right_pad_press']
        self.app.capture_tick()
        self.settle()
        profile = ap.active(self.app.store)
        self.assertEqual(list(profile['layers'][0]), ['right_pad_press'])
        self.assertIn('sends Button 1', self.app.capture_note)

    def test_a_press_made_before_a_control_was_picked_binds_nothing(self):
        self.app.edges = ['right_a']
        self.app.capture_tick()
        self.app.ui['wsel'] = 'b1'
        self.settle()
        self.assertEqual(ap.active(self.app.store)['layers'][0], {})

    def test_nothing_binds_while_the_controls_are_stopped_or_on_another_page(self):
        self.app.ui['wsel'] = 'b1'
        self.app.live = False
        self.app.edges = ['right_a']
        self.app.capture_tick()
        self.settle()
        self.app.live, self.app.ui['page'] = True, 'drive'
        self.app.edges = ['right_a']
        self.settle()
        self.assertEqual(ap.active(self.app.store)['layers'][0], {})

    def test_the_dpad_takes_four_touches_in_a_row_without_a_click_between(self):
        self.app.ui.update(wsel='dp', slot='up')
        for key in ('right_pad_touch_up', 'right_pad_touch_right', 'right_pad_touch_down', 'right_pad_touch_left'):
            self.app.edges = [key]
            self.app.capture_tick()
            self.settle()
        layer = ap.active(self.app.store)['layers'][0]
        self.assertEqual({k: (b['control'], b['slot']) for k, b in layer.items()},
                         {'right_pad_touch_up': ('dp', 'up'), 'right_pad_touch_right': ('dp', 'right'), 'right_pad_touch_down': ('dp', 'down'), 'right_pad_touch_left': ('dp', 'left')})

    def test_the_guided_run_walks_the_controls_and_stops_at_the_end(self):
        self.app.guide_action('start')
        self.assertEqual(self.app.ui['wsel'], 'b1')
        self.app.edges = ['left_a']
        self.app.capture_tick()
        self.settle()
        self.assertEqual(self.app.ui['wsel'], 'dp')                                          # Button 1 is done: on to the D-pad
        self.app.guide_action('skip')
        self.assertEqual(self.app.ui['wsel'], 'b2')
        self.app.guide_action('back')
        self.assertEqual(self.app.ui['wsel'], 'dp')
        self.app.guide_action('stop')
        self.assertIsNone(self.app.ui['guide'])
        self.assertIsNone(self.app.ui['wsel'])


if __name__ == '__main__':
    unittest.main()
