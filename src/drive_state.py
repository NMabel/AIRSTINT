"""The Drive page's state worked out from the panel model, with no drawing and no window code (shared by the web window and the old Tk panels).

Everything here takes the model dict. Do not import the page or window modules here: they import this one.
"""
import math
import time

import assign_page
import input_map


def previewed(model):
    """While the preview is open (the flask key in the title bar), draw pretend states instead of the real ones: controls stopped, a hand lost,
    the VR menu open, output paused, or simulated driving. Only the picture changes; nothing is sent to the bridge or the headset."""
    demo = (model.get('ui') or {}).get('demo')
    if not demo:
        return model
    shown = dict(model, run=demo['run'], tracking=(demo['left'], demo['right']), dashboard_open=demo['menu'], paused=demo['paused'], status=None)
    if demo['driving']:
        t = time.monotonic()
        pedal = math.sin(.9 * t + 1)
        shown.update(angle=round(70 * math.sin(1.3 * t) * 2) / 2, throttle=round(max(0., pedal) * .9, 2), brake=round(max(0., -pedal) * .6, 2))
    return shown


def hero_state(model):
    """The Drive headline as (tone, eyebrow, title, sub)."""
    m, s = model, model['s']
    if m.get('status'):
        return 'warn', 'Attention', 'Controls need attention', m['status']
    run = bool(m.get('run'))
    if not run and m.get('starting'):
        return None, 'Starting', 'Starting the controls', m['starting']
    if not run:
        return None, 'Stopped', 'Controls are stopped', 'Start controls and the wheel appears where you are looking.'
    if m.get('dashboard_open'):
        return 'warn', 'Wheel released', 'The VR menu is open', 'Game output is held neutral until you close the SteamVR menu.'
    if m.get('paused'):
        return 'warn', 'Paused', 'Output paused', 'The game sees a centred wheel and idle pedals until you resume.'
    left, right = m.get('tracking') or (False, False)
    if not (left or right):
        return 'warn', 'Wheel released', 'No controllers found', 'Turn them on and check SteamVR is running.'
    if not (left and right):
        side = 'Left' if not left else 'Right'
        return 'warn', 'Wheel released', f'{side} hand not tracked', f'Bring the {side.lower()} controller back into view, then take the wheel again.'
    out = 'a racing wheel and an Xbox pad' if (s.get('wheel_output') and s.get('gamepad')) else 'a racing wheel' if s.get('wheel_output') else 'an Xbox pad' if s.get('gamepad') else None
    sub = f'Steering and pedals go to the game as {out}.' if out else 'Game output is off. Everything here still works.'
    return 'go', 'Live', 'Output live', sub


def status_items(model):
    """The four lights of the title bar as (name, state): both hands, the game output, and game forces."""
    m, s = model, model['s']
    run = bool(m.get('run'))
    left, right = m.get('tracking') or (False, False)
    if s.get('wheel_output'):
        out = 'Wheel'
    elif s.get('gamepad'):
        out = 'Gamepad'
    else:
        out = 'Monitor'
    held = m.get('dashboard_open') or m.get('paused')
    return (('L', 'go' if (run and left) else ('stop' if run else None)),
            ('R', 'go' if (run and right) else ('stop' if run else None)),
            (out, (('warn' if held else 'go') if out != 'Monitor' else None) if run else None),
            ('Forces', 'go' if (run and s.get('wheel_dynamics')) else None))


def assign_state(s, ui, controls):
    """Everything the Assign page needs to know, worked out once: the active profile, the chosen wheel control and slot, what uses what."""
    store = s.get('input_profiles') or input_map.new_store(None)
    profile = assign_page.active(store)
    layer = int(ui.get('layer') or 0)
    by_id = {c['id']: c for c in controls}
    wsel = by_id.get(ui.get('wsel'))
    slot = None
    if wsel:
        slot = ui.get('slot') if ui.get('slot') in wsel['slots'] else next((sl for sl in wsel['slots'] if not slot_input(profile, layer, wsel, sl)), wsel['slots'][0])
    used = {key: (b['control'], b['slot']) if b.get('control') else (b['function'], 'fn') for key, b in profile['layers'][layer].items() if b.get('control') or b.get('function')}
    return {'store': store, 'profile': profile, 'layer': layer, 'by_id': by_id, 'wsel': wsel, 'slot': slot, 'used': used,
            'default': store.get('default') == profile['name'], 'mine': slot_input(profile, layer, wsel, slot) if wsel else None}


def slot_input(profile, layer, control, slot):
    """The input that sends a wheel control's slot (or carries a function) on a layer, or None."""
    if control['kind'] == 'function':
        return input_map.function_input(profile, layer, control['id'])
    return input_map.slot_input(profile, layer, control['id'], slot)


def numbers_in_use(model):
    """The wheel button numbers (1-32) that have something assigned to them."""
    s, ui = model['s'], model['ui']
    used = {int(e['wheel']) for e in (s.get('button_map') or {}).values() if isinstance(e, dict) and e.get('wheel')}
    view = model.get('assign') or {'controls': assign_page.controls_for(None), 'functions': assign_page.function_controls()}
    controls_ = view['controls']
    st = assign_state(s, ui, controls_ + (view.get('functions') or assign_page.function_controls()))
    for c in controls_:
        for sl in c['slots']:
            number = c.get('numbers', {}).get(sl)
            if number and any(slot_input(st['profile'], layer, c, sl) for layer in (0, 1)):
                used.add(int(number))
    return used
