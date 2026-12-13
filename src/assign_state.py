"""The Controls > Assign page's state worked out from the model, with no drawing and no window code (shared by the web window and Slipstream).

Do not import slipstream_*, carbon_dashboard, window_layout or page_* here: they import this one.
"""
import assign_page
import drive_state
import input_map


class AssignState:
    """Everything one view of the Assign page needs, so the pieces can share it."""

    def __init__(self, model, extras=False):
        model = drive_state.previewed(model)
        self.m = model
        self.s, self.ui = model['s'], model['ui']
        self.run = bool(model.get('run'))
        m, s, ui = self.m, self.s, self.ui
        view = m.get('assign') or {'controls': assign_page.controls_for(None), 'spots': {}, 'picture': None}
        self.controls, self.spots, self.picture = view['controls'], view['spots'], view.get('picture')
        self.functions = view.get('functions') or assign_page.function_controls()
        if extras:
            self.functions = self.functions + [f for f in assign_page.function_controls(True) if f['id'] in input_map.EXTRA_FUNCTIONS or f['id'] in input_map.HAT_FUNCTIONS]
        self.st = drive_state.assign_state(s, ui, self.controls + self.functions)
        st = self.st
        self.profile, self.layer, self.wsel, self.slot, self.used, self.by_id = st['profile'], st['layer'], st['wsel'], st['slot'], st['used'], st['by_id']
        self.hand = ui.get('hand', 'right')
        self.picking = ui.get('picking')
        self.opened = ui.get('ing')
        self.outline = view.get('outlines')

    # state of one input and what pressing it does (the same rules as Carbon Dash's Assign page)
    def slot_key(self, control, slot, layer=None):
        return drive_state.slot_input(self.profile, self.layer if layer is None else layer, control, slot)

    def first_slot(self, c):
        return next((sl for sl in c['slots'] if not self.slot_key(c, sl)), c['slots'][0])

    def next_slot(self, c, now):
        return next((sl for sl in c['slots'] if sl != now and not self.slot_key(c, sl)), now)

    def input_state(self, key):
        if key in input_map.FIXED:
            return 'fixed', 'FIXED'
        if key == self.profile.get('shift'):
            return 'shift', 'SHIFT'
        if key in self.used:
            c = self.by_id.get(self.used[key][0])
            return 'used', (c['short'] if c else '?')
        return 'free', ''

    def input_action(self, key):
        kind = self.input_state(key)[0]
        if kind in ('fixed', 'res') or (kind == 'shift' and self.picking != 'shift'):
            return None
        if self.picking == 'shift':
            return f'bind:shift:{key}'
        if self.wsel:
            return f'bind:set:{self.layer}:{key}:{self.wsel["id"]}:{self.slot}:{self.next_slot(self.wsel, self.slot)}'
        if key in self.used:
            return f'asg:w:{self.used[key][0]}:{self.used[key][1]}'
        return None

    def part_info(self, side, grp):
        """(state, label, sub, action) of one pressable part of a controller."""
        keys = assign_page.group_inputs(side, grp)
        st, wsel, picking, opened = self.st, self.wsel, self.picking, self.opened
        if len(keys) == 1:
            kind, text = self.input_state(keys[0])
            state = {'fixed': 'fixed', 'res': 'res', 'used': 'set', 'shift': 'set'}.get(kind) or ('cand' if (wsel or picking) else 'idle')
            if st['mine'] == keys[0] or (picking == 'shift' and self.profile.get('shift') == keys[0]):
                state = 'sel'
            return state, (grp.upper() if not text else text), None, self.input_action(keys[0])
        kinds = [self.input_state(k)[0] for k in keys]
        count = sum(1 for k in kinds if k in ('used', 'shift'))
        state = 'sel' if opened == f'{side}_{grp}' else 'link' if st['mine'] in keys else 'set' if count else \
            'cand' if ((wsel or picking) and 'free' in kinds) else 'idle'
        return state, {'tight': 'HARD'}.get(grp, grp.upper()), (str(count) if count else None), f'asg:g:{side}_{grp}'
