"""Input tuning cards for the shared dashboard."""
import carbon_dashboard as cd
import input_map
import window_layout as wl


def _step(panel, x, y, width, tuning, key, value):
    steps = input_map.TUNING_STEPS[key]
    panel.key((x, y, x + 76, y + 76), '−', f'bind:tune:{key}:down',
              disabled=tuning[key] == steps[0], size=38)
    panel.fit(x + width / 2, y + 38, value, 35, cd.WHITE, max_width=width - 164)
    panel.key((x + width - 76, y, x + width, y + 76), '+', f'bind:tune:{key}:up',
              disabled=tuning[key] == steps[-1], size=38)


def _bar(panel, x, y, width, level, thresholds):
    if panel.dry:
        return
    panel.d.rounded_rectangle((x, y, x + width, y + 22), 5, fill='#1B1E23')
    if level:
        color = cd.WHITE
        for threshold, _, active in thresholds:
            if level >= threshold:
                color = active
        panel.d.rounded_rectangle((x, y, x + round(width * level), y + 22), 5, fill=color)
    for threshold, marker, _ in thresholds:
        cut = x + round(width * threshold)
        panel.d.line((cut, y - 5, cut, y + 27), fill=marker, width=4)


def _sensor(panel, x, y, width, label, level, thresholds):
    panel.text(x, y, label, 18, cd.DIM)
    _bar(panel, x + 80, y, width - 154, level or 0, thresholds)
    panel.text(x + width, y, '—' if level is None else f'{round(level * 100)} %',
               19, cd.WHITE, align='r')


def assigned_tuning(panel, store, assigned, opened, x=1600, width=252):
    """Show the sensor and adjustments that apply to the selected controller input."""
    if assigned:
        side, _, name = assigned.partition('_')
    else:
        side, _, name = (opened or '').partition('_')
    rows = ()
    sensor = None
    hand = int(side == 'right')
    if name in ('grip', 'grip_hard', 'grip_tap'):
        rows = (('grip_hard', 'Hard squeeze', '%'), ('tap_ms', 'Tap window', 'ms'))
        sensor = (1 + hand * 2, 'Grip', 'grip_hard')
    elif name == 'slide' or name.startswith('pad_slide_'):
        rows = (('slide_step', 'Slide step', '/ pad'),)
    elif name == 'pad' or (name.startswith('pad_') and not name.startswith('pad_touch')):
        rows = (('pad_hard', 'Hard press', '%'), ('hard_settle_ms', 'Light vs hard wait', 'ms'))
        sensor = (hand * 2, 'Pad', 'pad_hard')
    elif name.endswith('_touch') or name.startswith('pad_touch_'):
        rows = (('touch_delay_ms', 'Touch delay', 'ms'),)
    else:
        finger, _, threshold = name.partition('_')
        if finger in input_map.FINGERS and threshold in ('curl', 'hard'):
            rows = ((f'{finger}_curl', 'Curl level', '%'), (f'{finger}_hard', 'Hard curl', '%'))
            sensor = (18 + hand * 5 + input_map.FINGERS.index(finger), 'Curl', f'{finger}_curl')

    if not rows:
        return False
    tuning = input_map.clean_tuning(store.get('tuning'))
    if sensor:
        index, label, key = sensor
        levels = panel.m.get('assign_levels') or ()
        thresholds = [(tuning[key], cd.WARN, cd.GO)]
        if label == 'Curl':
            thresholds = [(tuning[key], cd.WARN, cd.WARN), (tuning[f'{finger}_hard'], cd.STOP, cd.GO)]
        level = levels[index] if len(levels) == 28 else None
        panel.chip((x, 300, x + width, 456))
        panel.lbl(x + 22, 335, {'Grip': 'Squeeze now', 'Pad': 'Press now', 'Curl': 'Curl now'}[label], 17, cd.DIM)
        panel.fit(x + width - 20, 334, '—' if level is None else f'{round(level * 100)} %',
                  35, cd.WHITE, max_width=130, align='r')
        _bar(panel, x + 22, 377, width - 44, level or 0, thresholds)
        panel.text(x + 22, 416, 'The marker shows the current threshold.', 17, cd.DIM)
    for i, (key, label, unit) in enumerate(rows):
        y = 476 + i * 103
        steps = input_map.TUNING_STEPS[key]
        value = tuning[key]
        shown = f'{round(value * 100)} %' if unit == '%' else f'{value / 1000:g} s' if unit == 'ms' else f'{round(2 / value)} / pad'
        panel.lbl(x, y + 14, label, 17, cd.DIM)
        panel.fit(x + width, y + 12, shown, 31, cd.WHITE, max_width=140, align='r')
        panel.key((x, y + 36, x + 66, y + 96), '−', f'bind:tune:{key}:down', disabled=value == steps[0], size=30)
        panel.key((x + width - 66, y + 36, x + width, y + 96), '+', f'bind:tune:{key}:up', disabled=value == steps[-1], size=30)
        if not panel.dry:
            for j in range(10):
                left = x + 78 + j * (width - 156) / 10
                panel.d.rectangle((left, y + 47, left + (width - 156) / 10 - 4, y + 83),
                                  fill=cd.SILVER if j < round(10 * (value - steps[0]) / (steps[-1] - steps[0])) else '#1B1E23')
    return True


