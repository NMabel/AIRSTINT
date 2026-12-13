"""Golden-output safety net for the web window state (web_ui.snapshot).

Each scenario is a model variant; its snapshot is compared with tests/golden/web_state.json. Regenerate the fixture after an INTENDED change:
    PYTHONPATH=src;tests python tests/test_web_golden.py --update
"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for _p in (str(ROOT / 'src'), str(ROOT / 'tests')):
    if _p not in sys.path:
        sys.path.insert(0, _p)
os.environ['AIRSTINT_NO_PICTURES'] = '1'
import json
import re
import unittest
from unittest import mock

import input_map as im
import web_ui
from model_helper import model

FIXTURE = ROOT / 'tests' / 'golden' / 'web_state.json'
UP = {'tracking': (True, True)}


def _m(page='drive', run=True, **over):
    over = {**UP, **over}
    return model(page, run=run, angle=30., throttle=.5, brake=.2, game_buttons=[1, 5], **over)


def _with_ui(m, **ui):
    m['ui'].update(ui)
    return m


def _bound():
    m = _m('buttons', run=True)
    m['ui']['ess'] = 'off'
    store = im.new_store(None)
    prof = store['profiles'][0]
    im.assign(prof, 0, 'left_a', 'x', 'press')
    im.assign(prof, 0, 'right_b', 'y', 'press')
    m['s']['input_profiles'] = store
    return m


def _inputs(run=True, bind=(), shift=None, tuning=None, **ui):
    """A Controls > Assign model: `bind` is (layer, input, control, slot[, mode]) rows put in the active profile."""
    m = _m('buttons', run=run)
    m['ui'].update(sub='assign', ess='off', **ui)
    store = im.new_store(None)
    prof = store['profiles'][0]
    for row in bind:
        im.assign(prof, *row)
    if shift:
        prof['shift'] = shift
    if tuning:
        store['tuning'] = dict(tuning)
    m['s']['input_profiles'] = store
    return m


def _pictured(m):
    """Give the model a wheel picture with a dial and a D-pad on it, and Valve-style controller outlines."""
    from PIL import Image
    controls = [{'id': 'b1', 'label': 'Button 1', 'short': 'B1', 'kind': 'button', 'slots': ['press'], 'numbers': {'press': 1}},
                {'id': 'b2', 'label': 'Button 2', 'short': 'B2', 'kind': 'button', 'slots': ['press'], 'numbers': {}},
                {'id': 'dial', 'label': 'Dial: left', 'short': 'DL', 'kind': 'dial', 'slots': ['cw', 'ccw', 'push'], 'numbers': {'cw': 5, 'ccw': 6}},
                {'id': 'dp', 'label': 'D-pad', 'short': 'DP', 'kind': 'dpad', 'slots': ['up', 'right', 'down', 'left'], 'numbers': {}},
                {'id': 'pad_l', 'label': 'Left paddle', 'short': 'PL', 'kind': 'paddle', 'slots': ['press'], 'numbers': {}}]
    spots = {'b1': (.3, .4), 'b2': (.34, .42), 'dial': (.6, .5), 'dp': (.45, .6), 'pad_l': (.1, .5)}
    pic = Image.new('RGB', (200, 100), (30, 30, 30))
    m['assign'] = {'controls': controls, 'spots': spots, 'picture': pic, 'functions': None,
                   'outlines': {h: {'image': Image.new('RGBA', (100, 140)), 'regions': {}} for h in ('left', 'right')}}
    return m


def _inputs_scenarios():
    out = {}
    live = {'assign_live': True}
    out['inputs_wheel_sel_unbound'] = _inputs(wsel='wheel_button_3', slot='press')
    out['inputs_wheel_sel_bound'] = _inputs(bind=[(0, 'left_a', 'wheel_button_3', 'press')], wsel='wheel_button_3', slot='press', ing='left_a')
    out['inputs_wheel_sel_stopped_layer1'] = _inputs(run=False, bind=[(1, 'right_b', 'gear_up', 'press', 'toggle')], wsel='gear_up', slot='press', layer=1)
    out['inputs_wheel_sel_gamepad_off'] = _inputs(bind=[(0, 'left_a', 'wheel_button_3', 'press')], wsel='wheel_button_3', hand='left')
    out['inputs_wheel_sel_gamepad_off']['s']['gamepad'] = False
    out['inputs_wheel_sel_gamepad_on'] = _inputs(bind=[(0, 'left_a', 'wheel_button_3', 'press')], wsel='wheel_button_3')
    out['inputs_wheel_sel_gamepad_on']['s']['gamepad'] = True
    base = [(0, 'left_a', 'b1', 'press'), (0, 'right_pad_up', 'dial', 'cw', 'hold')]
    out['inputs_pictured_idle'] = _pictured(_inputs(bind=base))
    out['inputs_pictured_dial_cw'] = _pictured(_inputs(bind=base, wsel='dial', slot='cw'))
    out['inputs_pictured_dial_push_free'] = _pictured(_inputs(bind=base, wsel='dial', slot='push'))
    out['inputs_pictured_dpad'] = _pictured(_inputs(bind=base + [(0, 'left_pad_up', 'dp', 'up', 'toggle')], wsel='dp', slot='up'))
    out['inputs_pictured_group_linked'] = _pictured(_inputs(bind=base, ing='right_pad'))
    out['inputs_pictured_hand_left'] = _pictured(_inputs(bind=base, hand='left', wsel='b2', slot='press'))
    out['inputs_no_outline_hand_left'] = _inputs(bind=base[:1], hand='left')
    for fn in ('stick_left_axes', 'stick_right_axes', 'wheel_toggle', 'steer_toggle', 'place_wheel', 'extra_13', 'hat1_up'):
        out[f'inputs_function_{fn}_bound'] = _inputs(bind=[(0, 'left_stick_click', fn, 'fn', 'toggle')], wsel=fn, slot='fn')
    out['inputs_function_stick_unbound'] = _inputs(wsel='stick_left_axes', slot='fn')
    for ing in ('left_grip', 'right_slide', 'left_pad', 'left_curl', 'right_tight', 'left_a', 'right_trigger', 'right_stick'):
        out[f'inputs_group_{ing}'] = _inputs(bind=[(0, ing.split('_')[0] + '_a', 'b1', 'press')], ing=ing)
    out['inputs_group_with_wheel_sel'] = _pictured(_inputs(bind=base, ing='left_grip', wsel='b1', slot='press'))
    for key in ('left_grip_hard', 'right_grip_tap', 'left_pad_slide_up', 'right_pad_hard', 'left_pad_up', 'right_pad_touch_up',
                'left_a_touch', 'right_index_curl', 'left_ring_hard', 'left_a'):
        out[f'inputs_tune_{key}'] = _inputs(bind=[(0, key, 'wheel_button_2', 'press')], wsel='wheel_button_2', slot='press')
    out['inputs_tune_changed_values'] = _inputs(bind=[(0, 'right_index_curl', 'wheel_button_2', 'press')], wsel='wheel_button_2', slot='press',
                                                tuning={'index_curl': 0.3, 'index_hard': 0.9, 'pad_hard': 0.5})
    out['inputs_tune_three_summary'] = _inputs(bind=[(0, 'left_a', 'wheel_button_1', 'press'), (0, 'left_b', 'wheel_button_2', 'press'),
                                                  (0, 'right_a', 'wheel_button_3', 'press'), (0, 'right_b', 'wheel_button_4', 'press')], wsel='wheel_button_5', slot='press')
    m = out['inputs_capture_waiting_live'] = _inputs(wsel='wheel_button_3', slot='press')
    m.update(live, capture_note='Button 3 sends Button 3')
    m = out['inputs_capture_waiting_slot'] = _pictured(_inputs(wsel='dial', slot='ccw'))
    m.update(live)
    m = out['inputs_capture_shift'] = _inputs(picking='shift')
    m.update(live)
    out['inputs_capture_shift_set'] = _inputs(picking='shift', shift='left_grip_touch', bind=[(0, 'left_a', 'wheel_button_3', 'press')], wsel='wheel_button_3', slot='press', ing='left_grip')
    out['inputs_shift_bound_idle'] = _inputs(shift='left_grip_touch', bind=[(0, 'left_a', 'wheel_button_3', 'press')])
    out['inputs_guide_midway'] = _inputs(wsel='wheel_button_2', slot='press', guide={'ids': ['wheel_button_1', 'wheel_button_2', 'wheel_button_3'], 'at': 'wheel_button_2', 'done': 1})
    out['inputs_guide_at_unknown'] = _inputs(guide={'ids': ['wheel_button_1', 'nope'], 'at': 'nope'})
    out['inputs_guide_stopped'] = _inputs(run=False, guide={'ids': ['wheel_button_1'], 'at': 'wheel_button_1'}, wsel='wheel_button_1', slot='press')
    return out


def _inputs_other_pages():
    out = {}
    out['inputs_profiles_view'] = _inputs(bind=[(0, 'left_a', 'wheel_button_3', 'press')], profiles_view=True)
    out['inputs_profiles_view_zero'] = _inputs(profiles_view=0)
    for run in (True, False):
        m = _bound()
        m['ui'].update(sub='list', ess='off')
        m['run'] = run
        m['bound'] = {'left_a': 'left_a', 'right_b': 'right_b'}
        out[f'inputs_list_bound_{"running" if run else "stopped"}'] = m
    m = _bound()
    m['ui'].update(sub='list', ess='off', pick='left_a')
    m['s']['gamepad'] = True
    m['model_controls'] = 3
    m['s']['button_map']['left_a'] = {'wheel': 7, 'gamepad': 'A', 'part': 'btn_one'}
    m['bound'] = {'left_a': 'left_a'}
    out['inputs_list_pick_with_pad'] = m
    m = _bound()
    m['ui'].update(sub='list', ess='off', grp=1)
    out['inputs_list_page2'] = m
    return out


def scenarios():
    out = {}
    for run in (False, True):
        tag = 'running' if run else 'stopped'
        for page in ('drive', 'feel', 'wheel', 'setup'):
            out[f'page_{page}_{tag}'] = _m(page, run=run)
        for sub in ('assign', 'list'):
            m = _with_ui(_m('buttons', run=run), sub=sub, ess='off')
            out[f'page_buttons_{sub}_{tag}'] = m
        out[f'page_buttons_essentials_{tag}'] = _m('buttons', run=run)
        out[f'page_setup_welcome_{tag}'] = _with_ui(_m('setup', run=run), welcome_step=0)
    out['page_setup_welcome_step2_running'] = _with_ui(_m('setup'), welcome_step=2)
    out['hands_left_lost'] = _m(tracking=(False, True))
    out['hands_right_lost'] = _m(tracking=(True, False))
    out['hands_both_lost'] = _m(tracking=(False, False))   # hero title currently reads 'Left hand not tracked' (known bug)
    demo = {'run': True, 'left': True, 'right': True, 'menu': False, 'paused': False, 'driving': False}
    out['demo_open'] = _with_ui(_m(), demo=dict(demo))
    out['demo_stopped'] = _with_ui(_m(), demo=dict(demo, run=False))
    out['demo_hand_lost'] = _with_ui(_m(), demo=dict(demo, left=False))
    out['demo_menu'] = _with_ui(_m(), demo=dict(demo, menu=True))
    out['demo_paused'] = _with_ui(_m(), demo=dict(demo, paused=True))
    out['dashboard_open'] = _m(dashboard_open=True)
    out['paused'] = _m(paused=True)
    out['profile_bound'] = _bound()
    m = _m('buttons')
    m['ui']['ess'] = 'off'
    out['profile_empty'] = m
    m = _m()
    m['s'].update(wheel_output=False, gamepad=False)
    out['game_output_off'] = m
    m = _m()
    m['s'].update(wheel_output=True, gamepad=False)
    out['game_output_wheel'] = m
    out.update(_inputs_scenarios())
    out.update(_inputs_other_pages())
    return out


def clean(x):
    """JSON-safe, deterministic: bytes become a length-free marker, sets and tuples become sorted lists."""
    if isinstance(x, dict):
        return {str(k): clean(v) for k, v in x.items()}
    if isinstance(x, (set, frozenset)):
        return sorted((clean(v) for v in x), key=repr)
    if isinstance(x, (list, tuple)):
        return [clean(v) for v in x]
    if isinstance(x, (bytes, bytearray)):
        return '<bytes>'
    if isinstance(x, float):
        return round(x, 6)
    if isinstance(x, str):
        return re.sub(r'\?k=[0-9a-f]+', '?k=<key>', x)     # picture cache keys differ between runs
    return x


def build():
    result = {}
    with mock.patch('time.monotonic', return_value=1000.0):
        for name, m in scenarios().items():
            assets = {}
            state = clean(web_ui.snapshot(m, assets))
            if name.startswith('inputs_'):             # the Inputs scenarios compare the page itself, not the settings every page repeats
                for k in ('s', 'quick', 'palette', 'tele', 'game', 'hero', 'buttons'):
                    state.pop(k, None)
                for k in ('steps', 'step', 'hold', 'hold_conditions', 'hold_max', 'hold_release', 'hold_squeeze', 'fingers', 'levels'):
                    (state.get('ctl') or {}).pop(k, None)
                (state.get('ctl') or {}).pop('ctl', None)      # the same as ctls[hand]
                wheel = (state.get('ctl') or {}).get('wheel') or {}
                for k in ('items', 'buttons', 'spots', 'functions', 'extras', 'hats'):     # one short line per control instead of a dozen
                    if k in wheel:
                        wheel[k] = [' '.join(f'{a}={e[a]}' for a in ('id', 'state', 'on', 'sel', 'x', 'y', 'action', 'label') if a in e) for e in wheel[k]]
                for c in ((state.get('ctl') or {}).get('ctls') or {}).values():
                    for part in c.get('parts', []) + c.get('pills', []):
                        part.pop('poly', None)               # shapes are fixed drawing data, not state
            state['_assets'] = sorted(assets)             # which pictures the page would ask for; bytes and cache keys are not compared
            result[name] = state
    return json.loads(json.dumps(result, sort_keys=True, default=str))


def diff(a, b, path=''):
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b)):
            if k not in a:
                yield f'{path}/{k}: new key, value {b[k]!r:.200}'
            elif k not in b:
                yield f'{path}/{k}: key gone (was {a[k]!r:.200})'
            else:
                yield from diff(a[k], b[k], f'{path}/{k}')
    elif isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        for i, (x, y) in enumerate(zip(a, b)):
            yield from diff(x, y, f'{path}[{i}]')
    elif a != b:
        yield f'{path}: expected {a!r:.200} got {b!r:.200}'


class WebGoldenTests(unittest.TestCase):
    def test_web_state_matches_the_golden_file(self):
        expected = json.loads(FIXTURE.read_text(encoding='utf-8'))
        got = build()
        problems = []
        for name in sorted(set(expected) | set(got)):
            if name not in got:
                problems.append(f'[{name}] scenario missing from output')
            elif name not in expected:
                problems.append(f'[{name}] scenario not in fixture (run --update)')
            else:
                problems += [f'[{name}] {line}' for line in diff(expected[name], got[name])]
        if problems:
            self.fail(f'{len(problems)} difference(s) from tests/golden/web_state.json:\n' + '\n'.join(problems[:60]))

    def test_the_output_is_deterministic(self):
        self.assertEqual(build(), build())

    def test_a_control_with_no_spot_on_the_picture_is_left_off_the_wheel(self):
        m = _pictured(_inputs())
        del m['assign']['spots']['b2']
        spots = web_ui.snapshot(m, {})['ctl']['wheel']['spots']
        ids = {sp['id'] for sp in spots}
        self.assertIn('b1', ids)
        self.assertNotIn('b2', ids)


if __name__ == '__main__':
    if '--update' in sys.argv:
        FIXTURE.parent.mkdir(exist_ok=True)
        data = build()
        FIXTURE.write_text(json.dumps(data, sort_keys=True, indent=1, ensure_ascii=False) + '\n', encoding='utf-8')
        print(f'wrote {FIXTURE} ({FIXTURE.stat().st_size} bytes, {len(data)} scenarios)')
    else:
        unittest.main()
