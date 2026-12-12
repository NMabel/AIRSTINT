"""The command palette of the Slipstream window (Ctrl K, or the Search key in the title bar): type a few letters, press Enter.

Every entry is one or more of the panel's ordinary actions, so the palette can do nothing a key on a page cannot. The entries are
fixed and numbered; a row sends palette:go:<n> and the launcher runs that entry's actions (run()). Typing is handled by the window
(airstint_ui.PanelHost); this module draws the overlay and knows what each entry does.
"""
GO = 'Go to'
DO = 'Do'
SET = 'Set'

ENTRIES = (
    ('Drive', GO, ('nav:drive',)),
    ('Wheel', GO, ('nav:wheel',)),
    ('Feel', GO, ('nav:feel',)),
    ('Controls · Assign', GO, ('nav:buttons', 'asg:sub:assign')),
    ('Controls · Touch & press', GO, ('nav:buttons', 'asg:tunetab:general')),
    ('Controls · Fingers', GO, ('nav:buttons', 'asg:tunetab:fingers')),
    ('Controls · Hold the wheel', GO, ('nav:buttons', 'asg:sub:hold')),
    ('Controls · Current list', GO, ('nav:buttons', 'asg:sub:list')),
    ('Profiles', GO, ('profiles:0',)),
    ('Settings', GO, ('nav:setup',)),
    ('Start controls', DO, ('start',)),
    ('Stop controls', DO, ('stop',)),
    ('Recenter the wheel', DO, ('recenter',)),
    ('Pause or resume output', DO, ('pause',)),
    ('Open SteamVR bindings', DO, ('bindings',)),
    ('Check SteamVR', DO, ('check',)),
    ('First-time setup', DO, ('welcome_open',)),
    ('Choose a wheel model', DO, ('model',)),
    ('Back to the built-in wheel', DO, ('model_clear',)),
    ('Open the log', DO, ('log',)),
    ('Windows game controllers', DO, ('joy',)),
    ('Reset the wheel position', DO, ('reset:position',)),
    ('Wheel size · Formula 28 cm', SET, ('set:wheel_width:0.28',)),
    ('Wheel size · GT 32 cm', SET, ('set:wheel_width:0.32',)),
    ('Wheel size · Road 37 cm', SET, ('set:wheel_width:0.37',)),
    ('Wheel size · Truck 45 cm', SET, ('set:wheel_width:0.45',)),
    ('Steering curve · Linear', SET, ('set:steer_curve:linear',)),
    ('Steering curve · Soft centre', SET, ('set:steer_curve:soft',)),
    ('Steering curve · Sharp', SET, ('set:steer_curve:sharp',)),
    ('Grip · Hold to steer', SET, ('set:mode:hold',)),
    ('Grip · Press to grab', SET, ('set:mode:toggle',)),
    ('Show the wheel in VR', SET, ('set:wheel_visible:1',)),
    ('Hide the wheel in VR', SET, ('set:wheel_visible:0',)),
    ('Game output · Racing wheel', SET, ('out:wheel',)),
    ('Game output · Xbox pad', SET, ('out:pad',)),
    ('Game output · Both', SET, ('out:both',)),
    ('Game output · None', SET, ('out:off',)),
    ('Window layout · Carbon Dash', SET, ('layout:carbon',)),
)
ROWS = 8


def matches(query):
    """The entries whose words all appear in the query, as (index, label, group), in catalogue order."""
    words = str(query or '').lower().split()
    return [(i, label, group) for i, (label, group, _) in enumerate(ENTRIES) if all(w in (group + ' ' + label).lower() for w in words)]


def run(panel_action, ui, index):
    """Do what entry `index` says (each action as an ordinary panel action) and close the palette."""
    ui.pop('palette', None)
    if 0 <= index < len(ENTRIES):
        for action in ENTRIES[index][2]:
            panel_action(action)


def key(ui, panel_action, keysym, char, ctrl=False):
    """One key press while the palette may be open. Returns True when the palette took it."""
    palette = ui.get('palette')
    if ctrl and keysym.lower() == 'k':
        if palette is None:
            ui['palette'] = {'q': '', 'sel': 0}
        else:
            ui.pop('palette', None)
        return True
    if palette is None:
        return False
    found = matches(palette['q'])
    if keysym == 'Escape':
        ui.pop('palette', None)
    elif keysym in ('Return', 'KP_Enter'):
        if found:
            run(panel_action, ui, found[min(palette['sel'], len(found) - 1)][0])
        else:
            ui.pop('palette', None)
    elif keysym == 'Down':
        palette['sel'] = min(max(0, len(found) - 1), palette['sel'] + 1, ROWS - 1)
    elif keysym == 'Up':
        palette['sel'] = max(0, palette['sel'] - 1)
    elif keysym == 'BackSpace':
        palette.update(q=palette['q'][:-1], sel=0)
    elif char and char.isprintable() and not ctrl and len(palette['q']) < 40:
        palette.update(q=palette['q'] + char, sel=0)
    return True                                             # nothing typed while the palette is open reaches the page


def draw(panel):
    """The overlay: a dimmed window, the search box, and up to eight matching entries."""
    import slipstream_ui as su
    palette = panel.ui.get('palette')
    if palette is None:
        return
    panel.hit((0, 0, su.WIDTH, su.HEIGHT), 'palette:close')      # a click outside closes it; the rows below are added after, so they win
    if not panel.dry:
        shade = su.Image.new('RGBA', (su.WIDTH, su.HEIGHT), (3, 4, 5, 160))
        panel.img.alpha_composite(shade, (0, 0))
    found = matches(palette['q'])
    shown = found[:ROWS]
    w, x = 640, (su.WIDTH - 640) // 2
    top = 110
    height = 64 + max(1, len(shown)) * 44 + 16
    panel.box((x, top, x + w, top + height), '#14161A', su.LINE2, 18)
    panel.text(x + 24, top + 32, palette['q'] or 'Type to search pages, actions and settings', 18, su.WHITE if palette['q'] else su.DIM, 'body')
    if not panel.dry and palette['q']:
        caret = x + 24 + su.cd._width(palette['q'], 18, 'body') + 2
        panel.line((caret, top + 20), (caret, top + 44), su.WHITE, 2)
    panel.line((x, top + 64), (x + w, top + 64), su.LINE)
    if not shown:
        panel.text(x + 24, top + 64 + 30, 'Nothing matches', 15, su.DIM)
    sel = min(palette['sel'], max(0, len(shown) - 1))
    for n, (index, label, group) in enumerate(shown):
        rect = (x + 8, top + 72 + n * 44, x + w - 8, top + 72 + n * 44 + 40)
        panel.hit(rect, f'palette:go:{index}')
        if panel.dry:
            continue
        hovered = panel.m.get('hovered') == f'palette:go:{index}'
        if n == sel or hovered:
            panel.box(rect, su.S3, su.LINE2, 10)
        panel.fit(rect[0] + 16, (rect[1] + rect[3]) / 2, label, 16, su.WHITE if n == sel or hovered else su.SILVER, 'body', 0, w - 160)
        panel.label(rect[2] - 16, (rect[1] + rect[3]) / 2, group, 10, su.DIM, 'r')