def _touch(panel, tuning, levels):
    cards = (
        ('touch_delay_ms', 'Touch delay', 'How long a finger rests before a touch counts. 0 is instant.'),
        ('pad_hard', 'Trackpad hard press', 'How hard the trackpad is pushed to count as a hard press.'),
        ('grip_hard', 'Grip hard squeeze', 'How hard the grip is squeezed to count as a hard squeeze.'),
        ('tap_ms', 'Squeeze tap time', 'Release a hard squeeze within this time to fire the tap input.'),
        ('hard_settle_ms', 'Light vs hard wait', 'For pad clicks and finger curls. Wait this long before firing the light input.'),
        ('slide_step', 'Pad slide step', 'How far a thumb slides on the pad for one step.'),
    )
    for i, (key, title, hint) in enumerate(cards):
        x, y = 184 + (i % 3) * 572, 264 + (i // 3) * 404
        wl.card(panel, (x, y, x + 540, y + 376))
        panel.text(x + 26, y + 18, title.upper(), 32, cd.WHITE, 'display')
        for n, line in enumerate(cd._wrap(hint, 18, 'body', 486)):
            panel.text(x + 26, y + 65 + n * 21, line, 18, cd.SILVER)
        wl.card(panel, (x + 26, y + 115, x + 514, y + 268), fill='#060709')
        value = tuning[key]
        if key == 'touch_delay_ms':
            for j, name in enumerate(('PAD', 'GRIP', 'A', 'B', 'STICK', 'TRIG')):
                sx = x + 112 + j * 67
                panel.lbl(sx, y + 155, name, 15, cd.SILVER, 'c')
                for hand in range(2):
                    panel.led(sx, y + 186 + hand * 26, 'go' if levels[4 + hand * 6 + j] else None)
            for hand, name in enumerate(('L', 'R')):
                panel.lbl(x + 55, y + 186 + hand * 26, name, 16, cd.DIM)
            shown = f'{value} ms'
        elif key in ('pad_hard', 'grip_hard'):
            for hand, name in enumerate(('L', 'R')):
                _sensor(panel, x + 45, y + 160 + hand * 41, 450, name,
                        levels[int(key == 'grip_hard') + hand * 2], ((value, cd.WARN, cd.WARN),))
            shown = f'{round(value * 100)} %'
        elif key == 'tap_ms':
            _bar(panel, x + 48, y + 174, 444, min(1, value / 1000), ((min(1, value / 1000), cd.WARN, cd.SILVER),))
            panel.lbl(x + 48, y + 220, 'Tap', 16, cd.DIM)
            panel.lbl(x + 482, y + 220, 'Held · hard input', 16, cd.DIM, 'r')
            shown = f'{value} ms'
        elif key == 'hard_settle_ms':
            panel.led(x + 82, y + 193, 'go' if value else None)
            panel.fit(x + 290, y + 193, 'LIGHT FIRES AT ONCE' if not value else f'LIGHT WAITS {value} MS',
                      21, cd.WHITE, 'small', .06, 360)
            shown = f'{value} ms' if value else 'Off'
        else:
            if not panel.dry:
                cy = y + 192
                panel.d.ellipse((x + 100, cy - 40, x + 440, cy + 40), outline=cd.LINE2, width=3)
                panel.line((x + 174, cy), (x + 366, cy), cd.SILVER, 4)
                for tip, sign in ((174, 1), (366, -1)):
                    for dy in (-16, 16):
                        panel.line((x + tip, cy), (x + tip + sign * 20, cy + dy), cd.SILVER, 4)
            shown = f'{round(2 / value)} / pad'
        _step(panel, x + 26, y + 282, 488, tuning, key, shown)


def _fingers(panel, tuning, levels):
    for i, finger in enumerate(input_map.FINGERS):
        y = 264 + i * 146
        wl.card(panel, (184, y, 1312, y + 134))
        panel.fit(210, y + 69, finger.upper(), 30, cd.WHITE, max_width=166, align='l')
        curl, hard = f'{finger}_curl', f'{finger}_hard'
        thresholds = ((tuning[curl], cd.WARN, cd.WARN), (tuning[hard], cd.STOP, cd.GO))
        for hand, label in enumerate(('L', 'R')):
            level = levels[18 + hand * 5 + i]
            sy = y + 43 + hand * 34
            panel.lbl(390, sy + 8, label, 16, cd.DIM)
            _bar(panel, 426, sy, 194, level, thresholds)
            panel.fit(686, sy + 9, '—' if level is None else f'{round(level * 100)}%',
                      18, cd.SILVER, 'small', .06, 62, 'r')
        for x, key, label, light in ((716, curl, 'Curl level', cd.WARN), (1012, hard, 'Hard curl', cd.STOP)):
            if not panel.dry:
                panel.d.ellipse((x, y + 24, x + 12, y + 36), fill=light)
            panel.lbl(x + 22, y + 30, label, 17, cd.DIM)
            _step(panel, x, y + 48, 268, tuning, key, f'{round(tuning[key] * 100)}%')
    panel.lbl(1352, 276, 'Live · Both hands', 18, cd.DIM)
    for hand, label in enumerate(('L hand', 'R hand')):
        y = 300 + hand * 310
        wl.card(panel, (1352, y, 1872, y + 296), fill='#060709')
        panel.lbl(1376, y + 28, label, 18, cd.SILVER)
        for i, finger in enumerate(input_map.FINGERS):
            x = 1376 + i * 97
            level = levels[18 + hand * 5 + i]
            if not panel.dry:
                panel.d.rounded_rectangle((x, y + 51, x + 84, y + 250), 4, fill='#1B1E23')
                if level:
                    color = cd.GO if level >= tuning[finger + '_hard'] else cd.WARN if level >= tuning[finger + '_curl'] else cd.WHITE
                    panel.d.rectangle((x, y + 250 - round(level * 198), x + 84, y + 250), fill=color)
            panel.lbl(x + 42, y + 272, finger[0].upper(), 17, cd.SILVER, 'c')
    for i, line in enumerate(cd._wrap('Amber marks the curl threshold. Red marks hard curl. Each threshold is a separate input on Assign. A bar turns amber at curl and green at hard curl.', 18, 'body', 1110)):
        panel.text(184, 998 + 23 * i, line, 18, cd.DIM)


def _hold(panel, store, tuning, levels):
    hold = input_map.clean_hold(store.get('hold'))
    conditions = (
        ('squeeze', 'Squeeze'), ('grip_touch', 'Grip'), ('pad_touch', 'Pad'),
        ('stick_touch', 'Stick'), ('a_touch', 'A'), ('b_touch', 'B'),
        ('trigger_touch', 'Trigger'),
    )
    # Leave space for a third combo only when either hand actually uses one.
    card_bottom = 740 + 110 * max(0, max(len(hold[s]) for s in ('left', 'right')) - 2)
    for hand, side in enumerate(('left', 'right')):
        x = 184 + hand * 860
        combos = hold[side]
        wl.card(panel, (x, 264, x + 828, card_bottom))
        panel.text(x + 26, 284, f'{side.upper()} HAND', 38, cd.WHITE, 'display')
        holding = levels[16 + hand]
        state = 'HOLDING' if holding else 'FREE' if holding is not None else 'NO READING'
        panel.led(x + 660, 307, 'go' if holding else None)
        panel.fit(x + 800, 307, state, 20, cd.WHITE, 'small', .06, 128, 'r')
        panel.lbl(x + 26, 350, f'Any of · {len(combos)} combo' + ('s' if len(combos) != 1 else ''), 18, cd.DIM)
        for index, combo in enumerate(combos):
            y = 397 + index * 115
            caption = f'Combo {index + 1}' + (' · all of these together' if len(combo) > 1 else '')
            panel.lbl(x + 26, y - 17, caption, 17, cd.SILVER)
            for i, (condition, label) in enumerate(conditions):
                sx = x + 26 + i * 99
                panel.key((sx, y, sx + 91, y + 74), label.upper(),
                          f'bind:hold:{side}:{index}:{condition}', size=19,
                          sub=None if condition == 'squeeze' else 'Touch', on=condition in combo)
            panel.key((x + 719, y, x + 800, y + 74), '×', f'bind:holddel:{side}:{index}',
                      size=32, disabled=len(combos) < 2)
        y = 376 + len(combos) * 115
        panel.key((x + 26, y, x + 408, y + 74), 'ADD A COMBO', f'bind:holdadd:{side}',
                  size=24, disabled=len(combos) >= input_map.HOLD_COMBOS)
        panel.key((x + 420, y, x + 800, y + 74), 'RESET', f'bind:holdreset:{side}', size=24)
        words = 'Hold while ' + input_map.hold_words(combos) if any(combos) else 'Choose an input to hold the wheel.'
        for i, line in enumerate(cd._wrap(words, 17, 'body', 774)):
            panel.text(x + 26, y + 89 + i * 20, line, 17, cd.SILVER)

    y = card_bottom + 32
    for x, title, hint, key in (
            (184, 'Squeeze level', 'How hard the grip must be squeezed to hold the wheel.', 'hold_squeeze'),
            (1044, 'Let go delay', 'Keeps holding briefly after the rule stops being true.', 'hold_release_ms')):
        wl.card(panel, (x, y, x + 828, y + 160))
        panel.text(x + 26, y + 17, title.upper(), 32, cd.WHITE, 'display')
        for i, line in enumerate(cd._wrap(hint, 18, 'body', 424)):
            panel.text(x + 26, y + 62 + i * 21, line, 18, cd.SILVER)
        value = tuning[key]
        if key == 'hold_squeeze':
            force = max((v for v in (levels[1], levels[3]) if v is not None), default=None)
            _bar(panel, x + 26, y + 124, 345, force, ((value, cd.WARN, cd.WARN),))
            panel.fit(x + 453, y + 135, '—' if force is None else f'{round(force * 100)}%',
                      18, cd.SILVER, 'small', .04, 68, 'r')
            shown = f'{round(value * 100)}%'
        else:
            shown = f'{value} ms' if value else 'Instant'
        _step(panel, x + 478, y + 42, 322, tuning, key, shown)


def inputs_new(panel):
    if 'profiles_view' in panel.ui:
        from page_profiles import profiles_new
        profiles_new(panel)
        return
    sub = panel.ui.get('sub', 'assign')
    hold = sub == 'hold'
    fingers = panel.ui.get('tune_tab') == 'fingers'
    tabs = (
        ('ASSIGN', None, 'asg:sub:assign', sub == 'assign'),
        ('TOUCH & PRESS', None, 'asg:tunetab:general', sub == 'tune' and not fingers),
        ('FINGERS', None, 'asg:tunetab:fingers', sub == 'tune' and fingers),
        ('HOLD THE WHEEL', None, 'asg:sub:hold', hold),
        ('CURRENT LIST', None, 'asg:sub:list', sub == 'list'),
    )
    panel.selector(tabs if sub == 'list' else tabs[:-1], 152, 76, 184,
                   1168 if sub == 'list' else 1000, 10, None, size=24)
    if sub == 'assign':
        panel.assign(shared=True)
        return
    if sub == 'list':
        panel.buttons_list(shared=True)
        return
    store = panel.s.get('input_profiles') or input_map.new_store(None)
    tuning = input_map.clean_tuning(store.get('tuning'))
    levels = panel.m.get('assign_levels') or ()
    if len(levels) != 28:
        levels = (None,) * 28
    if hold:
        _hold(panel, store, tuning, levels)
    else:
        (_fingers if fingers else _touch)(panel, tuning, levels)
