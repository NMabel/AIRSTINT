"""The Controls page of the Slipstream window: Touch & press, Fingers, Hold the wheel, Current list and Profiles, drawn natively.

Assign (the binding flow) is in slipstream_assign.py. These pages send the same actions as Carbon's Inputs page
(asg:* to move between tabs, bind:tune:* and bind:hold* to change a value), so a setting behaves the same in both layouts.
"""
import assign_page
import carbon_dashboard as cd
import input_map
import input_sources
import panel_ui

TABS = (('Assign', 'asg:sub:assign'), ('Touch & press', 'asg:tunetab:general'), ('Fingers', 'asg:tunetab:fingers'), ('Hold the wheel', 'asg:sub:hold'))


def _levels(panel):
    levels = panel.m.get('assign_levels') or ()
    return levels if len(levels) == 28 else (None,) * 28


def _meter(panel, rect, level, thresholds=()):
    """A live bar with a marker per threshold: (threshold, marker colour, colour the bar takes at or past it)."""
    if panel.dry:
        return
    import slipstream_ui as su
    x1, y1, x2, y2 = rect
    panel.box(rect, '#1B1E23', None, (y2 - y1) // 2)
    if level:
        color = su.WHITE
        for threshold, _, active in thresholds:
            if level >= threshold:
                color = active
        width = round((x2 - x1) * level)
        if width > 2:
            panel.box((x1, y1, x1 + width, y2), color, None, min((y2 - y1) // 2, width // 2))
    for threshold, marker, _ in thresholds:
        cut = x1 + round((x2 - x1) * threshold)
        panel.line((cut, y1 - 4), (cut, y2 + 4), marker, 3)


def _step(panel, x, y, width, tuning, key, shown, height=34):
    """[-] value [+] for one input_map tuning value."""
    steps = input_map.TUNING_STEPS[key]
    value = tuning[key]
    panel.button((x, y, x + height + 4, y + height), '−', f'bind:tune:{key}:down', disabled=value == steps[0], size=17)
    panel.button((x + width - height - 4, y, x + width, y + height), '+', f'bind:tune:{key}:up', disabled=value == steps[-1], size=17)
    panel.number(x + width / 2, y + height / 2, shown, 22, '#F1F3F6', 'c')


def _tabs(panel, x1, y1):
    sub = panel.ui.get('sub', 'assign')
    fingers = panel.ui.get('tune_tab') == 'fingers'
    selected = (sub == 'assign' and 'profiles_view' not in panel.ui, sub == 'tune' and not fingers, sub == 'tune' and fingers, sub == 'hold')
    tabs = TABS
    if sub == 'list':
        tabs, selected = TABS + (('Current list', 'asg:sub:list'),), selected + (True,)
    panel.segmented((x1, y1, x1 + 165 * len(tabs), y1 + 38), tuple((label, action, on) for (label, action), on in zip(tabs, selected)), 12)


def _touch(panel, x1, y, x2, y2, tuning, levels):
    import slipstream_ui as su
    cards = (
        ('touch_delay_ms', 'Touch delay', 'How long a finger rests before a touch counts. 0 is instant.'),
        ('pad_hard', 'Trackpad hard press', 'How hard the trackpad is pushed to count as a hard press.'),
        ('grip_hard', 'Grip hard squeeze', 'How hard the grip is squeezed to count as a hard squeeze.'),
        ('tap_ms', 'Squeeze tap time', 'Release a hard squeeze within this time to fire the tap input.'),
        ('hard_settle_ms', 'Light vs hard wait', 'For pad clicks and finger curls. Wait this long before firing the light input.'),
        ('slide_step', 'Pad slide step', 'How far a thumb slides on the pad for one step.'),
    )
    w, h = (x2 - x1 - 32) // 3, (y2 - y - 16) // 2
    for i, (key, title, hint) in enumerate(cards):
        cx, cy = x1 + (i % 3) * (w + 16), y + (i // 3) * (h + 16)
        panel.card((cx, cy, cx + w, cy + h))
        panel.text(cx + 18, cy + 28, title, 20, su.WHITE, 'display', .3)
        for n, line in enumerate(cd._wrap(hint, 13, 'body', w - 36)[:2]):
            panel.text(cx + 18, cy + 58 + n * 17, line, 13, su.DIM)
        vis = (cx + 18, cy + 100, cx + w - 18, cy + h - 78)
        panel.box(vis, '#060709', su.LINE, 10)
        value = tuning[key]
        mid_y = (vis[1] + vis[3]) // 2
        if key == 'touch_delay_ms':
            for j, name in enumerate(('Pad', 'Grip', 'A', 'B', 'Stick', 'Trig')):
                sx = vis[0] + 70 + j * ((vis[2] - vis[0] - 90) / 5)
                panel.label(sx, vis[1] + 20, name, 10, su.SILVER, 'c')
                for hand in range(2):
                    panel.led(sx, vis[1] + 46 + hand * 24, 'go' if levels[4 + hand * 6 + j] else None)
            for hand, name in enumerate(('L', 'R')):
                panel.label(vis[0] + 24, vis[1] + 46 + hand * 24, name, 11)
            shown = f'{value} ms'
        elif key in ('pad_hard', 'grip_hard'):
            for hand, name in enumerate(('L', 'R')):
                level = levels[int(key == 'grip_hard') + hand * 2]
                ry = vis[1] + 26 + hand * 40
                panel.label(vis[0] + 16, ry + 6, name, 11)
                _meter(panel, (vis[0] + 40, ry, vis[2] - 70, ry + 14), level or 0, ((value, su.WARN, su.WARN),))
                panel.text(vis[2] - 16, ry + 7, '—' if level is None else f'{round(level * 100)}%', 13, su.WHITE, 'body', 0, 'r')
            shown = f'{round(value * 100)} %'
        elif key == 'tap_ms':
            _meter(panel, (vis[0] + 22, mid_y - 8, vis[2] - 22, mid_y + 6), min(1, value / 1000), ((min(1, value / 1000), su.WARN, su.SILVER),))
            panel.label(vis[0] + 22, vis[3] - 18, 'Tap', 10)
            panel.label(vis[2] - 22, vis[3] - 18, 'Held · hard input', 10, su.DIM, 'r')
            shown = f'{value} ms'
        elif key == 'hard_settle_ms':
            panel.led(vis[0] + 34, mid_y, 'go' if value else None)
            panel.fit(vis[0] + 54, mid_y, 'LIGHT FIRES AT ONCE' if not value else f'LIGHT WAITS {value} MS', 16, su.WHITE, 'small', .06, vis[2] - vis[0] - 70)
            shown = f'{value} ms' if value else 'Off'
        else:
            if not panel.dry:
                panel.d.ellipse((vis[0] + 70, mid_y - 30, vis[2] - 70, mid_y + 30), outline=su.LINE2, width=2)
                panel.line((vis[0] + 110, mid_y), (vis[2] - 110, mid_y), su.SILVER, 3)
                for tip, sign in ((vis[0] + 110, 1), (vis[2] - 110, -1)):
                    for dy in (-10, 10):
                        panel.line((tip, mid_y), (tip + sign * 12, mid_y + dy), su.SILVER, 3)
            shown = f'{round(2 / value)} / pad'
        _step(panel, cx + 18, cy + h - 58, w - 36, tuning, key, shown)


def _fingers(panel, x1, y, x2, y2, tuning, levels):
    import slipstream_ui as su
    left = x1 + 880
    row_h = (y2 - 24 - y - 4 * 8) // 5
    for i, finger in enumerate(input_map.FINGERS):
        ry = y + i * (row_h + 8)
        panel.card((x1, ry, left, ry + row_h))
        panel.text(x1 + 18, ry + row_h / 2, finger.capitalize(), 20, su.WHITE, 'display', .3)
        curl, hard = f'{finger}_curl', f'{finger}_hard'
        thresholds = ((tuning[curl], su.WARN, su.WARN), (tuning[hard], su.STOP, su.GO))
        for hand, label in enumerate(('L', 'R')):
            level = levels[18 + hand * 5 + i]
            by = ry + row_h / 2 - 22 + hand * 30
            panel.label(x1 + 120, by + 6, label, 11)
            _meter(panel, (x1 + 142, round(by), x1 + 330, round(by) + 12), level or 0, thresholds)
            panel.text(x1 + 388, by + 6, '—' if level is None else f'{round(level * 100)}%', 13, su.SILVER, 'body', 0, 'r')
        for x, key, label in ((x1 + 410, curl, 'Curl level'), (x1 + 650, hard, 'Hard curl')):
            panel.label(x, ry + 24, label, 11)
            _step(panel, x, ry + row_h - 54, 210, tuning, key, f'{round(tuning[key] * 100)}%')
    panel.text(x1, y2 - 6, 'Amber marks the curl threshold and red marks hard curl. Each is a separate input on Assign.', 13, su.DIM)
    rx = left + 16
    panel.label(rx, y + 4, 'Live · both hands', 11)
    hh = (y2 - 24 - y - 24 - 16) // 2
    for hand, label in enumerate(('L hand', 'R hand')):
        cy = y + 24 + hand * (hh + 16)
        panel.card((rx, cy, x2, cy + hh))
        panel.label(rx + 18, cy + 24, label, 11, su.SILVER)
        for i, finger in enumerate(input_map.FINGERS):
            bx = rx + 18 + i * ((x2 - rx - 36) / 5)
            bw = (x2 - rx - 36) / 5 - 10
            top, bottom = cy + 44, cy + hh - 40
            level = levels[18 + hand * 5 + i]
            panel.box((round(bx), top, round(bx + bw), bottom), '#1B1E23', None, 4)
            if level and not panel.dry:
                color = su.GO if level >= tuning[finger + '_hard'] else su.WARN if level >= tuning[finger + '_curl'] else su.WHITE
                panel.box((round(bx), bottom - max(4, round((bottom - top) * level)), round(bx + bw), bottom), color, None, 4)
            panel.label(bx + bw / 2, bottom + 18, finger[0], 11, su.SILVER, 'c')


def _hold(panel, x1, y, x2, y2, store, tuning, levels):
    import slipstream_ui as su
    hold = input_map.clean_hold(store.get('hold'))
    conditions = (('squeeze', 'Squeeze'), ('grip_touch', 'Grip'), ('pad_touch', 'Pad'), ('stick_touch', 'Stick'),
                  ('a_touch', 'A'), ('b_touch', 'B'), ('trigger_touch', 'Trigger'))
    w = (x2 - x1 - 16) // 2
    card_h = 94 + max(len(hold['left']), len(hold['right'])) * 90 + 130
    for hand, side in enumerate(('left', 'right')):
        x = x1 + hand * (w + 16)
        combos = hold[side]
        panel.card((x, y, x + w, y + card_h))
        panel.text(x + 18, y + 30, f'{side.capitalize()} hand', 22, su.WHITE, 'display', .4)
        holding = levels[16 + hand]
        state = 'Holding' if holding else 'Free' if holding is not None else 'No reading'
        panel.led(x + w - 120, y + 30, 'go' if holding else None)
        panel.label(x + w - 18, y + 30, state, 11, su.MUTE, 'r')
        panel.label(x + 18, y + 64, f'Any of · {len(combos)} combo' + ('s' if len(combos) != 1 else ''), 11)
        for index, combo in enumerate(combos):
            cy = y + 108 + index * 90
            panel.text(x + 18, cy - 14, f'Combo {index + 1}' + (' · all of these together' if len(combo) > 1 else ''), 12, su.SILVER)
            kw = (w - 36 - 44 - 6 * 4) / 7
            for i, (condition, label) in enumerate(conditions):
                sx = round(x + 18 + i * (kw + 4))
                panel.button((sx, cy, round(sx + kw), cy + 54), label, f'bind:hold:{side}:{index}:{condition}', size=11,
                             sub=None if condition == 'squeeze' else 'Touch', on=condition in combo)
            panel.button((x + w - 18 - 40, cy, x + w - 18, cy + 54), '×', f'bind:holddel:{side}:{index}', size=18, disabled=len(combos) < 2)
        by = y + 108 + len(combos) * 90 - 14
        half = (w - 36 - 10) / 2
        panel.button((x + 18, by, round(x + 18 + half), by + 38), 'Add a combo', f'bind:holdadd:{side}', size=12, disabled=len(combos) >= input_map.HOLD_COMBOS)
        panel.button((round(x + 28 + half), by, x + w - 18, by + 38), 'Reset', f'bind:holdreset:{side}', size=12)
        words = 'Hold while ' + input_map.hold_words(combos) if any(combos) else 'Choose an input to hold the wheel.'
        for n, line in enumerate(cd._wrap(words, 13, 'body', w - 36)[:3]):
            panel.text(x + 18, by + 60 + n * 18, line, 13, su.SILVER)
    by = y + card_h + 16
    for i, (title, hint, key) in enumerate((('Squeeze level', 'How hard the grip must be squeezed to hold the wheel.', 'hold_squeeze'),
                                            ('Let go delay', 'Keeps holding briefly after the rule stops being true.', 'hold_release_ms'))):
        x = x1 + i * (w + 16)
        panel.card((x, by, x + w, by + 134))
        panel.text(x + 18, by + 30, title, 20, su.WHITE, 'display', .3)
        panel.text(x + 18, by + 58, hint, 13, su.DIM)
        value = tuning[key]
        if key == 'hold_squeeze':
            force = max((v for v in (levels[1], levels[3]) if v is not None), default=None)
            _meter(panel, (x + 18, by + 100, x + w - 18, by + 114), force or 0, ((value, su.WARN, su.WARN),))
            shown = f'{round(value * 100)}%'
        else:
            shown = f'{value} ms' if value else 'Instant'
        _step(panel, x + w - 18 - 160, by + 16, 160, tuning, key, shown)


def _list(panel, x1, y, x2, y2):
    """Every action SteamVR can bind and what it sends to the game (Carbon Dash's Current list)."""
    import slipstream_ui as su
    s, ui = panel.s, panel.ui
    bound = panel.m.get('bound') or {}
    gamepad = bool(s.get('gamepad'))
    rows = input_sources.ROWS
    per_page = panel_ui.ROWS_PER_PAGE
    page = min(int(ui.get('grp', 0)), (len(rows) - 1) // per_page)
    shown = rows[page * per_page:(page + 1) * per_page]
    panel.segmented((x1, y, x1 + 480, y + 36), (('Controls · gears · 1-6', 'grp:0', page == 0), ('Buttons 7-16', 'grp:1', page == 1)), 11)
    panel.text(x2, y + 18, 'SteamVR actions. Pick one to choose what it sends to the game.', 13, su.DIM, 'body', 0, 'r')
    column = (x2 - x1 - 16) // 2
    for i, action in enumerate(shown):
        rx = x1 + (i // 6) * (column + 16)
        ry = y + 52 + (i % 6) * 72
        rect = (rx, ry, rx + column, ry + 64)
        info = action in input_sources.INFO_ACTIONS
        selected = ui.get('pick') == action
        if info:
            panel.box(rect, su.S1, su.LINE, 12)
        else:
            panel.button(rect, '', f'pick:{"" if selected else action}', on=selected)
        if panel.dry:
            continue
        if panel.m.get('run'):
            where = bound.get(action)
            where_text, where_color = (str(where).upper(), su.SILVER) if where else ('NOT BOUND', su.DIM)
        else:
            where_text, where_color = 'START CONTROLS TO SEE', su.DIM
        panel.label(rx + 16, ry + 18, input_sources.label(action), 10)
        panel.fit(rx + 16, ry + 42, where_text, 18, where_color if not info else su.DIM, 'display', .5, column / 2 - 20, 'l', minimum=11)
        if info:
            value = {input_sources.TOGGLE_ACTION: 'GRAB / RELEASE · TOGGLE MODE', input_sources.PLACE_ACTION: 'MOVE · TILT · CARRY',
                     'pedal_throttle': 'THROTTLE', 'pedal_brake': 'BRAKE'}.get(action, '')
        else:
            entry = s['button_map'].get(action) or {}
            value = f'WHEEL {entry["wheel"]}' if entry.get('wheel') else 'OFF'
            if gamepad and entry.get('gamepad', 'None') != 'None':
                value += f' · {entry["gamepad"].upper()}'
        panel.fit(rx + column - 16, ry + 42, value, 18, su.DIM if info else (su.WHITE if selected else su.SILVER), 'display', .5, column / 2 - 20, 'r', minimum=11)
    fy = y + 52 + 6 * 72 + 8
    panel.line((x1, fy - 4), (x2, fy - 4))
    picked = ui.get('pick')
    if not picked:
        for n, line in enumerate(cd._wrap("Bind any control to these in SteamVR, on either hand. Place wheel: hold on the wheel's side (9 or 3 o'clock) to move it, on its top or bottom (12 or 6) to tilt it, "
                                          "both sides at once to carry it. Flip the pedals on the Wheel page.", 13, 'body', x2 - x1 - 250)[:3]):
            panel.text(x1, fy + 18 + n * 19, line, 13, su.DIM)
        panel.button((x2 - 220, fy + 6, x2, fy + 46), 'SteamVR bindings', 'bindings', disabled=not panel.run, size=12)
        return
    entry = s['button_map'][picked]
    panel.label(x1, fy + 14, input_sources.label(picked), 10)
    panel.text(x1, fy + 38, 'Sends', 20, su.WHITE, 'display', .4)
    px = x1 + 100
    panel.button((px, fy + 6, px + 44, fy + 50), '−', f'btn:{picked}:wheel:-1', size=20)
    label = f'Wheel button {entry["wheel"]}' if entry['wheel'] else 'Off'
    panel.box((px + 52, fy + 6, px + 262, fy + 50), su.S1, su.LINE, 10)
    panel.fit(px + 157, fy + 28, label.upper(), 16, su.WHITE, 'display', .5, 190, 'c')
    panel.button((px + 270, fy + 6, px + 314, fy + 50), '+', f'btn:{picked}:wheel:1', size=20)
    panel.button((px + 330, fy + 6, px + 560, fy + 50), f'Xbox · {entry["gamepad"]}', f'btn:{picked}:pad:next', disabled=not gamepad, size=12,
                 sub='Press to change' if gamepad else 'Gamepad output is off')
    part = str(entry.get('part') or '')
    has_parts = bool(panel.m.get('model_controls'))
    text = part.replace('_', ' ') or ('Auto' if picked in input_sources.SHIFT_ACTIONS else 'None')
    panel.button((px + 576, fy + 6, px + 806, fy + 50), text, f'btn:{picked}:part:1', disabled=not has_parts, size=12,
                 sub='Moves on the 3D wheel' if has_parts else 'Needs a model with parts')
    panel.button((x2 - 110, fy + 6, x2, fy + 50), 'Done', 'pick:', primary=True, size=13)


def _profiles(panel, x1, y, x2, y2):
    """Saved driving profiles: use one, duplicate one, make a new one from the current settings."""
    import slipstream_ui as su
    store = panel.s.get('input_profiles') or input_map.new_store()
    profiles = store['profiles']
    active = assign_page.active(store)
    pages = (len(profiles) + 3) // 4
    page = min(panel.ui['profiles_view'], pages - 1)
    left = x1 + 880
    w, h = (left - x1 - 16) // 2, 226
    for index, profile in enumerate(profiles[page * 4:page * 4 + 4], page * 4):
        px, py = x1 + (index % 2) * (w + 16), y + ((index % 4) // 2) * (h + 16)
        panel.card((px, py, px + w, py + h))
        current = profile is active
        values = panel.s if current else (profile.get('setup') or {}).get('settings', {})
        panel.fit(px + 18, py + 36, profile['name'], 24, su.WHITE, 'display', .3, w - 36)
        panel.label(px + 18, py + 66, 'Active' if current else 'Saved profile', 11, su.GO if current else su.DIM)
        if all(type(values.get(key)) in (int, float) and 0 < values[key] < 1000 for key in ('steering_range', 'wheel_width')):
            panel.text(px + 18, py + 98, f'{round(values["wheel_width"] * 100)} cm wheel · {round(values["steering_range"] * 2)}° lock to lock', 15, su.SILVER)
        panel.text(px + 18, py + 124, f'{sum(len(layer) for layer in profile["layers"])} bindings', 14, su.DIM)
        half = (w - 36 - 10) / 2
        panel.button((px + 18, py + h - 62, round(px + 18 + half), py + h - 18), 'In use' if current else 'Use', f'profile:use:{index}', disabled=current, on=current, size=13)
        panel.button((round(px + 28 + half), py + h - 62, px + w - 18, py + h - 18), 'Duplicate', f'profile:copy:{index}', disabled=len(profiles) >= 24, size=13)
    if pages > 1:
        by = y + 2 * (h + 16) + 4
        panel.button((x1, by, x1 + 50, by + 40), '‹', f'profiles:{max(0, page - 1)}', disabled=page == 0, size=20)
        panel.text(x1 + 100, by + 20, f'{page + 1} / {pages}', 15, su.SILVER, 'body', 0, 'c')
        panel.button((x1 + 150, by, x1 + 200, by + 40), '›', f'profiles:{min(pages - 1, page + 1)}', disabled=page == pages - 1, size=20)
    side = (left + 16, y, x2, y + 460)
    panel.card(side, 'What a profile saves')
    for i, name in enumerate(('Wheel size and position', 'Steering feel', 'Bindings', 'Touch, press and hold rules', 'Game output')):
        panel.led(side[0] + 24, side[1] + 66 + i * 34, 'go')
        panel.fit(side[0] + 42, side[1] + 66 + i * 34, name, 15, su.SILVER, 'body', 0, side[2] - side[0] - 60)
    panel.button((side[0] + 18, side[1] + 250, side[2] - 18, side[1] + 296), 'New from current', 'profile:new', primary=True, disabled=len(profiles) >= 24, size=13)
    half = (side[2] - side[0] - 36 - 10) / 2
    panel.button((side[0] + 18, side[1] + 308, round(side[0] + 18 + half), side[1] + 350), 'Import', 'profile_import', disabled=len(profiles) >= 24, size=12)
    panel.button((round(side[0] + 28 + half), side[1] + 308, side[2] - 18, side[1] + 350), 'Export active', 'profile_export', size=12)
    panel.text(side[0] + 18, side[1] + 388, 'Output changes apply when controls restart.', 13, su.DIM)


def controls(panel):
    import slipstream_ui as su
    x1, y1, x2, y2 = su.CONTENT
    if 'profiles_view' in panel.ui:
        panel.button((x1, y1, x1 + 190, y1 + 38), 'Back to controls', 'nav:buttons', size=12)
        panel.text(x1 + 210, y1 + 19, 'Your profiles', 20, su.WHITE, 'display', .4)
        _profiles(panel, x1, y1 + 54, x2, y2)
        return
    _tabs(panel, x1, y1)
    top = y1 + 54
    if panel.ui.get('sub', 'assign') == 'assign':
        import slipstream_assign
        slipstream_assign.assign(panel)
        return
    store = panel.s.get('input_profiles') or input_map.new_store(None)
    tuning = input_map.clean_tuning(store.get('tuning'))
    levels = _levels(panel)
    if panel.ui.get('sub') == 'list':
        _list(panel, x1, top, x2, y2)
    elif panel.ui.get('sub') == 'hold':
        _hold(panel, x1, top, x2, y2, store, tuning, levels)
    elif panel.ui.get('tune_tab') == 'fingers':
        _fingers(panel, x1, top, x2, y2, tuning, levels)
    else:
        _touch(panel, x1, top, x2, y2, tuning, levels)
